"""Motor de «Móvil»: conexión con el teléfono Android.

- kcd (protocolo de KDE Connect): notificaciones, SMS, archivos, portapapeles, batería y música.
  Es lo único que queda arrancado, y solo si hay un móvil emparejado.
- adb y scrcpy: pantalla, aplicaciones en ventana, cámara e internet por cable. Solo mientras se usan.
- titan-movil-llamada: llamadas por Bluetooth con PipeWire.
"""
import glob
import json
import os
import re
import shutil
import subprocess
import time

from PySide6.QtCore import QObject, QThread, QTimer, Signal
from PySide6.QtNetwork import QLocalSocket

from titan_idioma import carpeta

HOME = os.path.expanduser("~")
CONF = os.environ.get("XDG_CONFIG_HOME") or os.path.join(HOME, ".config")
CACHE = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.join(HOME, ".cache"), "titan")
RUNTIME = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
SOCKET = os.path.join(RUNTIME, "kcd", "kcd.sock")
KCD_TOML = os.path.join(CONF, "kcd", "kcd.toml")
# Lo lee el escritorio (shell/Movil.qml): sin móvil emparejado no se conecta y kcd no arranca
MARCA = os.path.join(CONF, "qt-shell", "movil.json")
APPS_JSON = os.path.join(CACHE, "movil-apps.json")
KDECONNECT = "org.kde.kdeconnect_tp"
NULO = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}

# Iconos del tema para las apps más comunes; el resto lleva su inicial
ICONOS = {
    "com.whatsapp": "whatsapp", "com.whatsapp.w4b": "whatsapp", "org.telegram.messenger": "telegram",
    "com.instagram.android": "instagram", "com.facebook.katana": "facebook",
    "com.google.android.apps.maps": "google-maps", "com.google.android.apps.photos": "google-photos",
    "com.google.android.keep": "google-keep", "com.google.android.gm": "gmail",
    "com.google.android.calendar": "google-agenda", "com.google.android.youtube": "youtube",
    "com.google.android.apps.youtube.music": "youtube-music", "com.google.android.apps.docs": "google-drive",
    "com.google.android.contacts": "google-contacts", "com.google.android.apps.translate": "google-translate",
    "com.google.android.apps.messaging": "android-messages-desktop", "com.android.vending": "google-play",
    "com.android.chrome": "google-chrome", "org.mozilla.firefox": "firefox", "com.spotify.music": "spotify",
    "com.zhiliaoapp.musically": "tiktok", "com.twitter.android": "twitter-x", "com.netflix.mediaclient": "netflix",
    "com.discord": "discord", "org.thoughtcrime.securesms": "signal-desktop", "com.reddit.frontpage": "reddit",
    "com.amazon.mShop.android.shopping": "amazon", "com.duolingo": "duolingo", "org.videolan.vlc": "vlc",
}


# ------------------------------------------------------------------ servicio
def _escribir(ruta, texto):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    tmp = ruta + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(texto)
    os.replace(tmp, ruta)


def carpeta_descargas():
    try:
        r = subprocess.run(["xdg-user-dir", "DOWNLOAD"], capture_output=True, text=True, timeout=3).stdout.strip()
        if r and r != HOME:
            return r
    except (OSError, subprocess.SubprocessError):
        pass
    return carpeta("DOWNLOAD", "Descargas")


def preparar_configuracion():
    """Configuración de kcd la primera vez. Los avisos los dibuja el escritorio, no kcd; y se
    quita lo que dejaría al teléfono ejecutar órdenes o mover el ratón del PC."""
    if os.path.exists(KCD_TOML):
        return
    _escribir(KCD_TOML, f"""# La crea la app «Móvil»
download_dir = {json.dumps(carpeta_descargas(), ensure_ascii=False)}

[backends]
notify = "none"

[plugins]
runcommand = false
mousepad = false
presenter = false
digitizer = false

[sms]
notify_incoming = false

[sftp]
auto_open = false
read_only = false
""")


def servicio_instalado():
    return shutil.which("kcd") is not None


