"""La pantalla de una máquina dentro de una ventana Qt.

Usa SPICE (spice-glib, el mismo protocolo que Cajas) sin GTK: la imagen llega a la memoria de este
proceso y se pinta directamente. Con aceleración 3D llega como textura de la tarjeta gráfica y se
pinta con OpenGL, sin copiarla."""
import ctypes as C
import ctypes.util
import os

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QImage, QPainter, QPixmap
from PySide6.QtWidgets import QWidget

_S = None


def spice():
    global _S
    if _S is None:
        import gi
        gi.require_version("SpiceClientGLib", "2.0")
        from gi.repository import SpiceClientGLib
        _S = SpiceClientGLib
    return _S


def oir(objeto, aviso, fn):
    """Los canales y la sesión de SPICE tienen un connect() propio que tapa el de los avisos."""
    from gi.repository import GObject
    return GObject.Object.connect(objeto, aviso, fn)


# ------------------------------------------------------------------ teclado
# Wayland da el código de la tecla (evdev + 8); las máquinas esperan los del teclado de PC (juego 1).
# Hasta el 88 coinciden. 0x100 marca las teclas con prefijo E0.
TECLAS = {96: 0x11c, 97: 0x11d, 98: 0x135, 99: 0x137, 100: 0x138, 102: 0x147, 103: 0x148, 104: 0x149, 105: 0x14b,
          106: 0x14d, 107: 0x14f, 108: 0x150, 109: 0x151, 110: 0x152, 111: 0x153, 113: 0x120, 114: 0x12e, 115: 0x130,
          116: 0x15e, 117: 0x59, 119: 0x146, 121: 0x7e, 125: 0x15b, 126: 0x15c, 127: 0x15d, 140: 0x121, 142: 0x15f,
          155: 0x16c, 158: 0x16a, 159: 0x169, 163: 0x119, 164: 0x122, 165: 0x110, 166: 0x124, 172: 0x132, 173: 0x167,
          183: 0x5d, 184: 0x5e, 185: 0x5f, 217: 0x165, 226: 0x16d}
CTRL, ALT, SUPR, SUPER, TAB, F1 = 29, 56, 0x153, 0x15b, 15, 59
COMBINACIONES = (("Ctrl + Alt + Supr", (CTRL, ALT, SUPR)), ("Ctrl + Alt + Retroceso", (CTRL, ALT, 14)),
                 ("Alt + Tab", (ALT, TAB)), ("Alt + F4", (ALT, F1 + 3)), ("Tecla Super", (SUPER,)),
                 ("Impr Pant", (0x137,)), None,
                 *((f"Ctrl + Alt + F{n}", (CTRL, ALT, F1 + n - 1)) for n in (1, 2, 3, 7)))


def codigo(scan):
    k = scan - 8
    return k if 0 < k <= 88 else TECLAS.get(k, 0)


# ------------------------------------------------------------------ atajos del escritorio
# Mientras se usa una máquina, Super, Alt+Tab y demás deben llegarle a ella. Wayland lo permite con el
# protocolo keyboard-shortcuts-inhibit, que Qt no ofrece: se pide aquí con libwayland.

class _Mensaje(C.Structure):
    _fields_ = [("nombre", C.c_char_p), ("firma", C.c_char_p), ("tipos", C.POINTER(C.c_void_p))]


class _Interfaz(C.Structure):
    _fields_ = [("nombre", C.c_char_p), ("version", C.c_int), ("n_ordenes", C.c_int), ("ordenes", C.POINTER(_Mensaje)),
                ("n_avisos", C.c_int), ("avisos", C.POINTER(_Mensaje))]


class _Arg(C.Union):
    _fields_ = [("u", C.c_uint32), ("s", C.c_char_p), ("o", C.c_void_p)]


