"""Pestaña Inicio de ConnorAi: aquí se abre un chat o un proyecto, cada uno en su pestaña.

Sin ninguna IA conectada, explica cómo empezar. Después enseña lo último que se ha hecho."""
import threading

import cuentas
import instalar_ia
import proyectos as P
import termia as T
from pestanas_suite import BarraFichas
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import (QComboBox, QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout,
                               QWidget)
from proyectos_ui import Fila
from oliba_common import mezclar

PESTANAS = (("Inicio", "Desde aquí abres chats y proyectos. Cada uno tiene su pestaña, a la izquierda."),
            ("Historial", "Tus conversaciones guardadas. Se guardan solas."),
            ("Proveedores", "Las IA que usas: añadir otra, cambiar de cuenta y ver cuánto te queda."),
            ("Ajustes", "La letra, las carpetas que puede usar la IA y las copias de seguridad."))


def color_proyecto(acento: str, oscuro: bool) -> QColor:
    """Distinto del de los chats, pero sale del mismo acento: azul para los chats da morado para los proyectos."""
    tono = QColor(acento).hslHueF()
    otro = (tono + 0.19) % 1 if tono >= 0 else 0.78
    if 0.11 < otro < 0.52:      # amarillos y verdes se leen mal sobre claro: se gira hacia el otro lado
        otro = (tono - 0.19) % 1
    return QColor.fromHslF(otro, 0.65, 0.76 if oscuro else 0.34)


