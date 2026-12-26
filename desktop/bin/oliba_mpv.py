"""Motor de vídeo de «Vídeos»: libmpv dentro de una ventana Qt, sin dependencias de Python extra.

- Mpv: envoltorio mínimo de libmpv con ctypes. Las órdenes son asíncronas y el estado llega por
  avisos; así la ventana nunca espera al motor (con vo=libmpv, esperar puede bloquear los dos).
- Lienzo: QOpenGLWidget donde pinta mpv. En Wayland le pasa la conexión de Qt, que es lo que
  necesita la aceleración por hardware (VA-API) para no copiar cada fotograma.
- SinReposo: evita que la pantalla se apague o se bloquee mientras se reproduce."""
import ctypes as C
import ctypes.util
import glob
import json
import locale
import sys

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QGuiApplication, QOpenGLContext
from PySide6.QtOpenGLWidgets import QOpenGLWidget

# ------------------------------------------------------------------ libmpv

TEXTO, LOGICO, REAL = 1, 3, 5             # mpv_format
EV_APAGAR, EV_FIN, EV_CARGADO, EV_PROPIEDAD = 1, 7, 8, 22   # mpv_event_id
FIN_ERROR = 4                             # mpv_end_file_reason

FN_AVISO = C.CFUNCTYPE(None, C.c_void_p)
FN_PROC = C.CFUNCTYPE(C.c_void_p, C.c_void_p, C.c_char_p)


class Evento(C.Structure):
    _fields_ = [("id", C.c_int), ("error", C.c_int), ("dato", C.c_uint64), ("datos", C.c_void_p)]


class Propiedad(C.Structure):
    _fields_ = [("nombre", C.c_char_p), ("formato", C.c_int), ("datos", C.c_void_p)]


class FinArchivo(C.Structure):
    _fields_ = [("motivo", C.c_int), ("error", C.c_int)]


class Parametro(C.Structure):
    _fields_ = [("tipo", C.c_int), ("datos", C.c_void_p)]


class InicioGL(C.Structure):
    _fields_ = [("proc", FN_PROC), ("ctx", C.c_void_p)]


class Destino(C.Structure):
    _fields_ = [("fbo", C.c_int), ("ancho", C.c_int), ("alto", C.c_int), ("formato", C.c_int)]


def _libmpv():
    lib = C.CDLL(ctypes.util.find_library("mpv") or "libmpv.so.2")
    p, s, i = C.c_void_p, C.c_char_p, C.c_int
    for nombre, res, args in (
            ("mpv_create", p, []), ("mpv_initialize", i, [p]), ("mpv_terminate_destroy", None, [p]),
            ("mpv_set_option_string", i, [p, s, s]), ("mpv_error_string", s, [i]),
            ("mpv_command_async", i, [p, C.c_uint64, C.POINTER(s)]),
            ("mpv_observe_property", i, [p, C.c_uint64, s, i]),
            ("mpv_wait_event", C.POINTER(Evento), [p, C.c_double]),
            ("mpv_set_wakeup_callback", None, [p, FN_AVISO, p]),
            ("mpv_render_context_create", i, [C.POINTER(p), p, C.POINTER(Parametro)]),
            ("mpv_render_context_set_update_callback", None, [p, FN_AVISO, p]),
            ("mpv_render_context_update", C.c_uint64, [p]),
            ("mpv_render_context_render", i, [p, C.POINTER(Parametro)]),
            ("mpv_render_context_report_swap", None, [p]),
            ("mpv_render_context_free", None, [p])):
        f = getattr(lib, nombre)
        f.restype, f.argtypes = res, args
    return lib


def pantalla_wayland():
    """Puntero wl_display de la conexión que ya tiene abierta Qt."""
    return int(QGuiApplication.instance().nativeInterface().display())


