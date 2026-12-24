"""Página de aplicaciones instaladas."""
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
from ..models import AppEntry, normalize_search
from ..widgets import (
    AppRow,
    ComboBox,
    EmptyState,
    FilterEntry,
    VScrollArea,
    clear_layout,
    make_button,
    make_label,
)


class InstalledPage(QWidget):
    entry_activated = Signal(object)
    entry_action = Signal(object, str)

    FILTERS = [("all", "Todas"), ("flatpak", "Flatpak"), ("dnf", f"{motor.DISTRO} ({motor.FORMATO})"), ("local", "Locales")]

    def __init__(self, ctx: AppContext, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.ctx = ctx
        self.setObjectName("RootPage")
        self._filter = "all"
        self._search = ""
        self._sort = "name_az"
        self._rows: list[AppRow] = []
        self._dirty = True
        self._refresh_timer = QTimer(self)
        self._refresh_timer.setSingleShot(True)
        self._refresh_timer.setInterval(50)
        self._refresh_timer.timeout.connect(self.refresh)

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
        self.col.setSpacing(8)
        outer.addWidget(self.column, 1000)
        outer.addStretch(1)
        self.scroll.setWidget(content)

        self.title_label = make_label("Aplicaciones instaladas", "h1")
        self.col.addWidget(self.title_label)
        self.count_label = make_label("", "muted")
        self.col.addWidget(self.count_label)

        self.filter_row = QWidget(self.column)
        fl = QHBoxLayout(self.filter_row)
        fl.setContentsMargins(0, 1, 0, 4)
        fl.setSpacing(6)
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
            fl.addWidget(btn)
        fl.addStretch(1)
        self.col.addWidget(self.filter_row)

        # Buscador y orden
        tools_row = QWidget(self.column)
        tl = QHBoxLayout(tools_row)
        tl.setContentsMargins(0, 1, 0, 4)
        tl.setSpacing(8)
        self.search_entry = FilterEntry(ctx, "Buscar en aplicaciones instaladas…", tools_row)
        self.search_entry.setFixedWidth(280)
        self.search_entry.textChanged.connect(self._on_search_changed)
        tl.addWidget(self.search_entry)
        tl.addStretch(1)
        tl.addWidget(make_label("Ordenar:", "caption"))
        self.sort_combo = ComboBox(ctx, tools_row)
        self.sort_combo.setMinimumWidth(170)
        for label, key in (
            ("Nombre (A–Z)", "name_az"),
            ("Nombre (Z–A)", "name_za"),
            ("Origen", "source"),
            ("Tamaño instalado", "size"),
        ):
            self.sort_combo.addItem(label, key)
        self.sort_combo.currentIndexChanged.connect(self._on_sort_changed)
        tl.addWidget(self.sort_combo)
        self.tools_row = tools_row
        self.col.addWidget(tools_row)

        self.list_host = QWidget(self.column)
        self.list_layout = QVBoxLayout(self.list_host)
        self.list_layout.setContentsMargins(0, 0, 0, 0)
        self.list_layout.setSpacing(6)
        self.col.addWidget(self.list_host)

        self.empty = EmptyState(
            ctx, "package", "No hay aplicaciones instaladas",
            "Cuando instales aplicaciones aparecerán aquí para que puedas abrirlas o desinstalarlas.",
        )
        self.col.addWidget(self.empty)
        self.empty.hide()
        self.col.addStretch(1)

        ctx.store.state_changed.connect(self._schedule_refresh)
        ctx.store.catalog_ready.connect(self._schedule_refresh)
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

    # -- eventos -------------------------------------------------------------
    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if self._dirty:
            QTimer.singleShot(0, self.refresh)

    def _schedule_refresh(self) -> None:
        self._dirty = True
        if self.isVisible():
            self._refresh_timer.start()

    def _set_filter(self, key: str) -> None:
        if key == self._filter:
            return
        self._filter = key
        self.filter_buttons[key].setChecked(True)
        self.scroll.verticalScrollBar().setValue(0)
        self.refresh()

    def _on_search_changed(self, text: str) -> None:
        self._search = text or ""
        self.scroll.verticalScrollBar().setValue(0)
        if self.isVisible():
            self.refresh()
        else:
            self._dirty = True

    def _on_sort_changed(self, index: int) -> None:
        key = self.sort_combo.itemData(index)
        if not key or key == self._sort:
            return
        self._sort = str(key)
        self.scroll.verticalScrollBar().setValue(0)
        if self.isVisible():
            self.refresh()
        else:
            self._dirty = True

    # -- construcción --------------------------------------------------------
    def _all_entries(self) -> list[AppEntry]:
        return self.ctx.store.installed_entries()

    def _installed_size(self, entry: AppEntry) -> int:
        info = self.ctx.store.installed_info(entry)
        return int(getattr(info, "size", 0) or entry.size_installed or 0)

    def _passes(self, entry: AppEntry) -> bool:
        query = normalize_search(self._search)
        if query:
            haystack = normalize_search(" ".join([
                entry.name, entry.summary, entry.developer,
                entry.app_id or "", entry.pkgname or "", entry.source_label,
            ]))
            if not all(part in haystack for part in query.split()):
                return False
        if self._filter == "flatpak":
            return entry.source in ("flathub", "fedora-flatpak")
        if self._filter == "dnf":
            return entry.source == "dnf" and bool(entry.pkgname)
        if self._filter == "local":
            return entry.local_only and not entry.pkgname
        return True

    def refresh(self) -> None:
        self._dirty = False
        store = self.ctx.store
        all_entries = self._all_entries()
        entries = [e for e in all_entries if self._passes(e)]
        if self._sort == "name_az":
            entries.sort(key=lambda e: (e.name.casefold(), e.source))
        elif self._sort == "name_za":
            entries.sort(key=lambda e: (e.name.casefold(), e.source), reverse=True)
        elif self._sort == "source":
            entries.sort(key=lambda e: (e.source_label.casefold(), e.name.casefold()))
        elif self._sort == "size":
            entries.sort(key=lambda e: (-self._installed_size(e), e.name.casefold()))

        for row in self._rows:
            row.setParent(None)
            row.deleteLater()
        self._rows = []
        clear_layout(self.list_layout)

        total = len(all_entries)
        shown = len(entries)
        if total == 0:
            self.count_label.setText("Aún no hay aplicaciones instaladas.")
        elif shown == total and not self._search.strip():
            self.count_label.setText("1 aplicación instalada" if total == 1 else f"{total} aplicaciones instaladas")
        elif self._search.strip():
            self.count_label.setText(f"Mostrando {shown} de {total} aplicaciones instaladas para «{self._search.strip()}»")
        else:
            self.count_label.setText(f"Mostrando {shown} de {total} aplicaciones instaladas")

        for entry in entries:
            row = AppRow(self.ctx, entry, self.list_host, mode=AppRow.MODE_INSTALLED)
            row.activated.connect(self.entry_activated)
            row.action.connect(self.entry_action)
            self.list_layout.addWidget(row)
            self._rows.append(row)

        self.list_host.setVisible(shown > 0)
        self.filter_row.setVisible(total > 0)
        self.tools_row.setVisible(total > 0)
        self.empty.setVisible(total == 0)
        if total == 0:
            self.empty.set_title("No hay aplicaciones instaladas")
            self.empty.set_description(
                "Cuando instales aplicaciones aparecerán aquí para que puedas abrirlas o desinstalarlas."
            )
        elif shown == 0:
            self.empty.set_title("Nada por aquí")
            if self._search.strip():
                self.empty.set_description(
                    f"Ninguna aplicación instalada coincide con «{self._search.strip()}»."
                )
            else:
                self.empty.set_description("No hay aplicaciones instaladas con este filtro.")
            self.empty.show()
        del store