def arrancar_servicio():
    preparar_configuracion()
    try:
        subprocess.run(["systemctl", "--user", "start", "kcd.socket"], timeout=10, **NULO)
    except (OSError, subprocess.SubprocessError):
        pass


def parar_servicio():
    """Sin móvil emparejado no hace falta nada en memoria."""
    try:
        subprocess.Popen(["systemctl", "--user", "stop", "kcd.service"], start_new_session=True, **NULO)
    except OSError:
        pass


def marcar_emparejado(si):
    try:
        with open(MARCA, encoding="utf-8") as fh:
            if bool(json.load(fh).get("emparejado")) == bool(si):
                return
    except (OSError, ValueError, AttributeError):
        if not si:
            return
    _escribir(MARCA, json.dumps({"emparejado": bool(si)}) + "\n")


def abrir_cortafuegos():
    """Abre los puertos de KDE Connect. firewalld pide la contraseña con el diálogo del escritorio."""
    exe = shutil.which("firewall-cmd")
    if not exe:
        return True
    try:
        if subprocess.run([exe, "--get-default-zone"], timeout=10, **NULO).returncode:
            return True        # apagado: no hay nada que abrir
        # mdns: para encontrar el móvil al vincular su pantalla por la Wi-Fi
        faltan = [s for s in ("kdeconnect", "mdns")
                  if subprocess.run([exe, "--query-service=" + s], timeout=10, **NULO).returncode]
        for extra in (["--permanent"], []) if faltan else ():
            if subprocess.run([exe, *extra, *("--add-service=" + s for s in faltan)], timeout=120, **NULO).returncode:
                return False
    except (OSError, subprocess.SubprocessError):
        return False
    return True


# ------------------------------------------------------------------ kcd
class Peticion(QObject):
    """Una orden a kcd: una conexión, una línea de ida y otra de vuelta."""

    def __init__(self, padre, cmd, datos=None, al_acabar=None, plazo=30000):
        super().__init__(padre)
        self._linea = json.dumps({"cmd": cmd, **({"payload": datos} if datos is not None else {})}).encode() + b"\n"
        self._fn = al_acabar
        self._buf = bytearray()
        self._hecha = False
        self._s = QLocalSocket(self)
        self._s.connected.connect(lambda: self._s.write(self._linea))
        self._s.readyRead.connect(self._leer)
        self._s.errorOccurred.connect(lambda *_: self._fin(False, "El servicio del móvil no responde."))
        self._s.disconnected.connect(lambda: self._fin(False, "El servicio del móvil no responde."))
        QTimer.singleShot(plazo, self, lambda: self._fin(False, "El móvil no ha contestado a tiempo."))
        self._s.connectToServer(SOCKET)

    def _leer(self):
        self._buf.extend(bytes(self._s.readAll()))
        if b"\n" not in self._buf:
            return
        try:
            r = json.loads(bytes(self._buf).split(b"\n", 1)[0])
        except ValueError:
            r = {}
        self._fin(bool(r.get("ok")), r.get("data") if r.get("ok") else r.get("error") or "Error desconocido.")

    def _fin(self, ok, datos):
        if self._hecha:
            return
        self._hecha = True
        fn, self._fn = self._fn, None
        self._s.abort()
        self.deleteLater()
        if fn:
            fn(ok, datos)


