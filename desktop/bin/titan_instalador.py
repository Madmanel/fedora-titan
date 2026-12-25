"""Motor del instalador: prepara el disco, copia el sistema de la ISO y lo deja listo para arrancar.

Lo usa el ayudante (titan-instalador-helper), como administrador. Los cambios de particiones los hace
el motor de «Particiones» (titan_particiones.py), con sus mismas comprobaciones.

Cómo queda el disco (GPT):
    arranque BIOS (1 MB, solo con el disco entero) · EFI propia (FAT32) · /boot (ext4) · Btrfs con root y home
Reglas que protegen los datos:
- nunca se toca el disco desde el que se ha arrancado, ni nada que esté montado por el sistema;
- junto a otro sistema solo se encoge una partición, y la EFI del otro sistema no se toca: se crea una propia;
- eligiendo particiones solo se borra la elegida, y una carpeta personal que ya exista se usa sin formatear;
- si el disco ha cambiado desde que se enseñó, no se hace nada;
- todo lo que puede fallar por falta de herramientas o de datos se comprueba antes de escribir."""
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import uuid

import titan_particiones as tp
from titan_particiones import ENTORNO, MIB, Fallo, orden

GB = 10 ** 9
MINIMO = 20 * GB              # disco entero más pequeño admitido
MINIMO_JUNTO = 25 * GB        # sitio mínimo junto a otro sistema
RESPIRO = 10 * GB             # lo que se deja libre como poco al sistema que ya había
EFI, BOOT = 512 * MIB, 2048 * MIB
GPT_BIOS = "21686148-6449-6E6F-744E-656564454649"
GPT_RESERVADA_WINDOWS = "e3c9e316-0b5c-4db8-817d-f92df00215ae"
SISTEMA = "Oliba"
MONTAJE = "btrfs"
OPCIONES = "compress=zstd:1"
# Arranque sin texto suelto: ni avisos menores del núcleo ni cursor, y la consola con el fondo de la animación
OPCIONES_ARRANQUE = ("rhgb quiet loglevel=3 vt.global_cursor_default=0 "
                     "vt.default_red=15 vt.default_grn=15 vt.default_blu=19")
MENU_ARRANQUE = "/usr/lib/titan/grub-menu.sh"      # títulos en español y, si hay otro sistema, el logo
FIRMWARE = "/sys/firmware/efi"
SESION = "titan.desktop"
CASAS = ("ext4", "btrfs", "xfs")          # sistemas de archivos que valen para reutilizar /home
NOMBRES_X = {"es": "es", "latam": "la-latin1", "us": "us", "gb": "uk", "fr": "fr", "de": "de", "pt": "pt-latin1",
             "it": "it"}      # distribución gráfica → la de la consola
HERRAMIENTAS = ("sfdisk", "partx", "wipefs", "mkfs.fat", "mkfs.ext4", "mkfs.btrfs", "btrfs", "cp", "chroot", "udevadm",
                "blkid")

# Lo que cambia entre Fedora y Debian: nombres del arranque y el grupo de los administradores. Los pasos distintos
# están en las funciones acabadas en _fedora y _debian.
ES_DEBIAN = os.path.isfile("/etc/debian_version")
if ES_DEBIAN:
    CARPETA_EFI, GRUB, INITRD, ADMIN = "debian", "grub", "initrd.img-{}", "sudo"
    IDIOMAS_DEBIAN = ("ca_ES.UTF-8", "en_GB.UTF-8", "en_US.UTF-8", "es_ES.UTF-8")    # los del escritorio, para cambiar después
else:
    CARPETA_EFI, GRUB, INITRD, ADMIN = "fedora", "grub2", "initramfs-{}.img", "wheel"
    HERRAMIENTAS += ("setfiles",)


def en_vivo():
    with open("/proc/cmdline", encoding="utf-8") as fh:
        return any(x.split("=")[0] == "rd.live.image" for x in fh.read().split())


def es_uefi():
    return os.path.isdir(FIRMWARE)


def origen():
    """El sistema limpio de la ISO, sin nada de lo que se haya hecho en la sesión en vivo."""
    sitios = ["/run/rootfsbase"]
    with open("/proc/self/mounts", encoding="utf-8") as fh:
        for l in fh:
            c = l.split()
            if c[1] == "/" and c[2] == "overlay":
                m = re.search(r"lowerdir=([^,]+)", c[3])
                sitios += m.group(1).split(":") if m else []
    for s in sitios:
        if os.path.isfile(os.path.join(s, "usr/bin/bash")) and os.path.isdir(os.path.join(s, "boot")):
            return s
    raise Fallo("No se encuentra el sistema que hay que instalar. Arranca el equipo desde el USB de instalación.")


# ------------------------------------------------------------------ qué se puede hacer en cada disco

def _ajeno(uso):
    """Usos que impiden tocar el disco. Lo montado desde Archivos y el intercambio se sueltan solos."""
    return not (uso.startswith("/run/media/") or uso == "[SWAP]")


def _usos(d):
    return d["usos"] + [u for p in d["partes"] for u in p["usos"]]


def motivo_disco(d):
    if d["solo_lectura"]:
        return "Es de solo lectura."
    if any(_ajeno(u) for u in _usos(d)):
        if any("/run/initramfs" in u for u in _usos(d)):
            return "Es el USB de instalación."
        return "Está en uso (puede formar parte de un RAID)."
    return ""


