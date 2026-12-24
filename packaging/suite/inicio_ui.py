"""Pestaña Inicio de ConnorAi: se escribe aquí y empieza una conversación, sin tener que saber nada más.

Sin ninguna IA conectada, explica cómo empezar. Después enseña lo último que se ha hecho."""
import threading

import cuentas
import proyectos as P
import termia as T
from pestanas_suite import BarraFichas
from PySide6.QtCore import QPoint, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (QDialog, QFrame, QHBoxLayout, QLabel, QMenu, QPushButton, QScrollArea, QVBoxLayout,
                               QWidget)
from proyectos_ui import Fila

IDEAS = (("Explicar un tema", "Explícame con palabras sencillas "),
         ("Escribir un correo", "Ayúdame a escribir un correo para "),
         ("Preguntar por un archivo", None))
PESTANAS = (("Proyectos", "Junta conversaciones, archivos e instrucciones de un mismo tema."),
            ("Historial", "Tus conversaciones guardadas. Se guardan solas."),
            ("Proveedores", "Las IA que usas: añadir otra, cambiar de cuenta y ver cuánto te queda."),
            ("+", "Otra conversación, sin cerrar la que tienes."))


class BarraInicio(BarraFichas):
    """Inicio, las conversaciones, «+» y después las demás secciones."""

    def _ultima(self) -> int:
        """Última conversación (o Inicio, si no hay): el «+» va detrás."""
        return min(sum(f.tipo == "chat" for f in self.fichas), self.count() - 1)

    def anadir(self, f, cerrable) -> None:
        if f.tipo != "chat":
            super().anadir(f, cerrable)
            return
        i = 1 + sum(x.tipo == "chat" for x in self.fichas)
        self.fichas.insert(i, f)
        self.insertTab(i, f.titulo)
        self.set_fija(i, not cerrable)
        self.pintar_ficha(f)

    # El sitio del «+» se reserva a la derecha de la pestaña que lo lleva detrás
    def _sitio(self) -> int:
        return self.CURVA + self.BOTON + 4

    def _disponible(self):
        return super()._disponible() - self.CURVA

    def tabSizeHint(self, i):  # noqa: N802
        t = super().tabSizeHint(i)
        return QSize(t.width() + self._sitio(), t.height()) if i == self._ultima() else t

    def sizeHint(self):  # noqa: N802
        t = super().sizeHint()
        return QSize(t.width() + self.CURVA, t.height())

    def cuerpo(self, i):
        r = super().cuerpo(i)
        return r.adjusted(0, 0, -self._sitio(), 0) if i == self._ultima() else r

    def rect_nueva(self):
        x = self.cuerpo(self._ultima()).right() + self.CURVA if self.count() else self._margen()
        return QRectF(x, self._centro() - self.BOTON / 2, self.BOTON, self.BOTON)

    def paintEvent(self, e) -> None:  # noqa: N802
        super().paintEvent(e)
        n = self.count() - 1
        if n > 0 and (self.sin_activa or self.currentIndex() != n):     # detrás de la última no va separador
            p = QPainter(self)
            p.fillRect(self.tabRect(n).right() - 1, self.AIRE, 5, self.ALTO - self.AIRE, self.paleta()["tira"])
            p.end()


def _tarjeta(titulo: str) -> tuple[QFrame, QVBoxLayout]:
    f = QFrame()
    f.setObjectName("tarjeta")
    v = QVBoxLayout(f)
    v.setContentsMargins(14, 10, 14, 10)
    v.setSpacing(4)
    t = QLabel(titulo)
    t.setObjectName("tarjetatitulo")
    v.addWidget(t)
    return f, v