class Escucha(QObject):
    """Conexión permanente con kcd que entrega sus eventos y se rehace sola si se corta."""
    evento = Signal(str, str, object)       # tipo, dispositivo, datos
    conectada = Signal(bool)

    def __init__(self, padre, tipos):
        super().__init__(padre)
        self._tipos = tipos
        self._buf = bytearray()
        self._espera = 1000
        self._activa = False
        self._s = QLocalSocket(self)
        self._s.connected.connect(self._pedir)
        self._s.readyRead.connect(self._leer)
        self._s.disconnected.connect(self._cortada)
        self._s.errorOccurred.connect(lambda *_: self._cortada())
        self._reintento = QTimer(self)
        self._reintento.setSingleShot(True)
        self._reintento.timeout.connect(self._conectar)

    def iniciar(self):
        self._activa = True
        self._conectar()

    def parar(self):
        self._activa = False
        self._reintento.stop()
        self._s.abort()

    def _conectar(self):
        if self._activa and self._s.state() == QLocalSocket.LocalSocketState.UnconnectedState:
            self._buf.clear()
            self._s.connectToServer(SOCKET)

    def _pedir(self):
        self._espera = 1000
        self._s.write(json.dumps({"cmd": "watch", "payload": {"events": self._tipos}}).encode() + b"\n")

    def _cortada(self):
        if self._activa and not self._reintento.isActive():
            self.conectada.emit(False)
            self._reintento.start(self._espera)
            self._espera = min(self._espera * 2, 30000)

    def _leer(self):
        self._buf.extend(bytes(self._s.readAll()))
        while b"\n" in self._buf:
            linea, _, resto = bytes(self._buf).partition(b"\n")
            self._buf = bytearray(resto)
            try:
                e = json.loads(linea)
            except ValueError:
                continue
            if isinstance(e, dict) and "ok" in e:
                self.conectada.emit(bool(e["ok"]))      # ya está suscrito: lo que se pida ahora no se pierde
            elif isinstance(e, dict) and e.get("type"):
                self.evento.emit(e["type"], e.get("deviceId") or "", e.get("payload") or {})