class Atajos:
    """Cede a la ventana los atajos del escritorio. Si el escritorio no lo admite, no hace nada."""
    _uno = None

    @classmethod
    def de_la_app(cls):
        if cls._uno is None:
            cls._uno = cls()
        return cls._uno

    def __init__(self):
        self.gestor = None
        try:
            self._preparar()
        except Exception:
            self.gestor = None

    def _preparar(self):
        nat = QGuiApplication.instance().nativeInterface()
        self.pantalla, self.asiento = nat.display(), nat.seat()
        w = self.w = C.CDLL(ctypes.util.find_library("wayland-client") or "libwayland-client.so.0")
        P = C.c_void_p
        w.wl_display_create_queue.restype = w.wl_proxy_create_wrapper.restype = P
        w.wl_proxy_marshal_array_flags.restype = P
        w.wl_proxy_marshal_array_flags.argtypes = [P, C.c_uint32, P, C.c_uint32, C.c_uint32, C.POINTER(_Arg)]
        for f, a in (("wl_display_create_queue", [P]), ("wl_proxy_create_wrapper", [P]), ("wl_proxy_wrapper_destroy", [P]),
                     ("wl_proxy_set_queue", [P, P]), ("wl_proxy_add_listener", [P, P, P]), ("wl_proxy_destroy", [P]),
                     ("wl_display_roundtrip_queue", [P, P]), ("wl_display_flush", [P]), ("wl_proxy_get_version", [P])):
            getattr(w, f).argtypes = a
        w.wl_proxy_get_version.restype = C.c_uint32
        reg = _Interfaz.in_dll(w, "wl_registry_interface")
        sup, asi = (C.addressof(_Interfaz.in_dll(w, n)) for n in ("wl_surface_interface", "wl_seat_interface"))
        nada = (C.c_void_p * 3)()
        self.i_inhibidor = _Interfaz(b"zwp_keyboard_shortcuts_inhibitor_v1", 1, 1, (_Mensaje * 1)(
            _Mensaje(b"destroy", b"", nada)), 2, (_Mensaje * 2)(
            _Mensaje(b"active", b"", nada), _Mensaje(b"inactive", b"", nada)))
        tipos = (C.c_void_p * 3)(C.addressof(self.i_inhibidor), sup, asi)
        self.i_gestor = _Interfaz(b"zwp_keyboard_shortcuts_inhibit_manager_v1", 1, 2, (_Mensaje * 2)(
            _Mensaje(b"destroy", b"", nada), _Mensaje(b"inhibit_shortcuts", b"noo", tipos)), 0, None)
        self._vivo = (nada, tipos)
        cola = w.wl_display_create_queue(self.pantalla)
        env = w.wl_proxy_create_wrapper(self.pantalla)
        w.wl_proxy_set_queue(env, cola)
        registro = w.wl_proxy_marshal_array_flags(env, 1, C.addressof(reg), w.wl_proxy_get_version(env), 0, (_Arg * 1)())
        w.wl_proxy_wrapper_destroy(env)
        hallado = []
        GLOBAL = C.CFUNCTYPE(None, P, P, C.c_uint32, C.c_char_p, C.c_uint32)
        QUITA = C.CFUNCTYPE(None, P, P, C.c_uint32)
        f1 = GLOBAL(lambda _d, _r, n, i, v: hallado.append(n) if i == self.i_gestor.nombre else None)
        f2 = QUITA(lambda *_: None)
        self._oyente = ((C.c_void_p * 2)(C.cast(f1, P), C.cast(f2, P)), f1, f2)
        w.wl_proxy_add_listener(registro, self._oyente[0], None)
        w.wl_display_roundtrip_queue(self.pantalla, cola)
        if hallado:
            a = (_Arg * 4)()
            a[0].u, a[1].s, a[2].u = hallado[0], self.i_gestor.nombre, 1
            self.gestor = w.wl_proxy_marshal_array_flags(registro, 0, C.addressof(self.i_gestor), 1, 0, a)

    def ceder(self, ventana):
        """Pide los atajos para la ventana (QWindow). Devuelve algo que pasar a recuperar()."""
        if not self.gestor or not ventana or not self.asiento:
            return None
        try:
            a = (_Arg * 3)()
            a[1].o, a[2].o = int(ventana.winId()), self.asiento
            p = self.w.wl_proxy_marshal_array_flags(self.gestor, 1, C.addressof(self.i_inhibidor), 1, 0, a)
            self.w.wl_display_flush(self.pantalla)
            return p
        except Exception:
            return None

    def recuperar(self, p):
        if p:
            self.w.wl_proxy_marshal_array_flags(p, 0, None, 1, 1, (_Arg * 1)())      # 1: destruir
            self.w.wl_display_flush(self.pantalla)