class InicioPanel(QWidget):
    comprobada = Signal(str, object)

    def __init__(self, app, crear_entrada, dialogo_cuenta) -> None:
        super().__init__()
        self.app, self._dialogo = app, dialogo_cuenta
        self.prov = ""
        self.comprobada.connect(self._comprobada)
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        rollo = QScrollArea()
        rollo.setWidgetResizable(True)
        rollo.setFrameShape(QFrame.Shape.NoFrame)
        rollo.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        raiz.addWidget(rollo)
        cont = QWidget()
        cont.setObjectName("paginaajustes")
        rollo.setWidget(cont)
        h = QHBoxLayout(cont)
        h.setContentsMargins(16, 24, 16, 24)
        h.addStretch(1)
        col = QWidget()
        col.setMaximumWidth(760)
        h.addWidget(col, 1000)
        h.addStretch(1)
        v = QVBoxLayout(col)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(14)
        v.addStretch(2)
        self.titulo = QLabel()
        self.titulo.setObjectName("bienvenida")
        self.titulo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.titulo.setWordWrap(True)
        v.addWidget(self.titulo)

        # Con alguna IA conectada: caja para escribir
        self.caja = QFrame()
        self.caja.setObjectName("compositor")
        cv = QVBoxLayout(self.caja)
        cv.setContentsMargins(12, 10, 8, 8)
        cv.setSpacing(6)
        self.inp = crear_entrada(app)
        self.inp.enviar.connect(self.enviar)
        self.inp.archivos.connect(lambda rutas: self._con_archivos(rutas))
        cv.addWidget(self.inp)
        fila = QHBoxLayout()
        fila.setSpacing(2)
        b = QPushButton("+")
        b.setObjectName("redondo")
        b.setFixedSize(34, 34)
        b.setToolTip("Adjuntar archivos: imágenes, PDF, Word, Excel, texto…")
        b.clicked.connect(lambda: self._con_archivos(None))
        fila.addWidget(b)
        self.b_prov = QPushButton()
        self.b_prov.setObjectName("enlace")
        self.b_prov.setToolTip("Elegir la IA")
        self.b_prov.clicked.connect(self._menu_prov)
        fila.addWidget(self.b_prov)
        fila.addStretch(1)
        b = QPushButton("↑")
        b.setObjectName("enviar")
        b.setFixedSize(34, 34)
        b.setToolTip("Enviar (Enter)")
        b.clicked.connect(self.enviar)
        fila.addWidget(b)
        cv.addLayout(fila)
        v.addWidget(self.caja)

        # Sin ninguna: cómo empezar
        self.conectar, cv = _tarjeta("Primero, conecta una IA")
        for texto, detalle, boton, accion in (
                ("Claude", "Con tu cuenta de Claude, sin claves.", "Entrar…", lambda: self._conectar("claude")),
                ("ChatGPT", "Con tu cuenta de ChatGPT, sin claves.", "Entrar…", lambda: self._conectar("codex")),
                ("Otra IA", "Gemini, DeepSeek, OpenRouter, Groq… Con una clave API, que te da su web.", "Añadir…",
                 self._con_clave)):
            f = QHBoxLayout()
            f.setContentsMargins(0, 6, 0, 0)
            f.setSpacing(12)
            txt = QVBoxLayout()
            txt.setSpacing(0)
            txt.addWidget(QLabel(texto))
            d = QLabel(detalle)
            d.setObjectName("tarjetadesc")
            d.setWordWrap(True)
            txt.addWidget(d)
            f.addLayout(txt, 1)
            b = QPushButton(boton)
            b.setObjectName("primario" if texto == "Claude" else "secundario")
            b.clicked.connect(lambda _=False, accion=accion: accion())
            f.addWidget(b, 0, Qt.AlignmentFlag.AlignVCenter)
            cv.addLayout(f)
        v.addWidget(self.conectar)
        self.msg = QLabel()
        self.msg.setObjectName("mensaje")
        self.msg.setWordWrap(True)
        self.msg.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.msg.hide()
        v.addWidget(self.msg)

        self.ideas = QWidget()
        f = QHBoxLayout(self.ideas)
        f.setContentsMargins(0, 0, 0, 0)
        f.setSpacing(8)
        f.addStretch(1)
        for nombre, texto in IDEAS:
            b = QPushButton(nombre)
            b.setObjectName("secundario")
            b.clicked.connect(lambda _=False, texto=texto: self._idea(texto))
            f.addWidget(b)
        f.addStretch(1)
        v.addWidget(self.ideas)

        self.listas = QHBoxLayout()
        self.listas.setSpacing(12)
        self.recientes, self.v_recientes = _tarjeta("Conversaciones recientes")
        self.proyectos, self.v_proyectos = _tarjeta("Proyectos")
        for f in (self.recientes, self.proyectos):
            self.listas.addWidget(f, 1, Qt.AlignmentFlag.AlignTop)
        v.addLayout(self.listas)

        self.guia, cv = _tarjeta("Qué hay en cada pestaña")
        for nombre, texto in PESTANAS:
            f = QHBoxLayout()
            f.setSpacing(12)
            n = QLabel(nombre)
            n.setFixedWidth(96)
            f.addWidget(n)
            d = QLabel(texto)
            d.setObjectName("tarjetadesc")
            d.setWordWrap(True)
            f.addWidget(d, 1)
            cv.addLayout(f)
        v.addWidget(self.guia)
        v.addStretch(3)

    # ---------- contenido
    def recargar(self) -> None:
        provs = [p["nombre"] for p in self.app.providers]
        hay = bool(provs)
        if self.prov not in provs:
            pref = self.app.settings.get("proveedor")
            self.prov = pref if pref in provs else provs[0] if provs else ""
        self.titulo.setText("¿En qué te ayudo?" if hay else "Te damos la bienvenida a ConnorAi")
        self.b_prov.setText(self.prov + "  ▾")
        self.caja.setVisible(hay)
        self.conectar.setVisible(not hay)
        if self.app.prov_error:
            self.decir(f"× {self.app.prov_error}")
        convs = T.list_conversations()
        self.ideas.setVisible(hay and not convs)
        self.guia.setVisible(not convs)
        self._rellenar(self.recientes, self.v_recientes, [
            (c["titulo"] or "Conversación", c["actualizada"][:10], "⋯", "Más opciones",
             lambda b, cid=c["id"]: self.app._menu_conv(cid, b), lambda cid=c["id"]: self.app.open_conversation(cid))
            for c in convs[:5]])
        proys = sorted(P.lista(), key=lambda d: d.get("actualizado", ""), reverse=True)
        self._rellenar(self.proyectos, self.v_proyectos, [
            (d["nombre"], "", "+", "Nueva conversación en este proyecto",
             lambda _b, pid=d["id"]: self.app.nueva_en_proyecto(pid), lambda pid=d["id"]: self.app.abrir_proyecto(pid))
            for d in proys[:5]])

    @staticmethod
    def _rellenar(tarjeta: QFrame, v: QVBoxLayout, filas: list[tuple]) -> None:
        while v.count() > 1:
            w = v.takeAt(1).widget()
            w.hide()
            w.deleteLater()
        for titulo, detalle, boton, ayuda, al_boton, al_clic in filas:
            f = Fila(titulo, detalle, boton, ayuda, al_boton)
            f.layout().setContentsMargins(0, 0, 0, 0)
            f.setFixedHeight(32)
            f.setCursor(Qt.CursorShape.PointingHandCursor)
            f.setToolTip(titulo)
            f.clic.connect(al_clic)
            v.addWidget(f)
        tarjeta.setVisible(bool(filas))

    def decir(self, txt: str, tipo: str = "err") -> None:
        self.msg.setProperty("tipo", tipo)
        self.msg.setText(txt)
        self.msg.setVisible(bool(txt))
        self.msg.style().unpolish(self.msg)
        self.msg.style().polish(self.msg)

    def showEvent(self, e) -> None:  # noqa: N802
        super().showEvent(e)
        self.inp.setFocus()

    # ---------- empezar a hablar
    def _abrir_chat(self) -> None:
        """Conversación nueva con lo escrito aquí y la IA elegida."""
        texto = self.inp.toPlainText()
        self.inp.clear()
        self.decir("")
        self.app.new_conversation(silencio=True)
        if self.app.cb_prov.currentText() != self.prov:
            self.app.cb_prov.setCurrentText(self.prov)
        self.app.inp.setPlainText(texto)

    def enviar(self) -> None:
        if self.inp.toPlainText().strip():
            self._abrir_chat()
            self.app.send()

    def _con_archivos(self, rutas) -> None:
        self._abrir_chat()
        if rutas:
            self.app.attach_paths(rutas)
        else:
            self.app.open_file()

    def _idea(self, texto: str | None) -> None:
        if texto is None:
            self._con_archivos(None)
            return
        self.inp.setPlainText(texto)
        self.inp.moveCursor(self.inp.textCursor().MoveOperation.End)
        self.inp.setFocus()

    def _menu_prov(self) -> None:
        m = QMenu(self)
        for p in self.app.providers:
            a = m.addAction(p["nombre"].replace("&", "&&"))
            a.setCheckable(True)
            a.setChecked(p["nombre"] == self.prov)
            a.triggered.connect(lambda _=False, n=p["nombre"]: self._elegir(n))
        m.addSeparator()
        m.addAction("Añadir otra…").triggered.connect(self._con_clave)
        m.exec(self.b_prov.mapToGlobal(QPoint(0, self.b_prov.height())))

    def _elegir(self, nombre: str) -> None:
        self.prov = nombre
        self.b_prov.setText(nombre + "  ▾")

    # ---------- conectar la primera IA
    def _con_clave(self) -> None:
        self.app._ir_a_fija("proveedores")
        self.app.prov_panel._nuevo_proveedor()

    def _conectar(self, cmd: str) -> None:
        nombre = cuentas.NOMBRES[cmd]
        if not cuentas.programa(cmd):
            self.decir(f"Para entrar con tu cuenta de {nombre} hace falta su programa oficial, {cuentas.PROGRAMAS[cmd]}, "
                       "y no está instalado. Instálalo o usa otra IA con clave API.")
            return
        self.conectar.setEnabled(False)
        self.decir(f"Comprobando si ya has entrado en {nombre}…", "dim")

        def work():
            d = cuentas.estado(cmd)
            try:
                self.comprobada.emit(cmd, d)
            except RuntimeError:
                pass    # se ha cerrado la ventana
        threading.Thread(target=work, daemon=True).start()

    def _comprobada(self, cmd: str, d: dict) -> None:
        self.conectar.setEnabled(True)
        self.decir("")
        if not d["dentro"] and self._dialogo(self, cmd).exec() != QDialog.DialogCode.Accepted:
            return
        nombre, tipo, url, _web = next(x for x in T.PLANTILLAS if x[2] == f"cli://{cmd}")
        prov = {"nombre": nombre.replace(" (suscripción)", ""), "tipo": tipo, "url": url, "clave": "", "cli": cmd}
        try:
            p = T.Provider(prov)
            prov["modelos"] = p.list_models()       # en estos no se conecta a internet
            prov["detalles"] = p.detalles
            err = self.app.set_providers([*self.app.providers, prov], prefer=prov["nombre"])
        except T.ProvError as e:
            err = str(e)
        if err:
            self.decir(f"× {err}")
            return
        self.app.prov_panel.sincronizar()
        self.prov = prov["nombre"]
        self.recargar()
        self.decir(f"√ {cuentas.NOMBRES[cmd]} está listo. Escribe tu primera pregunta.", "ok")
        self.inp.setFocus()
