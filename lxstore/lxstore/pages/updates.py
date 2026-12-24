"""Página de actualizaciones disponibles (Flatpak + Fedora)."""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .. import icons, motor
from ..context import AppContext
from ..models import UpdateItem, format_datetime
from ..widgets import (
    Spinner,
    UpdateRow,
    VScrollArea,
    clear_layout,
    make_button,
    make_label,
)


class UpdatesPage(QWidget):
    item_action = Signal(object, str)   # (UpdateItem|None, "update"|"update_all"|"check")
    entry_activated = Signal(object)     # AppEntry

    CHUNK = 60

    def __init__(self, ctx: AppContext, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.ctx = ctx
        self.setObjectName("RootPage")
        self._rows: list[UpdateRow] = []
        self._others: list[UpdateItem] = []
        self._others_shown = 0
        self._others_host: Optional[QWidget] = None
        self._others_layout: Optional[QVBoxLayout] = None
        self._more_btn = None
        self._dirty = True
        self._summary_spinner: Optional[Spinner] = None
        self._summary_progress: Optional[QProgressBar] = None
        self._summary_task = None
        self._refresh_timer = QTimer(self)
        self._refresh_timer.setSingleShot(True)
        self._refresh_timer.setInterval(60)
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
        self.col.setSpacing(10)
        outer.addWidget(self.column, 1000)
        outer.addStretch(1)
        self.scroll.setWidget(content)

        # Cabecera
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(10)
        title_col = QVBoxLayout()
        title_col.setContentsMargins(0, 0, 0, 0)
        title_col.setSpacing(2)
        title_col.addWidget(make_label("Actualizaciones", "h1"))
        self.subtitle = make_label(
            f"Mantén al día tus aplicaciones Flatpak y los paquetes de {motor.DISTRO}.", "muted", wrap=True,
        )
        title_col.addWidget(self.subtitle)
        top.addLayout(title_col, 1)
        self.check_btn = make_button("Comprobar de nuevo", "secondary", icon_name="refresh",
                                     theme=ctx.theme, icon_color=ctx.theme.accent)
        self.check_btn.clicked.connect(self._on_check_clicked)
        top.addWidget(self.check_btn, 0, Qt.AlignmentFlag.AlignTop)
        self.col.addLayout(top)

        # Tarjeta de resumen
        self.summary_host = QWidget(self.column)
        self.summary_layout = QVBoxLayout(self.summary_host)
        self.summary_layout.setContentsMargins(0, 0, 0, 0)
        self.summary_layout.setSpacing(0)
        self.col.addWidget(self.summary_host)

        # Lista de actualizaciones
        self.list_host = QWidget(self.column)
        self.list_layout = QVBoxLayout(self.list_host)
        self.list_layout.setContentsMargins(0, 0, 0, 0)
        self.list_layout.setSpacing(6)
        self.col.addWidget(self.list_host)
        self.col.addStretch(1)

        store = ctx.store
        store.state_changed.connect(self._schedule_refresh)
        store.updates_checking.connect(self._on_checking)
        store.task_started.connect(self._on_task_signal)
        store.task_updated.connect(self._on_task_signal)
        store.task_finished.connect(self._on_task_signal)
        store.catalog_ready.connect(self._schedule_refresh)

    # -- eventos ---------------------------------------------------------------
    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if self._dirty:
            QTimer.singleShot(0, self.refresh)

    def _schedule_refresh(self) -> None:
        self._dirty = True
        if self.isVisible():
            self._refresh_timer.start()

    def _on_check_clicked(self) -> None:
        self.item_action.emit(None, "check")

    def _on_checking(self, checking: bool) -> None:
        self.check_btn.setEnabled(not checking)
        self._build_summary()
        if checking:
            self.scroll.verticalScrollBar().setValue(0)

    def _global_update_task(self):
        """Tarea de «Actualizar todo» en curso o, si no, la primera en cola."""
        store = self.ctx.store
        kinds = ("flatpak-update-all", "dnf-upgrade-all")
        current = store.current_task
        if current is not None and current.kind in kinds:
            return current
        for task in store.queue:
            if task.kind in kinds:
                return task
        return None

    def _on_task_signal(self, task) -> None:
        if not self.isVisible():
            return
        global_task = self._global_update_task()
        if global_task is not self._summary_task:
            self._build_summary()
        elif global_task is not None:
            self._update_summary_task()
        for row in self._rows:
            row.refresh()

    # -- construcción ----------------------------------------------------------
    def refresh(self) -> None:
        self._dirty = False
        store = self.ctx.store
        self.check_btn.setEnabled(not store.checking_updates)
        self._build_summary()
        self._build_list()
        if self._summary_task is not None:
            self._update_summary_task()

    def _clear_list(self) -> None:
        for row in self._rows:
            row.setParent(None)
            row.deleteLater()
        self._rows = []
        self._others_host = None
        self._others_layout = None
        self._more_btn = None
        clear_layout(self.list_layout)

    def _make_row(self, item: UpdateItem, parent: QWidget) -> UpdateRow:
        row = UpdateRow(self.ctx, item, parent)
        row.action.connect(self.item_action)
        row.activated.connect(self._on_row_activated)
        return row

    def _on_row_activated(self, item: UpdateItem) -> None:
        if item.entry_key:
            entry = self.ctx.store.entry_for_key(item.entry_key)
            if entry is not None:
                self.entry_activated.emit(entry)

    def _build_list(self) -> None:
        store = self.ctx.store
        updates = store.all_updates()
        self._clear_list()
        self._others = []
        self._others_shown = 0
        if not updates:
            self.list_host.hide()
            return
        self.list_host.show()

        apps = [u for u in updates if not (u.kind == "dnf" and not u.entry_key)]
        others = [u for u in updates if u.kind == "dnf" and not u.entry_key]
        self._others = others

        if apps:
            for item in apps:
                row = self._make_row(item, self.list_host)
                self.list_layout.addWidget(row)
                self._rows.append(row)

        if others:
            header = QWidget(self.list_host)
            hl = QVBoxLayout(header)
            hl.setContentsMargins(4, 12 if apps else 4, 4, 2)
            hl.setSpacing(1)
            hl.addWidget(make_label(f"Otros paquetes del sistema ({len(others)})", "h3"))
            hl.addWidget(make_label(
                f"Paquetes de {motor.DISTRO} que no son aplicaciones de escritorio. Se actualizan junto con el sistema.",
                "caption", wrap=True,
            ))
            self.list_layout.addWidget(header)

            host = QWidget(self.list_host)
            layout = QVBoxLayout(host)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(6)
            self.list_layout.addWidget(host)
            self._others_host = host
            self._others_layout = layout

            self._append_others()

            self._more_btn = make_button("", "ghost", theme=self.ctx.theme)
            self._more_btn.clicked.connect(self._show_more_others)
            self.list_layout.addWidget(self._more_btn, 0, Qt.AlignmentFlag.AlignHCenter)
            self._update_more_button()

    def _append_others(self) -> None:
        if self._others_layout is None:
            return
        end = min(len(self._others), self._others_shown + self.CHUNK)
        for item in self._others[self._others_shown:end]:
            row = self._make_row(item, self._others_host)
            self._others_layout.addWidget(row)
            self._rows.append(row)
        self._others_shown = end

    def _show_more_others(self) -> None:
        self._append_others()
        self._update_more_button()

    def _update_more_button(self) -> None:
        if self._more_btn is None:
            return
        remaining = len(self._others) - self._others_shown
        if remaining > 0:
            self._more_btn.setText(f"Mostrar más ({remaining} restantes)")
            self._more_btn.show()
        else:
            self._more_btn.hide()

    # -- tarjeta de resumen ------------------------------------------------------
    def _build_summary(self) -> None:
        store = self.ctx.store
        theme = self.ctx.theme
        clear_layout(self.summary_layout)
        self._summary_spinner = None
        self._summary_progress = None
        self._summary_task = None
        card = QFrame(self.summary_host)
        card.setProperty("card", "true")
        layout = QHBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(12)

        update_task = self._global_update_task()
        busy = update_task is not None

        if store.checking_updates:
            spinner = Spinner(theme, 22, card, line_width=2.6)
            spinner.start()
            self._summary_spinner = spinner
            layout.addWidget(spinner, 0, Qt.AlignmentFlag.AlignVCenter)
            text = QVBoxLayout()
            text.setSpacing(1)
            text.addWidget(make_label("Buscando actualizaciones…", "h2"))
            text.addWidget(make_label(f"Consultando Flatpak y los repositorios de {motor.DISTRO}.", "muted"))
            layout.addLayout(text, 1)
        elif update_task is not None:
            self._summary_task = update_task
            spinner = Spinner(theme, 22, card, line_width=2.6)
            spinner.start()
            self._summary_spinner = spinner
            layout.addWidget(spinner, 0, Qt.AlignmentFlag.AlignVCenter)
            text = QVBoxLayout()
            text.setSpacing(1)
            title = make_label(update_task.title, "h2")
            detail = make_label("En cola…" if update_task.state == "queued" else (update_task.status or "Procesando…"), "muted")
            text.addWidget(title)
            text.addWidget(detail)
            layout.addLayout(text, 1)
            bar = QProgressBar(card)
            bar.setFixedWidth(140)
            bar.setTextVisible(False)
            self._summary_progress = bar
            layout.addWidget(bar)
            self._summary_detail = detail
            if update_task.state == "running" and update_task.pct is not None and update_task.pct >= 0:
                bar.setRange(0, 100)
                bar.setValue(int(update_task.pct))
            else:
                bar.setRange(0, 0)
        elif store.updates_count == 0 and (store.updates_error or store.updates_checked_at is None):
            failed = bool(store.updates_error)
            icon = QLabel(card)
            icon.setFixedSize(38, 38)
            icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
            icon.setPixmap(icons.pixmap("warning" if failed else "clock", theme.warning if failed else theme.muted, 30))
            layout.addWidget(icon)
            text = QVBoxLayout()
            text.setSpacing(2)
            text.addWidget(make_label("No se ha podido comprobar" if failed else "Aún no se ha comprobado", "h2"))
            text.addWidget(make_label(store.updates_error if failed else
                                      "Pulsa «Comprobar de nuevo» para buscar actualizaciones.", "muted", wrap=True))
            layout.addLayout(text, 1)
        elif store.updates_count == 0:
            icon = QLabel(card)
            icon.setFixedSize(38, 38)
            icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
            icon.setPixmap(icons.pixmap("check_circle_filled", theme.success, 36))
            layout.addWidget(icon)
            text = QVBoxLayout()
            text.setSpacing(2)
            text.addWidget(make_label("Todo está al día", "h2"))
            when = format_datetime(store.updates_checked_at)
            caption = f"Tu sistema tiene las últimas actualizaciones. Última comprobación: {when}." if when \
                else "Tu sistema tiene las últimas actualizaciones."
            text.addWidget(make_label(caption, "muted", wrap=True))
            layout.addLayout(text, 1)
        else:
            n = store.updates_count
            icon = QLabel(card)
            icon.setFixedSize(38, 38)
            icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
            icon.setPixmap(icons.pixmap("updates", theme.accent, 22))
            icon.setStyleSheet(f"background: {theme.accent_soft.name()}; border-radius: 19px;")
            layout.addWidget(icon)
            text = QVBoxLayout()
            text.setSpacing(2)
            text.addWidget(make_label("Hay 1 actualización disponible" if n == 1 else f"Hay {n} actualizaciones disponibles", "h2"))
            fp_n = len(store.flatpak_updates)
            dnf_n = len(store.dnf_updates)
            parts = []
            if fp_n:
                parts.append(f"Flatpak: {fp_n}")
            if dnf_n:
                parts.append(f"{motor.DISTRO}: {dnf_n}")
            when = format_datetime(store.updates_checked_at)
            if when:
                parts.append(f"Última comprobación: {when}")
            text.addWidget(make_label("  ·  ".join(parts), "muted", wrap=True))
            if store.updates_error:
                text.addWidget(make_label("La lista puede estar incompleta. " + store.updates_error, "muted", wrap=True))
            layout.addLayout(text, 1)
            btn = make_button("Actualizar todo", "primary", icon_name="download", theme=theme)
            btn.setEnabled(not busy and not store.checking_updates)
            btn.clicked.connect(lambda: self.item_action.emit(None, "update_all"))
            layout.addWidget(btn, 0, Qt.AlignmentFlag.AlignVCenter)
        self.summary_layout.addWidget(card)

    def _update_summary_task(self) -> None:
        task = self._summary_task
        if task is None:
            return
        detail = getattr(self, "_summary_detail", None)
        if detail is not None:
            detail.setText(task.status or ("En cola…" if task.state == "queued" else "Procesando…"))
        bar = self._summary_progress
        if bar is not None:
            if task.state == "running" and task.pct is not None and task.pct >= 0:
                bar.setRange(0, 100)
                bar.setValue(int(task.pct))
            else:
                bar.setRange(0, 0)