# ------------------------------------------------------------------ conexión con la máquina

class Conexion:
    """Canales de SPICE de una máquina. abrir_fd(): devuelve un conector nuevo para cada canal."""

    def __init__(self, vista, abrir_fd, sonido=True):
        S = spice()
        self.vista, self.abrir_fd = vista, abrir_fd
        self.principal = self.pantalla = self.entrada = self.cursor = None
        self.oidos = []
        self.sesion = S.Session()
        self.sesion.set_property("enable-usbredir", True)
        self._oir(self.sesion, "channel-new", self._canal)
        self._oir(self.sesion, "disconnected", lambda *_: self.vista.al_cortarse())
        try:
            S.UsbDeviceManager.get(self.sesion)     # sin él, los canales USB dan error al abrirse
        except Exception:
            self.sesion.set_property("enable-usbredir", False)
        self.audio = None
        if sonido:
            try:
                self.audio = S.Audio.get(self.sesion, None)
            except Exception:
                pass
        self.sesion.open_fd(-1)

    def _oir(self, o, aviso, fn):
        self.oidos.append((o, oir(o, aviso, fn)))

    def _canal(self, _s, c):
        S, v = spice(), self.vista
        self._oir(c, "open-fd", lambda c, _tls: self._abrir(c))
        self._oir(c, "channel-event", self._evento)
        if isinstance(c, S.MainChannel):
            self.principal = c
            self._oir(c, "main-mouse-update", lambda *_: v.modo_raton())
            self._oir(c, "main-agent-update", lambda *_: v.al_agente())
            self._oir(c, "main-clipboard-selection-grab", v.porta.ofrece_maquina)
            self._oir(c, "main-clipboard-selection-request", v.porta.pide_maquina)
            self._oir(c, "main-clipboard-selection", v.porta.llega_de_maquina)
            self._oir(c, "new-file-transfer", lambda _c, t: v.envio.emit(t))
        elif isinstance(c, S.DisplayChannel) and c.get_property("channel-id") == 0:
            self.pantalla = c
            self._oir(c, "display-primary-create", v.primaria)
            self._oir(c, "display-primary-destroy", lambda *_: v.sin_imagen())
            self._oir(c, "display-invalidate", lambda _c, x, y, w, h: v.cambia(x, y, w, h))
            self._oir(c, "gl-draw", lambda _c, x, y, w, h: v.dibujo_gl())
            self._oir(c, "notify::gl-scanout", lambda *_: v.dibujo_gl(False))    # al conectar puede no haber dibujo
        elif isinstance(c, S.InputsChannel):
            self.entrada = c
        elif isinstance(c, S.CursorChannel):
            self.cursor = c
            self._oir(c, "cursor-set", lambda _c, *a: v.nuevo_cursor(*a))
            self._oir(c, "cursor-hide", lambda *_: v.sin_cursor())
            self._oir(c, "cursor-reset", lambda *_: v.sin_cursor())
        elif not isinstance(c, (S.PlaybackChannel, S.RecordChannel, S.UsbredirChannel)):
            return
        if c is not self.principal:         # el principal lo abre la propia sesión
            self._abrir(c)

    def _abrir(self, c):
        try:
            fd = self.abrir_fd()
        except Exception:                   # se ha apagado mientras se conectaba
            return self.vista.al_cortarse()
        c.open_fd(fd)

    def _evento(self, c, ev):
        if ev != spice().ChannelEvent.OPENED and c in (self.principal, self.pantalla):
            self.vista.al_cortarse()

    def cerrar(self):
        from gi.repository import GObject
        s, self.sesion = self.sesion, None
        self.vista = _Nadie()
        for o, n in self.oidos:         # los canales tardan en irse: que no avisen a una vista cerrada
            GObject.Object.disconnect(o, n)
        self.oidos = []
        if s:
            # nunca destroy() canal a canal: quita una referencia que no es nuestra y se cae todo
            spice().Session.disconnect(s)
        self.principal = self.pantalla = self.entrada = self.cursor = self.audio = None

    # -- dispositivos USB
    def usb(self):
        """(gestor, [(dispositivo, nombre, conectado)])"""
        S = spice()
        try:
            g = S.UsbDeviceManager.get(self.sesion)
            return g, [(d, d.get_description("%s %s"), g.is_device_connected(d)) for d in g.get_devices()]
        except Exception:
            return None, []


