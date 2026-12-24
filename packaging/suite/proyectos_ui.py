"""Pestaña Proyectos de ConnorAi y lo que la une con las conversaciones."""
import threading
from pathlib import Path

import proyectos as P
import termia as T
from PySide6.QtCore import QObject, QPoint, QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QFileDialog, QFrame, QHBoxLayout, QInputDialog, QLabel,
                               QListWidget, QListWidgetItem, QMenu, QMessageBox, QPlainTextEdit, QProgressBar,
                               QPushButton, QScrollArea, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget)


def fmt_tokens(n: int) -> str:
    return f"{n / 1000:.1f}".replace(".", ",") + " mil" if n >= 1000 else str(n)


class Fila(QWidget):
    """Una línea de una lista: título, detalle y un botón a la derecha."""
    clic = Signal()

    def __init__(self, titulo: str, detalle: str, boton: str, ayuda: str, al_boton) -> None:
        super().__init__()
        self.titulo = titulo
        h = QHBoxLayout(self)
        h.setContentsMargins(10, 0, 4, 0)
        h.setSpacing(8)
        self.lbl = QLabel(titulo)
        self.lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        h.addWidget(self.lbl, 1)
        if detalle:
            d = QLabel(detalle)
            d.setObjectName("estado")
            d.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            h.addWidget(d)
        b = QPushButton(boton)
        b.setObjectName("icono")
        b.setFixedSize(28, 26)
        b.setToolTip(ayuda)
        b.clicked.connect(lambda: al_boton(b))
        h.addWidget(b)

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self.lbl.setText(self.lbl.fontMetrics().elidedText(self.titulo, Qt.TextElideMode.ElideMiddle,
                                                           max(20, self.lbl.width())))

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clic.emit()
        super().mouseReleaseEvent(e)


def _lista() -> QListWidget:
    w = QListWidget()
    w.setObjectName("listaconvs")
    w.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
    w.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    w.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
    w.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    return w


def _poner(lista: QListWidget, fila: Fila) -> None:
    it = QListWidgetItem()
    it.setSizeHint(QSize(10, 36))
    lista.addItem(it)
    lista.setItemWidget(it, fila)


def _tarjeta(titulo: str, ayuda: str) -> tuple[QFrame, QVBoxLayout, QHBoxLayout]:
    f = QFrame()
    f.setObjectName("tarjeta")
    v = QVBoxLayout(f)
    v.setContentsMargins(14, 10, 14, 12)
    v.setSpacing(6)
    cab = QHBoxLayout()
    t = QLabel(titulo)
    t.setObjectName("tarjetatitulo")
    cab.addWidget(t)
    cab.addStretch(1)
    v.addLayout(cab)
    d = QLabel(ayuda)
    d.setObjectName("tarjetadesc")
    d.setWordWrap(True)
    v.addWidget(d)
    return f, v, cab


