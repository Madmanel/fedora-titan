"""Motor de Máquinas: habla con libvirt (QEMU/KVM) en la sesión del usuario, sin permisos de administrador.

No deja nada en marcha: libvirt arranca solo al abrir la aplicación y se cierra a los dos minutos de
quedarse sin conexiones ni máquinas encendidas.

Reconocer una ISO carga una base de datos de casi 90 MB, así que se hace en un proceso aparte que
termina al acabar:  python3 maquinas_motor.py isos | mirar ARCHIVO…"""
import glob
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import uuid as _uuid
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape, quoteattr

GIB = 1024 ** 3
URI = "qemu:///session"
DATOS = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "maquinas")
CACHE = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "maquinas")
NS_OS = "http://libosinfo.org/xmlns/libvirt/domain/1.0"
DISCOS = (".qcow2", ".vdi", ".vmdk", ".vhdx", ".vhd", ".img", ".raw")
ET.register_namespace("libosinfo", NS_OS)
ET.register_namespace("qemu", "http://libvirt.org/schemas/domain/qemu/1.0")
ET.register_namespace("boxes", "https://wiki.gnome.org/Apps/Boxes")


# ------------------------------------------------------------------ equipo

def equipo():
    """(memoria en MB, hilos) del ordenador."""
    return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") // 1024 ** 2, os.cpu_count() or 1


def falta_virtualizacion():
    """Texto con lo que impide usar KVM, o "" si está todo bien."""
    if os.access("/dev/kvm", os.R_OK | os.W_OK):
        return ""
    if os.path.exists("/dev/kvm"):
        return "Tu usuario no tiene permiso para usar la virtualización de este equipo."
    return ("La virtualización está desactivada en este equipo. Actívala en la BIOS o UEFI "
            "(suele llamarse Intel VT-x, AMD-V o SVM) para crear y encender máquinas.")


# ------------------------------------------------------------------ reconocer sistemas (proceso aparte)

def _arranques(ruta):
    """Formas de arranque de una ISO, según su catálogo El Torito: {"bios", "efi"}."""
    out = set()
    try:
        with open(ruta, "rb") as fh:
            fh.seek(17 * 2048)
            s = fh.read(2048)
            if s[1:6] != b"CD001" or not s[7:39].startswith(b"EL TORITO"):
                return out
            fh.seek(struct.unpack("<I", s[71:75])[0] * 2048)
            cat = fh.read(2048)
    except OSError:
        return out
    if cat[0] == 1:
        out.add("efi" if cat[1] == 0xEF else "bios")
    pos = 64
    while pos + 32 <= len(cat) and cat[pos] in (0x90, 0x91):
        out.add("efi" if cat[pos + 1] == 0xEF else "bios")
        pos += 32 * (1 + struct.unpack("<H", cat[pos + 2:pos + 4])[0])
    return out