class Movil(QObject):
    """Estado del móvil emparejado y órdenes para manejarlo."""
    cambiado = Signal()                     # algo del estado: repintar
    avisos_cambiados = Signal()
    sms = Signal(dict)
    contactos_cambiados = Signal()
    emparejar = Signal(str, str, str, bool)  # id, nombre, código, entrante
    emparejado = Signal(str, bool)          # id, aceptado
    progreso = Signal(str, int)             # archivo, %
    mensaje = Signal(str, bool)             # texto, es error

    TIPOS = ["device.added", "device.removed", "device.connected", "device.disconnected", "battery.update",
             "connectivity.update", "mpris.update", "notification", "notification.canceled", "pair.requested",
             "pair.accepted", "pair.rejected", "share.progress", "share.complete", "contacts.updated"]

    def __init__(self, padre=None):
        super().__init__(padre)
        self.dispositivos = {}
        self.avisos = {}                    # id → notificación, la más nueva al final
        self.contactos = {}                 # últimas 9 cifras → nombre
        self.servicio = False
        self._enviando = set()
        self._esc = Escucha(self, self.TIPOS)
        self._esc.evento.connect(self._evento)
        self._esc.conectada.connect(self._servicio)
        self._esc_sms = None

    def iniciar(self):
        self._esc.iniciar()

    # -------------------------------------------------- estado
    @property
    def dev(self):
        """El móvil emparejado (primero el conectado) o None."""
        p = [d for d in self.dispositivos.values() if d.get("state") == "PAIRED"]
        return next((d for d in p if d.get("connected")), p[0] if p else None)

    @property
    def conectado(self):
        return bool(self.dev and self.dev.get("connected"))

    def disponibles(self):
        """Teléfonos y tabletas de la red sin emparejar."""
        return [d for d in self.dispositivos.values()
                if d.get("state") != "PAIRED" and d.get("type") in ("phone", "tablet")]

    def buscar(self):
        """Se anuncia en la red para que aparezcan los móviles sin emparejar."""
        Peticion(self, "broadcast_start")

    def red(self):
        s = ((self.dev or {}).get("signal") or {}).get("signalStrengths") or {}
        return next((v.get("networkType") for v in s.values() if v.get("networkType")), "")

    def _servicio(self, si):
        self.servicio = si
        self.cambiado.emit()

    def _evento(self, tipo, did, d):
        propio = self.dev and did == self.dev.get("id")
        if tipo == "state.snapshot":
            self.dispositivos = {x["id"]: x for x in d.get("devices") or []}
            if self.dev:
                marcar_emparejado(True)
                self.cargar_contactos()
                if self.conectado:
                    self.pedir("contacts_sync")
            else:
                self.buscar()
        elif tipo == "device.added":
            self.dispositivos[d.get("id") or did] = d
        elif tipo == "device.removed":
            self.dispositivos.pop(did, None)
        elif tipo in ("device.connected", "device.disconnected"):
            x = self.dispositivos.setdefault(did, {"id": did, "state": "UNPAIRED", **d})
            x["connected"] = tipo == "device.connected"
            if tipo == "device.disconnected" and propio:
                self.avisos.clear()
                self.avisos_cambiados.emit()
        elif tipo == "battery.update":
            self.dispositivos.get(did, {})["battery"] = d
        elif tipo == "connectivity.update":
            self.dispositivos.get(did, {})["signal"] = d
        elif tipo == "mpris.update":
            self.dispositivos.get(did, {})["media"] = d
        elif tipo == "pair.requested":
            x = self.dispositivos.setdefault(did, {"id": did, "name": d.get("name"), "type": d.get("type"),
                                                   "connected": True, "state": "UNPAIRED"})
            self.emparejar.emit(did, d.get("name") or x.get("name") or "Móvil", d.get("verificationKey") or "",
                                d.get("direction") != "outgoing")
        elif tipo in ("pair.accepted", "pair.rejected"):
            si = tipo == "pair.accepted"
            if did in self.dispositivos:
                self.dispositivos[did]["state"] = "PAIRED" if si else "UNPAIRED"
            marcar_emparejado(self.dev is not None)
            if si:
                self.pedir("contacts_sync")
            self.emparejado.emit(did, si)
        elif tipo == "notification":
            if propio and d.get("id"):
                self.avisos.pop(d["id"], None)
                self.avisos[d["id"]] = d
                while len(self.avisos) > 40:
                    self.avisos.pop(next(iter(self.avisos)))
                self.avisos_cambiados.emit()
            return
        elif tipo == "notification.canceled":
            if propio and self.avisos.pop(d.get("id"), None):
                self.avisos_cambiados.emit()
            return
        elif tipo == "share.progress":
            total = d.get("total") or 0
            if total:
                self.progreso.emit(d.get("file") or "", int(100 * (d.get("current") or 0) / total))
            return
        elif tipo == "share.complete":
            f = os.path.basename(d.get("file") or "archivo")
            verbo = "enviado" if f in self._enviando else "recibido"
            self._enviando.discard(f)
            self.progreso.emit(f, 100)
            if d.get("success"):
                self.mensaje.emit(f"«{f}» {verbo}.", False)
            else:
                self.mensaje.emit(f"«{f}» no se ha podido pasar.", True)
            return
        elif tipo == "contacts.updated":
            if d.get("phase") == "vcards" or not d.get("pending"):
                self.cargar_contactos()
            return
        self.cambiado.emit()

    # -------------------------------------------------- órdenes
    def pedir(self, cmd, al_acabar=None, dispositivo=None, plazo=30000, **datos):
        did = dispositivo or (self.dev or {}).get("id")
        if not did:
            if al_acabar:
                al_acabar(False, "No hay ningún móvil emparejado.")
            return

        def fin(ok, r):
            if al_acabar:
                al_acabar(ok, r)
            elif not ok and cmd != "contacts_sync":
                self.mensaje.emit(str(r), True)
        Peticion(self, cmd, {"deviceId": did, **datos}, fin, plazo)

    def responder(self, aviso, texto):
        self.pedir("notify_reply", replyId=aviso["requestReplyId"], message=texto)
        self.descartar(aviso)

    def descartar(self, aviso):
        self.pedir("notify_dismiss", notificationId=aviso["id"])
        if self.avisos.pop(aviso["id"], None):
            self.avisos_cambiados.emit()

    def enviar_archivos(self, rutas):
        for r in rutas:
            if os.path.isdir(r):
                self.mensaje.emit(f"«{os.path.basename(r)}» es una carpeta: comprímela para enviarla.", True)
            elif os.path.isfile(r):
                self._enviando.add(os.path.basename(r))
                self.pedir("share", filePath=os.path.abspath(r))

    def seguir_sms(self):
        """Los SMS solo se piden al teléfono cuando se abre «Mensajes»."""
        if self._esc_sms is None:
            self._esc_sms = Escucha(self, ["sms.incoming"])
            self._esc_sms.evento.connect(
                lambda t, did, d: self.sms.emit(d) if t == "sms.incoming" and self.dev
                and did == self.dev.get("id") else None)
            self._esc_sms.conectada.connect(lambda si: self.pedir("sms_request_conversations") if si else None)
            self._esc_sms.iniciar()

    def cargar_contactos(self):
        def fin(ok, lista):
            if ok:
                self.contactos = {clave_numero(t): c.get("name") for c in lista or [] for t in c.get("phones") or []
                                  if c.get("name")}
                self.contactos_cambiados.emit()
        self.pedir("contacts_list", fin)

    def nombre_de(self, numero):
        return self.contactos.get(clave_numero(numero)) or numero or "Desconocido"


