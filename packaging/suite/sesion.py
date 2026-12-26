"""Una sola ventana por app y cambio de claro/oscuro en vivo, como las demás apps del escritorio.

    app = QApplication(sys.argv)
    if not sesion.unica("radio", sys.argv[1:]):
        return                                  # ya estaba abierta: se le han pasado los argumentos
    ventana = Ventana()
    sesion.lista(ventana, al_recibir)           # al_recibir(argumentos), opcional
    sesion.seguir_tema(lambda: colores, ventana.aplicar_tema)
"""
import functools
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from collections import OrderedDict

from PySide6.QtCore import QFileSystemWatcher, QTimer
from PySide6.QtGui import QAction, QIcon, QPixmap, QPixmapCache
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QAbstractButton, QApplication, QLabel

try:
    import tema_suite
except ImportError:             # ConnorAi lleva su propia paleta
    tema_suite = None

ARCHIVO_TEMA = os.path.expanduser("~/.config/qt-shell/theme.json")
_estado = {"id": "", "ventana": None, "al_recibir": None, "pendientes": [], "servidor": None}


# ------------------------------------------------------------------ una sola ventana
def _absolutos(args):
    return [os.path.abspath(a) if a and not a.startswith("-") and os.path.exists(a) else a for a in args]


def unica(app_id, args=()):
    """True si esta es la primera copia. Si ya hay otra, le pasa los argumentos y devuelve False."""
    # Una por sesión gráfica. Corto: la ruta de un socket no puede pasar de 108 letras
    pantalla = os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY") or "0"
    nombre = f"suite-{app_id}-{os.getuid()}-{hashlib.md5(pantalla.encode()).hexdigest()[:6]}"
    _estado["id"] = app_id
    servidor = QLocalServer(QApplication.instance())
    # Primero escuchar: si se abre dos veces a la vez, solo una lo consigue. Sin setSocketOptions: con
    # permisos propios, Qt sustituye el socket de la otra copia en vez de fallar
    if not servidor.listen(nombre):
        s = QLocalSocket()
        s.connectToServer(nombre)
        if s.waitForConnected(700):
            s.write(json.dumps(_absolutos(list(args))).encode("utf-8") + b"\n")
            s.waitForBytesWritten(1000)
            s.disconnectFromServer()
            if s.state() != QLocalSocket.LocalSocketState.UnconnectedState:
                s.waitForDisconnected(500)
            return False
        QLocalServer.removeServer(nombre)       # resto de una copia que se cerró mal
        servidor.listen(nombre)
    servidor.newConnection.connect(_conexion)
    _estado["servidor"] = servidor
    return True


def _conexion():
    c = _estado["servidor"].nextPendingConnection()
    if c is None:
        return
    datos = bytearray()

    def leer():
        datos.extend(bytes(c.readAll()))
        if not datos.endswith(b"\n"):
            return
        try:
            args = json.loads(bytes(datos).decode("utf-8"))
        except ValueError:
            args = []
        datos.clear()
        if _estado["ventana"] is None:
            _estado["pendientes"].append(args)
        else:
            _recibir(args)
    c.readyRead.connect(leer)
    c.disconnected.connect(c.deleteLater)
    if c.bytesAvailable():
        leer()


def _recibir(args):
    if args and _estado["al_recibir"]:
        try:
            _estado["al_recibir"](args)
        except Exception as e:  # noqa: BLE001 - un argumento malo no debe cerrar la app abierta
            print(f"sesion: {e}", file=sys.stderr)
    mostrar()


