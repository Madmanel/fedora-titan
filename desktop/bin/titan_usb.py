"""Motor de «USB de arranque»: lee los USB conectados, reconoce la imagen y la graba.

Sigue el método de Fedora Media Writer: no hay ningún ayudante propio con permisos de administrador,
todo se pide a UDisks2 por D-Bus y es él quien pide la contraseña cuando hace falta. Se han añadido:
- la comprobación de todo lo grabado (Media Writer solo comprueba las imágenes que llevan su propia
  suma, las de Fedora; las demás las da por buenas);
- las ISO de Windows, que no arrancan copiadas tal cual: se prepara un USB en FAT32 con sus archivos.

Solo se ofrecen unidades extraíbles que no use el sistema, y se vuelve a mirar justo antes de escribir.
"""
import array
import errno
import fcntl
import hashlib
import mmap
import os
import re
import shutil
import stat
import struct
import subprocess
import time

from gi.repository import Gio, GLib

MIB = 1024 * 1024
BLOQUE = 4 * MIB
MAX_FAT = 4 * 1024 * MIB - 1          # el archivo más grande que cabe en FAT32
TROZO_WIM = 3800                      # MiB de cada parte de install.wim
BLKGETSIZE64 = 0x80081272

UD = "org.freedesktop.UDisks2"
RAIZ = "/org/freedesktop/UDisks2"
# Donde el escritorio monta los USB. Una unidad montada en otro sitio la está usando el sistema.
MONTAJES_USB = ("/run/media/", "/media/", "/mnt/")


class Fallo(Exception):
    """Error con un texto listo para enseñar."""


class Cancelado(Exception):
    pass


class SinPermiso(Exception):
    """Se cerró la petición de contraseña: no se ha escrito nada."""


# ------------------------------------------------------------------ UDisks2

def _llamar(ruta, interfaz, metodo, firma=None, args=(), fds=None, bus=[None]):
    if bus[0] is None:
        bus[0] = Gio.bus_get_sync(Gio.BusType.SYSTEM)
    try:
        r, salida = bus[0].call_with_unix_fd_list_sync(
            UD, ruta, interfaz, metodo, GLib.Variant(firma, args) if firma else None, None,
            Gio.DBusCallFlags.ALLOW_INTERACTIVE_AUTHORIZATION, GLib.MAXINT, fds, None)
    except GLib.Error as e:
        nombre = Gio.DBusError.get_remote_error(e) or ""
        Gio.DBusError.strip_remote_error(e)
        if "NotAuthorized" in nombre:
            raise SinPermiso(e.message)
        f = Fallo(_explicar(e.message))
        f.nombre = nombre
        raise f
    return r.unpack(), salida


def _explicar(texto):
    if re.search(r"No such (device|file|interface|object)|not found|Object does not exist", texto, re.I):
        return "El USB se ha desconectado."
    if re.search(r"busy|in use", texto, re.I):
        return "Otro programa está usando el USB. Ciérralo y vuelve a intentarlo."
    return texto


def _objetos():
    return _llamar(RAIZ, "org.freedesktop.DBus.ObjectManager", "GetManagedObjects")[0][0]


def _texto(b):
    return bytes(b).rstrip(b"\0").decode(errors="replace")


def _opciones(**k):
    return {n.replace("_", "-"): GLib.Variant("b" if isinstance(v, bool) else "i" if isinstance(v, int) else "s", v)
            for n, v in k.items()}


# ------------------------------------------------------------------ unidades

def _montajes():
    """{dispositivo: [puntos de montaje]} y zonas de intercambio, según el núcleo."""
    out = {}
    try:
        with open("/proc/self/mounts", encoding="utf-8", errors="replace") as fh:
            for linea in fh:
                dev, punto = linea.split(" ")[:2]
                if dev.startswith("/dev/"):
                    punto = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), punto)
                    out.setdefault(os.path.realpath(dev), []).append(punto)
        with open("/proc/swaps", encoding="utf-8") as fh:
            for linea in fh.readlines()[1:]:
                out.setdefault(os.path.realpath(linea.split()[0]), []).append("[SWAP]")
    except OSError:
        pass
    return out