def clave_numero(n):
    """El mismo teléfono con o sin prefijo de país: se comparan las 9 últimas cifras."""
    cifras = re.sub(r"\D", "", str(n or ""))
    return cifras[-9:] if cifras else str(n or "")


# ------------------------------------------------------------------ tareas en segundo plano
class Tarea(QThread):
    """Ejecuta fn() fuera del hilo de la interfaz y entrega (resultado, error)."""
    lista = Signal(object, str)
    _vivas = set()

    def __init__(self, fn, al_acabar=None):
        super().__init__()
        self._fn = fn
        if al_acabar:
            self.lista.connect(al_acabar)
        Tarea._vivas.add(self)
        self.finished.connect(lambda: Tarea._vivas.discard(self))
        self.start()

    def run(self):
        try:
            self.lista.emit(self._fn(), "")
        except Exception as e:      # el motivo se enseña en la ventana
            self.lista.emit(None, str(e) or e.__class__.__name__)


# ------------------------------------------------------------------ adb
class ErrorMovil(Exception):
    pass


def adb(*args, serie=None, plazo=20):
    exe = shutil.which("adb")
    if not exe:
        raise ErrorMovil("Falta el paquete android-tools.")
    try:
        p = subprocess.run([exe, *(["-s", serie] if serie else []), *args], capture_output=True, text=True,
                           timeout=plazo)
    except subprocess.TimeoutExpired:
        raise ErrorMovil("El móvil no ha contestado a tiempo.") from None
    if p.returncode:
        raise ErrorMovil((p.stderr or p.stdout).strip() or "adb ha fallado.")
    return p.stdout


def elegir_adb(salida):
    """(estado, serie) a partir de «adb devices»: primero el cable, luego la red."""
    filas = [ln.split()[:2] for ln in salida.splitlines()[1:] if len(ln.split()) >= 2]
    listas = [s for s, e in filas if e == "device" and not s.startswith("emulator-")]
    if listas:
        return "listo", sorted(listas, key=por_red)[0]
    if any(e == "unauthorized" for _, e in filas):
        return "permiso", ""
    return "nada", ""


def por_red(serie):
    return ":" in serie or "._adb-tls-" in serie


def estado_adb():
    return elegir_adb(adb("devices"))


def _servicios_red(tipo):
    """Direcciones «IP:puerto» que anuncian los móviles por la red: «pairing» o «connect»."""
    try:
        salida = adb("mdns", "services")
    except ErrorMovil:
        return []
    r = []
    for ln in salida.splitlines():
        m = re.search(r"(\S+:\d+)\s*$", ln)
        if f"_adb-tls-{tipo}." in ln and m:
            r.append(m.group(1))
    return r


def esperar_adb(segundos=6):
    """Un móvil vinculado por la Wi-Fi tarda unos segundos en aparecer al arrancar adb."""
    fin, probadas = time.monotonic() + segundos, set()
    while True:
        estado, serie = estado_adb()
        if estado != "nada" or time.monotonic() > fin:
            return estado, serie
        for d in _servicios_red("connect"):
            if d not in probadas:
                probadas.add(d)
                try:
                    adb("connect", d, plazo=8)
                except ErrorMovil:
                    pass
        time.sleep(0.7)