class _Nadie:
    """Recibe los avisos que lleguen tras cerrar."""

    def __getattr__(self, _):
        return lambda *_: None


class Portapapeles:
    """Copiar y pegar entre el escritorio y la máquina (texto e imágenes), si tiene el agente de SPICE.
    El contenido del escritorio solo se le ofrece mientras se está usando esa máquina."""

    def __init__(self, vista):
        self.v, self.recibido = vista, None
        self.cb = QGuiApplication.clipboard()
        self.cb.dataChanged.connect(self.ofrecer)

    def _p(self):
        c = self.v.con
        return c.principal if c and c.principal and c.principal.get_property("agent-connected") else None

    def ofrecer(self):
        p, S = self._p(), spice()
        if not p or not self.v.hasFocus():
            return
        md = self.cb.mimeData()
        if md is None or (self.recibido is not None and md.text() == self.recibido):
            return              # es lo que acaba de llegar de la máquina
        tipos = [t for t, si in ((S.VD_AGENT_CLIPBOARD_UTF8_TEXT if hasattr(S, "VD_AGENT_CLIPBOARD_UTF8_TEXT") else 1,
                                  md.hasText()), (2, md.hasImage())) if si]
        if tipos:
            p.clipboard_selection_grab(0, tipos)

    def pide_maquina(self, c, sel, tipo):
        if sel or not self.v.hasFocus():
            return False
        md = self.cb.mimeData()
        datos = b""
        if tipo == 1:
            datos = md.text().encode()
        elif tipo == 2:
            from PySide6.QtCore import QBuffer
            b = QBuffer()
            b.open(QBuffer.WriteOnly)
            self.cb.image().save(b, "PNG")
            datos = bytes(b.data())
        c.clipboard_selection_notify(sel, tipo, datos)
        return True

    def ofrece_maquina(self, c, sel, tipos, n):
        if sel or not self.v.isVisible():
            return False
        if not isinstance(tipos, (list, tuple)):
            tipos = list((C.c_uint32 * n).from_address(tipos)) if tipos else []
        for t in (1, 2):
            if t in tipos:
                c.clipboard_selection_request(sel, t)
                return True
        return False

    def llega_de_maquina(self, _c, sel, tipo, datos, n):
        if sel or not n:
            return
        b = C.string_at(datos, n) if isinstance(datos, int) else bytes(datos)[:n]
        if tipo == 1:
            t = b.rstrip(b"\0").decode("utf-8", "replace").replace("\r\n", "\n")
            self.recibido = t
            self.cb.setText(t)
        elif tipo == 2:
            im = QImage.fromData(b, "PNG")
            if not im.isNull():
                self.recibido = ""
                self.cb.setImage(im)

    def cerrar(self):
        self.cb.dataChanged.disconnect(self.ofrecer)


# ------------------------------------------------------------------ imagen con aceleración 3D

PLANOS = ((0x3272, 0x3443), (0x3275, 0x3445), (0x3278, 0x3447), (0x3440, 0x3449))      # EGL: (fd, modificador)


def _cuadro(con):
    """Lo último que ha dibujado la tarjeta: (ancho, alto, formato, primera fila arriba, modificador, [(fd, desde, paso)])."""
    p = con.pantalla if con else None
    if p is None:
        return None
    s = p.get_gl_scanout2()
    if s is not None and s.num_planes and s.fd[0] >= 0:
        n = min(s.num_planes, 4)
        m = None if s.modifier & 0xffffffffffffff == 0xffffffffffffff else s.modifier
        return s.width, s.height, s.format, not s.y0top, m, list(zip(s.fd[:n], s.offset[:n], s.stride[:n]))
    s = p.get_gl_scanout()
    if s is None or s.fd < 0:
        return None
    return s.width, s.height, s.format, not s.y0top, None, [(s.fd, 0, s.stride)]