class Mpv(QObject):
    propiedad = Signal(str, object)
    cargado = Signal()
    fallo = Signal(str)
    _despertar = Signal()

    OPCIONES = {
        "vo": "libmpv", "config": "no", "terminal": "no", "osc": "no", "load-scripts": "no",
        "ytdl": "no", "input-default-bindings": "no", "input-vo-keyboard": "no",
        "idle": "yes", "keep-open": "yes", "osd-level": "0",
        "hwdec": "auto-safe",             # tarjeta gráfica si puede; si no, procesador
        "profile": "fast",                # escalado sencillo: menos gráfica y menos batería
        "demuxer-max-bytes": "32MiB", "demuxer-max-back-bytes": "8MiB",   # de serie: 150 + 50
        "sub-auto": "fuzzy", "slang": "es,spa", "sub-font": "Adwaita Sans",
        "audio-client-name": "Vídeos",
    }
    # propiedad de mpv: formato en que la queremos
    VIGILADAS = {
        "time-pos": REAL, "duration": REAL, "pause": LOGICO, "eof-reached": LOGICO,
        "volume": REAL, "mute": LOGICO, "speed": REAL, "seeking": LOGICO,
        "sub-delay": REAL, "paused-for-cache": LOGICO,
        "track-list": TEXTO, "chapter-list": TEXTO, "path": TEXTO, "media-title": TEXTO,
        "hwdec-current": TEXTO, "video-params": TEXTO,
    }
    JSON = {"track-list", "chapter-list", "video-params"}

    def __init__(self, parent=None, **opciones):
        super().__init__(parent)
        locale.setlocale(locale.LC_NUMERIC, "C")   # libmpv se niega a arrancar con coma decimal
        self.lib = _libmpv()
        self.h = self.lib.mpv_create()
        if not self.h:
            raise RuntimeError("libmpv no arranca")
        for k, v in {**self.OPCIONES, **opciones}.items():
            if self.lib.mpv_set_option_string(self.h, k.encode(), v.encode()) < 0:
                print(f"vídeos: mpv no admite {k}={v}", file=sys.stderr)
        r = self.lib.mpv_initialize(self.h)
        if r < 0:
            raise RuntimeError(self.error(r))
        for k, f in self.VIGILADAS.items():
            self.lib.mpv_observe_property(self.h, 0, k.encode(), f)
        self._despertar.connect(self._eventos)
        # mpv avisa desde otro hilo: la señal lo trae al de la ventana
        self._cb = FN_AVISO(lambda _: self._despertar.emit())
        self.lib.mpv_set_wakeup_callback(self.h, self._cb, None)
        self._despertar.emit()

    def error(self, n):
        return self.lib.mpv_error_string(n).decode()

    def orden(self, *partes):
        if self.h:
            v = [str(x).encode("utf-8", "surrogateescape") for x in partes]
            self.lib.mpv_command_async(self.h, 0, (C.c_char_p * (len(v) + 1))(*v, None))

    def poner(self, propiedad, valor):
        if isinstance(valor, bool):
            valor = "yes" if valor else "no"
        self.orden("set", propiedad, valor)

    def _valor(self, p):
        if not p.datos:
            return None
        if p.formato == REAL:
            return C.cast(p.datos, C.POINTER(C.c_double))[0]
        if p.formato == LOGICO:
            return bool(C.cast(p.datos, C.POINTER(C.c_int))[0])
        if p.formato == TEXTO:
            t = C.cast(p.datos, C.POINTER(C.c_char_p))[0].decode("utf-8", "surrogateescape")
            if p.nombre.decode() in self.JSON:
                try:
                    return json.loads(t)
                except ValueError:
                    return None
            return t
        return None

    def _eventos(self):
        while self.h:
            ev = self.lib.mpv_wait_event(self.h, 0).contents
            if ev.id == 0:
                return
            if ev.id == EV_PROPIEDAD:
                p = C.cast(ev.datos, C.POINTER(Propiedad)).contents
                self.propiedad.emit(p.nombre.decode(), self._valor(p))
            elif ev.id == EV_CARGADO:
                self.cargado.emit()
            elif ev.id == EV_FIN:
                f = C.cast(ev.datos, C.POINTER(FinArchivo)).contents
                if f.motivo == FIN_ERROR:
                    self.fallo.emit(self.error(f.error))

    def cerrar(self):
        """Después de Lienzo.soltar()."""
        if self.h:
            h, self.h = self.h, None
            self.lib.mpv_set_wakeup_callback(h, FN_AVISO(), None)
            self.lib.mpv_terminate_destroy(h)