def serie_lista(cable=False):
    estado, serie = estado_adb() if cable else esperar_adb()
    if estado == "permiso":
        raise ErrorMovil("Acepta en el móvil el aviso «¿Permitir depuración USB?».")
    if cable and (estado != "listo" or por_red(serie)):
        raise ErrorMovil("Para esto hace falta conectar el móvil con el cable y activar la depuración USB.")
    if estado != "listo":
        raise ErrorMovil("No se encuentra el móvil. Comprueba que tiene activada la «Depuración inalámbrica» y que "
                         "está en la misma red Wi-Fi.")
    return serie


class FaltaDireccion(ErrorMovil):
    """La red no deja encontrar el móvil solo: hay que escribir la dirección que enseña."""


def vincular(codigo, direccion=""):
    """Vincula el móvil por la Wi-Fi (Android 11 o posterior) con el código de seis cifras que enseña."""
    codigo, direccion = re.sub(r"\D", "", codigo), direccion.strip()
    if len(codigo) != 6:
        raise ErrorMovil("El código tiene seis cifras.")
    if direccion and not re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}:\d{1,5}", direccion):
        raise ErrorMovil("La dirección es como 192.168.1.20:37123, tal como sale en el móvil.")
    destinos = [direccion] if direccion else []
    fin = time.monotonic() + 8
    while not destinos and time.monotonic() < fin:
        destinos = _servicios_red("pairing")
        if not destinos:
            time.sleep(0.7)
    if not destinos:
        raise FaltaDireccion("No se encuentra el móvil en la red. Escribe también la dirección que sale junto al código.")
    for d in destinos:
        try:
            if "successfully paired" in adb("pair", d, codigo, plazo=25).lower():
                break
        except ErrorMovil:
            continue
    else:
        raise ErrorMovil("El móvil no ha aceptado el código. Pide uno nuevo en su pantalla y escríbelo.")
    if esperar_adb(12)[0] != "listo":
        raise ErrorMovil("Vinculado, pero el móvil no se conecta. Apaga y enciende la «Depuración inalámbrica».")


def permitir_codigos():
    """Android 15 y posteriores ocultan los códigos de verificación a KDE Connect salvo permiso."""
    adb("shell", "cmd", "appops", "set", "--user", "0", KDECONNECT, "RECEIVE_SENSITIVE_NOTIFICATIONS", "allow",
        serie=serie_lista())


def funciones_usb(serie):
    """Para qué está usando el móvil el cable ahora mismo («mtp», «uvc», «rndis»…)."""
    return adb("shell", "svc usb getFunctions 2>&1", serie=serie).strip().lower()


def funcion_usb(nombre):
    """Cambia para qué sirve el cable: uvc (cámara web), rndis (internet) o mtp (archivos)."""
    serie = serie_lista(cable=True)
    try:
        adb("shell", "svc usb setFunctions " + nombre + " 2>&1", serie=serie)
    except ErrorMovil:
        pass                        # al cambiar, el cable se desconecta un momento y adb se queja
    for _ in range(8):
        time.sleep(1)
        try:
            ahora = funciones_usb(serie)
        except ErrorMovil:
            continue
        if nombre in ahora or (nombre == "rndis" and "ncm" in ahora):
            return serie
    raise ErrorMovil("Este móvil no lo permite desde el PC.")


def cerrar_adb():
    """adb deja un servidor en memoria: se apaga cuando ya no queda ninguna ventana del móvil."""
    if shutil.which("adb") and not ventanas_abiertas() and _hay_servidor_adb():
        subprocess.Popen(["adb", "kill-server"], start_new_session=True, **NULO)


def _procesos():
    for f in glob.glob("/proc/[0-9]*/cmdline"):
        try:
            if os.stat(f).st_uid != os.getuid():
                continue
            with open(f, "rb") as fh:
                a = fh.read().decode("utf-8", "replace").split("\0")
        except OSError:
            continue
        if a and a[0]:
            yield int(f.split("/")[2]), a


