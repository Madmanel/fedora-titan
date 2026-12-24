"""Motor de «Particiones»: lee los discos y aplica cambios con sfdisk y las herramientas de cada
sistema de archivos.

Lo usan dos procesos:
- la ventana (titan-partitions), sin permisos: solo leer_discos() y las tablas de sistemas;
- el ayudante (titan-partitions-helper), como administrador: medir() y Motor.aplicar().

Todas las posiciones y tamaños van en bytes. Reglas que protegen los datos:
- nunca se toca una partición en uso (se comprueba con el núcleo, con O_EXCL, justo antes);
- si el disco ha cambiado desde que se preparó la lista, no se aplica nada;
- al reducir, primero encoge el sistema de archivos y después la partición; al ampliar, al revés;
- mover copia por bloques en el sentido seguro y anota el avance en un diario: si se corta la luz,
  reanudar() sigue por donde iba."""
import errno
import fcntl
import hashlib
import json
import mmap
import os
import re
import shutil
import subprocess
import tempfile
import time
import uuid

MIB = 1024 * 1024
ALINEADO = MIB
BLOQUE = 8 * MIB              # lo que se copia de una vez
TANDA = 128 * MIB             # cada cuánto se asegura en disco y se anota en el diario
ESTADO = "/var/lib/titan-particiones"

GPT_LINUX = "0FC63DAF-8483-4772-8E79-3D69D8477DE4"
GPT_SWAP = "0657FD6D-A4AB-43C4-84E5-0933C84B4F4F"
GPT_DATOS = "EBD0A0A2-B9E5-4433-87C0-68B6B72699C7"
GPT_EFI = "C12A7328-F81F-11D2-BA4B-00A0C93EC93B"

# nombre visible, etiqueta máxima, tipos GPT y MBR, tamaño mínimo al crear, orden para crear
SISTEMAS = {
    "ext4": ("ext4", 16, GPT_LINUX, "83", 16 * MIB, lambda d, n: ["mkfs.ext4", "-F", "-q", "-L", n, d]),
    "btrfs": ("Btrfs", 255, GPT_LINUX, "83", 128 * MIB, lambda d, n: ["mkfs.btrfs", "-f", "-q", "-L", n, d]),
    "xfs": ("XFS", 12, GPT_LINUX, "83", 300 * MIB, lambda d, n: ["mkfs.xfs", "-f", "-q", "-L", n, d]),
    "exfat": ("exFAT", 11, GPT_DATOS, "7", 8 * MIB, lambda d, n: ["mkfs.exfat", "-L", n, d]),
    "vfat": ("FAT32", 11, GPT_DATOS, "c", 34 * MIB, lambda d, n: ["mkfs.fat", "-F", "32", "-n", n, d]),
    "ntfs": ("NTFS", 128, GPT_DATOS, "7", 8 * MIB, lambda d, n: ["mkntfs", "-Q", "-F", "-q", "-L", n, d]),
    "swap": ("Intercambio", 15, GPT_SWAP, "82", 8 * MIB, lambda d, n: ["mkswap", "-q", "-L", n, d]),
}
AMPLIA = {"ext4", "btrfs", "xfs", "ntfs", "swap"}     # se pueden ampliar
REDUCE = {"ext4", "btrfs", "ntfs", "swap"}            # se pueden reducir
MUEVE = set(SISTEMAS)                                  # se pueden mover y copiar
OTROS = {"crypto_LUKS": "Cifrada (LUKS)", "LVM2_member": "LVM", "linux_raid_member": "RAID",
         "ext2": "ext2", "ext3": "ext3", "hfsplus": "HFS+", "apfs": "APFS", "f2fs": "F2FS",
         "iso9660": "ISO 9660", "BitLocker": "BitLocker", "squashfs": "SquashFS"}


def nombre_fs(fs):
    if fs in SISTEMAS:
        return SISTEMAS[fs][0]
    return OTROS.get(fs, fs or "Sin formato")


class Fallo(Exception):
    """Error que se enseña al usuario tal cual."""


# ------------------------------------------------------------------ órdenes

ENTORNO = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C.UTF-8", "HOME": "/root"}


def orden(args, entrada=None, valen=(0,), error=None):
    try:
        # sin entrada propia, nada: si no, la orden podría leer lo que la ventana manda al ayudante
        r = subprocess.run(args, capture_output=True, text=True, errors="replace", env=ENTORNO,
                           **({"input": entrada} if entrada is not None else {"stdin": subprocess.DEVNULL}))
    except FileNotFoundError:
        raise Fallo(f"Falta la herramienta «{args[0]}».")
    if r.returncode not in valen:
        det = (r.stderr.strip() or r.stdout.strip()).splitlines()
        raise Fallo((error or f"Ha fallado «{args[0]}».") + ("\n" + "\n".join(det[-4:]) if det else ""))
    return r


# ------------------------------------------------------------------ lectura (sin permisos)

COLUMNAS = "NAME,PATH,TYPE,SIZE,MODEL,VENDOR,TRAN,HOTPLUG,RO,ROTA,PTTYPE,PTUUID,PARTTYPE,LABEL,FSTYPE,MOUNTPOINTS,FSUSED,LOG-SEC"


def _sys(nombre, que, defecto=0):
    try:
        with open(f"/sys/class/block/{nombre}/{que}", encoding="ascii") as fh:
            return int(fh.read())
    except (OSError, ValueError):
        return defecto