class Lienzo(QOpenGLWidget):
    _repintar = Signal()

    def __init__(self, mpv, parent=None):
        super().__init__(parent)
        self.mpv, self.ctx = mpv, None
        self._repintar.connect(self._toca_pintar)
        self.frameSwapped.connect(self._mostrado)

    def initializeGL(self):
        self.soltar()
        gl = QOpenGLContext.currentContext()
        self._proc = FN_PROC(lambda _, n: int(gl.getProcAddress(n) or 0))
        self._ini = InicioGL(self._proc, None)
        api = C.create_string_buffer(b"opengl")
        par = [(1, C.cast(api, C.c_void_p)), (2, C.cast(C.pointer(self._ini), C.c_void_p))]
        # sin gráfica (máquinas virtuales) no hay nada que acelerar, y alguna libva se cae al probarlo
        if QGuiApplication.platformName().startswith("wayland") and glob.glob("/dev/dri/renderD*"):
            try:
                par.append((9, C.c_void_p(pantalla_wayland())))     # MPV_RENDER_PARAM_WL_DISPLAY
            except AttributeError:
                print("vídeos: este PySide6 no da la conexión Wayland; sin copia directa", file=sys.stderr)
        ctx = C.c_void_p()
        r = self.mpv.lib.mpv_render_context_create(C.byref(ctx), self.mpv.h, self._lista(par))
        if r < 0:
            print("vídeos: no se puede pintar:", self.mpv.error(r), file=sys.stderr)
            return
        self.ctx = ctx
        self._cb = FN_AVISO(lambda _: self._repintar.emit())
        self.mpv.lib.mpv_render_context_set_update_callback(ctx, self._cb, None)
        gl.aboutToBeDestroyed.connect(self.soltar)

    @staticmethod
    def _lista(par):
        return (Parametro * (len(par) + 1))(*[Parametro(t, d) for t, d in par], Parametro(0, None))

    def _toca_pintar(self):
        if self.ctx and self.mpv.lib.mpv_render_context_update(self.ctx) & 1:
            self.update()

    def _mostrado(self):
        if self.ctx:
            self.mpv.lib.mpv_render_context_report_swap(self.ctx)

    def paintGL(self):
        if not self.ctx:
            return
        e = self.devicePixelRatioF()
        dst = Destino(self.defaultFramebufferObject(), round(self.width() * e), round(self.height() * e), 0)
        si, no = C.c_int(1), C.c_int(0)
        ptr = lambda x: C.cast(C.pointer(x), C.c_void_p)  # noqa: E731
        # 3 = destino, 4 = del revés (así lo quiere Qt), 12 = no esperar a la hora del fotograma
        self.mpv.lib.mpv_render_context_render(self.ctx, self._lista([(3, ptr(dst)), (4, ptr(si)), (12, ptr(no))]))

    def soltar(self):
        """Libera lo que mpv tiene en la gráfica (siempre antes de Mpv.cerrar)."""
        if self.ctx:
            ctx, self.ctx = self.ctx, None
            self.makeCurrent()
            self.mpv.lib.mpv_render_context_free(ctx)
            self.doneCurrent()


# ------------------------------------------------------------------ pantalla siempre encendida
# Protocolo idle-inhibit de Wayland: es el que respeta swayidle, que bloquea la sesión a los 10
# minutos. Qt no lo ofrece, así que se habla con libwayland-client directamente.

class _Interfaz(C.Structure):
    pass


class _Mensaje(C.Structure):
    _fields_ = [("nombre", C.c_char_p), ("firma", C.c_char_p), ("tipos", C.POINTER(C.POINTER(_Interfaz)))]


_Interfaz._fields_ = [("nombre", C.c_char_p), ("version", C.c_int), ("n_metodos", C.c_int),
                      ("metodos", C.POINTER(_Mensaje)), ("n_eventos", C.c_int), ("eventos", C.POINTER(_Mensaje))]


class _Arg(C.Union):
    _fields_ = [("u", C.c_uint32), ("s", C.c_char_p), ("o", C.c_void_p), ("n", C.c_uint32)]