class ProyectosPanel(QWidget):
    anadidos = Signal(str, list)

    def __init__(self, app) -> None:
        super().__init__()
        self.app = app
        self.pid = ""
        self._cargando = self._pendiente = False
        self.setAcceptDrops(True)
        self.anadidos.connect(self._archivos_anadidos)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        izq = QFrame()
        izq.setObjectName("lateral")
        izq.setFixedWidth(200)
        iv = QVBoxLayout(izq)
        iv.setContentsMargins(8, 12, 8, 10)
        iv.setSpacing(6)
        cab = QHBoxLayout()
        s = QLabel("PROYECTOS")
        s.setObjectName("seccion")
        cab.addWidget(s)
        cab.addStretch(1)
        b = QPushButton("+")
        b.setObjectName("secundario")
        b.setFixedSize(28, 28)
        b.setStyleSheet("padding: 0;")
        b.setToolTip("Nuevo proyecto")
        b.clicked.connect(lambda: self.nuevo())
        cab.addWidget(b)
        iv.addLayout(cab)
        self.lb = QListWidget()
        self.lb.setObjectName("provlista")
        self.lb.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.lb.currentItemChanged.connect(lambda it, _a: self.elegir(it.data(Qt.ItemDataRole.UserRole) if it else ""))
        self.lb.setStyleSheet("#provlista::item { padding: 0 10px; }")
        iv.addWidget(self.lb, 1)
        h.addWidget(izq)
        self.pila = QStackedWidget()
        h.addWidget(self.pila, 1)

        vacia = QWidget()
        v = QVBoxLayout(vacia)
        v.setContentsMargins(40, 24, 40, 24)
        v.setSpacing(10)
        v.addStretch(1)
        t = QLabel("Junta en un proyecto las conversaciones de un mismo tema")
        t.setObjectName("bienvenida")
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        t.setWordWrap(True)
        v.addWidget(t)
        t = QLabel("Sus instrucciones, su memoria y sus archivos llegan a la IA en cada conversación, uses Claude, "
                   "ChatGPT, Gemini o cualquier otra.")
        t.setObjectName("sub")
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        t.setWordWrap(True)
        v.addWidget(t)
        b = QPushButton("Nuevo proyecto")
        b.setObjectName("primario")
        b.clicked.connect(lambda: self.nuevo())
        v.addSpacing(6)
        v.addWidget(b, 0, Qt.AlignmentFlag.AlignHCenter)
        v.addStretch(1)
        self.pila.addWidget(vacia)

        pag = QWidget()
        v = QVBoxLayout(pag)
        v.setContentsMargins(16, 12, 16, 12)
        v.setSpacing(10)
        cab = QHBoxLayout()
        cab.setSpacing(8)
        self.lbl_nombre = QLabel()
        self.lbl_nombre.setObjectName("titulopagina")
        self.lbl_nombre.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        cab.addWidget(self.lbl_nombre, 1)
        self.b_mas = QPushButton("⋯")
        self.b_mas.setObjectName("icono")
        self.b_mas.setFixedSize(30, 28)
        self.b_mas.setToolTip("Cambiar el nombre o borrar el proyecto")
        self.b_mas.clicked.connect(self._menu)
        cab.addWidget(self.b_mas)
        b = QPushButton("Nueva conversación")
        b.setObjectName("primario")
        b.clicked.connect(lambda: self.app.nueva_en_proyecto(self.pid))
        cab.addWidget(b)
        v.addLayout(cab)
        self.lbl_uso = QLabel()
        self.lbl_uso.setObjectName("estado")
        self.lbl_uso.setWordWrap(True)
        v.addWidget(self.lbl_uso)
        cols = QHBoxLayout()
        cols.setSpacing(12)
        f, cv, _cab = _tarjeta("Conversaciones", "Para traer una que ya tengas: en Historial, ⋯ → Proyecto.")
        self.lista_convs = _lista()
        cv.addWidget(self.lista_convs, 1)
        self.sin_convs = QLabel("Todavía no hay conversaciones en este proyecto.")
        self.sin_convs.setObjectName("estado")
        cv.addWidget(self.sin_convs)
        cv.addStretch(0)
        cols.addWidget(f, 5)
        caja = QWidget()
        caja.setObjectName("paginaajustes")
        der = QVBoxLayout(caja)
        der.setContentsMargins(0, 0, 0, 0)
        der.setSpacing(10)
        rollo = QScrollArea()
        rollo.setWidgetResizable(True)
        rollo.setFrameShape(QFrame.Shape.NoFrame)
        rollo.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        rollo.setWidget(caja)
        self.textos: dict[str, QPlainTextEdit] = {}
        for clave, titulo, ayuda, hueco in (
                ("instrucciones", "Instrucciones", "Cómo quieres que trabaje la IA en este proyecto.",
                 "Por ejemplo: responde breve y con ejemplos en Python."),
                ("memoria", "Memoria", "Lo que debe recordar entre conversaciones.", "Escríbelo o, en una conversación, usa ⋯ → Guardar en la memoria.")):
            f, cv, _cab = _tarjeta(titulo, ayuda)
            e = QPlainTextEdit()
            e.setObjectName("proyTexto")
            e.setPlaceholderText(hueco)
            e.setMinimumHeight(74)
            e.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
            e.setTabChangesFocus(True)
            e.textChanged.connect(self._escrito)
            cv.addWidget(e, 1)
            self.textos[clave] = e
            f.setMinimumHeight(150)
            der.addWidget(f, 1)
        f, cv, cab = _tarjeta("Archivos", "Añádelos o arrástralos aquí. Se actualizan solos si cambias el original.")
        self.b_archivos = QPushButton("Añadir…")
        self.b_archivos.setObjectName("secundario")
        self.b_archivos.clicked.connect(self._elegir_archivos)
        cab.addWidget(self.b_archivos)
        self.lista_arch = _lista()
        self.lista_arch.setMinimumHeight(84)
        self.lista_arch.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
        cv.addWidget(self.lista_arch, 1)
        self.barra = QProgressBar()
        self.barra.setObjectName("proyBarra")
        self.barra.setTextVisible(False)
        self.barra.setFixedHeight(4)
        cv.addWidget(self.barra)
        self.lbl_arch = QLabel()
        self.lbl_arch.setObjectName("estado")
        self.lbl_arch.setWordWrap(True)
        cv.addWidget(self.lbl_arch)
        f.setMinimumHeight(236)
        der.addWidget(f, 2)
        cols.addWidget(rollo, 6)
        v.addLayout(cols, 1)
        self.msg = QLabel()
        self.msg.setObjectName("mensaje")
        self.msg.setWordWrap(True)
        self.msg.hide()
        v.addWidget(self.msg)
        self.pila.addWidget(pag)
        self.guardar_luego = QTimer(self)
        self.guardar_luego.setSingleShot(True)
        self.guardar_luego.setInterval(500)
        self.guardar_luego.timeout.connect(self.guardar_textos)
        self.recargar()

    # ---------- lista
    def recargar(self, elegir: str | None = None) -> None:
        self.guardar_textos()
        pid = elegir or self.pid
        todos = P.lista()
        self.lb.blockSignals(True)
        self.lb.clear()
        fila = 0 if todos else -1
        for i, d in enumerate(todos):
            it = QListWidgetItem(d["nombre"])
            it.setData(Qt.ItemDataRole.UserRole, d["id"])
            it.setToolTip(d["nombre"])
            it.setSizeHint(QSize(10, 38))
            self.lb.addItem(it)
            if d["id"] == pid:
                fila = i
        self.lb.setCurrentRow(fila)
        self.lb.blockSignals(False)
        self.elegir(todos[fila]["id"] if todos else "")

    def decir(self, txt: str, tipo: str = "err") -> None:
        self.msg.setProperty("tipo", tipo)
        self.msg.setText(txt)
        self.msg.setVisible(bool(txt))
        self.msg.style().unpolish(self.msg)
        self.msg.style().polish(self.msg)

    def elegir(self, pid: str) -> None:
        self.guardar_textos()
        if pid != self.pid:
            self.decir("")
        d = P.cargar(pid)
        self.pid = pid if d else ""
        self.pila.setCurrentIndex(1 if d else 0)
        if not d:
            return
        self._cargando = True
        self.lbl_nombre.setText(d["nombre"])
        for k, e in self.textos.items():
            if e.toPlainText() != d[k]:
                e.setPlainText(d[k])
        self._cargando = False
        self._pintar_archivos(d)
        self.lista_convs.clear()
        convs = P.conversaciones(pid)
        for c in convs:
            f = Fila(("★ " if c.get("favorito") else "") + (c["titulo"] or "Conversación"), c["actualizada"][:10], "⋯",
                     "Abrir, cambiar el nombre, mover, exportar o borrar", lambda b, cid=c["id"]: self.app._menu_conv(cid, b))
            f.clic.connect(lambda cid=c["id"]: self.app.open_conversation(cid))
            f.setCursor(Qt.CursorShape.PointingHandCursor)
            f.setToolTip(f"{c['titulo']}\n{c.get('proveedor', '')} · {c.get('modelo', '')}\n{c['actualizada']}")
            _poner(self.lista_convs, f)
        self.lista_convs.setVisible(bool(convs))
        self.sin_convs.setVisible(not convs)

    def _pintar_archivos(self, d: dict) -> None:
        self.lista_arch.clear()
        for a in d["archivos"]:
            f = Fila(a["nombre"], fmt_tokens(a.get("tokens", 0)) + " tokens", "×", "Quitar del proyecto",
                     lambda _b, aid=a["id"]: self._quitar(aid))
            f.setToolTip(a.get("ruta") or a["nombre"])
            _poner(self.lista_arch, f)
        self.lista_arch.setVisible(bool(d["archivos"]))
        self._pintar_uso(d)

    def _contexto_modelo(self) -> int | None:
        return self.app.contexto_del_modelo()

    def _pintar_uso(self, d: dict) -> None:
        total, tope = P.tokens_archivos(d), P.presupuesto(self._contexto_modelo())
        self.barra.setRange(0, tope)
        self.barra.setValue(min(total, tope))
        self.barra.setVisible(bool(d["archivos"]))
        if not d["archivos"]:
            self.lbl_arch.setText("Sin archivos.")
        elif total <= tope:
            self.lbl_arch.setText(f"{fmt_tokens(total)} de {fmt_tokens(tope)} tokens: caben enteros.")
        else:
            self.lbl_arch.setText(f"Ocupan {fmt_tokens(total)} tokens y caben {fmt_tokens(tope)}: la IA recibe las "
                                  "partes que más tienen que ver con cada pregunta.")
        n = P.tokens_enviados(d["id"], self._contexto_modelo())
        self.lbl_uso.setText(f"Este proyecto añade unos {fmt_tokens(n)} tokens a cada mensaje." if n else
                             "Escribe unas instrucciones o añade archivos para darle contexto a la IA.")

    # ---------- cambios
    def _escrito(self) -> None:
        if not self._cargando:
            self._pendiente = True
            self.guardar_luego.start()

    def guardar_textos(self) -> None:
        if not self._pendiente:     # el temporizador ya no está activo cuando salta: hace falta la marca
            return
        self._pendiente = False
        self.guardar_luego.stop()
        try:
            d = P.cambiar(self.pid, **{k: e.toPlainText() for k, e in self.textos.items()})
        except OSError as e:
            self._pendiente = True
            self.decir(f"No se ha podido guardar: {e}")
            return
        if d:
            self._pintar_uso(d)

    def nuevo(self) -> str:
        nombre, ok = QInputDialog.getText(self, "Nuevo proyecto", "Nombre del proyecto:")
        if not ok or not nombre.strip():
            return ""
        try:
            d = P.crear(nombre)
        except OSError as e:
            QMessageBox.warning(self, "Nuevo proyecto", f"No se ha podido crear: {e}")
            return ""
        self.recargar(d["id"])
        self.textos["instrucciones"].setFocus()
        return d["id"]

    def _menu(self) -> None:
        m = QMenu(self)
        m.addAction("Cambiar el nombre…").triggered.connect(lambda: self._renombrar())
        m.addSeparator()
        m.addAction("Borrar proyecto…").triggered.connect(lambda: self._borrar())
        m.exec(self.b_mas.mapToGlobal(QPoint(0, self.b_mas.height())))

    def _renombrar(self) -> None:
        d = P.cargar(self.pid)
        nombre, ok = QInputDialog.getText(self, "Cambiar nombre", "Nombre del proyecto:", text=d["nombre"] if d else "")
        if d and ok and nombre.strip():
            P.cambiar(self.pid, nombre=nombre.strip()[:80])
            self.recargar()

    def _borrar(self) -> None:
        d = P.cargar(self.pid)
        if not d:
            return
        r = QMessageBox.question(
            self, "Borrar proyecto", f"¿Borrar «{d['nombre']}»?\n\nSe borran sus instrucciones y su memoria, y no se "
            "pueden recuperar. Las conversaciones se quedan en el Historial y tus archivos originales no se tocan.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
        if r != QMessageBox.StandardButton.Yes:
            return
        self._pendiente = False
        self.guardar_luego.stop()
        pid, self.pid = self.pid, ""
        self.app.soltar_proyecto(pid)
        P.borrar(pid)
        self.recargar()
        self.app.refresh_conversations()

    # ---------- archivos
    def _elegir_archivos(self) -> None:
        rutas, _ = QFileDialog.getOpenFileNames(self, "Añadir archivos al proyecto", str(T.docs_dir()))
        self.anadir([Path(r) for r in rutas])

    def anadir(self, rutas: list[Path]) -> None:
        if not rutas or not self.pid:
            return
        pid = self.pid
        self.b_archivos.setEnabled(False)
        self.decir("Leyendo los archivos…", "dim")

        def work():
            errores = []
            for r in rutas:
                try:
                    P.anadir_archivo(pid, r)
                except T.ToolError as e:
                    errores.append(str(e))
                except OSError as e:
                    errores.append(f"No se puede leer {r.name}: {e}")
            try:
                self.anadidos.emit(pid, errores)
            except RuntimeError:
                pass    # se ha cerrado la ventana
        threading.Thread(target=work, daemon=True).start()

    def _archivos_anadidos(self, pid: str, errores: list) -> None:
        self.b_archivos.setEnabled(True)
        self.decir("\n".join(errores))
        d = P.cargar(self.pid)
        if d and pid == self.pid:
            self._pintar_archivos(d)

    def _quitar(self, aid: str) -> None:
        P.quitar_archivo(self.pid, aid)
        d = P.cargar(self.pid)
        if d:
            QTimer.singleShot(0, lambda: self._pintar_archivos(d))

    def dragEnterEvent(self, e) -> None:  # noqa: N802
        if self.pid and e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e) -> None:  # noqa: N802
        self.anadir([Path(u.toLocalFile()) for u in e.mimeData().urls() if u.isLocalFile()])
        e.acceptProposedAction()

    def hideEvent(self, e) -> None:  # noqa: N802
        self.guardar_textos()
        super().hideEvent(e)


