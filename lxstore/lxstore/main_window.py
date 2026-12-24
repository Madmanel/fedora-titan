"""Ventana principal: barra superior, navegación entre páginas y avisos."""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from titan_common import BarraPestanas

from . import APP_DESKTOP_ID, APP_NAME, APP_SUMMARY, APP_VERSION, icons, motor
from .context import AppContext
from .images import app_pixmap
from .models import AppEntry, CATEGORY_BY_ID, UpdateItem
from .pages.category import CategoryPage
from .pages.detail import DetailPage
from .pages.home import HomePage
from .pages.installed import InstalledPage
from .pages.search import SearchPage
from .pages.system_packages import SystemPackagesPage
from .pages.updates import UpdatesPage
from .widgets import ElidedLabel, TaskBar, Toast, icon_button, make_button, make_label


# ---------------------------------------------------------------------------
# Campo de búsqueda y barra superior
# ---------------------------------------------------------------------------


class SearchEntry(QLineEdit):
    def __init__(self, ctx: AppContext, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.ctx = ctx
        self.setObjectName("SearchEntry")
        self.setPlaceholderText("Buscar aplicaciones…")
        self.setClearButtonEnabled(False)
        self.addAction(icons.icon("search", ctx.theme.muted, 16), QLineEdit.ActionPosition.LeadingPosition)
        self.clear_action = self.addAction(icons.icon("close", ctx.theme.muted, 14),
                                           QLineEdit.ActionPosition.TrailingPosition)
        self.clear_action.setToolTip("Borrar búsqueda")
        self.clear_action.setVisible(False)
        self.clear_action.triggered.connect(self._clear_text)
        self.textChanged.connect(lambda text: self.clear_action.setVisible(bool(text)))
        self.setFixedWidth(270)
        self.setFixedHeight(30)
        self.setAccessibleName("Buscar aplicaciones")

    def _clear_text(self) -> None:
        self.clear()
        self.setFocus(Qt.FocusReason.ShortcutFocusReason)

    def set_text_silently(self, text: str) -> None:
        self.blockSignals(True)
        self.setText(text)
        self.blockSignals(False)
        self.clear_action.setVisible(bool(text))


class HeaderBar(QFrame):
    back_clicked = Signal()
    forward_clicked = Signal()
    home_clicked = Signal()
    search_changed = Signal(str)
    search_submitted = Signal()
    updates_clicked = Signal()
    installed_clicked = Signal()
    menu_action = Signal(str)

    def __init__(self, ctx: AppContext, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.ctx = ctx
        self.setObjectName("HeaderBar")
        self.setFixedHeight(46)
        theme = ctx.theme

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 0, 10, 0)
        layout.setSpacing(2)

        self.back_btn = icon_button("back", theme.text, tooltip="Atrás (Alt+Izquierda)",
                                    disabled_color=theme.border_strong)
        self.forward_btn = icon_button("forward", theme.text, tooltip="Adelante (Alt+Derecha)",
                                       disabled_color=theme.border_strong)
        self.back_btn.clicked.connect(self.back_clicked)
        self.forward_btn.clicked.connect(self.forward_clicked)
        layout.addWidget(self.back_btn)
        layout.addWidget(self.forward_btn)
        layout.addSpacing(3)

        # Secciones principales, siempre a la vista
        # (pestañas estilo Chrome, comunes a todas las apps; la cabecera es la tira)
        self.tabs = BarraPestanas(self, colores=lambda: (theme.bg, theme.text, theme.muted))
        self.tabs.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.sections: list[str] = []
        self._signals = []
        for key, text, icon_name, tip, signal in (
            ("home", "Explorar", "home", "Ir al inicio", self.home_clicked),
            ("installed", "Instaladas", "package", "Aplicaciones instaladas", self.installed_clicked),
            ("updates", "Actualizaciones", "updates", "Ver actualizaciones disponibles (F5)", self.updates_clicked),
        ):
            i = self.tabs.addTab(icons.icon(icon_name, theme.muted, 16), text)
            self.tabs.setTabToolTip(i, tip)
            self.sections.append(key)
            self._signals.append(signal)
        self.tabs.currentChanged.connect(self._section_changed)
        self.tabs.tabBarClicked.connect(self._section_clicked)
        layout.addWidget(self.tabs, 1, Qt.AlignmentFlag.AlignBottom)
        self.search = SearchEntry(ctx, self)
        self.search.textEdited.connect(self.search_changed)
        self.search.returnPressed.connect(self.search_submitted)
        layout.addWidget(self.search, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addSpacing(4)

        self.menu_btn = icon_button("menu", theme.text, tooltip="Menú principal")
        self.menu_btn.clicked.connect(self._open_menu)
        layout.addWidget(self.menu_btn)

        self.menu = QMenu(self)
        self._add_menu_action("refresh", "Actualizar catálogo", "refresh")
        self._add_menu_action("packages", "Paquetes del sistema…", "package")
        self.menu.addSeparator()
        self._add_menu_action("prefs", "Preferencias…", "sliders")
        self._add_menu_action("shortcuts", "Atajos de teclado", "info")
        self.menu.addSeparator()
        self._add_menu_action("about", f"Acerca de {APP_NAME}", "info")
        self.menu.addSeparator()
        self._add_menu_action("quit", "Salir", "close")

        self.set_state(False, False, "home")
        self.set_updates(0, False, False)

    def _add_menu_action(self, key: str, text: str, icon_name: str) -> None:
        action = QAction(icons.icon(icon_name, self.ctx.theme.text, 14), text, self.menu)
        action.triggered.connect(lambda checked=False, k=key: self.menu_action.emit(k))
        self.menu.addAction(action)

    def _open_menu(self) -> None:
        pos = self.menu_btn.mapToGlobal(self.menu_btn.rect().bottomLeft())
        size = self.menu.sizeHint()
        pos.setX(pos.x() + self.menu_btn.width() - size.width())
        pos.setY(pos.y() + 4)
        self.menu.popup(pos)

    def set_state(self, can_back: bool, can_forward: bool, section: str) -> None:
        self.back_btn.setEnabled(can_back)
        self.forward_btn.setEnabled(can_forward)
        activa = section in self.sections
        self.tabs.set_sin_activa(not activa)
        if activa:
            self.tabs.blockSignals(True)
            self.tabs.setCurrentIndex(self.sections.index(section))
            self.tabs.blockSignals(False)

    def _section_changed(self, i: int) -> None:
        if i >= 0:
            self._signals[i].emit()

    def _section_clicked(self, i: int) -> None:
        # Pulsar la que ya era la actual (desde una ficha o una búsqueda) también lleva a ella
        if i >= 0 and i == self.tabs.currentIndex():
            self._signals[i].emit()

    def set_updates(self, count: int, checking: bool, has_tasks: bool) -> None:
        i = self.sections.index("updates")
        self.tabs.setTabText(i, f"Actualizaciones ({count})" if count else "Actualizaciones")
        self.tabs.setTabToolTip(i, "Buscando actualizaciones…" if checking else "Ver actualizaciones disponibles (F5)")


# ---------------------------------------------------------------------------
# Diálogo «Acerca de»
# ---------------------------------------------------------------------------


class AboutDialog(QDialog):
    def __init__(self, ctx: AppContext, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowTitle(f"Acerca de {APP_NAME}")
        self.setModal(True)
        self.setMinimumWidth(400)
        theme = ctx.theme
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(6)
        layout.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)

        icon_label = QLabel(self)
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_label.setPixmap(icons.app_icon_pixmap(72, theme.accent, theme.accent.lighter(125)))
        layout.addWidget(icon_label, 0, Qt.AlignmentFlag.AlignHCenter)
        title = make_label(APP_NAME, "h2", align=Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(title)
        version = make_label(f"Versión {APP_VERSION}", "caption", align=Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(version)
        summary = make_label(APP_SUMMARY + ". Una alternativa ligera a GNOME Software, hecha con Qt.", "body", wrap=True, align=Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(summary)
        layout.addSpacing(6)

        stats = ctx.store.catalog.stats() if ctx.store.catalog is not None else {}
        total = sum(stats.values())
        fp_version = ""
        try:
            from . import backends
            proc = backends.run_cmd(["flatpak", "--version"], timeout=5)
            fp_version = (proc.stdout or "").strip()
        except Exception:
            fp_version = ""

        rows = [
            ("Aplicaciones en el catálogo", f"{total:,}".replace(",", ".")),
            ("Flathub", f"{stats.get('flathub', 0):,}".replace(",", ".")),
            ("Fedora Flatpak", f"{stats.get('fedora-flatpak', 0):,}".replace(",", ".")),
            (f"Paquetes de {motor.DISTRO} ({motor.FORMATO})", f"{stats.get('dnf', 0):,}".replace(",", ".")),
        ]
        if fp_version:
            rows.append(("Flatpak", fp_version))
        rows.append(("Interfaz", "PySide6 / Qt 6"))
        rows.append((f"Instalación de {motor.FORMATO}", motor.INSTALACION))

        card = QFrame(self)
        card.setObjectName("InfoCard")
        grid = QVBoxLayout(card)
        grid.setContentsMargins(16, 10, 16, 10)
        grid.setSpacing(6)
        for label, value in rows:
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            lbl = make_label(label, "muted")
            val = make_label(value, "body")
            val.setStyleSheet("")
            val.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            row.addWidget(lbl)
            row.addStretch(1)
            row.addWidget(val)
            grid.addLayout(row)
        layout.addWidget(card)
        layout.addSpacing(6)
        close_btn = make_button("Cerrar", "primary", theme=theme)
        close_btn.clicked.connect(self.accept)
        close_btn.setDefault(True)
        layout.addWidget(close_btn, 0, Qt.AlignmentFlag.AlignHCenter)


# ---------------------------------------------------------------------------
# Ventana principal
# ---------------------------------------------------------------------------


class MainWindow(QMainWindow):
    def __init__(self, ctx: AppContext, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.ctx = ctx
        self.store = ctx.store
        self.setObjectName("MainWindow")
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(icons.app_icon(ctx.theme.accent, ctx.theme.accent.lighter(125)))
        self.resize(1000, 660)
        self.setMinimumSize(780, 520)

        central = QWidget(self)
        central.setObjectName("Central")
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.header = HeaderBar(ctx, central)
        root.addWidget(self.header)

        self.stack = QStackedWidget(central)
        root.addWidget(self.stack, 1)

        self.home_page = HomePage(ctx, self.stack)
        self.search_page = SearchPage(ctx, self.stack)
        self.category_page = CategoryPage(ctx, self.stack)
        self.detail_page = DetailPage(ctx, self.stack)
        self.installed_page = InstalledPage(ctx, self.stack)
        self.updates_page = UpdatesPage(ctx, self.stack)
        self.packages_page = SystemPackagesPage(ctx, self.stack)
        for page in (self.home_page, self.search_page, self.category_page, self.detail_page,
                     self.installed_page, self.updates_page, self.packages_page):
            self.stack.addWidget(page)

        self.task_bar = TaskBar(ctx, central)
        root.addWidget(self.task_bar)
        self.setCentralWidget(central)

        central.task_bar = self.task_bar   # el aviso se coloca por encima de esta barra
        self.toast = Toast(ctx, central)
        central.setFocus()   # sin marco de foco en la primera pestaña al abrir

        # Navegación
        self.history: list[tuple] = []
        self.history_index = -1
        self._previewing = False
        self.store.key_requested.connect(self._on_key_requested)

        # Señales de la barra superior
        self.header.back_clicked.connect(self.go_back)
        self.header.forward_clicked.connect(self.go_forward)
        self.header.home_clicked.connect(self.go_home)
        self.header.search_changed.connect(self._on_search_changed)
        self.header.search_submitted.connect(self._on_search_submitted)
        self.header.updates_clicked.connect(lambda: self.navigate(("updates",)))
        self.header.installed_clicked.connect(lambda: self.navigate(("installed",)))
        self.header.menu_action.connect(self._on_menu_action)
        self.header.search.installEventFilter(self)

        # Señales de las páginas
        self.home_page.category_selected.connect(lambda cid: self.navigate(("category", cid)))
        self.home_page.entry_activated.connect(self.open_detail)
        self.home_page.entry_action.connect(self.handle_entry_action)

        self.search_page.entry_activated.connect(self.open_detail)
        self.search_page.entry_action.connect(self.handle_entry_action)
        self.search_page.suggestion_clicked.connect(self._on_suggestion)
        self.search_page.first_result_activated.connect(self.open_detail)

        self.category_page.entry_activated.connect(self.open_detail)

        self.detail_page.entry_action.connect(self.handle_entry_action)

        self.installed_page.entry_activated.connect(self.open_detail)
        self.installed_page.entry_action.connect(self.handle_entry_action)

        self.updates_page.item_action.connect(self._on_update_action)
        self.updates_page.entry_activated.connect(self.open_detail)
        self.store.task_finished.connect(self.packages_page.on_task_finished)

        # Señales del store
        self.store.toast.connect(self.show_toast)
        self.store.state_changed.connect(self._refresh_header)
        self.store.updates_checking.connect(self._on_updates_checking)
        self.store.catalog_ready.connect(self._on_catalog_ready)
        self.store.task_started.connect(self._on_task_started)
        self.store.task_added.connect(self._on_task_added)
        self.store.task_updated.connect(self._on_task_updated)
        self.store.task_finished.connect(self._on_task_finished)
        self.task_bar.cancel_requested.connect(self.store.cancel_task)

        # Atajos de teclado
        self._install_shortcuts()

        self.navigate(("home",), push=True)

        # Si ya hay una tarea en marcha (p. ej. al reconstruir la interfaz tras
        # un cambio de tema), la barra de tareas arranca mostrándola.
        if self.store.current_task is not None:
            self.task_bar.set_task(self.store.current_task, queued=self.store.queued_count())
        self._refresh_header()

    # ------------------------------------------------------------------
    # Atajos
    # ------------------------------------------------------------------
    def _install_shortcuts(self) -> None:
        def shortcut(seq: str, callback) -> None:
            sc = QShortcut(QKeySequence(seq), self)
            sc.setContext(Qt.ShortcutContext.WindowShortcut)
            sc.activated.connect(callback)

        shortcut("Ctrl+F", self.focus_search)
        shortcut("Ctrl+K", self.focus_search)
        shortcut("Ctrl+L", self.focus_search)
        shortcut("Alt+Left", self.go_back)
        shortcut("Alt+Right", self.go_forward)
        shortcut("Alt+Home", self.go_home)
        shortcut("Escape", self._on_escape)
        shortcut("F5", lambda: self.store.check_updates(silent=False))
        shortcut("Ctrl+Shift+R", self.store.refresh_catalog)
        shortcut("Ctrl+Q", self.close)

    def focus_search(self) -> None:
        self.header.search.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self.header.search.selectAll()

    def _on_escape(self) -> None:
        if self.header.search.hasFocus() and self.header.search.text():
            self.header.search.clear()
        elif self.current_route()[0] != "home":
            self.go_back()

    # ------------------------------------------------------------------
    # Navegación
    # ------------------------------------------------------------------
    def current_route(self) -> tuple:
        if 0 <= self.history_index < len(self.history):
            return self.history[self.history_index]
        return ("home",)

    def _same_place(self, a: tuple, b: tuple) -> bool:
        if a[0] != b[0]:
            return False
        if a[0] == "detail" and self.store.catalog is not None:
            ea = self.store.entry_for_key(a[1]) if a[1] in self.store.catalog.by_key else None
            eb = self.store.entry_for_key(b[1]) if b[1] in self.store.catalog.by_key else None
            if ea is not None and eb is not None:
                return (ea.group_key or ea.key) == (eb.group_key or eb.key)
            return a[1] == b[1]
        return a == b

    def navigate(self, route: tuple, push: bool = True) -> None:
        if push:
            current = self.current_route()
            if self._same_place(current, route) and self.history_index >= 0:
                self._show_route(route, update_history=True)
                return
            self.history = self.history[: self.history_index + 1]
            self.history.append(route)
            self.history_index = len(self.history) - 1
        self._show_route(route, update_history=True)

    def open_detail(self, entry: AppEntry) -> None:
        if self.store.catalog is None:
            return
        # Si el clic viene de un representante de grupo, abrimos esa entrada.
        self.navigate(("detail", entry.key))

    def go_back(self) -> None:
        if self.history_index > 0:
            self.history_index -= 1
            self._show_route(self.history[self.history_index], update_history=False)

    def go_forward(self) -> None:
        if self.history_index < len(self.history) - 1:
            self.history_index += 1
            self._show_route(self.history[self.history_index], update_history=False)

    def go_home(self) -> None:
        self.navigate(("home",))

    def _show_route(self, route: tuple, update_history: bool) -> None:
        kind = route[0]
        title = "Explorar"
        if kind == "home":
            self.stack.setCurrentWidget(self.home_page)
            title = "Explorar"
            self.header.search.set_text_silently("")
        elif kind == "search":
            query = route[1] if len(route) > 1 else ""
            self.stack.setCurrentWidget(self.search_page)
            self.header.search.set_text_silently(query)
            self.search_page.set_query(query)
            title = "Búsqueda"
        elif kind == "category":
            category = CATEGORY_BY_ID.get(route[1])
            if category is None:
                self.navigate(("home",), push=False)
                return
            self.category_page.set_category(category.id)
            self.stack.setCurrentWidget(self.category_page)
            title = category.label
            self.header.search.set_text_silently("")
        elif kind == "detail":
            entry = self.store.entry_for_key(route[1])
            if entry is None:
                # La entrada ya no existe (catálogo recargado): volvemos al inicio.
                self.history = [("home",)]
                self.history_index = 0
                self._show_route(("home",), update_history=False)
                return
            same_group = (self.stack.currentWidget() is self.detail_page and
                          self.detail_page.group_key == (entry.group_key or entry.key))
            self.detail_page.set_entry(entry, reset_scroll=not same_group)
            self.stack.setCurrentWidget(self.detail_page)
            title = entry.name
            self.header.search.set_text_silently("")
        elif kind == "installed":
            self.stack.setCurrentWidget(self.installed_page)
            title = "Instaladas"
            self.header.search.set_text_silently("")
        elif kind == "updates":
            self.stack.setCurrentWidget(self.updates_page)
            title = "Actualizaciones"
            self.header.search.set_text_silently("")
        elif kind == "packages":
            self.stack.setCurrentWidget(self.packages_page)
            title = "Paquetes del sistema"
            self.header.search.set_text_silently("")
        else:
            self.stack.setCurrentWidget(self.home_page)
        self.header.set_state(self.history_index > 0, self.history_index < len(self.history) - 1, kind)
        self.setWindowTitle(APP_NAME if kind == "home" else f"{title} — {APP_NAME}")
        if kind != "search":
            self.header.search.clearFocus()
        self.toast.reposition()

    # ------------------------------------------------------------------
    # Búsqueda
    # ------------------------------------------------------------------
    def _on_search_changed(self, text: str) -> None:
        route = self.current_route()
        if text.strip():
            if route[0] == "search":
                # Actualizamos la ruta actual sin crear una entrada nueva.
                self.history[self.history_index] = ("search", text)
                self.search_page.set_query(text)
            else:
                self.navigate(("search", text))
                self.search_page.set_query(text)
        else:
            if route[0] == "search":
                if self.history_index > 0:
                    self.go_back()
                else:
                    self.history = [("home",)]
                    self.history_index = 0
                    self._show_route(("home",), update_history=False)

    def _on_search_submitted(self) -> None:
        if self.current_route()[0] == "search":
            self.search_page.activate_selected()

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if obj is self.header.search and event.type() == QEvent.Type.KeyPress:
            if self.current_route()[0] == "search":
                key = event.key()
                if key == Qt.Key.Key_Down:
                    self.search_page.move_selection(1)
                    return True
                if key == Qt.Key.Key_Up:
                    self.search_page.move_selection(-1)
                    return True
        return super().eventFilter(obj, event)

    def _on_suggestion(self, word: str) -> None:
        self.header.search.set_text_silently(word)
        self.navigate(("search", word))
        self.header.search.setFocus(Qt.FocusReason.OtherFocusReason)
        self.header.search.setCursorPosition(len(word))

    # ------------------------------------------------------------------
    # Acciones sobre aplicaciones
    # ------------------------------------------------------------------
    def handle_entry_action(self, entry: AppEntry, action: str) -> None:
        if action == "install":
            self.store.install(entry)
        elif action == "open":
            self.store.launch(entry)
        elif action == "remove":
            self._start_remove(entry)
        elif action == "update":
            item = self.store.update_for_entry(entry)
            if item is not None:
                self.store.update_item(item)
        elif action == "cancel":
            task = self.store.active_task_for(entry.key)
            if task is not None:
                self.store.cancel_task(task)

    def _start_remove(self, entry: AppEntry) -> None:
        """Con los RPM, primero pregunta a Fedora qué más se iría y luego confirma."""
        if entry.is_flatpak or not entry.pkgname:
            self._ask_and_remove(entry, [])
            return
        if self._previewing:
            return
        self._previewing = True
        self.show_toast("Comprobando qué se quitaría…")

        def on_preview(extra: list, error: str) -> None:
            self._previewing = False
            self.toast.hide()
            if error:
                box = QMessageBox(self)
                box.setWindowTitle("Desinstalar aplicación")
                box.setIcon(QMessageBox.Icon.Information)
                box.setText(f"No se puede desinstalar «{entry.name}».")
                box.setInformativeText(error)
                box.addButton("Entendido", QMessageBox.ButtonRole.AcceptRole)
                box.exec()
                return
            self._ask_and_remove(entry, extra)

        self.store.preview_remove(entry, on_preview)

    def _ask_and_remove(self, entry: AppEntry, extra: list) -> None:
        ok, delete_data = self._confirm_remove(entry, extra)
        if ok:
            self.store.remove(entry, delete_data=delete_data)

    def _on_key_requested(self, task, key: dict) -> None:
        """Un repositorio externo presenta una clave nueva: decide el usuario."""
        box = QMessageBox(self)
        box.setWindowTitle("Clave de un repositorio")
        box.setIcon(QMessageBox.Icon.Warning)
        box.setText("¿Confías en este origen de programas?")
        box.setInformativeText(
            "Un repositorio usa una clave de firma que tu sistema no conoce. Acéptala solo si "
            "sabes de dónde viene.\n\n"
            f"De: {', '.join(key.get('users') or []) or 'desconocido'}\n"
            f"Huella: {key.get('fingerprint') or key.get('id')}\n"
            f"Dirección: {key.get('url')}"
        )
        box.setTextFormat(Qt.TextFormat.PlainText)
        yes_btn = box.addButton("Confiar en la clave", QMessageBox.ButtonRole.AcceptRole)
        no_btn = box.addButton("No confiar", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(no_btn)
        box.exec()
        self.store.answer_key(task, str(key.get("id")), box.clickedButton() is yes_btn)

    def _confirm_remove(self, entry: AppEntry, extra: list = ()) -> tuple[bool, bool]:
        if entry.source == "dnf" and not entry.pkgname:
            self.show_toast(f"Esta aplicación no pertenece a ningún paquete de {motor.DISTRO}; no se puede desinstalar desde la tienda.", "error")
            return False, False
        box = QMessageBox(self)
        box.setWindowTitle("Desinstalar aplicación")
        box.setIconPixmap(app_pixmap(entry, 56, self.ctx.theme))
        box.setText(f"¿Desinstalar «{entry.name}»?")
        checkbox: Optional[QCheckBox] = None
        if entry.is_flatpak:
            box.setInformativeText(
                "Se quitará la aplicación Flatpak. Los datos personales asociados se conservarán "
                "salvo que marques la casilla inferior."
            )
            checkbox = QCheckBox("Eliminar también los datos de la aplicación")
            box.setCheckBox(checkbox)
        else:
            info = f"Se quitará el paquete «{entry.pkgname}»."
            if extra:
                shown = ", ".join(extra[:10]) + (f" y {len(extra) - 10} más" if len(extra) > 10 else "")
                info = f"También se quitarán {len(extra)} paquetes: {shown}." if len(extra) > 1 else \
                    f"También se quitará el paquete {shown}."
            box.setInformativeText(info + f"\n\n{motor.DISTRO} te pedirá tu contraseña para confirmarlo.")
        yes_btn = box.addButton("Desinstalar", QMessageBox.ButtonRole.DestructiveRole)
        no_btn = box.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(no_btn)
        box.exec()
        if box.clickedButton() is yes_btn:
            return True, bool(checkbox is not None and checkbox.isChecked())
        return False, False

    def _on_update_action(self, item: Optional[UpdateItem], action: str) -> None:
        if action == "check":
            self.store.check_updates(silent=False)
        elif action == "update" and item is not None:
            self.store.update_item(item)
        elif action == "update_all":
            self.store.update_all()

    def _on_menu_action(self, key: str) -> None:
        if key == "installed":
            self.navigate(("installed",))
        elif key == "updates":
            self.navigate(("updates",))
        elif key == "refresh":
            self.store.refresh_catalog()
        elif key == "packages":
            self.navigate(("packages",))
        elif key == "prefs":
            from .preferences import PreferencesDialog
            PreferencesDialog(self.ctx, self).exec()
        elif key == "shortcuts":
            from .preferences import ShortcutsDialog
            ShortcutsDialog(self).exec()
        elif key == "about":
            AboutDialog(self.ctx, self).exec()
        elif key == "quit":
            self.close()

    # ------------------------------------------------------------------
    # Estado
    # ------------------------------------------------------------------
    def _on_catalog_ready(self) -> None:
        self._refresh_header()
        if self.detail_page.isVisible() and self.detail_page.group_key:
            self.detail_page.refresh()

    def _on_updates_checking(self, *_args) -> None:
        self._refresh_header()

    def _refresh_header(self) -> None:
        store = self.store
        checking = bool(store.checking_updates)
        has_tasks = store.current_task is not None
        self.header.set_updates(store.updates_count, checking, has_tasks)

    def show_toast(self, message: str, kind: str = "info") -> None:
        self.toast.show_message(message, kind)

    # ------------------------------------------------------------------
    # Tareas en segundo plano
    # ------------------------------------------------------------------
    def _on_task_added(self, task) -> None:
        if task is not self.store.current_task and self.task_bar.task is not None:
            self.task_bar.update_task(self.task_bar.task, queued=self.store.queued_count())

    def _on_task_started(self, task) -> None:
        if task is self.store.current_task:
            self.task_bar.set_task(task, queued=self.store.queued_count())
            QTimer.singleShot(0, self.toast.reposition)
        else:
            # Tarea en cola
            self.task_bar.update_task(self.task_bar.task, queued=self.store.queued_count())

    def _on_task_updated(self, task) -> None:
        if self.task_bar.task is task:
            self.task_bar.update_task(task, queued=self.store.queued_count())
        elif task is self.store.current_task:
            self.task_bar.set_task(task, queued=self.store.queued_count())

    def _on_task_finished(self, task) -> None:
        current = self.store.current_task
        if current is None:
            self.task_bar.clear()
        elif self.task_bar.task is not current:
            self.task_bar.set_task(current, queued=self.store.queued_count())
        QTimer.singleShot(0, self.toast.reposition)
        self._refresh_header()

    # ------------------------------------------------------------------
    # Eventos de ventana
    # ------------------------------------------------------------------
    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if hasattr(self, "toast") and self.toast.isVisible():
            self.toast.reposition()

    def closeEvent(self, event) -> None:  # noqa: N802
        store = self.store
        if store.current_task is not None and store.current_task.meta.get("committing"):
            self.show_toast(f"{motor.DISTRO} está aplicando los cambios. Espera a que termine para cerrar.", "info")
            event.ignore()
            return
        if store.current_task is not None or store.queue:
            box = QMessageBox(self)
            box.setWindowTitle(f"Salir de {APP_NAME}")
            box.setIcon(QMessageBox.Icon.Question)
            box.setText("Hay operaciones en curso.")
            box.setInformativeText("Si sales ahora, se cancelarán las instalaciones o actualizaciones pendientes. ¿Quieres salir de todos modos?")
            yes_btn = box.addButton("Salir de todos modos", QMessageBox.ButtonRole.DestructiveRole)
            no_btn = box.addButton("Seguir aquí", QMessageBox.ButtonRole.RejectRole)
            box.setDefaultButton(no_btn)
            box.exec()
            if box.clickedButton() is not yes_btn:
                event.ignore()
                return
            for task in list(store.queue) + ([store.current_task] if store.current_task else []):
                store.cancel_task(task)
        event.accept()
