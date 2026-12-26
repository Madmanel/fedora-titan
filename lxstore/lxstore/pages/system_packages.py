"""Página «Paquetes del sistema»: herramienta avanzada RPM/dnf5 dentro de Tienda."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from oliba_common import BarraPestanas

from .. import icons, motor
from ..context import AppContext
from ..models import format_size, normalize_search
from ..widgets import FilterEntry, VScrollArea, make_button, make_label

TABS = [
    ("search", "Buscar"),
    ("installed", "Instaladas"),
    ("updates", "Actualizaciones"),
    ("history", "Historial"),
]

SYSTEM_TASK_KINDS = {
    "dnf-install", "dnf-remove", "dnf-upgrade", "dnf-upgrade-all",
    "dnf-refresh", "dnf-history-undo",
}

_ACTIONS_ES = {
    "Install": "Instalar",
    "Upgrade": "Actualizar",
    "Remove": "Eliminar",
    "Reinstall": "Reinstalar",
    "Downgrade": "Cambiar versión",
    "Obsoleted": "Obsoletar",
    "Reason Change": "Cambiar motivo",
}


def _action_label(action: str) -> str:
    return _ACTIONS_ES.get(action, action or "Cambio")


def _fmt_timestamp(ts) -> str:
    try:
        return datetime.fromtimestamp(int(ts)).strftime("%d/%m/%Y %H:%M")
    except (TypeError, ValueError, OSError, OverflowError):
        return "—"


class SystemPackagesPage(QWidget):
    """Gestor avanzado de paquetes RPM (búsqueda, instalados, updates e historial)."""

    def __init__(self, ctx: AppContext, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.ctx = ctx
        self.setObjectName("RootPage")
        self._tab = "search"
        self._search_results: list[dict] = []
        self._search_query = ""
        self._search_loading = False
        self._installed_items: list[dict] = []
        self._installed_loaded = False
        self._installed_loading = False
        self._history_items: list[dict] = []
        self._history_loaded = False
        self._history_loading = False
        self._history_details: dict[int, dict] = {}
        self._detail_token = 0
        self._saved_text = {"search": "", "installed": ""}

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        outer = QHBoxLayout()
        outer.setContentsMargins(18, 14, 18, 18)
        outer.setSpacing(0)
        outer.addStretch(1)
        self.column = QWidget(self)
        self.column.setMaximumWidth(1080)
        self.column.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.col = QVBoxLayout(self.column)
        self.col.setContentsMargins(0, 0, 0, 0)
        self.col.setSpacing(9)
        outer.addWidget(self.column, 1000)
        outer.addStretch(1)
        root.addLayout(outer, 1)

        # Cabecera
        self.col.addWidget(make_label("Paquetes del sistema", "h1"))
        subtitle = make_label(
            f"Herramienta avanzada para administrar los paquetes {motor.FORMATO} de {motor.DISTRO} ({motor.GESTOR}): "
            "buscar, instalar, desinstalar, actualizar y revisar el historial.",
            "muted",
        )
        subtitle.setWordWrap(True)
        self.col.addWidget(subtitle)

        # Fila de búsqueda / repositorios
        self.search_row = QWidget(self.column)
        sr = QHBoxLayout(self.search_row)
        sr.setContentsMargins(0, 2, 0, 2)
        sr.setSpacing(8)
        self.search_entry = FilterEntry(ctx, "Buscar paquetes por nombre…", self.search_row)
        self.search_entry.setFixedWidth(320)
        self.search_entry.returnPressed.connect(self._on_search_requested)
        self.search_entry.textChanged.connect(self._on_filter_text_changed)
        sr.addWidget(self.search_entry)
        self.btn_search = make_button("Buscar", "primary", theme=ctx.theme, icon_name="search")
        self.btn_search.clicked.connect(self._on_search_requested)
        sr.addWidget(self.btn_search)
        self.btn_repos = make_button(
            "Actualizar repositorios", "secondary", theme=ctx.theme, icon_name="refresh"
        )
        self.btn_repos.setToolTip(f"Descarga los metadatos más recientes de los repositorios de {motor.DISTRO}")
        self.btn_repos.clicked.connect(self._refresh_repositories)
        sr.addWidget(self.btn_repos)
        sr.addStretch(1)
        self.col.addWidget(self.search_row)

        # Pestañas estilo Chrome, las mismas de todas las apps
        theme = ctx.theme
        self.tab_bar = BarraPestanas(self, colores=lambda: (theme.bg, theme.text, theme.muted))
        for _key, label in TABS:
            self.tab_bar.addTab(label)
        self.tab_bar.currentChanged.connect(lambda i: self._switch_tab(TABS[i][0]))
        self.col.addWidget(self.tab_bar)

        # Cuerpo: lista + detalles
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(12)
        left = QVBoxLayout()
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(6)

        self.info_label = make_label("", "muted")
        self.info_label.setWordWrap(True)
        left.addWidget(self.info_label)

        self.list = QListWidget(self.column)
        self.list.setObjectName("PackageList")
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.list.setIconSize(QSize(18, 18))
        self.list.setUniformItemSizes(False)
        self.list.setWordWrap(False)
        self.list.itemSelectionChanged.connect(self._on_selection_changed)
        self.list.itemDoubleClicked.connect(self._on_item_activated)
        left.addWidget(self.list, 1)

        actions = QHBoxLayout()
        actions.setContentsMargins(0, 2, 0, 0)
        actions.setSpacing(6)
        self.btn_install = make_button(
            "Instalar seleccionados", "primary", theme=ctx.theme, icon_name="download"
        )
        self.btn_install.clicked.connect(self._install_selected)
        self.btn_remove = make_button(
            "Desinstalar seleccionados", "danger", theme=ctx.theme, icon_name="trash"
        )
        self.btn_remove.clicked.connect(self._remove_selected)
        self.btn_update_sel = make_button(
            "Actualizar seleccionados", "primary", theme=ctx.theme, icon_name="updates"
        )
        self.btn_update_sel.clicked.connect(self._update_selected)
        self.btn_update_all = make_button(
            "Actualizar todo", "secondary", theme=ctx.theme, icon_name="updates"
        )
        self.btn_update_all.clicked.connect(self._update_all)
        self.btn_check = make_button(
            "Comprobar actualizaciones", "secondary", theme=ctx.theme, icon_name="refresh"
        )
        self.btn_check.clicked.connect(self._check_updates)
        self.btn_undo = make_button(
            "Deshacer transacción", "danger", theme=ctx.theme, icon_name="refresh"
        )
        self.btn_undo.clicked.connect(self._undo_selected)
        self.btn_reload = make_button(
            "Recargar", "secondary", theme=ctx.theme, icon_name="refresh"
        )
        self.btn_reload.clicked.connect(self._reload_current)
        for btn in (self.btn_install, self.btn_remove, self.btn_update_sel,
                    self.btn_update_all, self.btn_check, self.btn_undo, self.btn_reload):
            actions.addWidget(btn)
        actions.addStretch(1)
        left.addLayout(actions)
        body.addLayout(left, 1)

        # Panel de detalles
        self.details_scroll = VScrollArea(self.column)
        self.details_scroll.setFixedWidth(310)
        self.details_scroll.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        self.details_card = QFrame()
        self.details_card.setObjectName("InfoCard")
        self.details_card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        dl = QVBoxLayout(self.details_card)
        dl.setContentsMargins(14, 12, 14, 12)
        dl.setSpacing(6)
        self.detail_title = make_label("", "h3", wrap=True)
        self.detail_subtitle = make_label("", "muted", wrap=True)
        self.detail_meta = make_label("", "body", wrap=True, selectable=True)
        self.detail_desc = make_label("", "muted", wrap=True, selectable=True)
        dl.addWidget(self.detail_title)
        dl.addWidget(self.detail_subtitle)
        dl.addWidget(self.detail_meta)
        dl.addSpacing(2)
        dl.addWidget(self.detail_desc)
        dl.addStretch(1)
        self.details_scroll.setWidget(self.details_card)
        body.addWidget(self.details_scroll)
        self.col.addLayout(body, 1)

        # Señales del store
        store = ctx.store
        store.task_finished.connect(self._on_store_changed)
        store.task_started.connect(self._on_store_changed)
        store.task_updated.connect(self._on_store_task_updated)
        store.state_changed.connect(self._on_store_changed)
        store.updates_checking.connect(self._on_store_changed)

        self._switch_tab("search")

    # ------------------------------------------------------------------
    # Utilidades de estado
    # ------------------------------------------------------------------
    def _toast(self, message: str, kind: str = "info") -> None:
        self.ctx.store.toast.emit(message, kind)

    def _clear_list(self) -> None:
        self.list.blockSignals(True)
        self.list.clear()
        self.list.blockSignals(False)
        self._clear_details()

    def _clear_details(self, text: str = "Selecciona un elemento para ver su información.") -> None:
        self._detail_token += 1
        self.detail_title.setText("")
        self.detail_subtitle.setText("")
        self.detail_meta.setText(text)
        self.detail_desc.setText("")

    def _add_item(self, text: str, data: dict, icon_name: str, color) -> QListWidgetItem:
        item = QListWidgetItem(icons.icon(icon_name, color, 18), text)
        item.setData(Qt.ItemDataRole.UserRole, data)
        item.setSizeHint(QSize(0, 54))
        self.list.addItem(item)
        return item

    # ------------------------------------------------------------------
    # Pestañas
    # ------------------------------------------------------------------
    def _switch_tab(self, key: str) -> None:
        if self._tab in self._saved_text:
            self._saved_text[self._tab] = self.search_entry.text()
        self._tab = key
        self.tab_bar.blockSignals(True)
        self.tab_bar.setCurrentIndex([k for k, _label in TABS].index(key))
        self.tab_bar.blockSignals(False)
        is_search = key == "search"
        is_installed = key == "installed"
        self.search_row.setVisible(key in ("search", "installed"))
        self.btn_search.setVisible(is_search)
        self.search_entry.setFixedWidth(320 if is_search else 250)
        self.search_entry.setPlaceholderText(
            "Buscar paquetes por nombre…" if is_search else "Filtrar paquetes instalados…"
        )
        self.search_entry.blockSignals(True)
        self.search_entry.setText(self._saved_text.get(key, "") if key in ("search", "installed") else "")
        self.search_entry.blockSignals(False)
        self.btn_install.setVisible(is_search)
        self.btn_remove.setVisible(is_installed)
        self.btn_update_sel.setVisible(key == "updates")
        self.btn_update_all.setVisible(key == "updates")
        self.btn_check.setVisible(key == "updates")
        self.btn_undo.setVisible(key == "history")
        self.btn_reload.setVisible(key in ("installed", "history"))
        self._clear_list()
        if is_search:
            self.btn_repos.setVisible(True)
            if self._search_results:
                self._populate_search()
            else:
                self.info_label.setText(
                    "Escribe un nombre (o parte) y pulsa Intro o «Buscar» para consultar todos "
                    f"los paquetes de los repositorios de {motor.DISTRO}."
                )
        elif is_installed:
            self.btn_repos.setVisible(True)
            if self._installed_loaded:
                self._populate_installed()
            else:
                self.info_label.setText("Cargando paquetes instalados…")
                self._load_installed()
        elif key == "updates":
            self.btn_repos.setVisible(False)
            self._populate_updates()
        else:
            self.btn_repos.setVisible(False)
            if self._history_loaded:
                self._populate_history()
            else:
                self.info_label.setText("Cargando historial de transacciones…")
                self._load_history()

    def _populate_search(self) -> None:
        self._clear_list()
        rows = self._search_results
        total = len(rows)
        shown = rows[:300]
        for row in shown:
            mark = "   ·   Instalado" if row.get("installed") else ""
            repo = f"   ·   {row['repo']}" if row.get("repo") else ""
            text = f"{row['name']}   {row.get('evr') or ''}{mark}{repo}\n{row.get('summary') or ''}"
            self._add_item(text, row, "package", self.ctx.theme.accent)
        if total == 0:
            self.info_label.setText(f"No se encontraron paquetes para «{self._search_query}».")
        elif total > 300:
            self.info_label.setText(
                f"Mostrando 300 de {total} paquetes para «{self._search_query}». "
                "Sé más específico para acotar la búsqueda."
            )
        else:
            self.info_label.setText(f"{total} paquetes encontrados para «{self._search_query}».")

    def _populate_installed(self) -> None:
        self._clear_list()
        query = normalize_search(self.search_entry.text())
        rows = self._installed_items
        if query:
            parts = query.split()
            rows = [
                r for r in rows
                if all(p in normalize_search(r["name"] + " " + r.get("summary", "")) for p in parts)
            ]
        for row in rows:
            text = f"{row['name']}   {row.get('evr') or ''}\n{row.get('summary') or ''}"
            self._add_item(text, row, "package", self.ctx.theme.accent_text)
        total = len(self._installed_items)
        if not total:
            self.info_label.setText("No hay paquetes instalados.")
        elif query:
            self.info_label.setText(f"Mostrando {len(rows)} de {total} paquetes instalados.")
        else:
            self.info_label.setText(f"{total} paquetes {motor.FORMATO} instalados.")
        self._update_action_state()

    def _populate_updates(self) -> None:
        self._clear_list()
        store = self.ctx.store
        updates = [u for u in store.dnf_updates if u.kind == "dnf"]
        if store.checking_updates:
            self.info_label.setText(f"Buscando actualizaciones de paquetes de {motor.DISTRO}…")
        elif store.updates_error:
            self.info_label.setText(f"No se pudieron comprobar las actualizaciones: {store.updates_error}")
        elif not updates:
            self.info_label.setText(
                f"No hay actualizaciones pendientes de paquetes {motor.FORMATO}. "
                "Pulsa «Comprobar actualizaciones» para volver a consultar."
            )
        else:
            self.info_label.setText(
                f"{len(updates)} actualizaciones de paquetes {motor.FORMATO} disponibles."
            )
        for item in updates:
            data = {
                "kind": "update",
                "name": item.name,
                "pkgname": item.pkgname or item.name,
                "current_version": item.current_version,
                "new_version": item.new_version,
                "size": item.size,
            }
            ver = (f"{item.current_version}  →  {item.new_version}"
                   if item.current_version or item.new_version else "")
            size_txt = format_size(item.size) if item.size else ""
            extra = f"   ·   {size_txt}" if size_txt and size_txt != "—" else ""
            self._add_item(f"{item.name}   {ver}{extra}", data, "updates", self.ctx.theme.warning)
        self._update_action_state()

    def _populate_history(self) -> None:
        self._clear_list()
        rows = self._history_items
        for row in rows:
            actions = ", ".join(_action_label(a) for a in (row.get("actions") or []))
            status = row.get("status") or ""
            text = (
                f"#{row.get('id')}   {_fmt_timestamp(row.get('start_time'))}   ·   "
                f"{actions}   ·   {row.get('altered_count', 0)} paquetes   ·   {status}\n"
                f"{row.get('command_line') or ''}"
            )
            self._add_item(text, dict(row), "clock", self.ctx.theme.muted)
        if not rows:
            self.info_label.setText(f"Todavía no hay transacciones en el historial de {motor.GESTOR}.")
        else:
            self.info_label.setText(f"{len(rows)} transacciones en el historial de {motor.GESTOR}.")
        self._update_action_state()

    # ------------------------------------------------------------------
    # Carga de datos
    # ------------------------------------------------------------------
    def _load_installed(self, force: bool = False) -> None:
        if self._installed_loading:
            return
        if self._installed_loaded and not force:
            if self._tab == "installed":
                self._populate_installed()
            return
        self._installed_loading = True
        if self._tab == "installed":
            self.info_label.setText("Cargando paquetes instalados…")

        def done(items: list[dict], error: str) -> None:
            self._installed_loading = False
            if error:
                self.info_label.setText(f"No se pudo leer la lista de paquetes instalados: {error}")
                return
            rows: list[dict] = []
            for it in items:
                name = str(it.get("name") or "")
                if not name:
                    continue
                rows.append({
                    "name": name,
                    "evr": str(it.get("evr") or ""),
                    "arch": str(it.get("arch") or ""),
                    "summary": str(it.get("summary") or ""),
                    "install_size": int(it.get("install_size") or 0),
                    "installed": True,
                    "installed_evr": str(it.get("evr") or ""),
                })
            rows.sort(key=lambda r: (r["name"].casefold(), r["arch"]))
            self._installed_items = rows
            self._installed_loaded = True
            if self._tab == "installed":
                self._populate_installed()

        self.ctx.store.list_installed_packages(done)

    def _load_history(self, force: bool = False) -> None:
        if self._history_loading:
            return
        if self._history_loaded and not force:
            if self._tab == "history":
                self._populate_history()
            return
        self._history_loading = True
        if self._tab == "history":
            self.info_label.setText("Cargando historial de transacciones…")

        def done(rows: list[dict], error: str) -> None:
            self._history_loading = False
            if error:
                self.info_label.setText(f"No se pudo leer el historial: {error}")
                return
            self._history_items = rows if isinstance(rows, list) else []
            self._history_loaded = True
            if self._tab == "history":
                self._populate_history()

        self.ctx.store.system_history(done)

    # ------------------------------------------------------------------
    # Búsqueda y filtros
    # ------------------------------------------------------------------
    def _on_filter_text_changed(self, _text: str) -> None:
        if self._tab == "installed" and self._installed_loaded:
            self._populate_installed()

    def _on_search_requested(self) -> None:
        if self._tab != "search" or self._search_loading:
            return
        query = self.search_entry.text().strip()
        if not query:
            self._search_results = []
            self._search_query = ""
            self._clear_list()
            self.info_label.setText(
                "Escribe un nombre (o parte) y pulsa Intro o «Buscar» para consultar todos "
                f"los paquetes de los repositorios de {motor.DISTRO}."
            )
            return
        self._search_loading = True
        self.btn_search.setEnabled(False)
        self._search_query = query
        self._clear_list()
        self.info_label.setText(f"Buscando paquetes «{query}»…")
        pattern = query if any(ch in query for ch in "*?[]") else f"*{query}*"

        def done(items: list[dict], error: str) -> None:
            self._search_loading = False
            self.btn_search.setEnabled(True)
            if self._tab != "search":
                return
            if error:
                self.info_label.setText(f"No se pudo buscar: {error}")
                return
            groups: dict[tuple[str, str], dict] = {}
            for row in items:
                name = str(row.get("name") or "")
                if not name:
                    continue
                arch = str(row.get("arch") or "")
                key = (name, arch)
                g = groups.get(key)
                if g is None:
                    g = {
                        "name": name, "arch": arch, "evr": "", "repo": "", "summary": "",
                        "download_size": 0, "install_size": 0, "installed": False,
                        "installed_evr": "", "installed_size": 0,
                    }
                    groups[key] = g
                scope = str(row.get("scope") or "")
                if scope == "installed" or bool(row.get("is_installed")):
                    g["installed"] = True
                    g["installed_evr"] = str(row.get("evr") or "")
                    g["installed_size"] = int(row.get("install_size") or 0)
                    if not g["summary"]:
                        g["summary"] = str(row.get("summary") or "")
                    if not g["evr"]:
                        g["evr"] = str(row.get("evr") or "")
                        g["repo"] = "@System"
                else:
                    g["evr"] = str(row.get("evr") or "")
                    g["repo"] = str(row.get("repo_id") or row.get("from_repo_id") or "")
                    g["summary"] = str(row.get("summary") or g["summary"] or "")
                    g["download_size"] = int(row.get("download_size") or 0)
                    g["install_size"] = int(row.get("install_size") or 0)
            rows = list(groups.values())
            rows.sort(key=lambda r: (0 if r["installed"] else 1, r["name"].casefold(), r["arch"]))
            self._search_results = rows
            self._populate_search()

        self.ctx.store.search_system_packages(pattern, done)

    # ------------------------------------------------------------------
    # Selección y detalles
    # ------------------------------------------------------------------
    def _on_selection_changed(self) -> None:
        items = self.list.selectedItems()
        if not items:
            self._clear_details()
            self._update_action_state()
            return
        item = self.list.currentItem()
        if item is None:
            item = items[0]
        data = item.data(Qt.ItemDataRole.UserRole)
        if not isinstance(data, dict):
            self._update_action_state()
            return
        if self._tab == "history":
            self._show_history_details(data)
        elif self._tab == "updates":
            self._show_update_details(data)
        else:
            self._show_package_details(data)
        self._update_action_state()

    def _on_item_activated(self, item: QListWidgetItem) -> None:
        if self._tab == "search":
            self._install_selected()
        elif self._tab == "installed":
            self._remove_selected()
        elif self._tab == "updates":
            self._update_selected()
        elif self._tab == "history":
            self._undo_selected()

    def _update_action_state(self) -> None:
        selected = [it.data(Qt.ItemDataRole.UserRole) for it in self.list.selectedItems()]
        selected = [d for d in selected if isinstance(d, dict)]
        if self._tab == "search":
            self.btn_install.setEnabled(any(not d.get("installed") for d in selected))
        elif self._tab == "installed":
            self.btn_remove.setEnabled(bool(selected))
        elif self._tab == "updates":
            self.btn_update_sel.setEnabled(bool(selected))
            self.btn_update_all.setEnabled(bool(self.ctx.store.dnf_updates))
        elif self._tab == "history":
            self.btn_undo.setEnabled(len(selected) == 1)

    def _show_package_details(self, data: dict) -> None:
        token = self._detail_token + 1
        self._detail_token = token
        initial = dict(data)
        self._render_package_details(initial, None)
        name = str(data.get("name") or "")
        if not name:
            return
        if not data.get("description"):
            self.detail_desc.setText("Cargando descripción…")

        def callback(info: dict) -> None:
            if token != self._detail_token:
                return
            merged = dict(initial)
            for key, value in (info or {}).items():
                if value not in (None, "", 0):
                    merged[key] = value
            self._render_package_details(merged, info or {})
            if not (info or {}).get("description"):
                self.detail_desc.setText("")

        self.ctx.store.get_dnf_info(name, callback)

    def _render_package_details(self, data: dict, info: Optional[dict]) -> None:
        info = info or {}
        name = str(info.get("name") or data.get("name") or "")
        evr = str(info.get("evr") or data.get("evr") or "")
        installed_evr = str(info.get("installed_evr") or data.get("installed_evr") or "")
        installed = bool(installed_evr or data.get("installed") or info.get("installed_evr"))
        summary = str(info.get("summary") or data.get("summary") or "")
        repo = str(data.get("repo") or info.get("repo_id") or "")
        arch = str(info.get("arch") or data.get("arch") or "")
        download = int(info.get("download_size") or data.get("download_size") or 0)
        install_size = int(
            info.get("installed_size") or info.get("install_size")
            or data.get("install_size") or data.get("installed_size") or 0
        )
        license_ = str(info.get("license") or data.get("license") or "")
        url = str(info.get("url") or data.get("url") or "")
        description = str(info.get("description") or data.get("description") or "")

        lines: list[str] = []
        if installed:
            status = "Instalado"
            if installed_evr:
                status += f" ({installed_evr})"
            if evr and evr != installed_evr:
                status += f"  ·  disponible {evr}"
            lines.append(f"Estado: {status}")
        else:
            lines.append("Estado: disponible para instalar")
        if evr:
            lines.append(f"Versión: {evr}")
        if arch:
            lines.append(f"Arquitectura: {arch}")
        if repo:
            lines.append(f"Repositorio: {repo}")
        if download:
            lines.append(f"Descarga: {format_size(download)}")
        if install_size:
            lines.append(f"Tamaño instalado: {format_size(install_size)}")
        if license_:
            lines.append(f"Licencia: {license_}")
        if url:
            lines.append(f"Sitio web: {url}")

        self.detail_title.setText(name)
        self.detail_subtitle.setText(summary)
        self.detail_meta.setText("\n".join(lines))
        self.detail_desc.setText(description)

    def _show_update_details(self, data: dict) -> None:
        token = self._detail_token + 1
        self._detail_token = token
        name = str(data.get("name") or "")
        lines = [
            "Actualización pendiente",
            f"Versión actual: {data.get('current_version') or '—'}",
            f"Versión nueva: {data.get('new_version') or '—'}",
        ]
        if data.get("size"):
            lines.append(f"Descarga: {format_size(data['size'])}")
        self.detail_title.setText(name)
        self.detail_subtitle.setText(f"Paquete {motor.FORMATO} de {motor.DISTRO}")
        self.detail_meta.setText("\n".join(lines))
        self.detail_desc.setText("Cargando descripción…")
        pkgname = str(data.get("pkgname") or name)

        def callback(info: dict) -> None:
            if token != self._detail_token:
                return
            desc = str((info or {}).get("description") or "")
            self.detail_desc.setText(desc)

        self.ctx.store.get_dnf_info(pkgname, callback)

    def _show_history_details(self, row: dict) -> None:
        token = self._detail_token + 1
        self._detail_token = token
        tx_id = int(row.get("id") or 0)
        self._render_history_details(row, self._history_details.get(tx_id))
        if tx_id and tx_id not in self._history_details:
            def callback(info: dict, error: str) -> None:
                if error or not info:
                    return
                self._history_details[tx_id] = info
                if token == self._detail_token and self._tab == "history":
                    self._render_history_details(row, info)

            self.ctx.store.system_history_info(tx_id, callback)

    def _render_history_details(self, row: dict, info: Optional[dict]) -> None:
        tx_id = row.get("id")
        actions = ", ".join(_action_label(a) for a in (row.get("actions") or []))
        lines = [
            f"Fecha: {_fmt_timestamp(row.get('start_time'))}",
            f"Acciones: {actions or '—'}",
            f"Estado: {row.get('status') or '—'}",
            f"Paquetes afectados: {row.get('altered_count', 0)}",
            f"Orden: {row.get('command_line') or '—'}",
        ]
        self.detail_title.setText(f"Transacción #{tx_id}")
        self.detail_subtitle.setText(f"Historial de {motor.GESTOR}")
        self.detail_meta.setText("\n".join(lines))
        desc_lines: list[str] = []
        if info:
            packages = info.get("packages") or []
            for pkg in packages:
                action = _action_label(str(pkg.get("action") or ""))
                nevra = str(pkg.get("nevra") or "")
                reason = str(pkg.get("reason") or "")
                extra = f" ({reason})" if reason and reason != "User" else ""
                desc_lines.append(f"{action}: {nevra}{extra}")
        self.detail_desc.setText("\n".join(desc_lines))

    # ------------------------------------------------------------------
    # Acciones
    # ------------------------------------------------------------------
    def _confirm(self, title: str, text: str, informative: str, accept_label: str,
                 destructive: bool = False) -> bool:
        box = QMessageBox(self)
        box.setWindowTitle(title)
        box.setIcon(QMessageBox.Icon.Warning if destructive else QMessageBox.Icon.Question)
        box.setText(text)
        box.setInformativeText(informative)
        role = QMessageBox.ButtonRole.DestructiveRole if destructive else QMessageBox.ButtonRole.AcceptRole
        accept = box.addButton(accept_label, role)
        cancel = box.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(cancel)
        box.exec()
        return box.clickedButton() is accept

    def _selected_dicts(self) -> list[dict]:
        result = []
        for it in self.list.selectedItems():
            data = it.data(Qt.ItemDataRole.UserRole)
            if isinstance(data, dict):
                result.append(data)
        return result

    def _install_selected(self) -> None:
        rows = self._selected_dicts()
        names = [r["name"] for r in rows if not r.get("installed")]
        if not names:
            self._toast("Selecciona al menos un paquete que no esté instalado.", "info")
            return
        if len(names) == 1:
            title, text = "Instalar paquete", f"¿Instalar «{names[0]}»?"
        else:
            title, text = "Instalar paquetes", f"¿Instalar {len(names)} paquetes?"
        shown = ", ".join(names[:10]) + (f" y {len(names) - 10} más" if len(names) > 10 else "")
        if not self._confirm(
            title, text,
            f"Paquetes: {shown}.\nSe descargarán e instalarán con sus dependencias. "
            f"{motor.DISTRO} puede pedirte autorización.",
            "Instalar",
        ):
            return
        self.ctx.store.install_system_packages(names)

    def _remove_selected(self) -> None:
        names = [r["name"] for r in self._selected_dicts() if r.get("name")]
        if not names:
            return
        self.info_label.setText("Comprobando qué paquetes se quitarían…")
        self.btn_remove.setEnabled(False)

        def done(extra: list[str], error: str) -> None:
            self.btn_remove.setEnabled(True)
            if self._tab == "installed":
                self._populate_installed()
            if error:
                box = QMessageBox(self)
                box.setWindowTitle("Desinstalar paquetes")
                box.setIcon(QMessageBox.Icon.Information)
                box.setText("No se pueden desinstalar los paquetes seleccionados.")
                box.setInformativeText(error)
                box.addButton("Entendido", QMessageBox.ButtonRole.AcceptRole)
                box.exec()
                return
            if len(names) == 1:
                text = f"¿Desinstalar «{names[0]}»?"
            else:
                text = f"¿Desinstalar {len(names)} paquetes?"
            shown = ", ".join(names[:10]) + (f" y {len(names) - 10} más" if len(names) > 10 else "")
            informative = f"Paquetes: {shown}."
            if extra:
                more = ", ".join(extra[:10]) + (f" y {len(extra) - 10} más" if len(extra) > 10 else "")
                informative += (
                    f"\nTambién se quitarán {len(extra)} paquetes que dependen de ellos: {more}."
                )
            informative += f"\n{motor.DISTRO} puede pedirte autorización."
            if self._confirm("Desinstalar paquetes", text, informative, "Desinstalar", destructive=True):
                self.ctx.store.remove_system_packages(names)

        self.ctx.store.preview_remove_names(names, done)

    def _update_selected(self) -> None:
        rows = self._selected_dicts()
        names = [str(r.get("pkgname") or r.get("name") or "") for r in rows]
        names = [n for n in names if n]
        if not names:
            self._toast("Selecciona al menos una actualización.", "info")
            return
        text = (f"¿Actualizar «{names[0]}»?" if len(names) == 1
                else f"¿Actualizar {len(names)} paquetes?")
        shown = ", ".join(names[:10]) + (f" y {len(names) - 10} más" if len(names) > 10 else "")
        if not self._confirm("Actualizar paquetes", text,
                             f"Paquetes: {shown}.\n{motor.DISTRO} puede pedirte autorización.",
                             "Actualizar"):
            return
        self.ctx.store.upgrade_system_packages(names)

    def _update_all(self) -> None:
        if not self._confirm(
            "Actualizar todo",
            f"¿Actualizar todos los paquetes {motor.FORMATO} del sistema?",
            "Se actualizarán todos los paquetes con actualizaciones disponibles en los "
            f"repositorios de {motor.DISTRO}. {motor.DISTRO} puede pedirte autorización.",
            "Actualizar todo",
        ):
            return
        self.ctx.store.upgrade_all_system_packages()

    def _check_updates(self) -> None:
        self.info_label.setText(f"Buscando actualizaciones de paquetes de {motor.DISTRO}…")
        self.ctx.store.check_updates(silent=False)

    def _refresh_repositories(self) -> None:
        self._toast(f"Actualizando los metadatos de los repositorios de {motor.DISTRO}…")
        self.ctx.store.refresh_system_repositories()

    def _undo_selected(self) -> None:
        rows = self._selected_dicts()
        if len(rows) != 1:
            self._toast("Selecciona una transacción del historial.", "info")
            return
        row = rows[0]
        tx_id = int(row.get("id") or 0)
        if not tx_id:
            return
        actions = ", ".join(_action_label(a) for a in (row.get("actions") or []))
        if not self._confirm(
            f"Deshacer transacción #{tx_id}",
            f"¿Revertir la transacción #{tx_id}?",
            f"Se desharán estos cambios: {actions or '—'} ({row.get('altered_count', 0)} paquetes).\n"
            f"Orden original: {row.get('command_line') or '—'}\n"
            f"{motor.DISTRO} puede pedirte autorización. Esta operación también quedará en el historial.",
            "Deshacer",
            destructive=True,
        ):
            return
        self.ctx.store.undo_system_transaction(tx_id)

    def _reload_current(self) -> None:
        if self._tab == "installed":
            self.info_label.setText("Recargando paquetes instalados…")
            self._load_installed(force=True)
        elif self._tab == "history":
            self.info_label.setText("Recargando historial…")
            self._load_history(force=True)

    # ------------------------------------------------------------------
    # Señales del store y eventos
    # ------------------------------------------------------------------
    def _on_store_task_updated(self, task) -> None:
        if getattr(task, "kind", "") in SYSTEM_TASK_KINDS:
            self._installed_loaded = False
            self._update_action_state()

    def _on_store_changed(self, *_args) -> None:
        if not self.isVisible():
            return
        if self._tab == "updates":
            self._populate_updates()
        else:
            self._update_action_state()

    def on_task_finished(self, task) -> None:
        kind = getattr(task, "kind", "")
        if kind not in SYSTEM_TASK_KINDS:
            return
        self._installed_loaded = False
        if kind in ("dnf-install", "dnf-remove", "dnf-upgrade", "dnf-upgrade-all",
                    "dnf-history-undo"):
            self._history_loaded = False
            self._history_details.clear()
        if not self.isVisible():
            return
        if self._tab == "installed":
            self._load_installed(force=True)
        elif self._tab == "search" and self._search_query:
            self._on_search_requested()
        elif self._tab == "updates":
            self._populate_updates()
        elif self._tab == "history":
            self._load_history(force=True)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if self._tab == "installed" and not self._installed_loaded:
            self._load_installed()
        elif self._tab == "history" and not self._history_loaded:
            self._load_history()
        elif self._tab == "updates":
            self._populate_updates()