def _disco_efi(ruta):
    """Si el sistema de un disco ya instalado arranca con UEFI (GPT con partición EFI y sin la de BIOS)."""
    try:
        d = subprocess.run(["qemu-img", "dd", "-O", "raw", "bs=1M", "count=1", f"if={ruta}", "of=/dev/stdout"],
                           capture_output=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        d = b""
    if d[512:520] != b"EFI PART":
        return False
    n, tam = struct.unpack("<II", d[512 + 80:512 + 88])
    tipos = {_uuid.UUID(bytes_le=d[1024 + i * tam:1040 + i * tam]) for i in range(min(n, 128)) if tam >= 128}
    return (_uuid.UUID("c12a7328-f81f-11d2-ba4b-00a0c93ec93b") in tipos
            and _uuid.UUID("21686148-6449-6e6f-744e-656564454649") not in tipos)


def _nombre_de_archivo(ruta):
    n = re.sub(r"\.[^.]+$", "", os.path.basename(ruta))
    n = re.sub(r"(?i)[-_. ](x86[-_]64|amd64|x64|64bit)\b", "", n)
    return re.sub(r"[-_ ]+", " ", n).strip() or "Máquina"


def _os_dic(o):
    """Lo que interesa de un sistema de la base de datos osinfo."""
    ram = disco = cpus = 0
    for lista in (o.get_recommended_resources(), o.get_minimum_resources()):
        for i in range(lista.get_length()):
            r = lista.get_nth(i)
            if r.get_architecture() in ("x86_64", "all", "i686"):
                ram, disco, cpus = (max(ram, r.get_ram() // 1024 ** 2), max(disco, r.get_storage() // GIB),
                                    max(cpus, r.get_n_cpus()))
        if ram > 0:
            break
    modos = set()
    fw = o.get_complete_firmware_list(None)
    for i in range(fw.get_length()):
        f = fw.get_nth(i)
        if f.get_architecture() == "x86_64":
            modos.add((f.get_firmware_type(), f.is_supported()))
    dev = o.get_all_devices(None)
    nombres = {dev.get_nth(i).get_name() for i in range(dev.get_length())}
    return {"os": o.get_id(), "sistema": o.get_name(), "corto": o.get_short_id(), "distro": o.get_distro() or "",
            "familia": o.get_family() or "", "ram": max(ram, 0), "disco": max(disco, 0), "cpus": max(cpus, 0),
            "sin_bios": ("bios", False) in modos,
            "virtio": o.get_family() == "linux" and bool(nombres & {"virtio-block", "virtio1.0-block"})}


def _base():
    import gi
    gi.require_version("Libosinfo", "1.0")
    from gi.repository import Libosinfo
    c = Libosinfo.Loader()
    c.process_default_path()
    return Libosinfo, c.get_db()


def _parecido(d, db, volumen, ruta):
    """La base va por detrás de los sistemas nuevos: si es de una familia conocida, se usa su versión
    más reciente para los recursos."""
    texto = f"{volumen} {os.path.basename(ruta)}".lower()
    for clave, distro in (("fedora", "fedora"), ("ubuntu", "ubuntu"), ("debian", "debian"), ("alpine", "alpinelinux"),
                          ("opensuse", "opensuse"), ("arch", "archlinux"), ("titan", "fedora"),
                          ("lineage", "android-x86"), ("android", "android-x86"), ("bliss", "android-x86")):
        if clave in texto:
            lista = db.get_os_list()
            cand = [o for o in (lista.get_nth(i) for i in range(lista.get_length()))
                    if o.get_distro() == distro and o.get_release_date_string() and "Silverblue" not in o.get_name()]
            if cand:
                d.update(_os_dic(max(cand, key=lambda o: o.get_release_date_string())))
                d["sistema"] = ""
                d["distro"] = "" if clave == "titan" else distro
            return


def mirar(ruta, base):
    """Ficha de una ISO o de un disco ya instalado."""
    osinfo, db = base
    d = {"ruta": ruta, "os": "", "sistema": "", "corto": "", "distro": "", "familia": "", "ram": 0, "disco": 0,
         "cpus": 0, "sin_bios": False, "virtio": False, "live": False, "error": "",
         "iso": not ruta.lower().endswith(DISCOS)}
    try:
        d["peso"] = os.path.getsize(ruta)
    except OSError:
        return dict(d, error="No se puede leer el archivo.")
    if not d["iso"]:
        d["sin_bios"] = _disco_efi(ruta)
        volumen = ""
        _parecido(d, db, volumen, ruta)
        d["nombre"] = _nombre_de_archivo(ruta)
        return d
    try:
        m = osinfo.Media.create_from_location(ruta, None)
        volumen, arq = m.get_volume_id() or "", m.get_architecture()
        if db.identify_media(m) and m.get_os():
            d.update(_os_dic(m.get_os()))
            arq = m.get_architecture() or arq
            d["live"] = m.get_live()
    except Exception as e:
        return dict(d, error="No es una ISO de arranque." if "boot" in str(e).lower() else "No se puede leer el archivo.")
    if arq and arq not in ("x86_64", "i686", "i386", "all"):
        return dict(d, error=f"Es para otro tipo de procesador ({arq}).")
    modos = _arranques(ruta)
    if modos == {"efi"}:
        d["sin_bios"] = True
    if not d["os"]:
        _parecido(d, db, volumen, ruta)
    generico = not d["sistema"] or d["sistema"].endswith("Unknown") or not re.search(r"\d", d["sistema"])
    d["nombre"] = _nombre_de_archivo(volumen if generico and len(volumen) > 5 else ruta) if generico else d["sistema"]
    return d


def carpetas_iso():
    out = []
    for clave, resto in (("DOWNLOAD", "Descargas"), ("DESKTOP", "Escritorio"), ("DOCUMENTS", "Documentos")):
        try:
            r = subprocess.run(["xdg-user-dir", clave], capture_output=True, text=True, timeout=5).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            r = ""
        r = r or os.path.expanduser("~/" + resto)
        if os.path.isdir(r) and os.path.realpath(r) != os.path.realpath(os.path.expanduser("~")):
            out.append(r)
    return out


def buscar_isos(tope=40):
    """Las ISO de Descargas, Escritorio y Documentos, la más nueva primero. Sin carpetas ocultas."""
    vistas = {}
    for base in carpetas_iso():
        for raiz, dirs, files in os.walk(base):
            hondo = raiz[len(base):].count(os.sep)
            dirs[:] = [] if hondo >= 4 else [x for x in dirs if not x.startswith(".") and x != "node_modules"]
            for f in files:
                if f.lower().endswith(".iso"):
                    r = os.path.join(raiz, f)
                    try:
                        s = os.stat(r)
                    except OSError:
                        continue
                    if s.st_size > 1024 ** 2:
                        vistas[(s.st_dev, s.st_ino)] = (s.st_mtime, r)
    return [r for _, r in sorted(vistas.values(), reverse=True)][:tope]


# Lo que se ofrece para descargar. Cada paso es (página, expresión): se queda con la versión más alta que
# encuentra y el siguiente paso parte de ahí. Así siempre sale la última, sin una lista que caduque.
CATALOGO = (
    ("Fedora", "Escritorio GNOME", "fedora",
     (("https://fedoraproject.org/releases.json", r'https://[^"]*?/(\d+)/Workstation/x86_64/iso/[^"]*\.iso'),)),
    ("Ubuntu", "Con soporte largo", "ubuntu",
     (("https://releases.ubuntu.com/", r'href="(\d[02468]\.04(?:\.\d+)?/)"'), ("", r'href="(ubuntu-[\d.]+-desktop-amd64\.iso)"'))),
    ("Linux Mint", "Escritorio Cinnamon", "linux-mint",
     (("https://mirrors.edge.kernel.org/linuxmint/stable/", r'href="(\d+(?:\.\d+)?/)"'),
      ("", r'href="(linuxmint-[\d.]+-cinnamon-64bit[^"]*\.iso)"'))),
    ("Debian", "Se instala por internet", "debian",
     (("https://cdimage.debian.org/debian-cd/current/amd64/iso-cd/", r'href="(debian-\d[\d.]*-amd64-netinst\.iso)"'),)),
    ("openSUSE Tumbleweed", "Siempre al día", "opensuse",
     (("https://download.opensuse.org/tumbleweed/iso/openSUSE-Tumbleweed-DVD-x86_64-Current.iso", ""),)),
    ("Arch Linux", "Se instala desde la terminal", "archlinux",
     (("https://geo.mirror.pkgbuild.com/iso/latest/archlinux-x86_64.iso", ""),)),
    ("Alpine Linux", "Muy pequeño, solo terminal", "alpine",
     (("https://dl-cdn.alpinelinux.org/latest-stable/releases/x86_64/", r'href="(alpine-standard-\d+\.\d+\.\d+-x86_64\.iso)"'),)),
)


def mas_nuevo(pagina, texto, expresion):
    """Dirección con la versión más alta de las que casan con la expresión, o ""."""
    c = [([int(x) for x in re.findall(r"\d+", m.group(1))], m.group(0) if m.group(0).startswith("http") else pagina + m.group(1))
         for m in re.finditer(expresion, texto)]
    return max(c)[1] if c else ""


# ------------------------------------------------------------------ definición de una máquina

def recomendado(d):
    """(memoria en MB, disco en GB, procesadores) para el sistema d en este equipo."""
    total, hilos = equipo()
    ram = max(d.get("ram") or 0, 4096 if d.get("familia") in ("linux", "winnt", "") else 1024)
    ram = min(ram, max(1024, total // 2)) // 512 * 512
    disco = max(d.get("disco") or 0, 64 if d.get("familia") == "winnt" else 25)
    return ram, disco, max(1, min(4, hilos // 2 or 1))


def es_windows_nuevo(d):
    return d.get("corto") in ("win11", "win2k22", "win2k25")


def xml_maquina(nombre, uid, d, ram, cpus, disco, iso="", efi=False, tresd=False):
    """La máquina en el formato de libvirt. d: la ficha que devuelve mirar()."""
    win, virtio = d.get("familia") == "winnt", d.get("virtio")
    nuevo = es_windows_nuevo(d)
    efi = efi or nuevo or d.get("sin_bios")
    seguro = "yes" if nuevo else "no"
    dev_disco, bus = ("vda", "virtio") if virtio else ("sda", "sata")
    firma = (f"<firmware><feature enabled='{seguro}' name='secure-boot'/>"
             f"<feature enabled='{seguro}' name='enrolled-keys'/></firmware>") if efi else ""
    hyperv = ("<hyperv mode='custom'><relaxed state='on'/><vapic state='on'/><spinlocks state='on' retries='8191'/>"
              "</hyperv>") if win else ""
    video = ("<model type='virtio' heads='1' primary='yes'><acceleration accel3d='yes'/>"
             "<resolution x='1280' y='800'/></model>") if tresd else (
        "<model type='qxl' ram='65536' vram='65536' vgamem='65536' heads='1' primary='yes'/>" if win else
        "<model type='virtio' heads='1' primary='yes'><resolution x='1280' y='800'/></model>")
    meta = (f"<metadata><libosinfo:libosinfo xmlns:libosinfo='{NS_OS}'><libosinfo:os id={quoteattr(d['os'])}/>"
            "</libosinfo:libosinfo></metadata>") if d.get("os") else ""
    return f"""<domain type='kvm'>
  <name>{escape(nombre)}</name><uuid>{uid}</uuid><title>{escape(nombre)}</title>{meta}
  <memory unit='MiB'>{ram}</memory>
  <vcpu>{cpus}</vcpu>
  <os{" firmware='efi'" if efi else ""}><type arch='x86_64' machine='q35'>hvm</type>{firma}</os>
  <features><acpi/><apic/>{hyperv}{"<smm state='on'/>" if nuevo else ""}</features>
  <cpu mode='host-passthrough' migratable='on'><topology sockets='1' cores='{cpus}' threads='1'/></cpu>
  <clock offset='{"localtime" if win else "utc"}'><timer name='rtc' tickpolicy='catchup'/>
    <timer name='pit' tickpolicy='delay'/><timer name='hpet' present='no'/>
    {"<timer name='hypervclock' present='yes'/>" if win else ""}</clock>
  <on_poweroff>destroy</on_poweroff><on_reboot>restart</on_reboot><on_crash>destroy</on_crash>
  <pm><suspend-to-mem enabled='no'/><suspend-to-disk enabled='no'/></pm>
  <devices>
    <disk type='file' device='disk'><driver name='qemu' type='qcow2' discard='unmap'/>
      <source file={quoteattr(disco)}/><target dev='{dev_disco}' bus='{bus}'/><boot order='1'/></disk>
    <disk type='file' device='cdrom'><driver name='qemu' type='raw'/>
      {f"<source file={quoteattr(iso)} startupPolicy='optional'/>" if iso else ""}
      <target dev='sdb' bus='sata'/><readonly/><boot order='2'/></disk>
    <controller type='usb' model='qemu-xhci'/>
    <controller type='virtio-serial'/>
    <interface type='user'><model type='{"virtio" if virtio else "e1000e"}'/></interface>
    <channel type='spicevmc'><target type='virtio' name='com.redhat.spice.0'/></channel>
    <channel type='unix'><target type='virtio' name='org.qemu.guest_agent.0'/></channel>
    <input type='tablet' bus='usb'/><input type='keyboard' bus='ps2'/>
    <graphics type='spice'><listen type='none'/><image compression='off'/><streaming mode='off'/>
      <gl enable='{"yes" if tresd else "no"}'/></graphics>
    <video>{video}</video>
    <sound model='ich9'/><audio id='1' type='spice'/>
    <redirdev bus='usb' type='spicevmc'/><redirdev bus='usb' type='spicevmc'/>
    {"<tpm model='tpm-crb'><backend type='emulator' version='2.0'/></tpm>" if nuevo else ""}
    <memballoon model='virtio' freePageReporting='on'/>
    <rng model='virtio'><backend model='random'>/dev/urandom</backend></rng>
  </devices>
</domain>"""


def nuevo_disco(nombre):
    """Ruta libre para el disco de una máquina."""
    os.makedirs(DATOS, exist_ok=True)
    limpio = re.sub(r"[^\w .()-]", "_", nombre).strip(" .")[:80] or "disco"
    ruta, n = os.path.join(DATOS, limpio + ".qcow2"), 2
    while os.path.exists(ruta):
        ruta, n = os.path.join(DATOS, f"{limpio} ({n}).qcow2"), n + 1
    return ruta


def orden_crear_disco(ruta, gb):
    return ["qemu-img", "create", "-q", "-f", "qcow2", "-o", "nocow=on,lazy_refcounts=on", ruta, f"{gb}G"]


def orden_copiar_disco(origen, destino):
    """Copia (y convierte) un disco. El original no se toca. Con -p escribe el avance."""
    return ["qemu-img", "convert", "-p", "-O", "qcow2", origen, destino]


# ------------------------------------------------------------------ libvirt

_lib = None


def _libvirt():
    global _lib
    if _lib is None:
        import gi
        for n in ("LibvirtGLib", "LibvirtGConfig", "LibvirtGObject"):
            gi.require_version(n, "1.0")
        from gi.repository import LibvirtGConfig, LibvirtGLib, LibvirtGObject
        LibvirtGLib.init(None)
        LibvirtGLib.event_register()
        _lib = (LibvirtGObject, LibvirtGConfig)
    return _lib


def limpiar_error(e):
    """El mensaje de libvirt sin su prefijo técnico."""
    t = re.sub(r"^[\w-]+-error-quark: ?", "", str(e))
    t = re.sub(r" \(\d+\)$", "", t)
    if "Failed to get \"write\" lock" in t or "Failed to get shared \"write\" lock" in t:
        return "Otra máquina o programa está usando su disco."
    if "Cannot allocate memory" in t or "cannot set up guest memory" in t:
        return "No hay memoria libre suficiente. Cierra programas o baja la memoria de la máquina."
    return t


class Maquina:
    """Una máquina de libvirt. Lo que se lee de su definición se guarda hasta que cambia."""

    def __init__(self, motor, dom):
        self.motor, self.dom, self.uid = motor, dom, dom.get_uuid()
        self.ocupada = ""           # «Guardando…» y parecidos, mientras dura
        for s in ("started", "stopped", "suspended", "resumed", "updated", "pmsuspended"):
            dom.connect(s, self._cambia)
        self.leer()

    def _cambia(self, *_):
        self.leer()
        self.motor.aviso_cambio(self)

    def leer(self):
        GV, _ = _libvirt()
        try:
            self.raiz = ET.fromstring(self.dom.get_config(GV.DomainXMLFlags.INACTIVE).to_xml())
            est = self.dom.get_info().state
        except Exception:
            return              # se está borrando
        E = GV.DomainState
        self.encendida = est in (E.RUNNING, E.BLOCKED, E.PAUSED, E.SHUTDOWN, E.PMSUSPENDED)
        self.pausada = est in (E.PAUSED, E.PMSUSPENDED)
        self.guardada = not self.encendida and self.dom.get_saved()
        r = self.raiz
        self.nombre = r.findtext("title") or r.findtext("name")
        mem = r.find("memory")
        kib = {"KiB": 1, "MiB": 1024, "GiB": 1024 ** 2, "b": 1 / 1024, "bytes": 1 / 1024}
        self.ram = round(int(mem.text) * kib.get(mem.get("unit") or "KiB", 1) / 1024)
        self.cpus = int(r.findtext("vcpu") or 1)
        self.efi = r.find("os").get("firmware") == "efi" or r.find("os/loader") is not None
        self.disco = next((d.find("source").get("file") or "" for d in self._discos("disk")
                           if d.find("source") is not None), "")
        cd = next(iter(self._discos("cdrom")), None)
        self.tiene_cd = cd is not None
        self.iso = (cd.find("source").get("file") or "") if cd is not None and cd.find("source") is not None else ""
        ac = r.find("devices/video/model/acceleration")
        self.tresd = ac is not None and ac.get("accel3d") == "yes"
        self.red = r.find("devices/interface") is not None
        self.spice = any(g.get("type") == "spice" for g in r.findall("devices/graphics"))
        o = r.find(f"metadata/{{{NS_OS}}}libosinfo/{{{NS_OS}}}os")
        self.os = o.get("id") if o is not None else ""

    def _discos(self, tipo, raiz=None):
        return [d for d in (raiz if raiz is not None else self.raiz).findall("devices/disk")
                if (d.get("device") or "disk") == tipo]

    @property
    def estado(self):
        return self.ocupada or ("En pausa" if self.pausada else "En marcha" if self.encendida else
                                "Guardada" if self.guardada else "Apagada")

    @property
    def miniatura(self):
        return os.path.join(CACHE, self.uid + ".png")

    @property
    def disco_propio(self):
        """El disco es de la aplicación (se puede borrar con la máquina)."""
        return bool(self.disco) and os.path.dirname(os.path.realpath(self.disco)) == os.path.realpath(DATOS)

    # -- encender, apagar y guardar. fin(error): "" si ha ido bien
    def _asinc(self, texto, metodo, args, acabar, fin):
        self.ocupada = texto
        self.motor.aviso_cambio(self)

        def listo(obj, res, *_):
            err = ""
            try:
                acabar(res)
            except Exception as e:
                err = limpiar_error(e)
            self.ocupada = ""
            self._cambia()
            if fin:
                fin(err)
        metodo(*args, None, listo, None)

    def encender(self, fin=None):
        if self.pausada:
            self._asinc("Reanudando…", self.dom.resume_async, (), self.dom.resume_finish, fin)
        elif self.encendida:
            if fin:
                fin("")
        else:
            self._asinc("Recuperando…" if self.guardada else "Encendiendo…", self.dom.start_async, (0,),
                        self.dom.start_finish, fin)

    def guardar(self, fin=None):
        """Guarda el estado en el disco y la apaga: al volver sigue donde estaba."""
        self._asinc("Guardando…", self.dom.save_async, (0,), self.dom.save_finish, fin)

    def pausar(self):
        self.dom.suspend()

    def apagar(self):
        """Pide al sistema que se apague (como pulsar el botón del equipo)."""
        self.dom.shutdown(0)

    def reiniciar(self):
        self.dom.reboot(0)

    def cortar(self):
        self.dom.stop(0)

    def abrir_pantalla(self):
        """Conexión directa con la pantalla de la máquina, sin puertos de red."""
        return self.dom.open_graphics_fd(0, 0)

    # -- cambios en la definición
    def _guardar_xml(self):
        _, GC = _libvirt()
        self.dom.set_config(GC.Domain.new_from_xml(ET.tostring(self.raiz, encoding="unicode")))
        self._cambia()

    def cambiar(self, nombre=None, ram=None, cpus=None, tresd=None, red=None):
        r = self.raiz
        if nombre:
            t = r.find("title")
            if t is None:
                t = ET.Element("title")
                r.insert(list(r).index(r.find("uuid")) + 1, t)
            t.text = nombre
        if ram:
            for k in ("memory", "currentMemory"):
                e = r.find(k)
                if e is not None:
                    e.text, _ = str(int(ram)), e.set("unit", "MiB")
        if cpus:
            v = r.find("vcpu")
            v.text = str(cpus)
            v.attrib.pop("current", None)
            t = r.find("cpu/topology")
            if t is not None:
                t.attrib = {"sockets": "1", "cores": str(cpus), "threads": "1"}
        dev = r.find("devices")
        if tresd is not None and tresd != self.tresd:
            v, g = dev.find("video"), next(x for x in dev.findall("graphics") if x.get("type") == "spice")
            for x in list(v):
                v.remove(x)
            m = ET.SubElement(v, "model", type="virtio", heads="1", primary="yes")
            if tresd:
                ET.SubElement(m, "acceleration", accel3d="yes")
            ET.SubElement(m, "resolution", x="1280", y="800")
            gl = g.find("gl")
            if gl is None:
                gl = ET.SubElement(g, "gl")
            gl.attrib = {"enable": "yes" if tresd else "no"}
        if red is not None and red != self.red:
            if red:
                i = ET.SubElement(dev, "interface", type="user")
                virtio = any(d.find("target").get("bus") == "virtio" for d in self._discos("disk"))
                ET.SubElement(i, "model", type="virtio" if virtio else "e1000e")
            else:
                for i in dev.findall("interface"):
                    dev.remove(i)
        self._guardar_xml()

    def poner_iso(self, ruta):
        """Mete una ISO en el lector de CD, o lo vacía con "". También con la máquina encendida."""
        GV, GC = _libvirt()
        nombre_dev = None
        cd = next(iter(self._discos("cdrom")), None)
        if cd is None:
            cd = ET.SubElement(self.raiz.find("devices"), "disk", type="file", device="cdrom")
            ET.SubElement(cd, "driver", name="qemu", type="raw")
            ET.SubElement(cd, "target", dev="sdz", bus="sata")
            ET.SubElement(cd, "readonly")
        else:
            nombre_dev = cd.find("target").get("dev")
        s = cd.find("source")
        if s is not None:
            cd.remove(s)
        if ruta:
            cd.insert(1, ET.Element("source", file=ruta, startupPolicy="optional"))
        if self.encendida and nombre_dev:
            viva = ET.fromstring(self.dom.get_config(0).to_xml())
            for d in self._discos("cdrom", viva):
                if d.find("target").get("dev") == nombre_dev:
                    s = d.find("source")
                    if s is not None:
                        d.remove(s)
                    if ruta:
                        d.insert(1, ET.Element("source", file=ruta))
            conf = GC.Domain.new_from_xml(ET.tostring(viva, encoding="unicode"))
            for x in conf.get_devices():
                if isinstance(x, GC.DomainDisk) and x.get_target_dev() == nombre_dev:
                    self.dom.update_device(x, GV.DomainUpdateDeviceFlags.LIVE)
        self._guardar_xml()

    # -- instantáneas
    def instantaneas(self, fin):
        """fin([(objeto, nombre visible, fecha)]) con la más nueva primero."""
        def listo(obj, res, *_):
            try:
                obj.fetch_snapshots_finish(res)
                lista = obj.get_snapshots() or []
            except Exception:
                lista = []
            out = []
            for s in lista:
                x = ET.fromstring(s.get_config(0).to_xml())
                out.append((s, x.findtext("description") or x.findtext("name"), int(x.findtext("creationTime") or 0)))
            fin(sorted(out, key=lambda t: -t[2]))
        self.dom.fetch_snapshots_async(0, None, listo, None)

    def crear_instantanea(self, texto, fin):
        _, GC = _libvirt()
        x = (f"<domainsnapshot><name>i{_uuid.uuid4().hex[:12]}</name>"
             f"<description>{escape(texto)}</description></domainsnapshot>")
        conf = GC.DomainSnapshot.new_from_xml(x)
        self._asinc("Guardando instantánea…", self.dom.create_snapshot_async, (conf, 0),
                    self.dom.create_snapshot_finish, fin)

    def volver_a(self, inst, fin):
        self._asinc("Volviendo atrás…", inst.revert_to_async, (0,), inst.revert_to_finish, fin)

    def borrar_instantanea(self, inst, fin):
        self._asinc("Borrando instantánea…", inst.delete_async, (0,), inst.delete_finish, fin)

    # -- borrar
    def eliminar(self):
        """Quita la máquina. Su disco, si es de la aplicación, va a la papelera."""
        GV, _ = _libvirt()
        F = GV.DomainDeleteFlags
        if self.encendida:
            self.cortar()
        disco = self.disco if self.disco_propio else ""
        self.dom.delete(F.SAVED_STATE | F.SNAPSHOTS_METADATA | getattr(F, "REMOVE_NVRAM", 0))
        for f in (self.miniatura,):
            if os.path.exists(f):
                os.remove(f)
        if disco and os.path.exists(disco):
            r = subprocess.run(["gio", "trash", disco], capture_output=True, text=True)
            if r.returncode:
                raise RuntimeError(f"La máquina se ha quitado, pero su disco sigue en {disco}.")


class Motor:
    """Conexión con libvirt. Los avisos llegan por las funciones que se le asignan."""

    def __init__(self):
        self.maquinas, self.con = {}, None
        self.al_cambiar = lambda m: None        # una máquina ha cambiado
        self.al_listar = lambda: None           # hay una más o una menos

    def aviso_cambio(self, m):
        self.al_cambiar(m)

    def conectar(self, fin):
        """fin(error)"""
        GV, _ = _libvirt()
        self.con = GV.Connection.new(URI)

        def abierta(c, res, *_):
            try:
                c.open_finish(res)
            except Exception as e:
                return fin(limpiar_error(e))
            c.connect("domain-added", lambda _c, d: self._entra(d))
            c.connect("domain-removed", lambda _c, d: self._sale(d))
            c.connect("connection-closed", lambda *_: fin("Se ha cortado la conexión con el motor de máquinas virtuales."))
            c.fetch_domains_async(None, listada, None)

        def listada(c, res, *_):
            try:
                c.fetch_domains_finish(res)
            except Exception as e:
                return fin(limpiar_error(e))
            for d in c.get_domains():
                self._entra(d, avisar=False)
            self.al_listar()
            fin("")
        self.con.open_async(None, abierta, None)

    def _entra(self, dom, avisar=True):
        uid = dom.get_uuid()
        if uid in self.maquinas:
            return self.maquinas[uid]
        m = self.maquinas[uid] = Maquina(self, dom)
        if avisar:
            self.al_listar()
        return m

    def _sale(self, dom):
        if self.maquinas.pop(dom.get_uuid(), None):
            self.al_listar()

    def nombre_libre(self, nombre):
        usados = {m.nombre for m in self.maquinas.values()} | {m.dom.get_name() for m in self.maquinas.values()}
        n, i = nombre, 2
        while n in usados:
            n, i = f"{nombre} {i}", i + 1
        return n

    def crear(self, xml):
        _, GC = _libvirt()
        return self._entra(self.con.create_domain(GC.Domain.new_from_xml(xml)))


def main():
    orden, args = sys.argv[1], sys.argv[2:]
    os.nice(5)

    def decir(x):
        print(json.dumps(x, ensure_ascii=False), flush=True)
    if orden == "isos":
        args = buscar_isos()
        if not args:
            return
    base = _base()
    for r in args:
        decir(mirar(r, base))


if __name__ == "__main__":
    main()