class DialogoMemoria(QDialog):
    """Resumen hecho por la IA, para repasarlo antes de guardarlo en la memoria del proyecto."""

    def __init__(self, padre, nombre: str, texto: str) -> None:
        super().__init__(padre)
        self.setWindowTitle("Guardar en la memoria")
        self.resize(560, 380)
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 16, 20, 16)
        v.setSpacing(10)
        t = QLabel(f"Se añadirá a la memoria de «{nombre}». Cambia o quita lo que quieras.")
        t.setWordWrap(True)
        v.addWidget(t)
        self.e = QPlainTextEdit(texto)
        self.e.setObjectName("proyTexto")
        v.addWidget(self.e, 1)
        h = QHBoxLayout()
        h.addStretch(1)
        for txt, nombre_b, fn in (("Cancelar", "secundario", self.reject), ("Guardar", "primario", self.accept)):
            b = QPushButton(txt)
            b.setObjectName(nombre_b)
            b.clicked.connect(fn)
            h.addWidget(b)
        v.addLayout(h)


class _Aviso(QObject):
    listo = Signal(str, str, str)


class ConProyectos:
    """Lo que añade la ventana principal: el proyecto de cada conversación."""

    def contexto_del_modelo(self) -> int | None:
        return P.contexto_de(self.current_provider(), self.current_model())

    def nueva_en_proyecto(self, pid: str) -> None:
        self.new_conversation()
        self.sesion_actual.proyecto = pid
        self.pintar_proyecto()

    def pintar_proyecto(self) -> None:
        """Nombre del proyecto junto al modelo, en la caja de escritura."""
        d = P.cargar(getattr(self.sesion_actual, "proyecto", ""))
        nombre = d["nombre"] if d else ""
        corto = nombre if len(nombre) <= 24 else nombre[:23] + "…"
        if self.b_proyecto.text() != corto:
            self.b_proyecto.setText(corto)
            self.b_proyecto.setToolTip(f"Proyecto «{nombre}»: esta conversación usa sus instrucciones, memoria y archivos")
        if self.b_proyecto.isHidden() == bool(d):
            self.b_proyecto.setVisible(bool(d))

    def abrir_proyecto(self, pid: str) -> None:
        self.proyectos.recargar(pid)
        self._ir_a_fija("proyectos")

    def menu_proyecto(self, m: QMenu, actual: str, poner) -> None:
        """Añade al menú el submenú «Proyecto», con el que tiene la conversación marcado."""
        sub = m.addMenu("Proyecto")
        for d in P.lista():
            a = sub.addAction(d["nombre"].replace("&", "&&"))
            a.setCheckable(True)
            a.setChecked(d["id"] == actual)
            a.triggered.connect(lambda _=False, pid=d["id"]: poner(pid))
        if not sub.isEmpty():
            sub.addSeparator()
        if actual:
            sub.addAction("Quitar del proyecto").triggered.connect(lambda: poner(""))

        def nuevo():
            pid = self.proyectos.nuevo()
            if pid:
                poner(pid)
        sub.addAction("Nuevo proyecto…").triggered.connect(nuevo)

    def mover_a_proyecto(self, cid: str | None, pid: str) -> None:
        """Cambia el proyecto de una conversación guardada o, sin «cid», de la que está abierta."""
        s = self.sesion_actual
        for p in self.pestanas_chat:
            if cid and p.sesion is not None and p.sesion.conv_id == cid:
                p.sesion.proyecto = pid
        if not cid:
            s.proyecto = pid
            cid = s.conv_id
        if cid:
            P.poner_en_conversacion(cid, pid)
        self.pintar_proyecto()
        self.actualizar_contexto()
        self.refresh_conversations()
        if self.proyectos.isVisible():
            QTimer.singleShot(0, self.proyectos.recargar)

    def soltar_proyecto(self, pid: str) -> None:
        for p in self.pestanas_chat:
            if p.sesion is not None and p.sesion.proyecto == pid:
                p.sesion.proyecto = ""
        self.pintar_proyecto()

    def menu_del_proyecto(self) -> None:
        pid = self.sesion_actual.proyecto
        m = QMenu(self)
        m.addAction("Abrir el proyecto").triggered.connect(lambda: self.abrir_proyecto(pid))
        m.addAction("Guardar en la memoria…").triggered.connect(lambda: self.guardar_en_memoria())
        m.addSeparator()
        m.addAction("Quitar del proyecto").triggered.connect(lambda: self.mover_a_proyecto(None, ""))
        m.exec(self.b_proyecto.mapToGlobal(QPoint(0, -m.sizeHint().height() - 4)))

    def guardar_en_memoria(self) -> None:
        """Pide a la IA de la conversación un resumen y lo enseña antes de guardarlo."""
        s, p, modelo = self.sesion_actual, self.current_provider(), self.current_model()
        d = P.cargar(s.proyecto)
        if not d or not p or not modelo:
            return
        if s.busy or not s.history:
            self.set_status("Espera a que termine la respuesta." if s.busy else "Todavía no hay nada que recordar.")
            return
        if getattr(self, "_memoria_en_curso", False):
            return
        self._memoria_en_curso = True
        if not hasattr(self, "_aviso_memoria"):
            self._aviso_memoria = _Aviso()
            self._aviso_memoria.listo.connect(self._memoria_lista)
        self.set_status("Resumiendo la conversación para la memoria del proyecto…")
        historial, prov = list(s.history), T.Provider(p)

        def work():
            txt = err = ""
            try:
                txt = P.resumir(prov, modelo, historial, d["memoria"], lambda: False)
            except Exception as e:
                err = str(e)
            self._aviso_memoria.listo.emit(d["id"], txt, err)
        threading.Thread(target=work, daemon=True).start()

    def _memoria_lista(self, pid: str, txt: str, err: str) -> None:
        self._memoria_en_curso = False
        d = P.cargar(pid)
        if err or not txt or not d:
            self.set_status(f"No se ha podido resumir: {err.splitlines()[0]}" if err else "No se ha podido resumir.")
            return
        self.set_status("")
        dlg = DialogoMemoria(self, d["nombre"], txt)
        if dlg.exec() != QDialog.DialogCode.Accepted or not dlg.e.toPlainText().strip():
            return
        self.proyectos.guardar_textos()
        memoria = (P.cargar(pid) or d)["memoria"].rstrip()
        P.cambiar(pid, memoria=(memoria + "\n" if memoria else "") + dlg.e.toPlainText().strip())
        self.proyectos.recargar()
        self.set_status(f"Guardado en la memoria de «{d['nombre']}».")