class BarraInicio(BarraFichas):
    """Inicio y lo que está abierto, a la izquierda; las demás secciones, a la derecha.

    El nombre de los chats va en el color de acento; el de los proyectos, en otro y con una carpeta."""

    def __init__(self, colores) -> None:
        super().__init__(colores, con_nueva=False)

    def _abiertas(self) -> int:
        return sum(f.tipo != "fija" for f in self.fichas)

    def anadir(self, f, cerrable) -> None:
        if f.tipo == "fija":
            super().anadir(f, cerrable)
            return
        i = 1 + self._abiertas()
        self.fichas.insert(i, f)
        self.insertTab(i, f.titulo)
        self.set_fija(i, not cerrable)
        self.pintar_ficha(f)

    def pintar_ficha(self, f) -> None:
        super().pintar_ficha(f)
        if f.tipo == "proyecto":
            self.setTabIcon(self.fichas.index(f), QIcon.fromTheme("folder"))
            self.setTabToolTip(self.fichas.index(f), f"Proyecto «{f.titulo}»")

    # El sitio que sobra queda detrás de lo abierto
    def _ultima(self) -> int:
        return min(self._abiertas(), self.count() - 1)

    def _sobra(self) -> int:
        return max(0, int(self._disponible() - sum(self._anchos())))

    def tabSizeHint(self, i):  # noqa: N802
        t = super().tabSizeHint(i)
        return QSize(t.width() + self._sobra(), t.height()) if i == self._ultima() else t

    def cuerpo(self, i):
        r = super().cuerpo(i)
        return r.adjusted(0, 0, -self._sobra(), 0) if i == self._ultima() else r

    def _pintar_contenido(self, p, i, col, activa):
        if i < len(self.fichas) and self.fichas[i].tipo != "fija":
            color = mezclar(self._c["accent"], self._c["text"], 0.25)
            if self.fichas[i].tipo == "proyecto":
                color = color_proyecto(self._c["accent"], QColor(self._c["bg"]).lightness() < 128)
            col = {**col, "texto": color, "tenue": color}
        super()._pintar_contenido(p, i, col, activa)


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

    def __init__(self, app, dialogo_cuenta) -> None:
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
        col.setMaximumWidth(960)
        h.addWidget(col, 1000)
        h.addStretch(1)
        v = QVBoxLayout(col)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(14)
        self.titulo = QLabel()
        self.titulo.setObjectName("bienvenida")
        self.titulo.setWordWrap(True)
        v.addWidget(self.titulo)

        # Con alguna IA conectada: a la izquierda los chats y a la derecha los proyectos
        self.caja, g = self._formulario("Chat nuevo", "Título")
        self.e_titulo = self._campo(g, "Si lo dejas vacío, será tu primera pregunta", self.abrir)
        g.addWidget(QLabel("IA"), 2, 0)
        self.cb_ia = QComboBox()
        self.cb_ia.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.cb_ia.activated.connect(lambda _i: self._elegir(self.cb_ia.currentText()))
        g.addWidget(self.cb_ia, 2, 1)
        self._boton(g, "Abrir chat", self.abrir)
        self.caja_proy, g = self._formulario("Proyecto nuevo", "Nombre")
        self.e_proyecto = self._campo(g, "Por ejemplo: Reforma de la casa", self.crear_proyecto)
        d = QLabel("Chats, archivos e instrucciones de un mismo tema.")
        d.setObjectName("tarjetadesc")
        d.setWordWrap(True)
        g.addWidget(d, 2, 0, 1, 2)
        self._boton(g, "Crear proyecto", self.crear_proyecto)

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
        self.msg.hide()
        v.addWidget(self.msg)

        self.recientes, self.v_recientes = _tarjeta("Conversaciones recientes")
        self.proyectos, self.v_proyectos = _tarjeta("Tus proyectos")
        columnas = QGridLayout()
        columnas.setSpacing(12)
        for c, (arriba, abajo) in enumerate(((self.caja, self.recientes), (self.caja_proy, self.proyectos))):
            columnas.addWidget(arriba, 0, c)
            columnas.addWidget(abajo, 1, c, Qt.AlignmentFlag.AlignTop)
            columnas.setColumnStretch(c, 1)
        v.addLayout(columnas)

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
        v.addStretch(1)

    @staticmethod
    def _formulario(titulo: str, campo: str) -> tuple[QFrame, QGridLayout]:
        f = QFrame()
        f.setObjectName("tarjeta")
        g = QGridLayout(f)
        g.setContentsMargins(14, 10, 14, 14)
        g.setHorizontalSpacing(12)
        g.setVerticalSpacing(10)
        t = QLabel(titulo)
        t.setObjectName("tarjetatitulo")
        g.addWidget(t, 0, 0, 1, 3)
        g.addWidget(QLabel(campo), 1, 0)
        g.setColumnStretch(1, 1)
        g.setRowStretch(3, 1)
        return f, g

    @staticmethod
    def _campo(g: QGridLayout, ayuda: str, al_entrar) -> QLineEdit:
        e = QLineEdit()
        e.setMaxLength(80)
        e.setPlaceholderText(ayuda)
        e.returnPressed.connect(al_entrar)
        g.addWidget(e, 1, 1, 1, 2)
        return e

    @staticmethod
    def _boton(g: QGridLayout, texto: str, al_clic) -> None:
        b = QPushButton(texto)
        b.setObjectName("primario")
        b.clicked.connect(lambda: al_clic())
        g.addWidget(b, 2, 2)

    # ---------- contenido
    def recargar(self) -> None:
        provs = [p["nombre"] for p in self.app.providers]
        hay = bool(provs)
        if self.prov not in provs:
            pref = self.app.settings.get("proveedor")
            self.prov = pref if pref in provs else provs[0] if provs else ""
        self.titulo.setText("¿Qué quieres abrir?" if hay else "Te damos la bienvenida a ConnorAi")
        self.cb_ia.clear()
        self.cb_ia.addItems(provs)
        self.cb_ia.setCurrentText(self.prov)
        self.caja.setVisible(hay)
        self.caja_proy.setVisible(hay)
        self.conectar.setVisible(not hay)
        if self.app.prov_error:
            self.decir(f"× {self.app.prov_error}")
        convs = T.list_conversations()
        self.guia.setVisible(not convs)
        self._rellenar(self.recientes, self.v_recientes, [
            (c["titulo"] or "Conversación", c["actualizada"][:10], "⋯", "Más opciones",
             lambda b, cid=c["id"]: self.app._menu_conv(cid, b), lambda cid=c["id"]: self.app.open_conversation(cid))
            for c in convs[:8]])
        proys = sorted(P.lista(), key=lambda d: d.get("actualizado", ""), reverse=True)
        self._rellenar(self.proyectos, self.v_proyectos, [
            (d["nombre"], "", "+", "Nueva conversación en este proyecto",
             lambda _b, pid=d["id"]: self.app.nueva_en_proyecto(pid), lambda pid=d["id"]: self.app.abrir_proyecto(pid),
             ("⋯", "Abrir, cambiar el nombre o eliminar el proyecto", lambda b, pid=d["id"]: self.app.menu_de_proyecto(
                 pid, b.mapToGlobal(b.rect().bottomLeft()))))
            for d in proys])

    @staticmethod
    def _rellenar(tarjeta: QFrame, v: QVBoxLayout, filas: list[tuple]) -> None:
        while v.count() > 1:
            w = v.takeAt(1).widget()
            w.hide()
            w.deleteLater()
        for titulo, detalle, boton, ayuda, al_boton, al_clic, *mas in filas:
            f = Fila(titulo, detalle, boton, ayuda, al_boton, *mas)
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
        self.e_titulo.setFocus()

    # ---------- abrir un chat
    def abrir(self) -> None:
        titulo = " ".join(self.e_titulo.text().split())
        self.e_titulo.clear()
        self.decir("")
        self.app.new_conversation(silencio=True)
        if self.app.cb_prov.currentText() != self.prov:
            self.app.cb_prov.setCurrentText(self.prov)
        if titulo:
            p = self.app.pestana_chat_actual
            p.titulo_personalizado = True
            p.set_titulo(titulo)

    def crear_proyecto(self) -> None:
        nombre = self.e_proyecto.text()
        if not nombre.strip():
            self.e_proyecto.setFocus()
            return
        pid = self.app.nuevo_proyecto(nombre)
        if pid:
            self.e_proyecto.clear()
            self.app.abrir_proyecto(pid)

    def _elegir(self, nombre: str) -> None:
        self.prov = nombre

    # ---------- conectar la primera IA
    def _con_clave(self) -> None:
        self.app._ir_a_fija("proveedores")
        self.app.prov_panel._nuevo_proveedor()

    def _conectar(self, cmd: str) -> None:
        nombre = cuentas.NOMBRES[cmd]
        if not instalar_ia.asegurar(self, cmd):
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
        self.decir(f"√ {cuentas.NOMBRES[cmd]} está listo. Ya puedes abrir tu primer chat.", "ok")
        self.e_titulo.setFocus()
