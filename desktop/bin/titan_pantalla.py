"""Pantalla remota (RDP o VNC) dentro de una ventana Qt.

Pantalla es un widget: dibuja la imagen de otro equipo y le manda el ratón, el teclado y el portapapeles.
El protocolo lo lleva un proceso aparte por sesión (desktop/src/remoto), que acaba en cuanto se cierra el
widget o la app. En desktop/src/remoto/motor.h está la conversación entre los dos."""
import base64
import ctypes
import mmap
import os

from PySide6.QtCore import QEvent, QProcess, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QImage, QPainter, QPixmap
from PySide6.QtWidgets import QWidget

MOTORES = os.environ.get("TITAN_MOTORES", "/usr/libexec")     # la variable es para probar desde el repositorio
MAX_TEXTO = 1024 * 1024                                        # portapapeles
MAYUS, NUM = 0x2, 0x10                                         # nativeModifiers: Bloq Mayús y Bloq Num
TECLA_INTRO, TECLA_INTRO_NUM = 28, 96                          # códigos evdev

BOTONES = ((Qt.LeftButton, 1), (Qt.MiddleButton, 2), (Qt.RightButton, 4), (Qt.BackButton, 8),
           (Qt.ForwardButton, 16))


def _b64(texto):
    return base64.b64encode((texto or "").encode("utf-8")).decode()


def _texto(b64):
    try:
        return base64.b64decode(b64).decode("utf-8", "replace")
    except ValueError:
        return ""