def _crear_lienzo_gl(vista):
    """Lienzo OpenGL que enseña la textura de la máquina. Se carga solo si hace falta."""
    from PySide6.QtGui import QMatrix4x4, QOpenGLContext
    from PySide6.QtOpenGL import QOpenGLTextureBlitter
    from PySide6.QtOpenGLWidgets import QOpenGLWidget
    TEX, EXTERNA, DMABUF = 0x0DE1, 0x8D65, 0x3270

    class Lienzo(QOpenGLWidget):
        def __init__(self):
            super().__init__(vista)
            self.setAttribute(Qt.WA_TransparentForMouseEvents)
            self.tex = self.imagen = 0
            self.sucia, self.tam, self.arriba = False, QSize(), True

        def initializeGL(self):
            egl = self.egl = C.CDLL("libEGL.so.1")
            egl.eglGetProcAddress.restype = C.c_void_p
            egl.eglGetProcAddress.argtypes = [C.c_char_p]
            egl.eglGetCurrentDisplay.restype = C.c_void_p

            def f(n, r, *a):
                p = egl.eglGetProcAddress(n)
                return C.CFUNCTYPE(r, *a)(p) if p else None
            self.crear = f(b"eglCreateImageKHR", C.c_void_p, C.c_void_p, C.c_void_p, C.c_uint, C.c_void_p, C.POINTER(C.c_int))
            self.soltar = f(b"eglDestroyImageKHR", C.c_uint, C.c_void_p, C.c_void_p)
            self.destino = f(b"glEGLImageTargetTexture2DOES", None, C.c_uint, C.c_void_p)
            self.generar = f(b"glGenTextures", None, C.c_int, C.POINTER(C.c_uint))
            self.dpy = egl.eglGetCurrentDisplay()
            self.pincel = QOpenGLTextureBlitter()
            self.pincel.create()
            QOpenGLContext.currentContext().aboutToBeDestroyed.connect(self.limpiar)

        def limpiar(self):
            self.makeCurrent()
            if self.imagen:
                self.soltar(self.dpy, self.imagen)
                self.imagen = 0
            self.pincel.destroy()
            self.doneCurrent()

        def _importar(self):
            self.sucia = False
            s = _cuadro(vista.con)
            if s is None or not self.crear or not self.destino:
                return
            ancho, alto, formato, y0, modo, planos = s
            at = [0x3057, ancho, 0x3056, alto, 0x3271, formato]
            for (n, m), (fd, desde, paso) in zip(PLANOS, planos):
                at += [n, fd, n + 1, desde, n + 2, paso]
                if modo is not None:
                    at += [m, modo & 0xffffffff, m + 1, modo >> 32]
            at = (C.c_int * (len(at) + 1))(*[C.c_int(x & 0xffffffff).value for x in at], 0x3038)
            im = self.crear(self.dpy, None, DMABUF, None, at)
            if not im:
                vista.fallo.emit("No se puede enseñar la imagen con aceleración 3D. Quítala en los ajustes de la máquina.")
                return
            g = self.context().functions()
            if not self.tex:
                n = C.c_uint(0)
                self.generar(1, C.byref(n))
                self.tex = n.value
            g.glBindTexture(TEX, self.tex)
            for k, x in ((0x2801, 0x2601), (0x2800, 0x2601), (0x2802, 0x812F), (0x2803, 0x812F)):
                g.glTexParameteri(TEX, k, x)
            self.destino(TEX, im)
            if self.imagen:
                self.soltar(self.dpy, self.imagen)
            self.imagen, self.tam, self.arriba = im, QSize(ancho, alto), y0

        def paintGL(self):
            g = self.context().functions()
            f = vista.color_fondo()
            g.glClearColor(f.redF(), f.greenF(), f.blueF(), 1)
            g.glClear(0x4000)
            if self.sucia:
                self._importar()
            if not self.imagen:
                return
            e = self.devicePixelRatio()
            r, todo = vista.marco(), QRect(0, 0, round(self.width() * e), round(self.height() * e))
            destino = QRect(round(r.x() * e), round(r.y() * e), round(r.width() * e), round(r.height() * e))
            m = QOpenGLTextureBlitter.targetTransform(QRectF(destino), todo)
            B = QOpenGLTextureBlitter.Origin
            self.pincel.bind()
            self.pincel.blit(self.tex, m if isinstance(m, QMatrix4x4) else m, B.OriginTopLeft if self.arriba else B.OriginBottomLeft)
            self.pincel.release()
    return Lienzo()