def mostrar():
    """Trae la ventana al frente. En Wayland lo tiene que hacer el escritorio."""
    v = _estado["ventana"]
    if v.isMinimized():
        v.showNormal()
    v.show()
    v.raise_()
    v.activateWindow()
    exe = shutil.which("qt-shell-labwc")
    if exe:
        try:
            subprocess.Popen([exe, "msg", "activar", _estado["id"]], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        except OSError:
            pass


def lista(ventana, al_recibir=None):
    _estado["ventana"], _estado["al_recibir"] = ventana, al_recibir
    pendientes, _estado["pendientes"] = _estado["pendientes"], []
    for args in pendientes:
        _recibir(args)


# ------------------------------------------------------------------ claro/oscuro y acento en vivo
_ORDEN_TEXTO = ("texto", "text", "suave", "sub", "acento", "accent", "dim", "sobre_acento", "texto_acento", "onaccent")
_ORDEN_FONDO = ("tarjeta", "card", "fondo", "bg", "borde", "line", "hover", "acento", "accent")
_iconos = OrderedDict()     # cacheKey -> (función, argumentos) para volver a dibujarlos


def recordar(fn):
    """Decorador de las funciones que dibujan iconos con un color del tema."""
    @functools.wraps(fn)
    def envuelta(*a, **k):
        r = fn(*a, **k)
        if isinstance(r, (QIcon, QPixmap)) and not r.isNull():
            _iconos[r.cacheKey()] = (envuelta, a, k)
            while len(_iconos) > 4000:
                _iconos.popitem(last=False)
        return r
    return envuelta


def _mapa(viejo, nuevo, orden):
    m = {}
    for clave in list(orden) + [c for c in viejo if c not in orden]:
        a, b = viejo.get(clave), nuevo.get(clave)
        if isinstance(a, str) and a.startswith("#") and isinstance(b, str):
            m.setdefault(a.lower(), b)
    return m


def _recolorear(viejo, nuevo):
    texto, fondo = _mapa(viejo, nuevo, _ORDEN_TEXTO), _mapa(viejo, nuevo, _ORDEN_FONDO)

    def hoja(s):
        def uno(m):
            propiedad = re.search(r"([\w-]+)\s*:[^:;{}]*$", s[:m.start()])
            mapa = texto if propiedad and propiedad.group(1) == "color" else fondo
            return mapa.get(m.group(0).lower(), m.group(0))
        return re.sub(r"#[0-9a-fA-F]{6}\b", uno, s)

    def otro(imagen):
        dato = _iconos.get(imagen.cacheKey()) if not imagen.isNull() else None
        if not dato:
            return None
        fn, a, k = dato
        cambia = lambda v: texto.get(v.lower(), v) if isinstance(v, str) and v.startswith("#") else v  # noqa: E731
        a2, k2 = tuple(cambia(v) for v in a), {c: cambia(v) for c, v in k.items()}
        return fn(*a2, **k2)     # sin color explícito, la función toma el del tema nuevo

    for w in QApplication.allWidgets():
        try:
            s = w.styleSheet()
            if "#" in s:
                n = hoja(s)
                if n != s:
                    w.setStyleSheet(n)
            if isinstance(w, QAbstractButton):
                i = otro(w.icon())
                if i is not None:
                    w.setIcon(i)
            elif isinstance(w, QLabel):
                p = w.pixmap()
                i = otro(p) if p is not None else None
                if isinstance(i, QPixmap):
                    w.setPixmap(i)
            for a in set(w.actions()) | set(w.findChildren(QAction)):
                i = otro(a.icon())
                if i is not None:
                    a.setIcon(i)
            w.update()
        except RuntimeError:     # Qt lo destruyó mientras se recorría la lista
            pass


def _clave():
    try:
        with open(ARCHIVO_TEMA, encoding="utf-8") as f:
            d = json.load(f)
        return str(d.get("mode")), str(d.get("accent"))
    except (OSError, ValueError):
        return None


def seguir_tema(paleta, aplicar):
    """paleta() devuelve los colores en uso; aplicar() los recalcula y pone la hoja de estilo."""
    app = QApplication.instance()
    estado = {"clave": _clave(), "colores": dict(paleta())}
    archivo, carpeta = ARCHIVO_TEMA, os.path.dirname(ARCHIVO_TEMA)
    vigia = QFileSystemWatcher(app)

    def vigilar():
        for ruta in (carpeta, archivo):      # el archivo se reemplaza al guardar: hay que volver a añadirlo
            if os.path.exists(ruta) and ruta not in vigia.files() + vigia.directories():
                vigia.addPath(ruta)

    def comprobar():
        vigilar()
        clave = _clave()
        if clave is None or clave == estado["clave"]:
            return
        estado["clave"] = clave
        viejo = estado["colores"]
        QPixmapCache.clear()
        try:
            aplicar()
        except Exception as e:  # noqa: BLE001
            print(f"cambio de tema: {e}", file=sys.stderr)
        if tema_suite:
            tema_suite.aplicar_estilo_dialogos(app)
        estado["colores"] = dict(paleta())
        if estado["colores"] != viejo:
            _recolorear(viejo, estado["colores"])

    espera = QTimer(app)
    espera.setSingleShot(True)
    espera.setInterval(200)
    espera.timeout.connect(comprobar)
    vigia.directoryChanged.connect(lambda *_: espera.start())
    vigia.fileChanged.connect(lambda *_: espera.start())
    vigilar()
    app._sesion_tema = (vigia, espera)