def _sonda(ruta):
    """Sistema de archivos leído del propio disco (hace falta ser administrador)."""
    r = subprocess.run(["blkid", "-p", "-o", "export", ruta], capture_output=True, text=True,
                       errors="replace", stdin=subprocess.DEVNULL, env=ENTORNO)
    return dict(l.split("=", 1) for l in r.stdout.splitlines() if "=" in l)


def _usos(nodo):
    """Puntos de montaje de una partición y de lo que tenga encima (LUKS, LVM…)."""
    out = [m for m in nodo.get("mountpoints") or [] if m]
    for h in nodo.get("children") or []:
        out += _usos(h) or [h["name"]]
    return out


def leer_discos(pruebas=False):
    """Lista de discos como diccionarios. pruebas=True añade los discos en archivo (loop)."""
    raiz = os.geteuid() == 0
    datos = json.loads(orden(["lsblk", "-J", "-b", "-o", COLUMNAS]).stdout)["blockdevices"]
    discos = []
    for d in datos:
        es_loop = d["type"] == "loop"
        if not (d["type"] == "disk" or (pruebas and es_loop)) or not d["size"]:
            continue
        if re.match(r"(zram|ram|fd|sr|nbd)\d", d["name"]):
            continue
        tabla, ptuuid, tipos = d.get("pttype"), d.get("ptuuid"), {}
        if raiz:
            r = subprocess.run(["sfdisk", "-J", d["path"]], capture_output=True, text=True, env=ENTORNO,
                               stdin=subprocess.DEVNULL)
            t = json.loads(r.stdout)["partitiontable"] if r.returncode == 0 and r.stdout.strip() else {}
            tabla, ptuuid = t.get("label"), t.get("id")
            tipos = {p["node"]: p.get("type", "") for p in t.get("partitions", [])}
        # sfdisk escribe el identificador MBR como 0x19b9e532 y lsblk como 19b9e532: la huella que calcula
        # la ventana (lsblk) tiene que ser la misma que la del ayudante (sfdisk).
        ptuuid = (ptuuid or "").lower().removeprefix("0x")
        if not ptuuid.strip("0"):
            ptuuid = ""
        disco = {"ruta": d["path"], "dev": d["name"], "tamano": int(d["size"]), "sector": int(d["log-sec"]),
                 "nombre": " ".join(re.sub(r"^0x[0-9a-f]+$", "", d.get("model") or d.get("vendor") or "")
                                    .replace("_", " ").split()) or "Disco",
                 "tipo": "Memoria USB" if d.get("tran") == "usb" and (not d["rota"] or _sys(d["name"], "removable")) else
                         "Disco USB" if d.get("tran") == "usb" else "Disco duro" if d["rota"] else "SSD",
                 "externo": bool(d.get("hotplug")) or d.get("tran") == "usb", "solo_lectura": bool(d["ro"]),
                 "tabla": tabla or "", "ptuuid": ptuuid, "partes": [],
                 "sin_tabla": (d.get("fstype") or "") if not tabla else "", "usos": []}
        for p in d.get("children") or []:
            if p["type"] != "part":
                disco["usos"] += _usos(p) or [p["name"]]
                continue
            info = _sonda(p["path"]) if raiz else {}
            fs = info.get("TYPE", "") if raiz else (p.get("fstype") or "")
            tipo = (tipos.get(p["path"]) or p.get("parttype") or "").lower().removeprefix("0x")
            disco["partes"].append({
                "ruta": p["path"], "num": _sys(p["name"], "partition"),
                "inicio": _sys(p["name"], "start") * 512, "tamano": int(p["size"]),
                "fs": fs, "nombre": (info.get("LABEL") if raiz else p.get("label")) or "",
                "tipo": tipo, "extendida": disco["tabla"] == "dos" and tipo in ("5", "f", "85"),
                "usos": _usos(p), "usado": int(p["fsused"]) if p.get("fsused") else None})
        disco["usos"] += [m for m in d.get("mountpoints") or [] if m]
        disco["partes"].sort(key=lambda x: x["inicio"])
        disco["huella"] = huella(disco)
        discos.append(disco)
    return discos


def huella(d):
    """Resume la tabla de particiones: si cambia, la lista de cambios preparada ya no vale."""
    t = [d["ruta"], d["tamano"], d["ptuuid"]] + [(p["num"], p["inicio"], p["tamano"]) for p in d["partes"]]
    return hashlib.sha256(json.dumps(t).encode()).hexdigest()


def limites(d):
    """Primer y último byte que pueden ocupar las particiones."""
    fin = d["tamano"] - ALINEADO
    if d["tabla"] == "dos":
        fin = min(fin, (2 ** 32 - 1) * d["sector"])
    return ALINEADO, fin // ALINEADO * ALINEADO


def motivo_solo_formato(d):
    """Por qué no se puede cambiar la estructura de este disco ('' si se puede)."""
    if d["solo_lectura"]:
        return "El disco es de solo lectura."
    if d["usos"]:
        return "El disco entero está en uso."
    if d["tabla"] not in ("gpt", "dos"):
        return "El disco no tiene una tabla de particiones que se pueda modificar."
    if any(p["extendida"] for p in d["partes"]):
        return "El disco usa particiones extendidas (formato antiguo): solo se puede formatear."
    return ""


# ------------------------------------------------------------------ sistemas de archivos (administrador)