class Pantalla(QWidget):
    conectada = Signal()
    terminada = Signal()                 # el otro equipo cerró la sesión
    fallida = Signal(str, str)           # código (ver motor.h) y detalle en inglés de la biblioteca
    pide_clave = Signal(bool)            # True si también hace falta el usuario; responder con dar_clave()
    pide_certificado = Signal(str, str)  # huella y asunto; responder con aceptar_certificado()
    alternar_completa = Signal()         # Ctrl+Alt+Intro
    raton_en_borde = Signal(int)         # altura del ratón, para la barra de pantalla completa

    _viva = False                        # sesión en marcha (Qt ya manda eventos durante __init__)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.setAttribute(Qt.WA_InputMethodEnabled, False)     # las teclas muertas van tal cual al otro equipo
        self.seguir_tamano = True        # pedir al otro equipo que se ajuste a la ventana
        self.ampliar = False             # agrandar la imagen si es menor que la ventana
        self.portapapeles = True
        self._motor = self._mapa = self._imagen = None
        self._buf = bytearray()
        self._pulsadas = {}              # evdev -> keysym
        self._botones = 0
        self._bloqueos = None
        self._ultimo_texto = None
        self._debe_listo = False         # zona recibida con la pestaña oculta: se responde al volver
        self._fallo = False
        self._espera_tamano = QTimer(self, singleShot=True, interval=350)
        self._espera_tamano.timeout.connect(self._pedir_tamano)
        QGuiApplication.clipboard().dataChanged.connect(self._ofrecer_texto)

    # ------------------------------------------------------------ sesión
    def conectar(self, protocolo, equipo, puerto=0, usuario="", clave="", sonido=False, teclado=0):
        """protocolo: «rdp» o «vnc». Con VNC, equipo puede ser la ruta de un socket local."""
        self.desconectar()
        self._fallo = self._viva = False
        m = self._motor = QProcess(self)
        m.setStandardErrorFile(QProcess.nullDevice() if not os.environ.get("TITAN_MOTORES_LOG")
                               else os.environ["TITAN_MOTORES_LOG"], QProcess.Append)
        m.readyReadStandardOutput.connect(lambda: self._leer(m))
        m.finished.connect(lambda *_: self._acabado(m))
        m.errorOccurred.connect(lambda e: self._acabado(m) if e == QProcess.FailedToStart else None)
        m.start(os.path.join(MOTORES, f"titan-remote-{protocolo}"), [])
        an, al = self._medida()
        self._mandar(f"equipo {_b64(equipo)}", f"puerto {int(puerto or 0)}", f"usuario {_b64(usuario)}",
                     f"clave {_b64(clave)}", f"sonido {int(sonido)}", f"portapapeles {int(self.portapapeles)}",
                     f"teclado {int(teclado)}", f"tamano {an} {al}", "conectar")

    def desconectar(self):
        m, self._motor = self._motor, None
        if m is not None:
            m.closeWriteChannel()                      # el motor acaba al quedarse sin entrada
            m.setParent(None)
            if m.state() != QProcess.NotRunning and not m.waitForFinished(300):
                m.kill()
                m.waitForFinished(1000)
            m.deleteLater()
        self._viva = False
        self._soltar_imagen()

    def activa(self):
        return self._viva

    def dar_clave(self, usuario, clave):
        self._mandar(f"usuario {_b64(usuario)}", f"clave {_b64(clave)}")

    def aceptar_certificado(self, si):
        self._mandar(f"acepto {int(bool(si))}")

    def poner_seguir_tamano(self, si):
        self.seguir_tamano = bool(si)
        self._pedir_tamano()

    def enviar_combinacion(self, *teclas):
        """teclas: pares (evdev, keysym). Se pulsan en orden y se sueltan al revés."""
        self._mandar(*(f"tecla {k} {s} 1" for k, s in teclas), *(f"tecla {k} {s} 0" for k, s in reversed(teclas)))

    def foto(self):
        """Copia de la pantalla en este momento (o None)."""
        return self._imagen.copy() if self._imagen is not None else None

    # ------------------------------------------------------------ conversación con el motor
    def _mandar(self, *ordenes):
        if self._motor is not None and self._motor.state() != QProcess.NotRunning:
            self._motor.write(("\n".join(ordenes) + "\n").encode())

    def _leer(self, m):
        if m is not self._motor:
            return
        self._buf += bytes(m.readAllStandardOutput())
        *lineas, resto = bytes(self._buf).split(b"\n")
        self._buf = bytearray(resto)
        for linea in lineas:
            if m is not self._motor:                   # una respuesta anterior cerró la sesión
                return
            nombre, *a = linea.decode("ascii", "replace").split(" ")
            fn = getattr(self, "_al_" + nombre, None)
            if fn:
                fn(*a)

    def _acabado(self, m):
        if m is not self._motor:
            return
        self._leer(m)
        if m is self._motor and not self._fallo:       # se cerró sin decir nada
            if self._viva:
                self._al_fin()
            else:
                self._al_fallo("otro", "")

    def _al_conectado(self):
        self._viva = True
        self._bloqueos = None
        self._ultimo_texto = None
        self.conectada.emit()
        if self.hasFocus():
            self._ofrecer_texto()

    def _al_fin(self):
        if not self._fallo:
            self._fallo, self._viva = True, False
            self.terminada.emit()

    def _al_fallo(self, codigo, detalle=""):
        if not self._fallo:
            self._fallo, self._viva = True, False
            self.fallida.emit(codigo, _texto(detalle))

    def _al_pide_clave(self, usuario):
        self.pide_clave.emit(usuario == "1")

    def _al_certificado(self, huella, asunto=""):
        self.pide_certificado.emit(huella, _texto(asunto))

    def _al_imagen(self, fd, ancho, alto, paso):
        self._soltar_imagen()
        ancho, alto, paso = int(ancho), int(alto), int(paso)
        try:
            f = os.open(f"/proc/{self._motor.processId()}/fd/{int(fd)}", os.O_RDONLY)
            try:
                self._mapa = mmap.mmap(f, paso * alto, prot=mmap.PROT_READ)
            finally:
                os.close(f)
        except (OSError, ValueError):                  # ya hay otra más nueva en camino
            self._mapa = None
            return
        self._imagen = QImage(memoryview(self._mapa), ancho, alto, paso, QImage.Format_RGB32)
        self.update()
        self._espera_tamano.start()

    def _soltar_imagen(self):
        self._imagen = None
        self._mapa = None                              # se desmapea al no quedar quien lo use
        self.unsetCursor()

    def _al_zona(self, x, y, an, al):
        if self.isVisible():
            self.update(self._a_ventana(QRect(int(x), int(y), int(an), int(al))))
            # responder después de pintar: así el motor junta los cambios que lleguen mientras tanto
            QTimer.singleShot(8, lambda: self._mandar("listo"))
        else:
            self._debe_listo = True

    def _al_puntero(self, *a):
        if not a:
            self.unsetCursor()
        elif len(a) < 5:
            self.setCursor(Qt.BlankCursor)
        else:
            an, al, px, py = (int(v) for v in a[:4])
            datos = base64.b64decode(a[4])
            if len(datos) != an * al * 4:
                return
            img = QImage(datos, an, al, an * 4, QImage.Format_ARGB32).copy()
            self.setCursor(QCursor(QPixmap.fromImage(img), min(px, an - 1), min(py, al - 1)))

    def _al_texto(self, b64=""):
        t = _texto(b64)
        if self.portapapeles and t and t != QGuiApplication.clipboard().text():
            self._ultimo_texto = t
            QGuiApplication.clipboard().setText(t)

    # ------------------------------------------------------------ portapapeles
    def _ofrecer_texto(self):
        """Solo con la pantalla remota en uso: lo que se copie mientras se trabaja en otra cosa no sale."""
        if not (self.portapapeles and self._viva and self.hasFocus()):
            return
        t = QGuiApplication.clipboard().text()
        if t and t != self._ultimo_texto and len(t) <= MAX_TEXTO:
            self._ultimo_texto = t
            self._mandar(f"texto {_b64(t)}")

    # ------------------------------------------------------------ medidas y dibujo
    def _medida(self):
        """Tamaño del widget en puntos reales de la pantalla."""
        k = self.devicePixelRatioF()
        return max(200, round(self.width() * k)), max(200, round(self.height() * k))

    def _pedir_tamano(self):
        if self.seguir_tamano and self._viva and self.isVisible():
            self._mandar("tamano %d %d" % self._medida())

    def _destino(self):
        """Dónde se dibuja la imagen, en coordenadas del widget."""
        k = self.devicePixelRatioF()
        an, al = self._imagen.width() / k, self._imagen.height() / k
        e = min(self.width() / an, self.height() / al)
        if e > 1 and not self.ampliar:
            e = 1
        if abs(e - 1) < 0.004:                         # uno o dos puntos de diferencia: sin emborronar
            e = 1
        an, al = an * e, al * e
        x, y = max(0, (self.width() - an) / 2), max(0, (self.height() - al) / 2)
        return QRectF(round(x * k) / k, round(y * k) / k, an, al)

    def _a_ventana(self, r):
        if self._imagen is None:
            return self.rect()
        d = self._destino()
        ex, ey = d.width() / self._imagen.width(), d.height() / self._imagen.height()
        return QRectF(d.x() + r.x() * ex, d.y() + r.y() * ey, r.width() * ex,
                      r.height() * ey).toAlignedRect().adjusted(-2, -2, 2, 2)

    def _a_remota(self, p):
        d = self._destino()
        x = int((p.x() - d.x()) * self._imagen.width() / d.width())
        y = int((p.y() - d.y()) * self._imagen.height() / d.height())
        return max(0, min(self._imagen.width() - 1, x)), max(0, min(self._imagen.height() - 1, y))

    def paintEvent(self, e):
        p = QPainter(self)
        if self._imagen is None:
            p.fillRect(e.rect(), QColor("#101216"))
            return
        d = self._destino()
        if not d.contains(QRectF(e.rect())):
            p.fillRect(e.rect(), QColor("#101216"))
        k = self.devicePixelRatioF()
        if abs(d.width() * k - self._imagen.width()) >= 0.5:
            p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setClipRect(e.rect())
        p.drawImage(d, self._imagen)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._espera_tamano.start()

    def showEvent(self, e):
        super().showEvent(e)
        self._espera_tamano.start()
        if self._debe_listo:
            self._debe_listo = False
            self.update()
            self._mandar("listo")

    # ------------------------------------------------------------ ratón
    def _raton(self, e):
        if self._imagen is None or not self._viva:
            return
        x, y = self._a_remota(e.position())
        self._mandar(f"raton {x} {y} {self._botones}")

    def mouseMoveEvent(self, e):
        self.raton_en_borde.emit(int(e.position().y()))
        self._raton(e)

    def mousePressEvent(self, e):
        self.setFocus(Qt.MouseFocusReason)
        self._botones |= dict(BOTONES).get(e.button(), 0)
        self._raton(e)

    mouseDoubleClickEvent = mousePressEvent            # el doble clic lo decide el otro equipo

    def mouseReleaseEvent(self, e):
        self._botones &= ~dict(BOTONES).get(e.button(), 0)
        self._raton(e)

    def wheelEvent(self, e):
        d = e.angleDelta()
        if self._imagen is not None and self._viva and not d.isNull():
            x, y = self._a_remota(e.position())
            self._mandar(f"rueda {x} {y} {d.y()} {d.x()}")
        e.accept()

    # ------------------------------------------------------------ teclado
    def event(self, e):
        # Con la sesión abierta todas las teclas son del otro equipo, también Tab y los atajos de la app
        if self._viva:
            if e.type() == QEvent.ShortcutOverride:
                e.accept()
                return True
            if e.type() == QEvent.KeyPress:
                self.keyPressEvent(e)
                return True
        return super().event(e)

    def _tecla(self, codigo, simbolo, abajo):
        self._mandar(f"tecla {codigo} {simbolo} {int(abajo)}")

    def keyPressEvent(self, e):
        if not self._viva:
            return super().keyPressEvent(e)
        k = e.nativeScanCode() - 8                     # Wayland y X11 suman 8 al código de Linux
        if k <= 0:
            return
        if k in (TECLA_INTRO, TECLA_INTRO_NUM) and e.modifiers() & (
                Qt.ControlModifier | Qt.AltModifier) == Qt.ControlModifier | Qt.AltModifier:
            if not e.isAutoRepeat():
                self.soltar_teclas()
                self.alternar_completa.emit()
            return
        bloqueos = e.nativeModifiers() & (MAYUS | NUM)
        if e.key() not in (Qt.Key_CapsLock, Qt.Key_NumLock) and bloqueos != self._bloqueos:
            self._bloqueos = bloqueos
            self._mandar(f"bloqueos {int(bool(bloqueos & MAYUS))} {int(bool(bloqueos & NUM))}")
        simbolo = self._pulsadas.setdefault(k, e.nativeVirtualKey())
        self._tecla(k, simbolo, True)

    def keyReleaseEvent(self, e):
        k = e.nativeScanCode() - 8
        if not e.isAutoRepeat() and k in self._pulsadas:
            self._tecla(k, self._pulsadas.pop(k), False)

    def soltar_teclas(self):
        """Que en el otro equipo no se quede ninguna tecla pulsada al irse de aquí."""
        for k, s in reversed(self._pulsadas.items()):
            self._tecla(k, s, False)
        self._pulsadas.clear()

    def focusNextPrevChild(self, _siguiente):
        return False

    def focusInEvent(self, e):
        super().focusInEvent(e)
        self._bloqueos = None
        self._ofrecer_texto()

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        self.soltar_teclas()