def _familia(dev):
    """El disco, sus particiones y todo lo que haya encima (LUKS, LVM, RAID)."""
    base = os.path.basename(dev)
    try:
        nombres = [base] + [n for n in os.listdir(f"/sys/class/block/{base}") if n.startswith(base)]
    except OSError:
        return {base}, False
    todos, encima = set(nombres), False
    while nombres:
        try:
            mas = os.listdir(f"/sys/class/block/{nombres.pop()}/holders")
        except OSError:
            continue
        encima = encima or bool(mas)
        nombres += [n for n in mas if n not in todos]
        todos.update(mas)
    return todos, encima


def en_uso_por_el_sistema(dev, montajes=None):
    """True si en el disco hay algo montado fuera de las carpetas de los USB, memoria de intercambio o
    un volumen abierto (LUKS, LVM, RAID). El USB desde el que se ha arrancado en vivo cae aquí."""
    montajes = _montajes() if montajes is None else montajes
    familia, encima = _familia(dev)
    if encima:
        return True
    return any(not p.startswith(MONTAJES_USB) for n in familia for p in montajes.get(f"/dev/{n}", []))


def leer_usb():
    """Las unidades extraíbles en las que se puede grabar, de menor a mayor."""
    obj, montajes, out = _objetos(), _montajes(), []
    for ruta, ifs in obj.items():
        b = ifs.get(f"{UD}.Block")
        if not b or f"{UD}.Partition" in ifs or b["Drive"] == "/":
            continue
        d = obj.get(b["Drive"], {}).get(f"{UD}.Drive")
        # MediaRemovable: lápices y tarjetas. «Removable» a secas también vale para los discos externos.
        if not d or not d["MediaRemovable"] or d["Optical"] or not d["MediaAvailable"] or not b["Size"]:
            continue
        if d["ConnectionBus"] not in ("usb", "sdio") and not d["Media"].startswith("flash"):
            continue
        dev = _texto(b["Device"])
        if b["ReadOnly"] or en_uso_por_el_sistema(dev, montajes):
            continue
        partes = []
        for r2, i2 in obj.items():
            b2 = i2.get(f"{UD}.Block")
            if b2 and b2["Drive"] == b["Drive"] and b2["IdUsage"] == "filesystem" and (
                    r2 == ruta or i2.get(f"{UD}.Partition", {}).get("Table") == ruta):
                puntos = [_texto(p) for p in i2.get(f"{UD}.Filesystem", {}).get("MountPoints", [])]
                usado = None
                if puntos:
                    try:
                        s = os.statvfs(puntos[0])
                        usado = (s.f_blocks - s.f_bfree) * s.f_frsize
                    except OSError:
                        pass
                partes.append({"nombre": b2["IdLabel"], "fs": b2["IdType"], "tamano": b2["Size"], "usado": usado})
        nombre = " ".join(f"{d['Vendor']} {d['Model']}".replace("_", " ").split())
        out.append({"ruta": ruta, "drive": b["Drive"], "dev": dev, "tamano": b["Size"],
                    "nombre": nombre or ("Tarjeta de memoria" if d["ConnectionBus"] != "usb" else "USB"),
                    "tarjeta": d["ConnectionBus"] == "sdio" or d["Media"].startswith("flash_sd"),
                    "id": d["Id"] or d["Serial"], "partes": partes})
    return sorted(out, key=lambda u: (u["tamano"], u["dev"]))


def huella_conectados():
    """Cambia al conectar o quitar una unidad; barata, para mirarla a menudo sin despertar a UDisks2."""
    out = []
    try:
        for n in sorted(os.listdir("/sys/block")):
            if not n.startswith(("loop", "ram", "zram", "dm-")):
                with open(f"/sys/block/{n}/size", encoding="ascii") as fh:
                    out.append((n, fh.read().strip()))
    except OSError:
        pass
    return tuple(out)


def _sigue_ahi(usb):
    """Vuelve a leer la unidad justo antes de escribir: tiene que ser la misma que se confirmó."""
    for u in leer_usb():
        if u["ruta"] == usb["ruta"]:
            if all(u[k] == usb[k] for k in ("dev", "tamano", "id", "drive", "nombre")):
                return
    raise Fallo("El USB ha cambiado o se ha desconectado. No se ha escrito nada.")


# ------------------------------------------------------------------ imágenes