class SinReposo:
    GLOBAL = C.CFUNCTYPE(None, C.c_void_p, C.c_void_p, C.c_uint32, C.c_char_p, C.c_uint32)
    QUITA = C.CFUNCTYPE(None, C.c_void_p, C.c_void_p, C.c_uint32)

    def __init__(self):
        self.gestor = self.inhibidor = None
        try:
            if QGuiApplication.platformName().startswith("wayland"):
                self._preparar()
        except Exception as e:
            print(f"vídeos: la pantalla puede apagarse sola: {e}", file=sys.stderr)

    def _preparar(self):
        w = self.w = C.CDLL("libwayland-client.so.0")
        p = C.c_void_p
        for n, res, args in (("wl_display_create_queue", p, [p]), ("wl_proxy_create_wrapper", p, [p]),
                             ("wl_proxy_wrapper_destroy", None, [p]), ("wl_proxy_set_queue", None, [p, p]),
                             ("wl_display_roundtrip_queue", C.c_int, [p, p]), ("wl_display_flush", C.c_int, [p]),
                             ("wl_proxy_add_listener", C.c_int, [p, p, p]), ("wl_proxy_destroy", None, [p]),
                             ("wl_proxy_marshal_array", None, [p, C.c_uint32, C.POINTER(_Arg)]),
                             ("wl_proxy_marshal_array_constructor_versioned", p,
                              [p, C.c_uint32, C.POINTER(_Arg), C.POINTER(_Interfaz), C.c_uint32])):
            f = getattr(w, n)
            f.restype, f.argtypes = res, args
        nuevo = w.wl_proxy_marshal_array_constructor_versioned
        registro_i = _Interfaz.in_dll(w, "wl_registry_interface")
        superficie_i = _Interfaz.in_dll(w, "wl_surface_interface")
        self._m1 = (_Mensaje * 1)(_Mensaje(b"destroy", b"", None))
        self.inhibidor_i = _Interfaz(b"zwp_idle_inhibitor_v1", 1, 1, self._m1, 0, None)
        self._tipos = (C.POINTER(_Interfaz) * 2)(C.pointer(self.inhibidor_i), C.pointer(superficie_i))
        self._m2 = (_Mensaje * 2)(_Mensaje(b"destroy", b"", None), _Mensaje(b"create_inhibitor", b"no", self._tipos))
        self.gestor_i = _Interfaz(b"zwp_idle_inhibit_manager_v1", 1, 2, self._m2, 0, None)

        self.pantalla = pantalla_wayland()
        cola = w.wl_display_create_queue(self.pantalla)      # cola propia: no toca la de Qt
        copia = w.wl_proxy_create_wrapper(self.pantalla)
        w.wl_proxy_set_queue(copia, cola)
        registro = nuevo(copia, 1, (_Arg * 1)(), C.byref(registro_i), 1)
        w.wl_proxy_wrapper_destroy(copia)
        hallado = []
        self._fns = (self.GLOBAL(lambda _d, _r, n, i, _v: hallado.append(n)
                                 if i == b"zwp_idle_inhibit_manager_v1" else None),
                     self.QUITA(lambda *_: None))
        self._oyente = (p * 2)(*[C.cast(f, p) for f in self._fns])
        w.wl_proxy_add_listener(registro, self._oyente, None)
        w.wl_display_roundtrip_queue(self.pantalla, cola)
        if hallado:
            a = (_Arg * 4)()
            a[0].u, a[1].s, a[2].u = hallado[0], b"zwp_idle_inhibit_manager_v1", 1
            self.gestor = nuevo(registro, 0, a, C.byref(self.gestor_i), 1)

    def activar(self, ventana, si):
        """ventana: el QWindow que se ve; el aviso solo vale mientras esté en pantalla."""
        if not self.gestor:
            return
        if si and not self.inhibidor:
            superficie = int(ventana.winId()) if ventana else 0
            if superficie < 1 << 16:      # Qt viejo: winId es un contador, no la superficie
                return
            a = (_Arg * 2)()
            a[1].o = superficie
            self.inhibidor = self.w.wl_proxy_marshal_array_constructor_versioned(
                self.gestor, 1, a, C.byref(self.inhibidor_i), 1)
        elif not si and self.inhibidor:
            self.w.wl_proxy_marshal_array(self.inhibidor, 0, (_Arg * 1)())
            self.w.wl_proxy_destroy(self.inhibidor)
            self.inhibidor = None
        self.w.wl_display_flush(self.pantalla)