def _hay_servidor_adb():
    return any(os.path.basename(a[0]) == "adb" and "fork-server" in a for _, a in _procesos())


def ventanas_abiertas():
    """{identificador: pid} de las ventanas de scrcpy abiertas desde aquí."""
    r = {}
    for pid, a in _procesos():
        if os.path.basename(a[0]) == "scrcpy":
            for x in a:
                if x.startswith("--vd-name=titan-"):
                    r[x[len("--vd-name="):]] = pid
    return r


# ------------------------------------------------------------------ scrcpy
def _codec():
    """H.264 si el sistema sabe leerlo; si no, VP8, que es libre pero va con más retraso."""
    try:
        import ctypes
        import ctypes.util
        ruta = ctypes.util.find_library("avcodec")
        lib = ctypes.CDLL(ruta) if ruta else None
        if lib:
            lib.avcodec_find_decoder.restype = ctypes.c_void_p
            if not lib.avcodec_find_decoder(27):     # AV_CODEC_ID_H264
                return ["--video-codec=vp8", "--max-fps=30", "--max-size=1280"]
    except (OSError, AttributeError):
        pass
    return []


def identificador(paquete=""):
    return "titan-movil-" + (paquete or "pantalla")


def orden_scrcpy(serie, titulo, paquete="", codec=()):
    o = ["scrcpy", "-s", serie, f"--window-title={titulo}", f"--vd-name={identificador(paquete)}",
         "--prefer-text", *codec]
    if paquete:
        o += ["--new-display=480x900/200", "--flex-display", "--display-ime-policy=local",
              "--no-vd-system-decorations", f"--start-app={paquete}"]
    return o


def abrir_ventana(titulo, paquete=""):
    """Abre la pantalla del móvil o una de sus apps. Devuelve el identificador si ya estaba abierta."""
    if not shutil.which("scrcpy"):
        raise ErrorMovil("Falta el paquete scrcpy.")
    ident = identificador(paquete)
    if ident in ventanas_abiertas():
        return ident
    orden = orden_scrcpy(serie_lista(), titulo, paquete, _codec())
    registro = os.path.join(CACHE, "movil-pantalla.log")
    os.makedirs(CACHE, exist_ok=True)
    with open(registro, "w", encoding="utf-8") as fh:
        p = subprocess.Popen(orden, stdout=fh, stderr=subprocess.STDOUT, start_new_session=True,
                             env=dict(os.environ, SDL_APP_ID=ident, SDL_VIDEO_DRIVER="wayland,x11"))
    for _ in range(12):             # los fallos de scrcpy llegan en los primeros segundos
        time.sleep(0.25)
        if p.poll() is not None:
            with open(registro, encoding="utf-8", errors="replace") as fh:
                errores = [ln.split("ERROR:", 1)[1].strip() for ln in fh if "ERROR:" in ln]
            raise ErrorMovil(errores[0] if errores else "La ventana se ha cerrado sola.")
    return ""


def leer_apps(salida):
    """[(nombre, paquete, del_sistema)] de «scrcpy --list-apps» (los nombres largos ocupan dos líneas)."""
    apps, pendiente = [], None
    for ln in salida.splitlines():
        m = re.match(r"^ ([*-]) (.+?)\s{1,}([A-Za-z][\w]*(?:\.[\w]+)+)\s*$", ln)
        if m:
            apps.append((m.group(2).strip(), m.group(3), m.group(1) == "*"))
            pendiente = None
            continue
        m = re.match(r"^ ([*-]) (.+)$", ln)
        if m:
            pendiente = (m.group(2).strip(), m.group(1) == "*")
            continue
        m = re.match(r"^\s+([A-Za-z][\w]*(?:\.[\w]+)+)\s*$", ln)
        if m and pendiente:
            apps.append((pendiente[0], m.group(1), pendiente[1]))
            pendiente = None
    return apps