def leer_imagen(ruta):
    """Qué es el archivo elegido. «problema» trae el motivo si no se puede grabar.
    clase: directa (se copia tal cual) o windows (hay que preparar el USB)."""
    im = {"ruta": ruta, "nombre": os.path.basename(ruta), "tamano": 0, "etiqueta": "", "clase": "", "problema": ""}
    try:
        with open(ruta, "rb") as fh:
            if not stat.S_ISREG(os.fstat(fh.fileno()).st_mode):
                im["problema"] = "No es un archivo de imagen."
                return im
            im["tamano"] = fh.seek(0, os.SEEK_END)
            fh.seek(0)
            cab = fh.read(1024)
            fh.seek(32768)
            desc = fh.read(64 * 2048)
    except OSError as e:
        im["problema"] = f"No se puede leer el archivo: {e.strerror}."
        return im
    # Tabla MBR con alguna partición, o GPT: el archivo ya tiene forma de disco y arranca copiado tal cual
    disco = cab[512:520] == b"EFI PART" or (cab[510:512] == b"\x55\xaa" and any(cab[446 + 16 * i + 4] for i in range(4)))
    iso = desc[1:6] == b"CD001"
    udf = any(desc[i + 1:i + 6] in (b"NSR02", b"NSR03") for i in range(0, len(desc) - 6, 2048))
    if iso:
        im["etiqueta"] = desc[40:72].decode("ascii", "replace").strip("\0 ")
        if struct.unpack_from("<I", desc, 80)[0] * 2048 > im["tamano"]:
            im["problema"] = "El archivo está incompleto. Vuelve a descargarlo."
            return im
    if disco:
        im["clase"] = "directa"
    elif udf:
        im["clase"] = "windows"        # se confirma al abrirla, antes de borrar el USB
    elif iso:
        im["problema"] = "Esta imagen es solo para CD o DVD: no puede arrancar desde un USB."
    else:
        im["problema"] = "No parece una imagen de arranque."
    return im


def necesario(im):
    """Lo que tiene que medir el USB como mínimo."""
    return im["tamano"] + (64 * MIB if im["clase"] == "windows" else 0)


# ------------------------------------------------------------------ trabajo