# ------------------------------------------------------------------ el widget

class Pantalla(QWidget):
    """Enseña una máquina y le manda teclado y ratón. La imagen se ajusta sola al tamaño de la ventana
    (si la máquina no lo admite, se escala)."""
    cortada = Signal()          # se ha cerrado la conexión
    fallo = Signal(str)
    envio = Signal(object)      # empieza el envío de un archivo
    lista = Signal()            # hay imagen por primera vez
    tecla_f11 = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.setAttribute(Qt.WA_InputMethodEnabled, False)
        self.setAcceptDrops(True)
        self.con = self.img = self.gl = self._dir = None
        self.puntero_propio = False
        self.tam = QSize()
        self.pulsadas, self.botones, self.rueda = set(), 0, QPoint()
        self.absoluto, self.ultimo, self.inhibidor = True, None, None
        self.porta = Portapapeles(self)
        self.t_tam = QTimer(self, singleShot=True, interval=250)
        self.t_tam.timeout.connect(self.pedir_tamano)

    # -- conexión
    def conectar(self, abrir_fd, sonido=True):
        self.desconectar()
        self.con = Conexion(self, abrir_fd, sonido)

    def desconectar(self):
        self.soltar_todo()
        c, self.con = self.con, None
        if c:
            c.cerrar()
        self.sin_imagen()
        if self.gl:
            self.gl.deleteLater()
            self.gl = None
        self.tam = QSize()
        self.unsetCursor()

    def al_cortarse(self):
        if self.con:
            QTimer.singleShot(0, self._avisar_corte)

    def _avisar_corte(self):
        if self.con:
            self.desconectar()
            self.cortada.emit()

    def closeEvent(self, e):
        self.desconectar()
        super().closeEvent(e)

    # -- imagen
    def color_fondo(self):
        return QColor("#000000")

    def _nuevo_tam(self, w, h):
        antes, self.tam = self.tam, QSize(w, h)
        if antes.isEmpty():
            self.lista.emit()
            self.t_tam.start()

    def primaria(self, _c, formato, w, h, paso, _shm, datos):
        F = {32: QImage.Format_RGB32, 96: QImage.Format_RGB32, 16: QImage.Format_RGB555, 80: QImage.Format_RGB16}
        self.sin_imagen()
        if formato not in F or not datos:
            return
        self._dir = (C.c_ubyte * (paso * h)).from_address(datos if isinstance(datos, int) else C.cast(datos, C.c_void_p).value)
        self.img = QImage(memoryview(self._dir), w, h, paso, F[formato])
        self._nuevo_tam(w, h)
        self.update()

    def sin_imagen(self):
        self.img = self._dir = None
        self.update()

    def cambia(self, x, y, w, h):
        r = self.marco()
        if self.tam.isEmpty() or r.isEmpty():
            return
        fx, fy = r.width() / self.tam.width(), r.height() / self.tam.height()
        self.update(QRectF(r.x() + x * fx, r.y() + y * fy, w * fx, h * fy).toAlignedRect().adjusted(-1, -1, 1, 1))

    def dibujo_gl(self, dibujado=True):
        s = _cuadro(self.con)
        if s:
            if self.gl is None:
                self.gl = _crear_lienzo_gl(self)
                self.gl.setGeometry(self.rect())
                self.gl.show()
            if self.tam != QSize(s[0], s[1]):
                self._nuevo_tam(s[0], s[1])
            self.gl.sucia = True
            self.gl.update()
        if dibujado and self.con and self.con.pantalla:
            self.con.pantalla.gl_draw_done()

    def marco(self):
        """Dónde se pinta la imagen: a tamaño real si cabe justa; si no, escalada sin deformar."""
        if self.tam.isEmpty():
            return QRectF()
        e = self.devicePixelRatioF()
        real = QRectF(0, 0, self.tam.width() / e, self.tam.height() / e)
        k = min(self.width() / real.width(), self.height() / real.height())
        if 0.995 < k < 1.03:
            k = 1.0
        w, h = real.width() * k, real.height() * k
        return QRectF(round((self.width() - w) / 2 * e) / e, round((self.height() - h) / 2 * e) / e, w, h)

    def paintEvent(self, e):
        if self.gl:
            return
        p = QPainter(self)
        p.fillRect(e.rect(), self.color_fondo())
        if self.img is None:
            return
        r = self.marco()
        fx, fy = self.tam.width() / r.width(), self.tam.height() / r.height()
        z = QRectF(e.rect()).intersected(r)
        o = QRectF((z.x() - r.x()) * fx, (z.y() - r.y()) * fy, z.width() * fx, z.height() * fy)
        p.setRenderHint(QPainter.SmoothPixmapTransform, abs(fx - self.devicePixelRatioF()) > 0.001)
        p.drawImage(z, self.img, o)

    def captura(self):
        """La imagen actual, para la miniatura, o None."""
        if self.gl and self.gl.imagen:
            im = self.gl.grabFramebuffer()
            r, e = self.marco(), im.devicePixelRatio()
            return im.copy(QRect(round(r.x() * e), round(r.y() * e), round(r.width() * e), round(r.height() * e)))
        return self.img.copy() if self.img is not None else None

    def pedir_tamano(self):
        """Pide a la máquina la resolución de la ventana."""
        if self.con and self.con.principal and not self.tam.isEmpty() and self.isVisible():
            e = self.devicePixelRatioF()
            w, h = max(640, round(self.width() * e)) // 8 * 8, max(480, round(self.height() * e)) // 2 * 2
            self.con.principal.update_display_enabled(0, True, False)
            self.con.principal.update_display(0, 0, 0, w, h, True)

    def resizeEvent(self, _):
        if self.gl:
            self.gl.setGeometry(self.rect())
        self.t_tam.start()

    def showEvent(self, _):
        self.t_tam.start()

    # -- puntero: se pinta el de la máquina con el del escritorio, así va sin retraso
    def nuevo_cursor(self, w, h, x, y, datos):
        if not w or not h or not datos:
            return self.sin_cursor()
        b = C.string_at(datos if isinstance(datos, int) else C.cast(datos, C.c_void_p).value, w * h * 4)
        im = QImage(b, w, h, w * 4, QImage.Format_RGBA8888).copy()
        pm = QPixmap.fromImage(im)
        e = self.devicePixelRatioF()
        pm.setDevicePixelRatio(e)
        self.setCursor(QCursor(pm, round(x / e), round(y / e)))

    def sin_cursor(self):
        """La máquina pinta su propio puntero en la imagen (o no tiene)."""
        self.setCursor(Qt.ArrowCursor if self.puntero_propio else Qt.BlankCursor)

    def modo_raton(self):
        p = self.con.principal if self.con else None
        self.absoluto = p is None or p.get_property("mouse-mode") == 2
        self.ultimo = None

    def al_agente(self):
        self.t_tam.start()
        self.porta.ofrecer()

    def _posicion(self, pos):
        r = self.marco()
        if r.isEmpty():
            return None
        x = (pos.x() - r.x()) * self.tam.width() / r.width()
        y = (pos.y() - r.y()) * self.tam.height() / r.height()
        return (max(0, min(self.tam.width() - 1, int(x))), max(0, min(self.tam.height() - 1, int(y))))

    def _mover(self, pos):
        en = self.con.entrada if self.con else None
        p = self._posicion(pos)
        if en is None or p is None:
            return
        if self.absoluto:
            en.position(p[0], p[1], 0, self.botones)
        elif self.ultimo:
            en.motion(p[0] - self.ultimo[0], p[1] - self.ultimo[1], self.botones)
        self.ultimo = p

    BOTON = {Qt.LeftButton: (1, 1), Qt.MiddleButton: (2, 2), Qt.RightButton: (3, 4), Qt.BackButton: (6, 32),
             Qt.ForwardButton: (7, 64)}

    def mouseMoveEvent(self, e):
        self._mover(e.position())

    def mousePressEvent(self, e):
        self._mover(e.position())
        n, m = self.BOTON.get(e.button(), (0, 0))
        if n and self.con and self.con.entrada:
            self.botones |= m
            self.con.entrada.button_press(n, self.botones)

    mouseDoubleClickEvent = mousePressEvent

    def mouseReleaseEvent(self, e):
        self._mover(e.position())
        n, m = self.BOTON.get(e.button(), (0, 0))
        if n and self.con and self.con.entrada:
            self.botones &= ~m
            self.con.entrada.button_release(n, self.botones)

    def wheelEvent(self, e):
        self._mover(e.position())
        self.rueda += e.angleDelta()
        en = self.con.entrada if self.con else None
        while en and abs(self.rueda.y()) >= 120:
            b = 4 if self.rueda.y() > 0 else 5
            en.button_press(b, self.botones)
            en.button_release(b, self.botones)
            self.rueda.setY(self.rueda.y() - (120 if b == 4 else -120))
        self.rueda.setX(0)
        e.accept()

    # -- teclado
    def event(self, e):
        if e.type() == QEvent.ShortcutOverride:
            e.accept()              # los atajos de la ventana no le quitan teclas a la máquina
            return True
        if e.type() in (QEvent.KeyPress, QEvent.KeyRelease):        # también Tab, que Qt usa para el foco
            self._tecla(e)
            return True
        return super().event(e)

    def _tecla(self, e):
        baja = e.type() == QEvent.KeyPress
        if e.key() == Qt.Key_F11:
            if baja and not e.isAutoRepeat():
                self.tecla_f11.emit()
            return
        k, en = codigo(e.nativeScanCode()), self.con.entrada if self.con else None
        if not k or en is None or (e.isAutoRepeat() and not baja):
            return
        if baja:
            self.pulsadas.add(k)
            en.key_press(k)
        elif k in self.pulsadas:
            self.pulsadas.discard(k)
            en.key_release(k)

    def soltar_todo(self):
        """Al irse a otra ventana, ninguna tecla puede quedarse pulsada en la máquina."""
        en = self.con.entrada if self.con else None
        for k in self.pulsadas:
            if en:
                en.key_release(k)
        self.pulsadas.clear()
        self.botones = 0
        if self.inhibidor:
            Atajos.de_la_app().recuperar(self.inhibidor)
            self.inhibidor = None

    def enviar(self, teclas):
        en = self.con.entrada if self.con else None
        if en:
            for k in teclas:
                en.key_press(k)
            for k in reversed(teclas):
                en.key_release(k)

    def focusInEvent(self, e):
        super().focusInEvent(e)
        if self.con and not self.inhibidor:
            self.inhibidor = Atajos.de_la_app().ceder(self.window().windowHandle())
        self.porta.ofrecer()

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        self.soltar_todo()

    # -- soltar archivos encima
    def dragEnterEvent(self, e):
        p = self.con.principal if self.con else None
        if p and p.get_property("agent-connected") and any(u.isLocalFile() and os.path.isfile(u.toLocalFile())
                                                          for u in e.mimeData().urls()):
            e.acceptProposedAction()

    def dropEvent(self, e):
        from gi.repository import Gio
        fs = [u.toLocalFile() for u in e.mimeData().urls() if os.path.isfile(u.toLocalFile())]
        p = self.con.principal if self.con else None
        if not fs or not p:
            return

        def listo(c, res, *_):
            try:
                c.file_copy_finish(res)
            except Exception:
                self.fallo.emit("No se han podido copiar los archivos en la máquina.")
        p.file_copy_async([Gio.File.new_for_path(f) for f in fs], 0, None, None, None, listo, None)
        e.acceptProposedAction()
