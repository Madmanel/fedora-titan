"""Pestañas de las apps de la suite sobre el componente común del escritorio (titan_common.BarraPestanas).

El dibujo y las medidas (estilo Chrome) son los de ahí; aquí solo está lo que las apps ya esperaban de sus
pestañas antiguas: secciones con icono y contador, y conversaciones con título editable y avisos."""
from PySide6.QtCore import QEvent, QObject, QPoint, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QLineEdit
from titan_common import BarraPestanas


class Barra(BarraPestanas):
    """Avisa con «pulsada» cuando el usuario elige una pestaña, aunque ya fuera la actual."""
    pulsada = Signal(int)

    def mousePressEvent(self, e):  # noqa: N802
        parte = self._parte(e.position())
        super().mousePressEvent(e)
        if e.button() == Qt.MouseButton.LeftButton and parte and parte[0] == "pestana":
            self.pulsada.emit(parte[1])

    def keyPressEvent(self, e):  # noqa: N802
        antes = self.currentIndex()
        super().keyPressEvent(e)
        if self.currentIndex() != antes:
            self.pulsada.emit(self.currentIndex())


class Seccion:
    """Una pestaña fija, con los nombres de los botones que había antes."""

    def __init__(self, barra, clave, texto):
        self.barra, self.clave, self.texto, self.datos = barra, clave, texto, {}
        self.i = barra.addTab(texto)

    def isChecked(self):  # noqa: N802
        return not self.barra.sin_activa and self.barra.currentIndex() == self.i

    def setChecked(self, si):  # noqa: N802
        if si:
            self.barra.setCurrentIndex(self.i)
            self.barra.set_sin_activa(False)
        elif self.isChecked():
            self.barra.set_sin_activa(True)

    def setIcon(self, icono):  # noqa: N802
        self.barra.setTabIcon(self.i, icono)

    def setToolTip(self, texto):  # noqa: N802
        self.barra.setTabToolTip(self.i, texto)

    def set_contador(self, n):
        self.barra.setTabText(self.i, f"{self.texto} ({n})" if n else self.texto)

    def setProperty(self, nombre, valor):  # noqa: N802
        self.datos[nombre] = valor

    def property(self, nombre):
        return self.datos.get(nombre)

    def update(self):
        self.barra.update()


class BarraSecciones(Barra):
    """Secciones de una app. secciones: (clave, texto); elegida(clave) al pulsar una."""
    elegida = Signal(str)

    def __init__(self, secciones, colores, parent=None):
        super().__init__(parent, colores)
        self.setIconSize(QSize(16, 16))
        self.secciones = {clave: Seccion(self, clave, texto) for clave, texto in secciones}
        self._claves = list(self.secciones)
        self.pulsada.connect(lambda i: self.elegida.emit(self._claves[i]))


