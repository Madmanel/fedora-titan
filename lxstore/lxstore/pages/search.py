"""Página de resultados de búsqueda."""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QHBoxLayout,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .. import motor
from ..context import AppContext
from ..models import AppEntry
from ..widgets import (
    AppRow,
    ComboBox,
    EmptyState,
    VScrollArea,
    clear_layout,
    make_button,
    make_label,
    set_prop,
)

SUGGESTIONS = [
    "Navegador", "Correo", "Música", "Vídeo", "Juegos", "Oficina",
    "Gráficos", "Desarrollo", "Mensajería", "Utilidades",
]


class SearchPage(QWidget):
    entry_activated = Signal(object)
    entry_action = Signal(object, str)
    suggestion_clicked = Signal(str)
    first_result_activated = Signal(object)

    FILTERS = [
        ("all", "Todo"),
        ("installed", "Instaladas"),
        ("flatpak", "Flatpak"),
        ("dnf", f"{motor.DISTRO} ({motor.FORMATO})"),
    ]

    def __init__(self, ctx: AppContext, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.ctx = ctx
        self.setObjectName("RootPage")
        self._query = ""
        self._filter = "all"
        self._sort = "relevance"
        self._selected_index = -1
        self._rows: list[AppRow] = []
        self._last_results: list[AppEntry] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.scroll = VScrollArea(self)
        root.addWidget(self.scroll, 1)
        content = QWidget()
        outer = QHBoxLayout(content)
        outer.setContentsMargins(18, 14, 18, 24)
        outer.setSpacing(0)
        outer.addStretch(1)
        self.column = QWidget(content)
        self.column.setMaximumWidth(900)
        self.column.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.col = QVBoxLayout(self.column)
        self.col.setContentsMargins(0, 0, 0, 0)
        self.col.setSpacing(9)
        outer.addWidget(self.column, 1000)
        outer.addStretch(1)
        self.scroll.setWidget(content)

        self.heading = make_label("", "h2")
        self.heading.setWordWrap(True)
        self.col.addWidget(self.heading)
        self.count_label = make_label("", "muted")
        self.col.addWidget(self.count_label)

        # Chips de filtro
        self.filter_row = QWidget(self.column)
        filter_layout = QHBoxLayout(self.filter_row)
        filter_layout.setContentsMargins(0, 0, 0, 1)
        filter_layout.setSpacing(6)
        self.filter_group = QButtonGroup(self)
        self.filter_group.setExclusive(True)
        self.filter_buttons: dict[str, QPushButton] = {}
        for key, label in self.FILTERS:
            btn = make_button(label, "chip")
            btn.setCheckable(True)
            btn.setChecked(key == "all")
            btn.clicked.connect(lambda checked=False, k=key: self._set_filter(k))
            self.filter_group.addButton(btn)
            self.filter_buttons[key] = btn
            filter_layout.addWidget(btn)
        filter_layout.addStretch(1)
        filter_layout.addWidget(make_label("Ordenar:", "caption"))
        self.sort_combo = ComboBox(ctx, self.filter_row)
        self.sort_combo.setMinimumWidth(175)
        for label, key in (
            ("Relevancia", "relevance"),
            ("Nombre (A–Z)", "name_az"),
            ("Nombre (Z–A)", "name_za"),
            ("Instaladas primero", "installed"),
        ):
            self.sort_combo.addItem(label, key)
        self.sort_combo.currentIndexChanged.connect(self._on_sort_changed)
        filter_layout.addWidget(self.sort_combo)
        self.col.addWidget(self.filter_row)

        # Lista de resultados
        self.results_host = QWidget(self.column)
        self.results_layout = QVBoxLayout(self.results_host)
        self.results_layout.setContentsMargins(0, 0, 0, 0)
        self.results_layout.setSpacing(6)
        self.col.addWidget(self.results_host)

        # Estado vacío
        self.empty = EmptyState(
            ctx, "search", "Sin resultados",
            "No se han encontrado aplicaciones. Prueba con otras palabras o revisa la ortografía.",
        )
        self.col.addWidget(self.empty)
        self.empty.hide()

        # Sugerencias (cuando no hay texto de búsqueda)
        self.suggest_host = QWidget(self.column)
        self.suggest_layout = QVBoxLayout(self.suggest_host)
        self.suggest_layout.setContentsMargins(0, 2, 0, 0)
        self.suggest_layout.setSpacing(8)
        self.suggest_title = make_label("Búsquedas populares", "h3")
        self.suggest_layout.addWidget(self.suggest_title)
        chip_row_host = QWidget(self.suggest_host)
        self.suggest_chips = QHBoxLayout(chip_row_host)
        self.suggest_chips.setContentsMargins(0, 0, 0, 0)
        self.suggest_chips.setSpacing(6)
        for word in SUGGESTIONS:
            chip = make_button(word, "chip")
            chip.clicked.connect(lambda checked=False, w=word: self.suggestion_clicked.emit(w))
            self.suggest_chips.addWidget(chip)
        self.suggest_chips.addStretch(1)
        self.suggest_layout.addWidget(chip_row_host)
        self.suggest_host.hide()
        self.col.addWidget(self.suggest_host)
        self.col.addStretch(1)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(140)
        self._timer.timeout.connect(self._run_search)

        ctx.store.catalog_ready.connect(self._on_catalog_changed)
        ctx.store.state_changed.connect(self._on_catalog_changed)
        self._task_timer = QTimer(self)
        self._task_timer.setSingleShot(True)
        self._task_timer.setInterval(90)
        self._task_timer.timeout.connect(self._refresh_rows)
        ctx.store.task_started.connect(self._on_task_signal)
        ctx.store.task_updated.connect(self._on_task_signal)
        ctx.store.task_finished.connect(self._on_task_signal)

    def _on_task_signal(self, _task) -> None:
        if self.isVisible() and self._rows:
            self._task_timer.start()

    def _refresh_rows(self) -> None:
        for row in self._rows:
            row.refresh()

    # -- API ---------------------------------------------------------------
    def set_query(self, query: str) -> None:
        self._query = query or ""
        self._timer.start()

    def current_query(self) -> str:
        return self._query

    def focus_results(self) -> None:
        if self._rows:
            self._selected_index = 0
            self._update_selection_style()
            self._rows[0].setFocus(Qt.FocusReason.OtherFocusReason)

    def activate_first(self) -> None:
        self.activate_selected()

    def activate_selected(self) -> None:
        if not self._last_results:
            return
        index = self._selected_index
        if not (0 <= index < len(self._last_results)):
            index = 0
        self.first_result_activated.emit(self._last_results[index])

    def move_selection(self, delta: int) -> None:
        if not self._rows:
            return
        n = len(self._rows)
        if self._selected_index < 0:
            index = 0 if delta > 0 else n - 1
        else:
            index = max(0, min(n - 1, self._selected_index + delta))
        self._selected_index = index
        self._update_selection_style()
        self.scroll.ensureWidgetVisible(self._rows[index], 0, 48)

    def _update_selection_style(self) -> None:
        for index, row in enumerate(self._rows):
            set_prop(row, "selected", "true" if index == self._selected_index else "false")

    def _on_sort_changed(self, index: int) -> None:
        key = self.sort_combo.itemData(index)
        if not key or key == self._sort:
            return
        self._sort = str(key)
        if self.isVisible() and self._query.strip():
            self._run_search()

    def _set_filter(self, key: str) -> None:
        if key == self._filter:
            return
        self._filter = key
        self.filter_buttons[key].setChecked(True)
        self._run_search()

    def _on_catalog_changed(self) -> None:
        # Si cambia el estado de instalación (o el catálogo), recalculamos para
        # que las filas muestren la fuente instalada y los botones correctos.
        if self.isVisible() and self._query.strip():
            self._timer.start()

    # -- búsqueda ------------------------------------------------------------
    def _run_search(self) -> None:
        store = self.ctx.store
        catalog = store.catalog
        query = self._query.strip()
        self._clear_results()
        self._last_results = []
        if catalog is None:
            return

        if not query:
            self.heading.setText("Busca aplicaciones")
            self.count_label.setText(
                "Escribe en el cuadro de búsqueda para encontrar aplicaciones en Flathub, "
                f"Fedora Flatpak y los repositorios de {motor.DISTRO}."
            )
            self.filter_row.hide()
            self.empty.hide()
            self.suggest_host.show()
            return

        self.suggest_host.hide()
        self.filter_row.show()
        results = catalog.search(query, store.installed_keys, limit=60)
        # Representante de cada grupo (prioriza la variante instalada)
        reps: list[AppEntry] = []
        seen: set[str] = set()
        for entry in results:
            rep = store.representative(entry)
            gkey = rep.group_key or rep.key
            if gkey in seen:
                continue
            seen.add(gkey)
            reps.append(rep)

        def passes(entry: AppEntry) -> bool:
            if self._filter == "installed":
                return store.is_installed(entry)
            if self._filter == "flatpak":
                return entry.source in ("flathub", "fedora-flatpak")
            if self._filter == "dnf":
                return entry.source == "dnf"
            return True

        filtered = [e for e in reps if passes(e)]
        if self._sort == "name_az":
            filtered.sort(key=lambda e: (e.name.casefold(), e.source))
        elif self._sort == "name_za":
            filtered.sort(key=lambda e: (e.name.casefold(), e.source), reverse=True)
        elif self._sort == "installed":
            filtered.sort(key=lambda e: (0 if store.is_installed(e) else 1, e.name.casefold()))
        self._last_results = filtered
        self._selected_index = -1
        n = len(filtered)
        self.heading.setText(f"Resultados para «{query}»")
        if n == 0:
            self.count_label.setText("")
            self._update_empty_text(query)
            self.empty.show()
            return
        self.empty.hide()
        self.count_label.setText("1 aplicación" if n == 1 else f"{n} aplicaciones")
        self.results_host.show()
        for entry in filtered:
            row = AppRow(self.ctx, entry, self.results_host, mode=AppRow.MODE_INSTALL)
            row.setProperty("selected", "false")
            row.activated.connect(self.entry_activated)
            row.action.connect(self.entry_action)
            self.results_layout.addWidget(row)
            self._rows.append(row)

    def _update_empty_text(self, query: str) -> None:
        self.empty.set_title("Sin resultados")
        if self._filter == "all":
            msg = f"No se encontraron aplicaciones para «{query}». Prueba con otras palabras o revisa la ortografía."
        elif self._filter == "installed":
            msg = f"Ninguna de las aplicaciones que coinciden con «{query}» está instalada."
        elif self._filter == "flatpak":
            msg = f"No hay aplicaciones Flatpak que coincidan con «{query}»."
        else:
            msg = f"No hay paquetes de {motor.DISTRO} ({motor.FORMATO}) que coincidan con «{query}»."
        self.empty.set_description(msg)

    def _clear_results(self) -> None:
        for row in self._rows:
            row.setParent(None)
            row.deleteLater()
        self._rows = []
        self._selected_index = -1
        clear_layout(self.results_layout)