def libre_de_uso(ruta):
    """Falla si el núcleo tiene la partición ocupada (montada, intercambio, LVM, RAID…)."""
    try:
        os.close(os.open(ruta, os.O_RDONLY | os.O_EXCL | os.O_CLOEXEC))
    except OSError as e:
        if e.errno == errno.EBUSY:
            raise Fallo(f"{ruta} está en uso. Desmóntala antes.")
        raise Fallo(f"No se puede abrir {ruta}: {e.strerror}.")


class Montada:
    """Monta un sistema de archivos un momento, solo para este proceso."""

    def __init__(self, ruta, fs, opciones):
        self.args = ["mount", "-t", fs, "-o", opciones + ",nosuid,nodev,noexec", ruta]

    def __enter__(self):
        self.dir = tempfile.mkdtemp(prefix="titan-particiones-", dir="/run")
        try:
            orden(self.args + [self.dir], error="No se puede abrir el sistema de archivos.")
        except Fallo:
            os.rmdir(self.dir)
            raise
        return self.dir

    def __exit__(self, *_):
        for _i in range(20):
            if subprocess.run(["umount", self.dir], capture_output=True, stdin=subprocess.DEVNULL, env=ENTORNO).returncode == 0:
                os.rmdir(self.dir)
                return
            time.sleep(0.25)
        raise Fallo("No se ha podido cerrar el sistema de archivos.")


def _campo(texto, patron, que):
    m = re.search(patron, texto, re.M)
    if not m:
        raise Fallo(f"No se ha podido leer {que}.")
    return int(m.group(1))


def btrfs_devid(ruta):
    t = orden(["btrfs", "filesystem", "show", "--raw", ruta]).stdout
    if _campo(t, r"Total devices (\d+)", "el sistema Btrfs") != 1:
        raise Fallo("Este Btrfs ocupa varios discos: no se puede cambiar desde aquí.")
    return _campo(t, r"devid\s+(\d+)", "el sistema Btrfs")


def tam_fs(ruta, fs):
    """Lo que ocupa el sistema de archivos dentro de la partición (None si no se sabe)."""
    if fs == "ext4":
        t = orden(["dumpe2fs", "-h", ruta]).stdout
        return _campo(t, r"^Block count:\s+(\d+)", "ext4") * _campo(t, r"^Block size:\s+(\d+)", "ext4")
    if fs == "btrfs":
        return _campo(orden(["btrfs", "inspect-internal", "dump-super", ruta]).stdout,
                      r"^dev_item\.total_bytes\s+(\d+)", "Btrfs")
    if fs == "xfs":
        t = orden(["xfs_db", "-r", "-c", "sb 0", "-c", "print blocksize dblocks", ruta]).stdout
        return _campo(t, r"^blocksize = (\d+)", "XFS") * _campo(t, r"^dblocks = (\d+)", "XFS")
    if fs == "ntfs":
        return _campo(orden(["ntfsresize", "--info", "--force", "--no-progress-bar", ruta], valen=(0, 1)).stdout,
                      r"Current volume size:\s*(\d+)", "NTFS")
    return None


