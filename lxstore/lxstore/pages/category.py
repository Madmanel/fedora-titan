"""Página de una categoría: cuadrícula de aplicaciones."""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from .. import icons
from ..context import AppContext
from ..models import CATEGORY_BY_ID
from ..widgets import AppCard, EmptyState, FlowLayout, VScrollArea, make_label


class CategoryPage(QWidget):
    entry_activated = Signal(object)

    def __init__(self, ctx: AppContext, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.ctx = ctx
        self.setObjectName("RootPage")
        self.category_id: Optional[str] = None
        self.cards: list[AppCard] = []
        self._rebuild_timer = QTimer(self)
        self._rebuild_timer.setSingleShot(True)
        self._rebuild_timer.setInterval(80)
        self._rebuild_timer.timeout.connect(self._rebuild)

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
        self.column.setMaximumWidth(1004)
        self.column.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.col = QVBoxLayout(self.column)
        self.col.setContentsMargins(0, 0, 0, 0)
        self.col.setSpacing(14)
        outer.addWidget(self.column, 1000)
        outer.addStretch(1)
        self.scroll.setWidget(content)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(10)
        self.icon_label = QLabel(self.column)
        self.icon_label.setFixedSize(44, 44)
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon_label.setStyleSheet(f"background: {ctx.theme.accent_soft.name()}; border-radius: 13px;")
        header.addWidget(self.icon_label, 0, Qt.AlignmentFlag.AlignTop)
        title_col = QVBoxLayout()
        title_col.setContentsMargins(0, 0, 0, 0)
        title_col.setSpacing(2)
        self.title_label = make_label("", "h1")
        self.title_label.setWordWrap(True)
        title_col.addWidget(self.title_label)
        self.subtitle_label = make_label("", "muted", wrap=True)
        title_col.addWidget(self.subtitle_label)
        header.addLayout(title_col, 1)
        self.col.addLayout(header)

        self.grid_host = QWidget(self.column)
        self.grid = FlowLayout(self.grid_host, h_spacing=10, v_spacing=10, fill_width=148)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.col.addWidget(self.grid_host)
        self.col.addStretch(1)

        self.empty = EmptyState(ctx, "grid", "No hay aplicaciones en esta categoría",
                               "Todavía no hay aplicaciones disponibles en esta categoría.")
        self.col.addWidget(self.empty)
        self.empty.hide()

        ctx.store.state_changed.connect(self._on_state_changed)
        ctx.store.catalog_ready.connect(self._on_catalog_ready)
        self._task_timer = QTimer(self)
        self._task_timer.setSingleShot(True)
        self._task_timer.setInterval(90)
        self._task_timer.timeout.connect(self._refresh_busy)
        ctx.store.task_started.connect(self._on_task_signal)
        ctx.store.task_updated.connect(self._on_task_signal)
        ctx.store.task_finished.connect(self._on_task_signal)

    def _on_task_signal(self, _task) -> None:
        if self.isVisible() and self.cards:
            self._task_timer.start()

    def _refresh_busy(self) -> None:
        for card in self.cards:
            card.refresh()

    # -- API ---------------------------------------------------------------
    def set_category(self, category_id: str) -> None:
        self.category_id = category_id
        category = CATEGORY_BY_ID.get(category_id)
        if category is None:
            return
        self.title_label.setText(category.label)
        self.subtitle_label.setText(category.description)
        self.icon_label.setPixmap(icons.pixmap_auto(category.icon, self.ctx.theme.accent, 26))
        self.scroll.verticalScrollBar().setValue(0)
        self._rebuild()

    def _on_state_changed(self) -> None:
        if not self.isVisible():
            return
        # Solo refrescamos los estados de las tarjetas; la lista de apps de la
        # categoría no cambia con instalar/desinstalar (salvo la variante elegida).
        self._rebuild_timer.start()

    def _on_catalog_ready(self) -> None:
        if self.category_id is not None:
            self._rebuild()

    def _rebuild(self) -> None:
        if self.category_id is None:
            return
        category = CATEGORY_BY_ID.get(self.category_id)
        if category is None:
            return
        store = self.ctx.store
        entries = store.category_entries(self.category_id)
        for card in self.cards:
            card.setParent(None)
            card.deleteLater()
        self.cards = []
        while self.grid.count():
            item = self.grid.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        for entry in entries:
            card = AppCard(self.ctx, entry, self.grid_host, width=148)
            card.activated.connect(self.entry_activated)
            self.cards.append(card)
            self.grid.addWidget(card)
        n = len(entries)
        self.subtitle_label.setText(
            f"{category.description}  ·  " + ("1 aplicación" if n == 1 else f"{n} aplicaciones")
        )
        self.grid_host.setVisible(n > 0)
        self.empty.setVisible(n == 0)