def pedir_apps():
    if not shutil.which("scrcpy"):
        raise ErrorMovil("Falta el paquete scrcpy.")
    try:
        p = subprocess.run(["scrcpy", "-s", serie_lista(), "--list-apps"], capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        raise ErrorMovil("El móvil no ha contestado a tiempo.") from None
    # Del sistema solo las que se usan como cualquier otra (Maps, Fotos, Gmail…)
    apps = sorted({(n, k) for n, k, sis in leer_apps(p.stdout) if not sis or k in ICONOS},
                  key=lambda a: a[0].casefold())
    if not apps:
        raise ErrorMovil("El móvil no ha dado su lista de aplicaciones.")
    _escribir(APPS_JSON, json.dumps(apps, ensure_ascii=False))
    return apps


def apps_guardadas():
    try:
        with open(APPS_JSON, encoding="utf-8") as fh:
            return [tuple(a) for a in json.load(fh)]
    except (OSError, ValueError):
        return []


# ------------------------------------------------------------------ cámara e internet
def camara_virtual():
    """Dispositivo de v4l2loopback si está instalado; con él la cámara funciona también sin cable."""
    for f in sorted(glob.glob("/sys/devices/virtual/video4linux/video*")):
        return "/dev/" + os.path.basename(f)
    return ""


def _pid_camara():
    return next((pid for pid, a in _procesos()
                 if os.path.basename(a[0]) == "scrcpy" and "--video-source=camera" in a), 0)


def camara_encendida():
    if _pid_camara():
        return True
    try:
        estado, serie = estado_adb()
        return estado == "listo" and not por_red(serie) and "uvc" in funciones_usb(serie)
    except ErrorMovil:
        return False


def camara(encender):
    """Usa el móvil como cámara web y devuelve lo que hay que contar a la persona."""
    pid = _pid_camara()
    if not encender:
        if pid:
            os.kill(pid, 15)
        else:
            funcion_usb("mtp")
        return "Cámara apagada."
    virtual = camara_virtual()
    if virtual and shutil.which("scrcpy"):
        p = subprocess.Popen(["scrcpy", "-s", serie_lista(), "--video-source=camera", "--camera-facing=back",
                              "--camera-size=1280x720", "--no-audio", "--no-window", f"--v4l2-sink={virtual}",
                              *_codec()[:1]], start_new_session=True, **NULO)
        time.sleep(3)
        if p.poll() is not None:
            raise ErrorMovil("El móvil no deja usar la cámara desde el PC.")
        return "Cámara encendida. Elígela en la videollamada."
    serie = serie_lista(cable=True)
    version = adb("shell", "getprop", "ro.build.version.sdk", serie=serie).strip()
    if version.isdigit() and int(version) < 34:
        raise ErrorMovil("Para usarlo como cámara hace falta Android 14 o posterior.")
    funcion_usb("uvc")
    return "Cámara encendida. Elige «Android Webcam» en la videollamada."


def internet(encender):
    """Android 14 y posteriores no suelen dejar encenderlo desde el PC: entonces se abre en el
    teléfono la pantalla donde está el interruptor."""
    if not encender:
        funcion_usb("mtp")
        return "El móvil ya no comparte su conexión."
    try:
        funcion_usb("rndis")
        return "El PC usa ahora la conexión del móvil."
    except ErrorMovil:
        adb("shell", "am", "start", "-a", "android.settings.TETHER_SETTINGS", serie=serie_lista(cable=True))
        return "Activa «Compartir por USB» en la pantalla que se ha abierto en el móvil."


def internet_encendido():
    try:
        estado, serie = estado_adb()
        f = funciones_usb(serie) if estado == "listo" and not por_red(serie) else ""
        return "rndis" in f or "ncm" in f
    except ErrorMovil:
        return False


# ------------------------------------------------------------------ llamadas
def llamada(orden, *args):
    exe = shutil.which("titan-movil-llamada") or os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                              "titan-movil-llamada")
    p = subprocess.run([exe, orden, *args], capture_output=True, text=True, timeout=30)
    r = json.loads(p.stdout or "{}")
    if orden != "estado" and not r.get("ok"):
        raise ErrorMovil(r.get("error") or "No se ha podido hacer.")
    return r