def huecos(d):
    """Zonas sin particiones, alineadas: (inicio, tamaño)."""
    ini, fin = tp.limites(d)
    out, pos = [], ini
    for p in d["partes"]:
        a = p["inicio"] // tp.ALINEADO * tp.ALINEADO
        if a > pos:
            out.append((pos, a - pos))
        pos = max(pos, -(-(p["inicio"] + p["tamano"]) // tp.ALINEADO) * tp.ALINEADO)
    if fin > pos:
        out.append((pos, fin - pos))
    return out


def junto(d, uefi):
    """Si cabe al lado de lo que hay, y cómo. Mide el sistema de archivos sin escribir en él."""
    if not d["partes"]:
        return {"motivo": ""}                                   # vacío: no hay junto a qué
    if not uefi or d["tabla"] != "gpt":
        return {"motivo": "Este equipo o este disco usan el arranque antiguo (BIOS): solo se puede usar el disco entero."}
    ini, libre = max(huecos(d) or [(0, 0)], key=lambda h: h[1])
    if libre >= MINIMO_JUNTO:
        return {"motivo": "", "clase": "hueco", "inicio": ini, "min": libre, "max": libre, "propuesto": libre}
    grandes = sorted(d["partes"], key=lambda p: -p["tamano"])
    if grandes[0]["fs"] == "BitLocker":
        return {"motivo": "Windows está cifrado con BitLocker. Para instalar a su lado, desactívalo antes en Windows."}
    p = next((x for x in grandes if x["fs"] in tp.REDUCE and x["fs"] != "swap"), None)
    if not p or p["tamano"] < MINIMO_JUNTO + RESPIRO:
        return {"motivo": "No hay sitio para los dos sistemas."}
    if any(_ajeno(u) for u in p["usos"]):
        return {"motivo": "La partición está en uso."}
    if p["usos"]:
        soltar(d)
    try:
        minimo = tp.medir(p["ruta"], p["fs"], p["tamano"])["minimo"]
    except Fallo as e:
        if p["fs"] == "ntfs":
            return {"motivo": "Windows no se cerró del todo o su disco tiene errores. Entra en Windows, apágalo con "
                              "«Reiniciar» y vuelve a probar."}
        return {"motivo": str(e).splitlines()[0]}
    # el final de la partición queda alineado, para que lo nuevo empiece justo detrás
    queda = -(-(p["inicio"] + minimo + RESPIRO) // tp.ALINEADO) * tp.ALINEADO - p["inicio"]
    sobra = (p["inicio"] + p["tamano"]) // tp.ALINEADO * tp.ALINEADO - p["inicio"] - queda
    if sobra < MINIMO_JUNTO:
        return {"motivo": "No queda bastante espacio libre: hacen falta 25 GB, y dejar algo de sitio al otro sistema."}
    return {"motivo": "", "clase": "reducir", "parte": p["num"], "actual": p["tamano"], "ocupado": minimo,
            "min": MINIMO_JUNTO, "max": sobra, "propuesto": max(MINIMO_JUNTO, min(sobra, p["tamano"] // 2))}


def tiene_windows(d):
    return any(p["tipo"] == GPT_RESERVADA_WINDOWS or p["fs"] == "BitLocker" for p in d["partes"]) or (
        d["tabla"] == "dos" and any(p["fs"] == "ntfs" for p in d["partes"]) and not d["externo"])


def zonas(d, uefi):
    """Para elegir a mano: sitios donde cabe el sistema (particiones que se borrarían y huecos) y posibles /home."""
    if not uefi or d["tabla"] != "gpt":
        return {"motivo": "Este equipo o este disco usan el arranque antiguo (BIOS): solo se puede usar el disco entero.",
                "sitios": [], "casas": []}
    sitios = [{"parte": p["num"], "inicio": p["inicio"], "tamano": p["tamano"], "fs": p["fs"], "nombre": p["nombre"]}
              for p in d["partes"] if p["tamano"] >= MINIMO and p["tipo"] != tp.GPT_EFI.lower()]
    sitios += [{"parte": None, "inicio": i, "tamano": t, "fs": "", "nombre": ""} for i, t in huecos(d) if t >= MINIMO]
    casas = [{"parte": p["num"], "tamano": p["tamano"], "fs": p["fs"], "nombre": p["nombre"]}
             for p in d["partes"] if p["fs"] in CASAS and p["tamano"] >= GB]
    return {"motivo": "" if sitios else "No hay ninguna partición ni hueco de 20 GB o más.",
            "sitios": sorted(sitios, key=lambda s: s["inicio"]), "casas": casas}


def mirar(pruebas=False):
    """Los discos donde se puede instalar, con lo que admite cada uno."""
    uefi, out = es_uefi(), []
    for d in tp.leer_discos(pruebas):
        m = motivo_disco(d)
        if m == "Es el USB de instalación.":
            continue
        if not m and d["tamano"] < MINIMO:
            m = "Es demasiado pequeño: hacen falta 20 GB."
        out.append({**d, "motivo": m, "windows": tiene_windows(d), "junto": {"motivo": m} if m else junto(d, uefi),
                    "manual": {"motivo": m, "sitios": [], "casas": []} if m else zonas(d, uefi)})
    return out


def soltar(d):
    """Desmonta lo que se haya abierto desde Archivos y apaga el intercambio de ese disco."""
    for p in d["partes"]:
        for u in p["usos"]:
            if u == "[SWAP]":
                orden(["swapoff", p["ruta"]], error="No se ha podido liberar el disco.")
            elif u.startswith("/run/media/"):
                # el ayudante tiene sus propios montajes: hay que soltarlo en los de la sesión
                orden(["nsenter", "-t", "1", "-m", "umount", u], error="Cierra las ventanas que usen este disco.")
                subprocess.run(["umount", "-l", u], capture_output=True, env=ENTORNO, stdin=subprocess.DEVNULL)


# ------------------------------------------------------------------ datos de la cuenta

def revisar_cuenta(c, reservados):
    """Lo mismo que comprueba la ventana; aquí manda, porque esto acaba en archivos del sistema."""
    for k in ("nombre", "usuario", "clave", "equipo", "teclado", "zona", "idioma"):
        if type(c.get(k)) is not str or re.search(r"[\x00-\x1f\x7f]", c[k]):
            raise Fallo("Los datos de la cuenta no son válidos.")
    if type(c.get("directo", False)) is not bool:
        raise Fallo("Los datos de la cuenta no son válidos.")
    if not c["nombre"].strip() or ":" in c["nombre"] or len(c["nombre"]) > 80:
        raise Fallo("El nombre no es válido.")
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,30}", c["usuario"]) or c["usuario"] in reservados:
        raise Fallo("El nombre de usuario no es válido.")
    if len(c["clave"]) < 6:
        raise Fallo("La contraseña es demasiado corta.")
    if not re.fullmatch(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?", c["equipo"]):
        raise Fallo("El nombre del equipo no es válido.")
    if not re.fullmatch(r"[a-z]{2,3}_[A-Z]{2}\.UTF-8", c["idioma"]):
        raise Fallo("El idioma no es válido.")
    if c["teclado"] not in NOMBRES_X:
        raise Fallo("El teclado no es válido.")
    if not re.fullmatch(r"[A-Za-z0-9_+-]+(/[A-Za-z0-9_+-]+){0,2}", c["zona"]) \
            or not os.path.isfile("/usr/share/zoneinfo/" + c["zona"]):
        raise Fallo("La zona horaria no es válida.")


def nombres_reservados(raiz):
    out = {"liveuser"}
    for f in ("passwd", "group"):
        with open(os.path.join(raiz, "etc", f), encoding="utf-8") as fh:
            out |= {l.split(":")[0] for l in fh}
    return sorted(out)


# ------------------------------------------------------------------ instalación

class Instalacion(tp.Motor):
    """«avisar» recibe fase (disco, copiar, ajustar, comprobar) y avance (0-100 o None)."""

    def __init__(self, avisar=lambda **k: None, pruebas=False, fuente=None):
        super().__init__(lambda **k: avisar(fase=self.fase, avance=k.get("avance")), pruebas)
        self.decir, self.fase, self.dst, self.empezado = avisar, "disco", None, False
        self.fuente = fuente or origen()
        self.avisos = []                      # cosas que no impiden usar el sistema

    def paso(self, fase, avance=None):
        self.fase = fase
        self.decir(fase=fase, avance=avance)

    def instalar(self, disco, huella, modo, cuenta, tamano=None, sitio=None, casa=None):
        """modo: «todo» (borra el disco), «junto» (con tamano, en bytes) o «manual» (sitio: inicio de la zona;
        casa: número de la partición que se usará como /home sin formatearla)."""
        revisar_cuenta(cuenta, nombres_reservados(self.fuente))
        uefi = es_uefi()
        faltan = [h for h in HERRAMIENTAS if not shutil.which(h, path=ENTORNO["PATH"])]
        if uefi and not shutil.which("efibootmgr", path=ENTORNO["PATH"]) and modo != "todo":
            faltan.append("efibootmgr")
        if faltan:
            raise Fallo("Faltan herramientas en este USB: " + ", ".join(faltan) + ".")
        self.paso("disco")
        d = self.disco(disco)
        if d["huella"] != huella:
            raise Fallo("El disco ha cambiado desde que lo elegiste. No se ha tocado nada.")
        if motivo_disco(d):
            raise Fallo("No se puede usar este disco. " + motivo_disco(d))
        plan = None
        if modo == "junto":
            plan = junto(d, uefi)
            if plan["motivo"] or "clase" not in plan:
                raise Fallo(plan["motivo"] or "El disco está vacío.")
            if type(tamano) is not int or not plan["min"] <= tamano <= plan["max"]:
                raise Fallo("El tamaño elegido no es válido.")
        elif modo == "manual":
            z = zonas(d, uefi)
            plan = next((x for x in z["sitios"] if x["inicio"] == sitio), None)
            if not plan:
                raise Fallo(z["motivo"] or "La partición elegida ya no está.")
            plan = {**plan, "clase": "manual"}
            if casa is not None and (casa == plan["parte"] or casa not in [x["parte"] for x in z["casas"]]):
                raise Fallo("La partición para tus archivos no es válida.")
        elif modo != "todo" or d["tamano"] < MINIMO:
            raise Fallo("No se puede instalar en este disco.")
        soltar(d)
        d = self.disco(disco)
        # antes de borrar nada: si esa partición no vale, se está a tiempo de elegir otra
        conserva = self._casa(self.parte(d, casa)) if casa is not None else None
        self._respaldo(d)
        enforcing = self._selinux(False)      # como hace el instalador de Fedora: dentro del chroot estorba
        try:
            self.empezado = True
            partes = self._particiones(d, plan, tamano)
            if conserva:
                partes["casa"] = conserva
            self._montar(partes)
            self._copiar()
            self.paso("ajustar", 0)
            self._configurar(partes, cuenta, uefi and d["tabla"] == "gpt" and tiene_windows(d) and modo != "todo")
            self._arranque(d, partes, uefi, modo)
            self._etiquetas()
            self._desmontar()
            self._comprobar(partes)
        finally:
            try:
                self._desmontar()
            finally:
                if enforcing:
                    self._selinux(True)
        return self.avisos

    @staticmethod
    def _selinux(activo):
        f = "/sys/fs/selinux/enforce"
        try:
            with open(f, encoding="ascii") as fh:
                antes = fh.read().strip() == "1"
            if antes != activo:
                with open(f, "w", encoding="ascii") as fh:
                    fh.write("1" if activo else "0")
            return antes
        except OSError:
            return False

    # ---- disco
    def _particiones(self, d, plan, tamano):
        ruta = d["ruta"]
        if plan is None:
            self.op_tabla({"disco": ruta})
            d = self.disco(ruta)
            pos, fin = tp.limites(d)
            lista = [("bios", MIB, GPT_BIOS)]
        else:
            if plan["clase"] == "reducir":
                p = self.parte(d, plan["parte"])
                fin = (p["inicio"] + p["tamano"]) // tp.ALINEADO * tp.ALINEADO
                pos = (fin - tamano) // tp.ALINEADO * tp.ALINEADO
                self.op_colocar({"disco": ruta, "parte": p["num"], "inicio": p["inicio"], "tamano": pos - p["inicio"]})
                d = self.disco(ruta)
            elif plan["clase"] == "manual":
                if plan["parte"] is not None:
                    self.op_borrar({"disco": ruta, "parte": plan["parte"]})
                pos = -(-plan["inicio"] // tp.ALINEADO) * tp.ALINEADO
                fin = (plan["inicio"] + plan["tamano"]) // tp.ALINEADO * tp.ALINEADO
            else:
                pos, fin = plan["inicio"], plan["inicio"] + tamano
            lista = []
        lista += [("efi", EFI, tp.GPT_EFI), ("boot", BOOT, tp.GPT_LINUX), ("raiz", 0, tp.GPT_LINUX)]
        out = {}
        for nombre, tam, tipo in lista:
            tam = tam or fin - pos
            p = self._anadir(self.disco(ruta), pos, tam, tipo, nombre)
            orden(["wipefs", "-a", "-q", p["ruta"]])
            out[nombre] = p
            pos += tam
        orden(["mkfs.fat", "-F", "32", "-n", "EFI", out["efi"]["ruta"]], error="No se ha podido preparar el arranque.")
        orden(["mkfs.ext4", "-F", "-q", "-L", "arranque", out["boot"]["ruta"]],
              error="No se ha podido preparar el arranque.")
        orden(["mkfs.btrfs", "-f", "-q", "-L", SISTEMA, out["raiz"]["ruta"]], error="No se ha podido formatear el disco.")
        for p in out.values():
            p["uuid"] = tp._sonda(p["ruta"]).get("UUID", "")
        if not all(out[x]["uuid"] for x in ("efi", "boot", "raiz")):
            raise Fallo("El disco no guarda bien lo que se escribe en él. Puede estar estropeado.")
        return out

    def _casa(self, p):
        """Una partición que ya tiene archivos: se revisa, pero no se formatea."""
        tp.libre_de_uso(p["ruta"])
        tp.comprobar(p["ruta"], p["fs"])
        p["opciones"], sub = "defaults", None
        with tp.Montada(p["ruta"], p["fs"], "ro") as m:
            if p["fs"] == "btrfs":
                lista = orden(["btrfs", "subvolume", "list", m]).stdout
                sub = next((s for s in ("home", "@home") if re.search(f" path {s}$", lista, re.M)), None)
                p["opciones"] = OPCIONES + (f",subvol={sub}" if sub else "")
            # con otro sistema dentro no es una carpeta de archivos: usarla como /home lo estropearía
            if not sub and any(os.path.lexists(os.path.join(m, x, "etc/fstab")) for x in ("", "root", "@")):
                raise Fallo("La partición elegida para tus archivos contiene otro sistema. Elige otra.")
        p["uuid"] = tp._sonda(p["ruta"]).get("UUID", "")
        if not p["uuid"]:
            raise Fallo("No se puede usar la partición elegida para tus archivos.")
        return p

    def _monta(self, que, donde, tipo, opciones="defaults"):
        os.makedirs(donde, exist_ok=True)
        orden(["mount", "-t", tipo, "-o", opciones, que, donde], error="No se ha podido abrir el disco nuevo.")

    def _montar(self, partes, crear=True):
        self.dst = tempfile.mkdtemp(prefix="titan-instalador-", dir="/run")
        raiz = partes["raiz"]["ruta"]
        if crear:
            self._monta(raiz, self.dst, MONTAJE)
            for s in ("root",) if "casa" in partes else ("root", "home"):
                orden(["btrfs", "subvolume", "create", os.path.join(self.dst, s)])
            orden(["umount", self.dst])
        solo = "" if crear else ",ro"
        self._monta(raiz, self.dst, MONTAJE, OPCIONES + ",subvol=root" + solo)
        if crear and "casa" in partes:
            self._monta(partes["casa"]["ruta"], self.en("home"), partes["casa"]["fs"], partes["casa"]["opciones"])
        elif crear:
            self._monta(raiz, self.en("home"), MONTAJE, OPCIONES + ",subvol=home")
        self._monta(partes["boot"]["ruta"], self.en("boot"), "ext4", "defaults" + solo)
        self._monta(partes["efi"]["ruta"], self.en("boot/efi"), "vfat", "umask=0077,shortname=winnt" + solo)

    def en(self, ruta):
        return os.path.join(self.dst, ruta.lstrip("/"))

    def _desmontar(self):
        if not self.dst:
            return
        for _i in range(40):
            r = subprocess.run(["umount", "-R", self.dst], capture_output=True, env=ENTORNO, stdin=subprocess.DEVNULL)
            if r.returncode == 0 or not os.path.ismount(self.dst):
                os.rmdir(self.dst)
                self.dst = None
                return
            time.sleep(0.5)
        raise Fallo("No se ha podido cerrar el disco nuevo.")

    # ---- copia
    def _copiar(self):
        self.paso("copiar", 0)
        src = self.fuente
        total = 0
        for base, _dirs, archivos in os.walk(src):
            for a in archivos:
                st = os.lstat(os.path.join(base, a))
                total += st.st_size if st.st_nlink == 1 else st.st_size // st.st_nlink
        # carpetas que el sistema llena al arrancar, y /boot, que va en otra partición y con otros permisos
        aparte = {"boot", "dev", "proc", "sys", "run", "tmp", "home"}
        self._cp([os.path.join(src, x) for x in sorted(os.listdir(src)) if x not in aparte], self.dst, total)
        for x in sorted(aparte - {"boot", "home"}):
            os.makedirs(self.en(x), exist_ok=True)
            shutil.copystat(os.path.join(src, x), self.en(x), follow_symlinks=False)
        os.chmod(self.en("tmp"), 0o1777)
        b = os.path.join(src, "boot")
        # el initramfs y las entradas de arranque de la ISO no sirven: se hacen nuevos
        fuera = re.compile(r"efi|loader|initramfs-.*|initrd\.img.*|grub2?")
        self._cp([os.path.join(b, x) for x in sorted(os.listdir(b)) if not fuera.fullmatch(x)], self.en("boot"))
        if ES_DEBIAN:                         # allí el arranque lo pone entero grub-install
            return
        for x in ("grub2/fonts", "loader/entries"):
            os.makedirs(self.en("boot/" + x), mode=0o700, exist_ok=True)
        if os.path.isdir(b + "/grub2/fonts"):
            self._cp([b + "/grub2/fonts"], self.en("boot/grub2"))
        orden(["cp", "-r", os.path.join(b, "efi/EFI"), self.en("boot/efi")], error="No se ha podido copiar el arranque.")

    def _cp(self, cosas, destino, total=0):
        p = subprocess.Popen(["cp", "-a", "--", *cosas, destino], env=ENTORNO, stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, errors="replace")
        # lo que «cp» lleva leído sale del núcleo; el hilo de errores no puede llenarse: se lee al final
        while total and p.poll() is None:
            try:
                with open(f"/proc/{p.pid}/io", encoding="ascii") as fh:
                    leido = int(fh.readline().split()[1])
                self.paso("copiar", min(99.0, round(leido * 100 / total, 1)))
            except (OSError, ValueError, IndexError):
                pass
            time.sleep(0.4)
        err = p.communicate()[1]
        if p.returncode:
            det = "\n".join(err.strip().splitlines()[-3:])
            if "Input/output error" in err:
                raise Fallo("El USB de instalación o el disco tienen errores de lectura. Prueba con otro USB.\n" + det)
            raise Fallo("No se ha podido copiar el sistema.\n" + det)

    # ---- ajustes
    def _escribe(self, ruta, texto, modo=0o644):
        f = self.en(ruta)
        os.makedirs(os.path.dirname(f), exist_ok=True)
        if os.path.lexists(f):
            os.unlink(f)
        with open(os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL, modo), "w", encoding="utf-8") as fh:
            fh.write(texto)
        os.chmod(f, modo)

    def _dentro(self, *args, entrada=None, error=None):
        return orden(["chroot", self.dst, *args], entrada=entrada, error=error)

    def _intenta(self, *args):
        try:
            self._dentro(*args)
        except Fallo:
            pass

    def _configurar(self, partes, c, reloj_local):
        u = {k: p["uuid"] for k, p in partes.items()}
        casa = partes.get("casa") or {"uuid": u["raiz"], "fs": "btrfs", "opciones": "subvol=home," + OPCIONES}
        self._escribe("etc/fstab", "\n".join([
            "# Creado por el instalador",
            f"UUID={u['raiz']} / btrfs subvol=root,{OPCIONES} 0 0",
            f"UUID={casa['uuid']} /home {casa['fs']} {casa['opciones']} 0 {2 if casa['fs'] == 'ext4' else 0}",
            f"UUID={u['boot']} /boot ext4 defaults 1 2",
            f"UUID={u['efi']} /boot/efi vfat umask=0077,shortname=winnt 0 2", ""]))
        # identidad propia de este equipo
        self.maquina = uuid.uuid4().hex
        self._escribe("etc/machine-id", self.maquina + "\n", 0o444)
        self._escribe("etc/locale.conf", f"LANG={c['idioma']}\n")
        self._escribe("etc/hostname", c["equipo"] + "\n")
        # en Debian, vconsole.conf es un enlace a este otro
        self._escribe("etc/default/keyboard" if ES_DEBIAN else "etc/vconsole.conf",
                      f"KEYMAP={NOMBRES_X[c['teclado']]}\nXKBLAYOUT={c['teclado']}\n"
                      "XKBMODEL=pc105\nXKBOPTIONS=terminate:ctrl_alt_bksp\n")
        self._escribe("etc/X11/xorg.conf.d/00-keyboard.conf",
                      'Section "InputClass"\n        Identifier "system-keyboard"\n        MatchIsKeyboard "on"\n'
                      f'        Option "XkbLayout" "{c["teclado"]}"\n        Option "XkbModel" "pc105"\n'
                      '        Option "XkbOptions" "terminate:ctrl_alt_bksp"\nEndSection\n')
        tz = self.en("etc/localtime")
        if os.path.lexists(tz):
            os.unlink(tz)
        os.symlink("../usr/share/zoneinfo/" + c["zona"], tz)
        if reloj_local:                       # Windows guarda la hora local en el equipo: sin esto bailaría una hora
            self._escribe("etc/adjtime", "0.0 0 0.0\n0\nLOCAL\n")
        # redes wifi ya configuradas en la sesión en vivo
        redes = "/etc/NetworkManager/system-connections"
        for f in os.listdir(redes) if os.path.isdir(redes) else []:
            if f.endswith(".nmconnection") and os.path.isfile(os.path.join(redes, f)):
                with open(os.path.join(redes, f), encoding="utf-8") as fh:
                    self._escribe(os.path.join(redes, f), fh.read(), 0o600)

        for x in ("dev", "proc", "sys"):
            orden(["mount", "--rbind", "/" + x, self.en(x)])
            orden(["mount", "--make-rslave", self.en(x)])
        orden(["mount", "-t", "tmpfs", "-o", "mode=755", "tmpfs", self.en("run")])
        if os.path.isdir("/run/udev"):
            os.mkdir(self.en("run/udev"))
            orden(["mount", "--bind", "/run/udev", self.en("run/udev")])

        self._quitar_vivo()
        if ES_DEBIAN:                         # Debian solo lleva hechos los idiomas que se piden
            self._escribe("etc/locale.gen", "".join(f"{i} UTF-8\n" for i in sorted({c["idioma"], *IDIOMAS_DEBIAN})))
            self._dentro("locale-gen", error="No se ha podido preparar el idioma.")

        mia = []
        try:                                  # una carpeta personal que ya existía conserva su dueño
            st = os.stat(self.en("home/" + c["usuario"]), follow_symlinks=False)
            if 1000 <= st.st_uid < 60000:
                mia = ["-u", str(st.st_uid)]
        except FileNotFoundError:
            pass
        self._dentro("useradd", "-m", "-s", "/bin/bash", "-c", c["nombre"].strip(), "-G", ADMIN, *mia, c["usuario"],
                     error="No se ha podido crear tu usuario.")
        self._dentro("chpasswd", entrada=f"{c['usuario']}:{c['clave']}\n", error="No se ha podido poner la contraseña.")
        if c.get("directo"):                  # al encender entra solo; al cerrar sesión, la pantalla de entrada de siempre
            self._escribe("etc/sddm.conf.d/entrada-directa.conf",
                          f"[Autologin]\nUser={c['usuario']}\nSession={SESION}\n")
        self.paso("ajustar", 15)

    def _quitar_vivo(self):
        """Lo que solo hace falta en la ISO."""
        if ES_DEBIAN:
            self._intenta("systemctl", "disable", "titan-vivo.service")
            sobra = ("etc/systemd/system/titan-vivo.service", "usr/libexec/titan-vivo")
        else:
            self._intenta("systemctl", "disable", "livesys.service", "livesys-late.service")
            self._intenta("rpm", "-e", "livesys-scripts")
            self._intenta("rpm", "-e", "dracut-live")
            shutil.rmtree(self.en("usr/libexec/livesys"), ignore_errors=True)
            sobra = ("etc/sysconfig/livesys", "boot/efi/EFI/fedora/gcdx64.efi")
        for f in sobra:
            if os.path.lexists(self.en(f)):
                os.unlink(self.en(f))

    def _arranque(self, d, partes, uefi, modo):
        if ES_DEBIAN:
            otros = self._arranque_debian(d, partes, uefi, modo)
        else:
            otros = self._arranque_fedora(d, partes, uefi, modo)
        csv = self.en(f"boot/efi/EFI/{CARPETA_EFI}/BOOTX64.CSV")
        with open(csv, "wb") as fh:          # nombre que usa el equipo si tiene que rehacer su lista de arranque
            fh.write(f"shimx64.efi,{SISTEMA},,Arranque de {SISTEMA}\n".encode("utf-16"))
        self._menu_oculto(otros or modo != "todo")
        self.paso("ajustar", 85)
        if uefi:
            self._entrada_uefi(d, partes, modo)

    def _grub_bios(self, d, partes, uefi):
        if "bios" in partes and os.path.isdir(self.en("usr/lib/grub/i386-pc")):
            try:
                self._dentro(GRUB + "-install", "--target=i386-pc", d["ruta"], error="No se ha podido instalar el arranque.")
                if not uefi:                 # algunas BIOS solo arrancan discos con una partición marcada como activa
                    orden(["sfdisk", "-q", "--no-reread", "--no-tell-kernel", "--activate", d["ruta"], "1"], valen=(0, 1))
            except Fallo:
                if not uefi:
                    raise
        elif not uefi:
            raise Fallo("Este USB no lleva el arranque para equipos antiguos (BIOS).")

    def _menu(self):
        """Crea el menú de arranque y dice si hay otros sistemas en él."""
        self._dentro(GRUB + "-mkconfig", "-o", f"/boot/{GRUB}/grub.cfg", error="No se ha podido crear el menú de arranque.")
        with open(self.en(f"boot/{GRUB}/grub.cfg"), encoding="utf-8", errors="replace") as fh:
            return "osprober" in fh.read()

    def _menu_oculto(self, visible):
        """Si solo está este sistema, el menú no se enseña (sale pulsando Esc al encender)."""
        if ES_DEBIAN:
            if not visible:
                with open(self.en("etc/default/grub"), encoding="utf-8") as fh:
                    t = fh.read()
                self._escribe("etc/default/grub", t.replace("GRUB_TIMEOUT=5", "GRUB_TIMEOUT=1\nGRUB_TIMEOUT_STYLE=hidden"))
                self._menu()
            return
        entorno = ["boot_success=1", f"saved_entry={self.maquina}-{self.nucleos[-1]}"]
        self._dentro("grub2-editenv", "-", "set", *entorno, *([] if visible else ["menu_auto_hide=1"]))

    def _arranque_debian(self, d, partes, uefi, modo):
        self._escribe("etc/default/grub", "\n".join([
            "GRUB_TIMEOUT=5", f'GRUB_DISTRIBUTOR="{SISTEMA}"', "GRUB_DEFAULT=0", 'GRUB_CMDLINE_LINUX_DEFAULT="quiet splash"',
            'GRUB_CMDLINE_LINUX=""', 'GRUB_DISABLE_RECOVERY="true"', "GRUB_DISABLE_OS_PROBER=false", ""]))
        self.nucleos = sorted(x for x in os.listdir(self.en("usr/lib/modules"))
                              if os.path.isfile(self.en(f"boot/vmlinuz-{x}")))
        if not self.nucleos:
            raise Fallo("La imagen de instalación no lleva núcleo.")
        for n in self.nucleos:                # con todos los controladores, como en Fedora
            self._dentro("dracut", "--force", "--quiet", "--no-hostonly", "/boot/" + INITRD.format(n), n,
                         error="No se ha podido preparar el arranque.")
        self.paso("ajustar", 70)
        # La carpeta tiene que llamarse «debian»: la lleva escrita el arranque firmado para Secure Boot.
        # La copia en EFI/BOOT sirve para los equipos que olvidan su lista de arranque; va en nuestra propia EFI.
        self._dentro("grub-install", "--target=x86_64-efi", "--efi-directory=/boot/efi", "--bootloader-id=debian",
                     "--uefi-secure-boot", "--force-extra-removable", "--no-nvram",
                     error="No se ha podido instalar el arranque.")
        self._grub_bios(d, partes, uefi)
        return self._menu()

    def _arranque_fedora(self, d, partes, uefi, modo):
        opciones = f"root=UUID={partes['raiz']['uuid']} ro rootflags=subvol=root {OPCIONES_ARRANQUE}"
        self._escribe("etc/kernel/cmdline", opciones + "\n")
        self._escribe("etc/default/grub", "\n".join([
            "GRUB_TIMEOUT=5", f'GRUB_DISTRIBUTOR="{SISTEMA}"', "GRUB_DEFAULT=saved", "GRUB_DISABLE_SUBMENU=true",
            # «console» deja en pantalla el logo del equipo, y el menú no se ve si no hay otro sistema
            'GRUB_TERMINAL_OUTPUT="console"',
            f'GRUB_CMDLINE_LINUX="{OPCIONES_ARRANQUE}"', 'GRUB_DISABLE_RECOVERY="true"',
            "GRUB_ENABLE_BLSCFG=true", "GRUB_DISABLE_OS_PROBER=false",
            f"if [ -f {MENU_ARRANQUE} ]; then . {MENU_ARRANQUE}; fi", ""]))
        # El primer initramfs lleva todos los controladores: si un núcleo futuro falla o el disco pasa a otro
        # equipo, este sigue arrancando. Los siguientes los hace Fedora como siempre.
        self._escribe("etc/dracut.conf.d/00-instalador.conf", 'hostonly="no"\n')
        try:
            nucleos = sorted(x for x in os.listdir(self.en("usr/lib/modules"))
                             if os.path.isfile(self.en(f"usr/lib/modules/{x}/vmlinuz")))
            if not nucleos:
                raise Fallo("La imagen de instalación no lleva núcleo.")
            for n in nucleos:
                self._dentro("kernel-install", "add", n, f"/lib/modules/{n}/vmlinuz",
                             error="No se ha podido preparar el arranque.")
        finally:
            os.unlink(self.en("etc/dracut.conf.d/00-instalador.conf"))
        self.nucleos = nucleos
        self.paso("ajustar", 70)

        # UEFI: grubx64.efi busca este archivo a su lado, y él lleva al menú de /boot
        self._escribe("boot/efi/EFI/fedora/grub.cfg",
                      f"search --no-floppy --root-dev-only --fs-uuid --set=dev {partes['boot']['uuid']}\n"
                      "set prefix=($dev)/grub2\nexport $prefix\nconfigfile $prefix/grub.cfg\n", 0o700)
        self._grub_bios(d, partes, uefi)
        otros = self._menu()
        if otros and uefi:
            self._menu_con_logo()
        return otros

    def _menu_con_logo(self):
        """El menú se va a ver: con el tema de la ISO. Va en /boot, que es lo que GRUB lee siempre, y sin el tipo de letra
        (en UEFI va dentro de GRUB, y Secure Boot no admite otro)."""
        tema, destino = self.en("usr/share/grub/themes/linux-titan"), self.en("boot/grub2/themes/linux-titan")
        try:
            os.makedirs(destino, exist_ok=True)
            for f in ("theme.txt", "logo.png"):
                shutil.copyfile(f"{tema}/{f}", f"{destino}/{f}")
            self._dentro("grub2-mkconfig", "-o", "/boot/grub2/grub.cfg")
        except (OSError, Fallo):       # sin el logo arranca igual, con el menú de texto
            shutil.rmtree(destino, ignore_errors=True)
            self._dentro("grub2-mkconfig", "-o", "/boot/grub2/grub.cfg", error="No se ha podido crear el menú de arranque.")

    def _entrada_uefi(self, d, partes, modo):
        try:
            for l in orden(["efibootmgr"]).stdout.splitlines():
                m = re.match(rf"Boot([0-9A-F]{{4}})[* ] (?:{re.escape(SISTEMA)}|ComiOS|Linux Titan)(\t|$)", l)   # y los nombres anteriores
                guid = re.search(r"GPT,([0-9a-f-]{36})", l, re.I)
                # restos de una instalación anterior en una partición que ya no existe
                if m and guid and not os.path.exists("/dev/disk/by-partuuid/" + guid.group(1).lower()):
                    orden(["efibootmgr", "-q", "-B", "-b", m.group(1)])
            orden(["efibootmgr", "-q", "-c", "-d", d["ruta"], "-p", str(partes["efi"]["num"]), "-L", SISTEMA,
                   "-l", "\\EFI\\" + CARPETA_EFI + "\\shimx64.efi"])
        except Fallo:
            # con el disco entero arranca igual por \EFI\BOOT; junto a otro sistema hay que elegirlo a mano
            if modo != "todo":
                self.avisos.append("El equipo no ha dejado añadir el arranque a su lista. Al encenderlo, abre el menú de "
                                   "arranque (F12, F8 o Esc) y elige el disco.")

    def _etiquetas(self):
        """Permisos de SELinux de todo lo copiado y creado. Va lo último, sin nada montado encima."""
        for x in ("run", "sys", "proc", "dev"):
            orden(["umount", "-R", self.en(x)] if x != "dev" else ["umount", "-R", "-l", self.en(x)])
        ctx = self.en("etc/selinux/targeted/contexts/files/file_contexts")
        if os.path.isfile(ctx):
            # setfiles no entra en lo que está montado dentro: /boot y /home van aparte
            for x in (self.dst, self.en("home"), self.en("boot")):
                orden(["setfiles", "-F", "-q", "-r", self.dst, ctx, x], error="No se han podido poner los permisos.")
        self.paso("ajustar", 100)

    # ---- comprobación
    def _comprobar(self, partes):
        """Vuelve a abrir el disco desde cero y relee todo lo escrito (Btrfs guarda una suma de cada bloque)."""
        self.paso("comprobar")
        self._montar(partes, crear=False)
        r = orden(["btrfs", "scrub", "start", "-B", "-r", self.dst], valen=(0, 1, 2, 3))
        if r.returncode or not re.search(r"no errors found", r.stdout + r.stderr):
            raise Fallo("El disco no devuelve lo mismo que se ha escrito. Puede estar estropeado.")
        efi = f"boot/efi/EFI/{CARPETA_EFI}/"
        hace_falta = ["etc/fstab", f"boot/{GRUB}/grub.cfg", efi + "grub.cfg", efi + "shimx64.efi", efi + "grubx64.efi",
                      "boot/efi/EFI/BOOT/BOOTX64.EFI"]
        if ES_DEBIAN:
            entrada = "boot/grub/grub.cfg"
        else:
            hace_falta += ["etc/kernel/cmdline", "boot/grub2/grubenv"]
            hace_falta += [f"boot/loader/entries/{self.maquina}-{n}.conf" for n in self.nucleos]
            entrada = f"boot/loader/entries/{self.maquina}-{self.nucleos[-1]}.conf"
        for n in self.nucleos:
            hace_falta += [f"boot/vmlinuz-{n}", "boot/" + INITRD.format(n)]
        for f in hace_falta:
            if not os.path.isfile(self.en(f)) or not os.path.getsize(self.en(f)):
                raise Fallo(f"Falta un archivo del arranque: /{f}")
        if os.path.isdir("/sys/fs/selinux/booleans"):      # un sistema sin etiquetas arranca, pero no deja entrar
            for f in ("etc/shadow", "boot/grub2/grub.cfg", "usr/bin/bash"):
                if b"unlabeled" in os.getxattr(self.en(f), "security.selinux"):
                    raise Fallo("No se han podido poner los permisos del sistema nuevo.")
        with open(self.en(entrada), encoding="utf-8") as fh:
            if partes["raiz"]["uuid"] not in fh.read():
                raise Fallo("El menú de arranque no apunta al disco nuevo.")
        self._desmontar()
        self.paso("comprobar", 100)