# ---------------------------------------------------------------- atajos del escritorio
# Con la pantalla completa, Super, Alt+Tab, Alt+F4… deben llegar al otro equipo (Ctrl+Alt+Supr no: Titan lo
# reserva para poder salir siempre; se envía desde el menú de la sesión). En Wayland se pide
# al compositor con el protocolo keyboard-shortcuts-inhibit-v1 (Wayfire lo trae y Titan lo tiene activado).
# Qt no lo ofrece: se habla directamente con libwayland sobre la conexión de Qt.

class _Mensaje(ctypes.Structure):
    _fields_ = [("nombre", ctypes.c_char_p), ("firma", ctypes.c_char_p), ("tipos", ctypes.POINTER(ctypes.c_void_p))]


class _Interfaz(ctypes.Structure):
    _fields_ = [("nombre", ctypes.c_char_p), ("version", ctypes.c_int), ("n_ordenes", ctypes.c_int),
                ("ordenes", ctypes.POINTER(_Mensaje)), ("n_avisos", ctypes.c_int), ("avisos", ctypes.POINTER(_Mensaje))]


_GLOBAL = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_char_p, ctypes.c_uint32)
_GLOBAL_FUERA = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32)
_DESTRUIR = 1                                          # WL_MARSHAL_FLAG_DESTROY