def medir(ruta, fs, tamano):
    """{'usado', 'minimo'} en bytes de una partición sin montar. No escribe en ella."""
    libre_de_uso(ruta)
    usado, minimo = None, tamano
    if fs == "ext4":
        t = orden(["dumpe2fs", "-h", ruta]).stdout
        b = _campo(t, r"^Block size:\s+(\d+)", "ext4")
        usado = (_campo(t, r"^Block count:\s+(\d+)", "ext4") - _campo(t, r"^Free blocks:\s+(\d+)", "ext4")) * b
        m = _campo(orden(["resize2fs", "-P", ruta]).stdout, r"filesystem:\s*(\d+)", "el mínimo de ext4") * b
        minimo = int(m * 1.05) + 16 * MIB
    elif fs == "btrfs":
        ident = btrfs_devid(ruta)
        with Montada(ruta, "btrfs", "ro,rescue=nologreplay") as m:   # medir no debe escribir nada
            t = orden(["btrfs", "inspect-internal", "min-dev-size", "--id", str(ident), m]).stdout
            v = os.statvfs(m)
        usado = (v.f_blocks - v.f_bfree) * v.f_frsize
        minimo = max(_campo(t, r"^(\d+) bytes", "el mínimo de Btrfs"), int(usado * 1.1)) + 64 * MIB
    elif fs == "xfs":
        t = orden(["xfs_db", "-r", "-c", "sb 0", "-c", "print blocksize dblocks fdblocks", ruta]).stdout
        usado = (_campo(t, r"^dblocks = (\d+)", "XFS") - _campo(t, r"^fdblocks = (\d+)", "XFS")) \
            * _campo(t, r"^blocksize = (\d+)", "XFS")
    elif fs == "ntfs":
        r = orden(["ntfsresize", "--info", "--force", "--no-progress-bar", ruta], valen=(0, 1))
        m = re.search(r"You might resize at (\d+) bytes", r.stdout)
        if m:
            usado = int(m.group(1))
            minimo = int(usado * 1.05) + 64 * MIB
    elif fs in ("vfat", "exfat"):
        usado = _usado_fat(ruta, fs)
    elif fs == "swap":
        usado, minimo = 0, SISTEMAS["swap"][4]
    minimo = min(tamano, -(-minimo // ALINEADO) * ALINEADO)
    return {"usado": usado, "minimo": minimo}


def _usado_fat(ruta, fs):
    if fs == "vfat":
        t = orden(["fsck.fat", "-n", "-v", ruta], valen=(0, 1)).stdout
        m = re.search(r"(\d+)/(\d+) clusters", t)
        b = re.search(r"(\d+) bytes per cluster", t)
        return int(m.group(1)) * int(b.group(1)) if m and b else None
    return None


def comprobar(ruta, fs, reparar=False):
    """Revisa el sistema de archivos. Con reparar=False no escribe en él, salvo ext4, que con -p
    aplica su diario y corrige lo que es seguro corregir."""
    mal = "El sistema de archivos tiene errores: repáralo antes («Comprobar y reparar»)."
    if fs == "ext4":
        orden(["e2fsck", "-f", "-y" if reparar else "-p", ruta], valen=(0, 1), error=mal)
    elif fs == "btrfs":
        orden(["btrfs", "check", "--readonly", ruta], error="Btrfs ha encontrado errores.")
    elif fs == "xfs":
        with Montada(ruta, "xfs", "rw"):      # al montar se aplica el diario, que xfs_repair exige limpio
            pass
        orden(["xfs_repair"] + ([] if reparar else ["-n"]) + [ruta], error=mal)
    elif fs == "ntfs":
        if reparar:
            orden(["ntfsfix", ruta], error="No se ha podido reparar el volumen NTFS.")
        orden(["ntfsresize", "--info", "--force", "--no-progress-bar", ruta],
              error="Windows no cerró bien este volumen. Arranca Windows, apágalo del todo "
                    "(sin inicio rápido ni hibernación) y vuelve a probar.")
    elif fs == "vfat":
        orden(["fsck.fat", "-a" if reparar else "-n", ruta], valen=(0, 1) if reparar else (0,), error=mal)
    elif fs == "exfat":
        orden(["fsck.exfat", "-y" if reparar else "-n", ruta], valen=(0, 1) if reparar else (0,), error=mal)


def ajustar_fs(ruta, fs, tamano=None):
    """Cambia el sistema de archivos a tamano bytes, o a toda la partición si es None."""
    if fs == "ext4":
        orden(["resize2fs", ruta] + ([f"{tamano // 1024}K"] if tamano else []),
              error="No se ha podido cambiar el tamaño de ext4.")
    elif fs == "btrfs":
        ident = btrfs_devid(ruta)
        with Montada(ruta, "btrfs", "rw") as m:
            orden(["btrfs", "filesystem", "resize", f"{ident}:{tamano or 'max'}", m],
                  error="No se ha podido cambiar el tamaño de Btrfs.")
    elif fs == "xfs":
        if tamano:
            raise Fallo("XFS no se puede reducir.")
        with Montada(ruta, "xfs", "rw") as m:
            orden(["xfs_growfs", "-d", m], error="No se ha podido ampliar XFS.")
    elif fs == "ntfs":
        base = ["ntfsresize", "--force", "--force", "--no-progress-bar"] + (["--size", str(tamano)] if tamano else [])
        orden(base + ["--no-action", ruta], error="El ensayo del cambio de tamaño de NTFS ha fallado.")
        orden(base + [ruta], error="No se ha podido cambiar el tamaño de NTFS.")
    elif fs == "swap":
        i = _sonda(ruta)
        if not tamano:                        # al reducir basta con rehacerlo al final
            orden(["mkswap", "-q"] + (["-U", i["UUID"]] if i.get("UUID") else [])
                  + (["-L", i["LABEL"]] if i.get("LABEL") else []) + [ruta])
    else:
        raise Fallo(f"{nombre_fs(fs)} no admite cambiar de tamaño.")


def poner_etiqueta(ruta, fs, nombre):
    args = {"ext4": ["e2label", ruta, nombre], "btrfs": ["btrfs", "filesystem", "label", ruta, nombre],
            "xfs": ["xfs_admin", "-L", nombre or "--", ruta], "ntfs": ["ntfslabel", ruta, nombre],
            "vfat": ["fatlabel", ruta, nombre] if nombre else ["fatlabel", "-r", ruta],
            "exfat": ["exfatlabel", ruta, nombre], "swap": ["swaplabel", "-L", nombre, ruta]}
    orden(args[fs], error="No se ha podido cambiar el nombre.")


def uuid_nuevo(ruta, fs):
    """Una copia no puede compartir identificador con el original: el sistema los confundiría."""
    if fs == "ext4":
        orden(["e2fsck", "-f", "-p", ruta], valen=(0, 1))
        orden(["tune2fs", "-U", "random", ruta])
    elif fs == "btrfs":
        orden(["btrfstune", "-f", "-u", ruta])
    elif fs == "xfs":
        orden(["xfs_admin", "-U", "generate", ruta])
    elif fs == "ntfs":
        orden(["ntfslabel", "--new-serial", ruta])
    elif fs == "vfat":
        orden(["fatlabel", "-i", "-r", ruta])
    elif fs == "exfat":
        orden(["tune.exfat", "-I", "0x" + os.urandom(4).hex(), ruta])
    elif fs == "swap":
        orden(["swaplabel", "-U", str(uuid.uuid4()), ruta])


# ------------------------------------------------------------------ copia de bloques

BLKFLSBUF = 0x1261


def _vaciar(ruta):
    try:
        fd = os.open(ruta, os.O_RDONLY | os.O_CLOEXEC)
    except OSError:
        return
    try:
        os.fsync(fd)
        fcntl.ioctl(fd, BLKFLSBUF, 0)
    except OSError:
        pass
    finally:
        os.close(fd)


def _todo(fn, vista, pos):
    """pread/pwrite hasta completar el bloque."""
    hecho = 0
    while hecho < len(vista):
        n = fn([vista[hecho:]], pos + hecho)
        if n <= 0:
            raise OSError(errno.EIO, "lectura o escritura incompleta")
        hecho += n


def copiar_bloques(origen, desde, destino, hasta, n, avance, hecho=0, asegurar=None):
    """Copia n bytes entre discos o dentro de uno, aunque las zonas se solapen.

    Si el destino está más adelante en el mismo disco se copia de atrás hacia delante. Cada tanda
    mide como mucho lo que se desplaza la partición: así nunca pisa datos que no estén ya a salvo
    en su sitio nuevo, y tras un corte basta con repetir desde lo último anotado (asegurar)."""
    mismo = origen == destino
    atras = mismo and hasta > desde
    solapa = mismo and abs(hasta - desde) < n
    tanda = min(TANDA, abs(hasta - desde)) if solapa else TANDA
    a = os.open(origen, os.O_RDONLY | os.O_DIRECT | os.O_CLOEXEC)
    b = os.open(destino, os.O_WRONLY | os.O_DIRECT | os.O_CLOEXEC)
    buf = mmap.mmap(-1, min(BLOQUE, tanda))
    try:
        while hecho < n:
            t = min(tanda, n - hecho)
            i = 0
            while i < t:
                k = min(len(buf), t - i)
                # posición dentro de la partición: por el final si se copia hacia atrás
                pos = n - hecho - i - k if atras else hecho + i
                v = memoryview(buf)[:k]
                try:
                    _todo(lambda x, p: os.preadv(a, x, p), v, desde + pos)
                    _todo(lambda x, p: os.pwritev(b, x, p), v, hasta + pos)
                finally:
                    v.release()
                i += k
            os.fdatasync(b)
            hecho += t
            if asegurar:
                asegurar(hecho)
            avance(hecho / n)
    finally:
        os.close(a)
        os.close(b)
        del buf         # sin close(): un error en curso aún puede apuntar a él y taparía ese error


# ------------------------------------------------------------------ diario de movimientos

def _guardar(ruta, datos):
    os.makedirs(ESTADO, mode=0o755, exist_ok=True)
    tmp = ruta + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(datos, fh)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, ruta)
    fd = os.open(ESTADO, os.O_RDONLY)
    os.fsync(fd)
    os.close(fd)


def _diario():
    return os.path.join(ESTADO, "movimiento.json")


def movimiento_pendiente():
    try:
        with open(_diario(), encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return None


# ------------------------------------------------------------------ motor (administrador)

class Motor:
    def __init__(self, avisar=lambda **k: None, pruebas=False):
        self.avisar, self.pruebas = avisar, pruebas
        self.nuevas = {}          # «nueva-1» → (disco, número) de lo creado en esta lista
        self.idx = 0

    # ---- estado
    def disco(self, ruta):
        d = next((x for x in leer_discos(self.pruebas) if x["ruta"] == ruta), None)
        if not d:
            raise Fallo(f"No se encuentra el disco {ruta}.")
        return d

    def parte(self, d, ref):
        if isinstance(ref, str):
            if ref not in self.nuevas or self.nuevas[ref][0] != d["ruta"]:
                raise Fallo("La lista de cambios no es válida.")
            ref = self.nuevas[ref][1]
        p = next((x for x in d["partes"] if x["num"] == ref), None)
        if not p:
            raise Fallo(f"No se encuentra la partición {ref} de {d['ruta']}.")
        return p

    def hueco(self, d, inicio, tamano, salvo=None):
        """Comprueba que la zona está alineada, dentro del disco y libre."""
        ini, fin = limites(d)
        if type(inicio) is not int or type(tamano) is not int or tamano < ALINEADO \
                or inicio % ALINEADO or tamano % d["sector"]:
            raise Fallo("La posición o el tamaño no son válidos.")
        if inicio < ini or inicio + tamano > max(fin, salvo["inicio"] + salvo["tamano"] if salvo else 0):
            raise Fallo("La partición no cabe en el disco.")
        for q in d["partes"]:
            if (not salvo or q["num"] != salvo["num"]) and q["inicio"] < inicio + tamano \
                    and inicio < q["inicio"] + q["tamano"]:
                raise Fallo("La partición se solaparía con otra.")

    # ---- tabla de particiones
    def sfdisk(self, d, *args, texto=None):
        orden(["sfdisk", "-q", "--lock=yes", "--no-reread", "--no-tell-kernel", "--wipe", "never",
               "--wipe-partitions", "never", *args], entrada=texto,
              error="No se ha podido cambiar la tabla de particiones.")

    def releer(self, ruta):
        """Avisa al núcleo sin molestar a las otras particiones, que pueden estar montadas."""
        for _i in range(10):
            # una a una y solo las que cambian: «partx -u» a secas quita y pone las demás, y si hay huecos en la
            # numeración se deja las últimas
            t = self._tabla(ruta)
            s = t.get("sectorsize", 512)
            tabla = {p["node"]: p for p in t.get("partitions", [])}
            nucleo = {p["ruta"]: p for p in self.disco(ruta)["partes"]}
            for nodo, p in nucleo.items():
                if nodo not in tabla:
                    self._partx("-d", p["num"], ruta)
            for nodo, p in tabla.items():
                num = int(re.search(r"\d+$", nodo).group())
                if nodo not in nucleo:
                    self._partx("-a", num, ruta)
                elif not nucleo[nodo]["extendida"] and \
                        (nucleo[nodo]["inicio"], nucleo[nodo]["tamano"]) != (p["start"] * s, p["size"] * s):
                    self._partx("-u", num, ruta)
            if shutil.which("udevadm"):
                subprocess.run(["udevadm", "settle", "-t", "10"], capture_output=True, stdin=subprocess.DEVNULL, env=ENTORNO)
            if self._nucleo_al_dia(ruta):
                return
            time.sleep(0.3)
        raise Fallo("El sistema no ha aceptado la nueva tabla de particiones. Reinicia antes de seguir.")

    @staticmethod
    def _partx(que, num, ruta):
        subprocess.run(["partx", que, "--nr", str(num), ruta], capture_output=True, stdin=subprocess.DEVNULL, env=ENTORNO)

    @staticmethod
    def _tabla(ruta):
        return json.loads(orden(["sfdisk", "-J", ruta]).stdout)["partitiontable"]

    def _nucleo_al_dia(self, ruta):
        t = self._tabla(ruta)
        s = t.get("sectorsize", 512)
        ve = {(p["inicio"], p["tamano"]) for p in self.disco(ruta)["partes"] if not p["extendida"]}
        dice = {(p["start"] * s, p["size"] * s) for p in t.get("partitions", [])
                if p["type"].lower() not in ("5", "f", "85")}
        return ve == dice

    def _colocar(self, d, num, inicio, tamano):
        s = d["sector"]
        self.sfdisk(d, "-N", str(num), d["ruta"], texto=f"start={inicio // s}, size={tamano // s}\n")
        self.releer(d["ruta"])

    def _tipo(self, d, p, fs):
        if p["tipo"] == GPT_EFI.lower() and fs == "vfat":
            return                              # sigue siendo la partición de arranque
        orden(["sfdisk", "-q", "--lock=yes", "--no-reread", "--no-tell-kernel", "--part-type", d["ruta"],
               str(p["num"]), SISTEMAS[fs][2 if d["tabla"] == "gpt" else 3]],
              error="No se ha podido cambiar el tipo de la partición.")
        self.releer(d["ruta"])

    def _anadir(self, d, inicio, tamano, tipo, ref):
        self.hueco(d, inicio, tamano)
        if d["tabla"] == "dos" and len(d["partes"]) >= 4:
            raise Fallo("Este disco (MBR) no admite más de cuatro particiones.")
        s = d["sector"]
        self.sfdisk(d, "--append", d["ruta"], texto=f"start={inicio // s}, size={tamano // s}, type={tipo}\n")
        self.releer(d["ruta"])
        p = next(x for x in self.disco(d["ruta"])["partes"] if x["inicio"] == inicio)
        self.nuevas[ref] = (d["ruta"], p["num"])
        return p

    def _crear_fs(self, ruta, fs, nombre):
        orden(["wipefs", "-a", "-q", ruta])
        orden(SISTEMAS[fs][5](ruta, nombre), error=f"No se ha podido crear {nombre_fs(fs)}.")

    # ---- validación
    @staticmethod
    def _fs_nombre(op):
        fs, nombre = op.get("fs"), op.get("nombre", "")
        if fs not in SISTEMAS:
            raise Fallo("Sistema de archivos no admitido.")
        return fs, Motor._etiqueta(fs, nombre)

    @staticmethod
    def _etiqueta(fs, nombre):
        if type(nombre) is not str or len(nombre.encode()) > SISTEMAS[fs][1] or nombre.startswith("-") \
                or re.search(r"[\x00-\x1f/]", nombre):
            raise Fallo(f"El nombre «{nombre}» no vale para {nombre_fs(fs)}.")
        if fs == "vfat":
            nombre = nombre.upper()
            if not nombre.isascii() or re.search(r'[*?.,;:|\\+=<>\[\]"]', nombre):
                raise Fallo("En FAT32 el nombre solo admite letras sin acentos, números, espacios y guiones.")
        return nombre

    # ---- operaciones
    def op_tabla(self, op):
        d = self.disco(op["disco"])
        if d["solo_lectura"] or d["usos"] or any(p["usos"] for p in d["partes"]):
            raise Fallo("El disco está en uso.")
        libre_de_uso(d["ruta"])
        orden(["wipefs", "-a", "-q"] + [p["ruta"] for p in d["partes"]] + [d["ruta"]])
        orden(["sfdisk", "-q", "--lock=yes", "--no-reread", "--no-tell-kernel", "--wipe", "always", d["ruta"]],
              entrada="label: gpt\n", error="No se ha podido crear la tabla de particiones.")
        self.releer(d["ruta"])

    def op_crear(self, op):
        fs, nombre = self._fs_nombre(op)
        d = self.disco(op["disco"])
        self._estructura(d)
        if op["tamano"] < SISTEMAS[fs][4]:
            raise Fallo(f"{nombre_fs(fs)} necesita al menos {SISTEMAS[fs][4] // MIB} MB.")
        p = self._anadir(d, op["inicio"], op["tamano"], SISTEMAS[fs][2 if d["tabla"] == "gpt" else 3], op["ref"])
        self._crear_fs(p["ruta"], fs, nombre)

    def op_borrar(self, op):
        d = self.disco(op["disco"])
        self._estructura(d)
        p = self.parte(d, op["parte"])
        libre_de_uso(p["ruta"])
        self.sfdisk(d, "--delete", d["ruta"], str(p["num"]))
        self.releer(d["ruta"])

    def op_formatear(self, op):
        fs, nombre = self._fs_nombre(op)
        d = self.disco(op["disco"])
        p = self.parte(d, op["parte"])
        if d["solo_lectura"] or p["extendida"]:
            raise Fallo("Esta partición no se puede formatear.")
        libre_de_uso(p["ruta"])
        if p["tamano"] < SISTEMAS[fs][4]:
            raise Fallo(f"{nombre_fs(fs)} necesita al menos {SISTEMAS[fs][4] // MIB} MB.")
        self._crear_fs(p["ruta"], fs, nombre)
        self._tipo(d, p, fs)

    def op_etiqueta(self, op):
        p = self.parte(self.disco(op["disco"]), op["parte"])
        if p["fs"] not in SISTEMAS:
            raise Fallo("No se puede cambiar el nombre de esta partición.")
        nombre = self._etiqueta(p["fs"], op["nombre"])
        libre_de_uso(p["ruta"])
        poner_etiqueta(p["ruta"], p["fs"], nombre)

    def op_comprobar(self, op):
        p = self.parte(self.disco(op["disco"]), op["parte"])
        libre_de_uso(p["ruta"])
        if p["fs"] == "swap" or p["fs"] not in SISTEMAS:
            raise Fallo("Esta partición no se puede comprobar.")
        comprobar(p["ruta"], p["fs"], reparar=True)

    def op_colocar(self, op):
        """Redimensionar, mover o las dos cosas."""
        d = self.disco(op["disco"])
        self._estructura(d)
        p = self.parte(d, op["parte"])
        ini, tam, fs = op["inicio"], op["tamano"], p["fs"]
        mueve = ini != p["inicio"]
        if not mueve:                          # una partición mal alineada puede quedarse donde está
            if type(tam) is not int or tam % d["sector"]:
                raise Fallo("El tamaño no es válido.")
            fin = min([q["inicio"] for q in d["partes"] if q["inicio"] > ini] + [max(limites(d)[1], ini + p["tamano"])])
            if tam < ALINEADO or ini + tam > fin:
                raise Fallo("La partición no cabe en ese sitio.")
        else:
            self.hueco(d, ini, tam, p)
        if (mueve and fs not in MUEVE) or (tam > p["tamano"] and fs not in AMPLIA) \
                or (tam < p["tamano"] and fs not in REDUCE):
            raise Fallo(f"{nombre_fs(fs)} no admite este cambio.")
        libre_de_uso(p["ruta"])
        if tam < p["tamano"]:
            m = medir(p["ruta"], fs, p["tamano"])["minimo"]
            if tam < m:
                raise Fallo(f"No se puede reducir tanto: el mínimo es {m // MIB} MB.")
        if fs != "swap":
            comprobar(p["ruta"], fs)
        if tam < p["tamano"]:
            ajustar_fs(p["ruta"], fs, tam)
            t = tam_fs(p["ruta"], fs)
            if t is not None and t > tam:      # nunca recortar una partición con datos fuera
                raise Fallo("El sistema de archivos no se ha reducido lo suficiente. La partición no se ha tocado.")
            self._colocar(d, p["num"], ini if not mueve else p["inicio"], tam)
        quieto = min(tam, p["tamano"])
        if mueve:
            self._mover(d, p, ini, quieto)
        if tam > p["tamano"]:
            self._colocar(d, p["num"], ini, tam)
        ruta = self.parte(self.disco(d["ruta"]), p["num"])["ruta"]
        if tam > p["tamano"] or fs == "swap":
            ajustar_fs(ruta, fs)
        if fs != "swap":
            comprobar(ruta, fs)

    def op_copiar(self, op):
        o = self.disco(op["origen_disco"])
        p = self.parte(o, op["origen"])
        fs = p["fs"]
        if fs not in MUEVE:
            raise Fallo(f"No se puede copiar una partición {nombre_fs(fs)}.")
        d = self.disco(op["disco"])
        self._estructura(d)
        if op["tamano"] < p["tamano"]:
            raise Fallo("El hueco es más pequeño que la partición.")
        if d["sector"] != o["sector"]:
            raise Fallo("Los dos discos usan sectores de distinto tamaño: no se puede copiar bloque a bloque.")
        libre_de_uso(p["ruta"])
        if fs != "swap":
            comprobar(p["ruta"], fs)
        q = self._anadir(d, op["inicio"], op["tamano"], SISTEMAS[fs][2 if d["tabla"] == "gpt" else 3], op["ref"])
        orden(["wipefs", "-a", "-q", q["ruta"]])
        fd = os.open(p["ruta"], os.O_RDONLY | os.O_EXCL | os.O_CLOEXEC)       # que nadie la monte mientras
        try:
            _vaciar(p["ruta"])
            copiar_bloques(p["ruta"], 0, q["ruta"], 0, p["tamano"], self._pct)
        finally:
            os.close(fd)
        _vaciar(q["ruta"])
        if fs == "ntfs":
            self._sector_ntfs(q["ruta"], q["inicio"] // d["sector"])
        uuid_nuevo(q["ruta"], fs)

    def _estructura(self, d):
        m = motivo_solo_formato(d)
        if m:
            raise Fallo(m)

    def _pct(self, x):
        self.avisar(paso=self.idx, avance=round(x * 100, 1))

    # ---- mover
    def _mover(self, d, p, nuevo, n):
        diario = {"disco": d["ruta"], "ptuuid": d["ptuuid"], "tamano_disco": d["tamano"], "num": p["num"],
                  "desde": p["inicio"], "hasta": nuevo, "n": n, "fs": p["fs"], "hecho": 0}
        self._seguir_moviendo(d, p["ruta"], diario)

    def _seguir_moviendo(self, d, ruta, j):
        if j["hecho"] < j["n"]:
            _vaciar(ruta)
            _vaciar(d["ruta"])
            fd = os.open(ruta, os.O_RDONLY | os.O_EXCL | os.O_CLOEXEC)
            try:
                if j["hecho"] == 0:
                    _guardar(_diario(), j)

                def asegurar(hecho):
                    j["hecho"] = hecho
                    _guardar(_diario(), j)
                copiar_bloques(d["ruta"], j["desde"], d["ruta"], j["hasta"], j["n"], self._pct,
                               j["hecho"], asegurar)
            finally:
                os.close(fd)
        self._colocar(d, j["num"], j["hasta"], j["n"])
        nueva = self.parte(self.disco(d["ruta"]), j["num"])["ruta"]
        _vaciar(nueva)
        if j["fs"] == "ntfs":
            self._sector_ntfs(nueva, j["hasta"] // d["sector"])
        os.unlink(_diario())

    @staticmethod
    def _sector_ntfs(ruta, sector):
        """Windows guarda dentro del volumen en qué sector del disco empieza; sin esto no arranca."""
        if sector >= 2 ** 32:
            return
        fd = os.open(ruta, os.O_RDWR | os.O_CLOEXEC)
        try:
            if os.pread(fd, 8, 3) == b"NTFS    ":
                os.pwrite(fd, sector.to_bytes(4, "little"), 0x1C)
                os.fsync(fd)
        finally:
            os.close(fd)

    def reanudar(self):
        """Termina un movimiento que se cortó a medias."""
        j = movimiento_pendiente()
        if not j:
            return
        # el nombre del disco puede cambiar entre arranques (sda → sdb): manda su identificador
        d = next((x for x in leer_discos(self.pruebas) if x["ptuuid"] == j["ptuuid"]
                  and x["tamano"] == j["tamano_disco"]), None)
        if not d:
            raise Fallo("Hay una partición a medio mover, pero su disco no está conectado.")
        p = self.parte(d, j["num"])
        if (p["inicio"], p["tamano"]) not in ((j["desde"], j["n"]), (j["hasta"], j["n"])):
            raise Fallo("La tabla de particiones ha cambiado desde que se cortó el movimiento. No se ha tocado nada.")
        libre_de_uso(p["ruta"])
        self._seguir_moviendo(d, p["ruta"], j)

    def quitar_particiones(self, ruta):
        """Tras borrar el disco entero, el núcleo todavía recuerda las particiones que tenía."""
        for p in self.disco(ruta)["partes"]:
            subprocess.run(["partx", "-d", "--nr", str(p["num"]), ruta], capture_output=True,
                           stdin=subprocess.DEVNULL, env=ENTORNO)

    # ---- la lista entera
    def aplicar(self, ops, huellas):
        """Aplica los cambios en orden y se detiene en el primer fallo."""
        if movimiento_pendiente():
            raise Fallo("Antes hay que terminar el movimiento que quedó a medias.")
        actos = {"tabla": self.op_tabla, "crear": self.op_crear, "borrar": self.op_borrar,
                 "formatear": self.op_formatear, "etiqueta": self.op_etiqueta, "comprobar": self.op_comprobar,
                 "colocar": self.op_colocar, "copiar": self.op_copiar}
        tocados = {o["disco"] for o in ops} | {o["origen_disco"] for o in ops if "origen_disco" in o}
        for ruta in tocados:
            d = self.disco(ruta)
            if d["huella"] != huellas.get(ruta):
                raise Fallo("El disco ha cambiado desde que preparaste la lista. No se ha tocado nada.")
            self._respaldo(d)
        for self.idx, op in enumerate(ops):
            if op["op"] not in actos:
                raise Fallo("La lista de cambios no es válida.")
            self.avisar(paso=self.idx, avance=None)
            actos[op["op"]](op)
            self.avisar(paso=self.idx, avance=100, hecho=True)

    def _respaldo(self, d):
        """Guarda la tabla de particiones de antes, por si hay que recuperarla a mano."""
        if d["tabla"] not in ("gpt", "dos"):
            return
        os.makedirs(ESTADO, mode=0o755, exist_ok=True)
        t = orden(["sfdisk", "-d", d["ruta"]]).stdout
        with open(os.path.join(ESTADO, f"tabla-{d['dev']}-{time.strftime('%Y%m%d-%H%M%S')}.sfdisk"), "w",
                  encoding="utf-8") as fh:
            fh.write(t)