class Ficha(QObject):
    """Una pestaña de BarraFichas (conversación, terminal o sección)."""
    clic = Signal()
    cerrar = Signal()
    menu = Signal(QPoint)

    def __init__(self, barra, titulo, tipo="chat", cerrable=False):
        super().__init__(barra)
        self.barra, self.tipo = barra, tipo
        self.titulo = titulo or "Nuevo chat"
        self.titulo_personalizado = False
        self.cid = self.sesion = None
        self.trabajando = self.alerta = self._parpadeo = self._editando = False
        self.edit = self._al_terminar = None
        barra.anadir(self, cerrable)

    def _i(self):
        return self.barra.fichas.index(self)

    def set_colores(self, c):
        self.barra.poner_colores(c)

    def set_escala(self, f):
        """La altura es la misma en todas las apps."""

    def set_activa(self, si):
        self.barra.activar(self, si)

    def set_titulo(self, t):
        self.titulo = (t or "Nuevo chat").strip()
        self.update()

    def set_alerta(self, si):
        self.alerta = bool(si)
        self._parpadeo = self._parpadeo and self.alerta
        self.update()

    def set_parpadeo(self, si):
        self._parpadeo = bool(si)
        self.update()

    def update(self):
        if self in self.barra.fichas:
            self.barra.pintar_ficha(self)

    def quitar(self):
        if self.edit is not None:
            self._terminar(False)
        self.barra.quitar(self)
        self.deleteLater()

    # -- cambiar el nombre sobre la propia pestaña
    def iniciar_edicion(self, al_terminar=None):
        if self._editando:
            return
        self._editando, self._al_terminar = True, al_terminar
        self.edit = QLineEdit(self.titulo, self.barra)
        self.edit.setObjectName("pestanaEdit")
        self.edit.setMaxLength(80)
        self.edit.installEventFilter(self)
        self.edit.selectAll()
        self.colocar_edicion()
        self.edit.show()
        self.edit.setFocus(Qt.FocusReason.OtherFocusReason)
        QTimer.singleShot(0, self.colocar_edicion)

    def colocar_edicion(self):
        if self.edit is not None and self in self.barra.fichas:
            c = self.barra.cuerpo(self._i())
            self.edit.setGeometry(int(c.left()) + 6, 8, max(40, int(c.width()) - 34), 26)

    def eventFilter(self, obj, ev):  # noqa: N802
        if obj is self.edit and self._editando:
            if ev.type() == QEvent.Type.KeyPress:
                if ev.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Escape):
                    self._terminar(ev.key() != Qt.Key.Key_Escape)
                    return True
            elif ev.type() == QEvent.Type.FocusOut:
                self._terminar(True)
        return super().eventFilter(obj, ev)

    def _terminar(self, aceptar):
        if not self._editando:
            return
        self._editando = False
        edit, self.edit = self.edit, None
        texto = edit.text().strip()
        edit.removeEventFilter(self)
        edit.hide()
        edit.deleteLater()
        aceptar = bool(aceptar and texto)
        if aceptar:
            self.titulo = texto[:80]
        self.update()
        cb, self._al_terminar = self._al_terminar, None
        if cb is not None:
            cb(self.titulo, aceptar)


class BarraFichas(Barra):
    """Conversaciones o terminales que se abren y se cierran, con secciones fijas delante y «+» al final."""

    def __init__(self, colores, con_nueva=True, parent=None):
        self.fichas = []
        self._c = colores
        super().__init__(parent, lambda: (self._c["bg"], self._c["text"], self._c["sub"]), con_nueva)
        self.setTabsClosable(True)
        self.setIconSize(QSize(16, 16))
        self.sin_activa = True
        self.pulsada.connect(lambda i: self.fichas[i].clic.emit())
        self.tabCloseRequested.connect(lambda i: self.fichas[i].cerrar.emit())

    def poner_colores(self, c):
        self._c = c
        for f in self.fichas:
            self.pintar_ficha(f)

    def anadir(self, f, cerrable):
        self.fichas.append(f)
        i = self.addTab(f.titulo)
        self.set_fija(i, not cerrable)
        self.pintar_ficha(f)

    def quitar(self, f):
        if f in self.fichas:
            i = self.fichas.index(f)
            if i == self.currentIndex():
                self.sin_activa = True
            self.fichas.remove(f)
            self.removeTab(i)

    def activar(self, f, si):
        if f not in self.fichas:
            return
        i = self.fichas.index(f)
        if si:
            self.setCurrentIndex(i)
            self.set_sin_activa(False)
        elif i == self.currentIndex():
            self.set_sin_activa(True)

    def pintar_ficha(self, f):
        i = self.fichas.index(f)
        self.setTabText(i, f.titulo)
        self.setTabToolTip(i, ("Esperando tu permiso · " if f.alerta else "") + f.titulo if f.tipo == "chat" else "")
        self.setTabIcon(i, self._punto(f) if f.alerta or f.trabajando else QIcon())
        self.update()

    def _punto(self, f):
        """Punto delante del título: con el acento si trabaja y en color de aviso si espera permiso."""
        color = QColor(self._c["warn"] if f.alerta else self._c["accent"])
        if f.alerta and not f._parpadeo:
            color.setAlphaF(0.35)
        m = QPixmap(32, 32)
        m.setDevicePixelRatio(2)
        m.fill(Qt.GlobalColor.transparent)
        p = QPainter(m)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        p.drawEllipse(QRectF(4, 4, 8, 8))
        p.end()
        return QIcon(m)

    def contextMenuEvent(self, e):  # noqa: N802
        parte = self._parte(e.pos())
        if parte and parte[1] >= 0 and self.fichas[parte[1]].tipo in ("chat", "proyecto"):
            self.fichas[parte[1]].menu.emit(e.globalPos())
        e.accept()

    def tabLayoutChange(self):  # noqa: N802
        super().tabLayoutChange()
        for f in self.fichas:
            f.colocar_edicion()