class AtajosRemotos:
    """capturar(ventana) manda todas las combinaciones a esa ventana; soltar() las devuelve al escritorio.
    Donde no se pueda (X11 u otro compositor), disponible() es False y no hacen nada."""

    def __init__(self):
        self._gestor = self._inhibidor = None
        try:
            self._preparar()
        except Exception:                              # sin Wayland o sin libwayland
            self._gestor = None

    def disponible(self):
        return bool(self._gestor)

    def _preparar(self):
        from PySide6.QtGui import QNativeInterface
        self._app = QGuiApplication.instance().nativeInterface()
        if not isinstance(self._app, QNativeInterface.QWaylandApplication):
            return
        wl = self._wl = ctypes.CDLL("libwayland-client.so.0")
        P, U = ctypes.c_void_p, ctypes.c_uint32
        for nombre, res, args in (
                ("wl_display_create_queue", P, [P]), ("wl_proxy_create_wrapper", P, [P]),
                ("wl_proxy_wrapper_destroy", None, [P]), ("wl_proxy_set_queue", None, [P, P]),
                ("wl_proxy_add_listener", ctypes.c_int, [P, P, P]), ("wl_proxy_destroy", None, [P]),
                ("wl_display_roundtrip_queue", ctypes.c_int, [P, P]), ("wl_event_queue_destroy", None, [P]),
                ("wl_display_flush", ctypes.c_int, [P]),
                ("wl_proxy_marshal_flags", P, [P, U, P, U, U])):
            fn = getattr(wl, nombre)
            fn.restype, fn.argtypes = res, args
        # Descripción del protocolo, como la que genera wayland-scanner
        nada = (P * 3)()
        self._if_inhibidor = _Interfaz(
            b"zwp_keyboard_shortcuts_inhibitor_v1", 1, 1, (_Mensaje * 1)(_Mensaje(b"destroy", b"", nada)), 2,
            (_Mensaje * 2)(_Mensaje(b"active", b"", nada), _Mensaje(b"inactive", b"", nada)))
        tipos = (P * 3)(ctypes.addressof(self._if_inhibidor),
                        ctypes.addressof(ctypes.c_char.in_dll(wl, "wl_surface_interface")),
                        ctypes.addressof(ctypes.c_char.in_dll(wl, "wl_seat_interface")))
        self._if_gestor = _Interfaz(
            b"zwp_keyboard_shortcuts_inhibit_manager_v1", 1, 2,
            (_Mensaje * 2)(_Mensaje(b"destroy", b"", nada), _Mensaje(b"inhibit_shortcuts", b"noo", tipos)), 0, None)
        self._pantalla = self._app.display()
        cola = wl.wl_display_create_queue(self._pantalla)
        envoltura = wl.wl_proxy_create_wrapper(self._pantalla)
        wl.wl_proxy_set_queue(envoltura, cola)
        registro = wl.wl_proxy_marshal_flags(                         # wl_display.get_registry
            envoltura, 1, ctypes.addressof(ctypes.c_char.in_dll(wl, "wl_registry_interface")), 1, 0, P(None))
        wl.wl_proxy_wrapper_destroy(envoltura)
        visto = []

        def anunciado(_d, _r, numero, interfaz, _version):
            if interfaz == self._if_gestor.nombre:
                visto.append(numero)
        fn1, fn2 = _GLOBAL(anunciado), _GLOBAL_FUERA(lambda *_: None)     # vivas hasta destruir el registro
        oyentes = (P * 2)(ctypes.cast(fn1, P).value, ctypes.cast(fn2, P).value)
        wl.wl_proxy_add_listener(registro, oyentes, None)
        wl.wl_display_roundtrip_queue(self._pantalla, cola)
        if visto:                                                     # wl_registry.bind
            self._gestor = wl.wl_proxy_marshal_flags(
                registro, 0, ctypes.addressof(self._if_gestor), 1, 0, U(visto[0]),
                ctypes.c_char_p(self._if_gestor.nombre), U(1), P(None))
        wl.wl_proxy_destroy(registro)
        if self._gestor:                                              # que no dependa de la cola temporal
            wl.wl_proxy_set_queue(self._gestor, None)
        wl.wl_event_queue_destroy(cola)

    def capturar(self, ventana):
        """ventana: el QWindow que tiene el teclado."""
        if not self._gestor or self._inhibidor or ventana is None:
            return
        P = ctypes.c_void_p
        superficie = int(ventana.winId())              # en Wayland, el wl_surface (visto en Qt 6.12)
        if superficie < 0x10000:                       # versiones antiguas: un simple número de orden
            return
        self._inhibidor = self._wl.wl_proxy_marshal_flags(
            self._gestor, 1, ctypes.addressof(self._if_inhibidor), 1, 0, P(None), P(superficie),
            P(self._app.seat()))
        self._wl.wl_display_flush(self._pantalla)

    def soltar(self):
        if self._inhibidor:
            self._wl.wl_proxy_marshal_flags(self._inhibidor, 0, None, 1, _DESTRUIR)
            self._wl.wl_display_flush(self._pantalla)
            self._inhibidor = None