class Motor:
    """aviso(fase, hecho, total) se llama a menudo. cancelar es un threading.Event."""

    def __init__(self, aviso, cancelar):
        self.aviso, self.cancelar = aviso, cancelar

    def _seguir(self):
        if self.cancelar.is_set():
            raise Cancelado()

    def grabar(self, im, usb):
        ahora = leer_imagen(im["ruta"])
        if ahora["problema"]:
            raise Fallo(ahora["problema"])
        if (ahora["tamano"], ahora["clase"]) != (im["tamano"], im["clase"]):
            raise Fallo("El archivo ha cambiado desde que lo elegiste. No se ha escrito nada.")
        if necesario(im) > usb["tamano"]:
            raise Fallo("La imagen no cabe en este USB. No se ha escrito nada.")
        despierto = self._no_dormir()
        try:
            self.aviso("preparar", 0, 0)
            (self._windows if im["clase"] == "windows" else self._directa)(im, usb)
        except OSError as e:
            time.sleep(0.5)            # al desconectarlo, el núcleo da errores distintos (EIO, ENOSPC…)
            if not os.path.exists(usb["dev"]):
                raise Fallo("El USB se ha desconectado.")
            raise Fallo({errno.EIO: "El USB ha dado un error al leer o escribir. Puede que esté estropeado.",
                         errno.ENOSPC: "No queda sitio en el USB.",
                         errno.EROFS: "El USB está protegido contra escritura.",
                         errno.EBUSY: "Otro programa está usando el USB. Ciérralo y vuelve a intentarlo.",
                         errno.ENODEV: "El USB se ha desconectado.", errno.ENXIO: "El USB se ha desconectado.",
                         errno.ENOMEDIUM: "El USB se ha desconectado."}.get(e.errno, e.strerror or str(e)))
        finally:
            if despierto is not None:
                os.close(despierto)

    @staticmethod
    def _no_dormir():
        try:
            bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
            r, fds = bus.call_with_unix_fd_list_sync(
                "org.freedesktop.login1", "/org/freedesktop/login1", "org.freedesktop.login1.Manager", "Inhibit",
                GLib.Variant("(ssss)", ("sleep:idle:handle-lid-switch", "USB de arranque", "Grabando un USB", "block")),
                None, Gio.DBusCallFlags.NONE, 5000, None, None)
            return fds.get(r.unpack()[0])
        except GLib.Error:
            return None

    @staticmethod
    def _desmontar(usb):
        for ruta, ifs in _objetos().items():
            if ifs.get(f"{UD}.Block", {}).get("Drive") == usb["drive"]:
                for _ in ifs.get(f"{UD}.Filesystem", {}).get("MountPoints", []):
                    _llamar(ruta, f"{UD}.Filesystem", "Unmount", "(a{sv})", ({},))

    # ---- copia directa

    def _directa(self, im, usb):
        _sigue_ahi(usb)
        self._desmontar(usb)
        # O_EXCL: el núcleo se niega si algo lo tiene montado. O_DIRECT: sin pasar por la memoria, así el
        # avance es el real, no se llena la RAM y la comprobación lee del USB y no de la copia en memoria.
        r, fds = _llamar(usb["ruta"], f"{UD}.Block", "OpenDevice", "(sa{sv})",
                         ("rw", _opciones(flags=os.O_EXCL | os.O_DIRECT | os.O_CLOEXEC)))
        fd = fds.get(r[0])
        try:
            med = array.array("Q", [0])
            fcntl.ioctl(fd, BLKGETSIZE64, med)
            if os.fstat(fd).st_rdev != os.stat(usb["dev"]).st_rdev or med[0] != usb["tamano"]:
                raise Fallo("El USB ha cambiado o se ha desconectado. No se ha escrito nada.")
            self._seguir()
            with open(im["ruta"], "rb", buffering=0) as fh, mmap.mmap(-1, BLOQUE) as buf:
                suma = self._escribir(fh, fd, buf, im["tamano"], usb["tamano"])
                self._comprobar(fd, buf, im["tamano"], suma)
        finally:
            os.close(fd)

    @staticmethod
    def _leer_trozo(fh, buf, n):
        """Llena buf con n bytes y pone a cero el resto hasta el siguiente bloque de 4096."""
        vista, hecho = memoryview(buf), 0
        try:
            while hecho < n:
                k = fh.readinto(vista[hecho:n])
                if not k:
                    raise Fallo("No se ha podido leer entera la imagen.")
                hecho += k
            justo = -(-n // 4096) * 4096
            vista[n:justo] = bytes(justo - n)
        finally:
            vista.release()
        return justo

    @staticmethod
    def _poner(fd, buf, n, pos):
        vista = memoryview(buf)
        try:
            hecho = 0
            while hecho < n:
                hecho += os.pwrite(fd, vista[hecho:n], pos + hecho)
        finally:
            vista.release()

    def _escribir(self, fh, fd, buf, total, capacidad):
        """El primer trozo se deja a ceros hasta el final: si se corta a medias, el USB queda vacío y no
        como un disco que parece bueno y no arranca."""
        suma, pos, primero = hashlib.sha256(), 0, b""
        while pos < total:
            self._seguir()
            n = min(BLOQUE, total - pos)
            justo = self._leer_trozo(fh, buf, n)
            suma.update(memoryview(buf)[:n])
            if pos == 0:
                primero = buf[:justo]
                buf[:justo] = bytes(justo)
            self._poner(fd, buf, justo, pos)
            pos += n
            self.aviso("grabar", pos, total)
        # La copia de la tabla GPT que hubiera al final del USB confundiría a los particionadores
        cola = capacidad // 4096 * 4096 - MIB
        if cola >= -(-total // 4096) * 4096:
            buf[:MIB] = bytes(MIB)
            self._poner(fd, buf, MIB, cola)
        self._seguir()
        buf[:len(primero)] = primero
        self._poner(fd, buf, len(primero), 0)
        os.fsync(fd)
        return suma.digest()

    def _comprobar(self, fd, buf, total, esperada):
        suma, pos = hashlib.sha256(), 0
        while pos < total:
            self._seguir()
            n = min(BLOQUE, total - pos)
            justo, hecho = -(-n // 4096) * 4096, 0
            vista = memoryview(buf)
            try:
                while hecho < justo:
                    k = os.preadv(fd, [vista[hecho:justo]], pos + hecho)
                    if not k:
                        raise OSError(errno.EIO, "")
                    hecho += k
                suma.update(vista[:n])
            finally:
                vista.release()
            pos += n
            self.aviso("comprobar", pos, total)
        if suma.digest() != esperada:
            raise Fallo("Lo grabado no coincide con la imagen. El USB está estropeado o no tiene la capacidad que dice.")

    # ---- Windows

    def _windows(self, im, usb):
        if not shutil.which("wimlib-imagex"):
            raise Fallo("Falta el programa «wimlib», necesario para las imágenes de Windows.")
        with open(im["ruta"], "rb") as fh:
            r, _ = _llamar(f"{RAIZ}/Manager", f"{UD}.Manager", "LoopSetup", "(ha{sv})",
                           (0, _opciones(read_only=True)), Gio.UnixFDList.new_from_array([os.dup(fh.fileno())]))
        lazo, parte = r[0], None
        try:
            origen = self._montar(lazo)
            lista = self._revisar(origen, usb)
            self._seguir()
            _sigue_ahi(usb)
            self._desmontar(usb)
            parte = self._formatear(usb, "vfat", "WINDOWS", "0x0c")
            destino = self._montar(parte)
            sumas = self._copiar(origen, destino, lista)
            # Se desmonta y se vuelve a montar para que la comprobación lea del USB y no de la memoria
            _llamar(parte, f"{UD}.Filesystem", "Unmount", "(a{sv})", ({},))
            self._comprobar_archivos(self._montar(parte), sumas)
        finally:
            for ruta, interfaz, metodo in ((parte, "Filesystem", "Unmount"), (lazo, "Filesystem", "Unmount"),
                                           (lazo, "Loop", "Delete")):
                if ruta:
                    try:
                        _llamar(ruta, f"{UD}.{interfaz}", metodo, "(a{sv})", ({},))
                    except (Fallo, SinPermiso):
                        pass

    @staticmethod
    def _montar(ruta):
        for intento in range(40):       # UDisks2 tarda un momento en reconocer lo recién creado
            try:
                return _llamar(ruta, f"{UD}.Filesystem", "Mount", "(a{sv})", ({},))[0][0]
            except Fallo as e:
                if getattr(e, "nombre", "").endswith("AlreadyMounted"):
                    puntos = _objetos().get(ruta, {}).get(f"{UD}.Filesystem", {}).get("MountPoints", [])
                    if puntos:
                        return _texto(puntos[0])
                elif not getattr(e, "nombre", "").endswith(("UnknownMethod", "UnknownInterface", "UnknownObject")):
                    raise Fallo("No se ha podido abrir la imagen o el USB: " + str(e))
            time.sleep(0.25)
        raise Fallo("No se ha podido abrir la imagen o el USB.")

    @staticmethod
    def _revisar(origen, usb):
        """Comprueba que es un instalador de Windows y que cabrá, antes de borrar nada."""
        lista = []
        for base, _, archivos in os.walk(origen):
            for a in archivos:
                p = os.path.join(base, a)
                lista.append((os.path.relpath(p, origen), os.path.getsize(p)))
        nombres = {r.lower() for r, _ in lista}
        if "sources/boot.wim" not in nombres:
            raise Fallo("Esta imagen no es un instalador de Windows y no puede arrancar desde un USB.")
        if not any(re.fullmatch(r"efi/boot/boot(x64|aa64|ia32)\.efi", n) for n in nombres):
            raise Fallo("Esta versión de Windows no arranca en equipos UEFI y aquí no se admite.")
        for r, n in lista:
            if n > MAX_FAT and r.lower() != "sources/install.wim":
                raise Fallo(f"La imagen lleva un archivo demasiado grande para el USB ({r}).")
        if sum(-(-n // 65536) * 65536 for _, n in lista) + 48 * MIB > usb["tamano"]:
            raise Fallo("La imagen no cabe en este USB. No se ha escrito nada.")
        return sorted(lista)

    @staticmethod
    def _formatear(usb, fs, nombre, tipo):
        _llamar(usb["ruta"], f"{UD}.Block", "Format", "(sa{sv})", ("dos", {}))
        r, _ = _llamar(usb["ruta"], f"{UD}.PartitionTable", "CreatePartitionAndFormat", "(ttssa{sv}sa{sv})",
                       (MIB, 0, tipo, "", {}, fs, _opciones(label=nombre)))
        return r[0]

    def _copiar(self, origen, destino, lista):
        total, hecho, sumas = sum(n for _, n in lista), 0, {}
        buf = bytearray(BLOQUE)
        for rel, n in lista:
            a, b = os.path.join(origen, rel), os.path.join(destino, rel)
            os.makedirs(os.path.dirname(b), exist_ok=True)
            if n > MAX_FAT:
                self._partir(a, b[:-4] + ".swm", hecho, total)
                sumas[rel[:-4] + ".swm"] = (n, None)
                hecho += n
                continue
            suma, pendiente = hashlib.sha256(), 0
            with open(a, "rb", buffering=0) as fa, open(b, "wb", buffering=0) as fb:
                while k := fa.readinto(buf):
                    self._seguir()
                    vista = memoryview(buf)[:k]
                    suma.update(vista)
                    while vista:
                        vista = vista[fb.write(vista):]
                    hecho += k
                    pendiente += k
                    if pendiente >= 8 * BLOQUE:       # que no se acumule en memoria: el avance es el real
                        os.fdatasync(fb.fileno())
                        pendiente = 0
                    self.aviso("grabar", hecho, total)
                if fb.tell() != n:
                    raise Fallo("No se ha podido leer entera la imagen.")
            sumas[rel] = (n, suma.digest())
        fd = os.open(destino, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
        return sumas

    def _orden(self, args, al_esperar):
        p = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                             env=dict(os.environ, LC_ALL="C.UTF-8"))
        try:
            while True:
                try:
                    _, err = p.communicate(timeout=0.4)
                    break
                except subprocess.TimeoutExpired:
                    self._seguir()
                    al_esperar()
        except BaseException:
            p.kill()
            p.communicate()
            raise
        if p.returncode:
            raise Fallo("wimlib: " + (err.decode(errors="replace").strip().splitlines() or ["error desconocido"])[-1])

    @staticmethod
    def _partes(primera):
        """install.swm, install2.swm, install3.swm…"""
        base, out = primera[:-4], []
        while os.path.exists(p := base + (str(len(out) + 1) if out else "") + ".swm"):
            out.append(p)
        return out

    def _partir(self, wim, swm, hecho, total):
        def mirar():
            partes = self._partes(swm)
            if partes:
                fd = os.open(partes[-1], os.O_RDONLY)
                try:
                    os.fdatasync(fd)
                finally:
                    os.close(fd)
            self.aviso("grabar", min(total, hecho + sum(os.path.getsize(p) for p in partes)), total)
        self._orden(["wimlib-imagex", "split", wim, swm, str(TROZO_WIM)], mirar)
        for p in self._partes(swm):
            if os.path.getsize(p) > MAX_FAT:
                raise Fallo("No se ha podido dividir install.wim en partes que quepan en el USB.")
            with open(p, "rb") as fh:
                os.fsync(fh.fileno())

    def _comprobar_archivos(self, destino, sumas):
        total, hecho = sum(n for n, _ in sumas.values()), 0
        buf = bytearray(BLOQUE)
        for rel, (n, esperada) in sumas.items():
            ruta = os.path.join(destino, rel)
            if esperada is None:
                # wimlib guarda la suma de cada archivo dentro del .swm y la comprueba entera
                self._orden(["wimlib-imagex", "verify", ruta, f"--ref={ruta[:-4]}*.swm"],
                            lambda h=hecho: self.aviso("comprobar", h, total))
                hecho += n
                self.aviso("comprobar", hecho, total)
                continue
            suma = hashlib.sha256()
            with open(ruta, "rb", buffering=0) as fh:
                while k := fh.readinto(buf):
                    self._seguir()
                    suma.update(memoryview(buf)[:k])
                    hecho += k
                    self.aviso("comprobar", hecho, total)
            if suma.digest() != esperada:
                raise Fallo("Lo grabado no coincide con la imagen. El USB está estropeado o no tiene la capacidad que dice.")

    # ---- lo demás

    def vaciar(self, usb):
        """Deja el USB vacío y con todo su tamaño, para volver a guardar archivos."""
        self.aviso("vaciar", 0, 0)
        _sigue_ahi(usb)
        self._desmontar(usb)
        self._formatear(usb, "exfat", "USB", "0x07")


def expulsar(usb):
    Motor._desmontar(usb)
    _llamar(usb["drive"], f"{UD}.Drive", "Eject", "(a{sv})", ({},))
