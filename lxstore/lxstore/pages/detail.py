"""Página de detalle de una aplicación."""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .. import icons, motor, translations
from ..backends import summarize_flatpak_permissions
from ..context import AppContext
from ..images import app_pixmap
from ..models import AppEntry, format_date, format_size, source_priority
from ..settings import get_bool
from ..widgets import (
    ComboBox,
    HScrollArea,
    Pill,
    Spinner,
    VScrollArea,
    clear_layout,
    make_button,
    make_label,
    set_prop,
    source_tone,
    task_short_text,
)


# ---------------------------------------------------------------------------
# Capturas de pantalla
# ---------------------------------------------------------------------------


class ScreenshotViewer(QDialog):
    def __init__(self, parent: Optional[QWidget], title: str, pixmap: QPixmap, theme):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setStyleSheet(f"QDialog {{ background: {theme.bg.name()}; }}")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(6)
        max_w, max_h = 900, 560
        shown = pixmap
        if pixmap.width() > max_w or pixmap.height() > max_h:
            shown = pixmap.scaled(max_w, max_h, Qt.AspectRatioMode.KeepAspectRatio,
                                  Qt.TransformationMode.SmoothTransformation)
        label = QLabel(self)
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setPixmap(shown)
        layout.addWidget(label)
        hint = make_label("Haz clic o pulsa Esc para cerrar", "caption", align=Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(hint)
        self.adjustSize()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self.accept()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() in (Qt.Key.Key_Escape, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.accept()
            return
        super().keyPressEvent(event)


class ScreenshotTile(QFrame):
    def __init__(self, ctx: AppContext, url: str, width: int = 300, height: int = 180,
                 parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.ctx = ctx
        self.url = url
        self._pix: Optional[QPixmap] = None
        self._scaled: Optional[QPixmap] = None
        self._failed = False
        self.setObjectName("ScreenshotFrame")
        self.setFixedSize(width, height)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Haz clic para ampliar la captura")
        ctx.images.loaded.connect(self._on_loaded)
        pm = ctx.images.get(url)
        if pm is not None:
            self._set_pixmap(pm)

    def _set_pixmap(self, pm: QPixmap) -> None:
        """Guarda la captura y su versión ya escalada al tamaño de la miniatura.

        Escalar una imagen grande en cada repintado es caro; así se hace una
        sola vez (importante en equipos con pocos recursos).
        """
        self._pix = pm
        w, h = self.width(), self.height()
        if pm.width() > w or pm.height() > h:
            self._scaled = pm.scaled(QSize(w, h), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                     Qt.TransformationMode.SmoothTransformation)
        else:
            self._scaled = pm

    def _on_loaded(self, url: str, pm: QPixmap) -> None:
        if url != self.url:
            return
        if pm.isNull():
            self._failed = True
            self._pix = None
            self._scaled = None
            self.setCursor(Qt.CursorShape.ArrowCursor)
            self.setToolTip("")
        else:
            self._set_pixmap(pm)
        self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self._pix is not None:
            viewer = ScreenshotViewer(self.window(), "Captura de pantalla", self._pix, self.ctx.theme)
            viewer.exec()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, 9, 9)
        p.fillPath(path, QColor(self.ctx.theme.surface_alt))
        p.save()
        p.setClipPath(path)
        if self._scaled is not None and not self._scaled.isNull():
            w, h = self.width(), self.height()
            scaled = self._scaled
            x = (w - scaled.width()) // 2
            y = (h - scaled.height()) // 2
            p.drawPixmap(x, y, scaled)
        else:
            color = self.ctx.theme.faint
            glyph = icons.pixmap_auto("photo", color, 30)
            p.drawPixmap((self.width() - 30) // 2, self.height() // 2 - 25, glyph)
            text = "Vista previa no disponible" if self._failed else "Cargando captura…"
            p.setPen(QColor(self.ctx.theme.muted))
            font = p.font()
            font.setPointSizeF(8.5)
            p.setFont(font)
            p.drawText(self.rect().adjusted(8, 20, -8, 0), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter, text)
        p.restore()
        # Borde
        p.setPen(QColor(self.ctx.theme.border))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        p.end()


# ---------------------------------------------------------------------------
# Página de detalle
# ---------------------------------------------------------------------------


class DetailPage(QWidget):
    entry_action = Signal(object, str)   # (entry, install|open|remove|update)

    def __init__(self, ctx: AppContext, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.ctx = ctx
        self.setObjectName("RootPage")
        self.group_key: Optional[str] = None
        self.selected_key: Optional[str] = None
        self.members: list[AppEntry] = []
        self.entry: Optional[AppEntry] = None
        self._dnf_info: dict[str, dict] = {}
        self._shot_tiles: list[ScreenshotTile] = []
        self._permissions: dict[str, str] = {}
        self._permissions_started: set[str] = set()
        self._english_cache: dict[str, bool] = {}
        self._translation_key: Optional[str] = None
        self._translation_data: Optional[dict] = None
        self._translation_view = False
        self._translating_key: Optional[str] = None
        self._translation_auto_tried = False

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.scroll = VScrollArea(self)
        root.addWidget(self.scroll, 1)

        content = QWidget()
        outer = QHBoxLayout(content)
        outer.setContentsMargins(18, 14, 18, 26)
        outer.setSpacing(0)
        outer.addStretch(1)
        self.column = QWidget(content)
        self.column.setMaximumWidth(900)
        self.column.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.col = QVBoxLayout(self.column)
        self.col.setContentsMargins(0, 0, 0, 0)
        self.col.setSpacing(16)
        outer.addWidget(self.column, 1000)
        outer.addStretch(1)
        self.scroll.setWidget(content)

        # --- Cabecera -----------------------------------------------------
        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(16)
        self.icon_tile = QLabel(self.column)
        self.icon_tile.setFixedSize(118, 118)
        self.icon_tile.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon_tile.setObjectName("DetailIconTile")
        self.icon_tile.setStyleSheet(
            f"background: {ctx.theme.surface.name()}; border: 1px solid {ctx.theme.border.name()}; border-radius: 20px;"
        )
        header.addWidget(self.icon_tile, 0, Qt.AlignmentFlag.AlignTop)

        info_col = QVBoxLayout()
        info_col.setContentsMargins(0, 1, 0, 0)
        info_col.setSpacing(4)
        self.name_label = make_label("", "h1", wrap=True)
        self.name_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        info_col.addWidget(self.name_label)
        self.dev_label = make_label("", "body")
        self.dev_label.setStyleSheet(f"font-size: 12px; color: {ctx.theme.muted.name()};")
        info_col.addWidget(self.dev_label)
        self.summary_label = make_label("", "body", wrap=True)
        self.summary_label.setStyleSheet("font-size: 13px;")
        info_col.addWidget(self.summary_label)
        info_col.addSpacing(2)

        pills_row = QHBoxLayout()
        pills_row.setContentsMargins(0, 0, 0, 0)
        pills_row.setSpacing(6)
        self.source_pill = Pill("", "accent")
        self.installed_pill = Pill("Instalada", "success")
        self.update_pill = Pill("Actualización disponible", "warning")
        self.group_pill = Pill("", "neutral")
        pills_row.addWidget(self.source_pill)
        pills_row.addWidget(self.installed_pill)
        pills_row.addWidget(self.update_pill)
        pills_row.addWidget(self.group_pill)
        pills_row.addStretch(1)
        info_col.addLayout(pills_row)
        info_col.addSpacing(5)

        actions_row = QHBoxLayout()
        actions_row.setContentsMargins(0, 0, 0, 0)
        actions_row.setSpacing(8)
        self.btn_primary = make_button("Instalar", "primary", theme=ctx.theme, icon_name="download")
        self.btn_primary.setMinimumWidth(104)
        self.btn_primary.clicked.connect(self._on_primary)
        actions_row.addWidget(self.btn_primary)
        self.btn_update = make_button("Actualizar", "secondary", theme=ctx.theme, icon_name="download",
                                      icon_color=ctx.theme.accent)
        self.btn_update.clicked.connect(self._on_update)
        actions_row.addWidget(self.btn_update)
        self.btn_secondary = make_button("Desinstalar", "danger", theme=ctx.theme)
        self.btn_secondary.clicked.connect(self._on_remove)
        actions_row.addWidget(self.btn_secondary)
        actions_row.addSpacing(6)
        self.source_box = QWidget(self.column)
        source_layout = QHBoxLayout(self.source_box)
        source_layout.setContentsMargins(0, 0, 0, 0)
        source_layout.setSpacing(8)
        source_layout.addWidget(make_label("Origen:", "caption"))
        self.source_combo = ComboBox(ctx, self.source_box)
        self.source_combo.setMinimumWidth(148)
        self.source_combo.currentIndexChanged.connect(self._on_source_changed)
        source_layout.addWidget(self.source_combo)
        actions_row.addWidget(self.source_box)
        actions_row.addStretch(1)
        info_col.addLayout(actions_row)
        header.addLayout(info_col, 1)
        self.col.addLayout(header)

        # --- Panel de progreso ---------------------------------------------
        self.progress_panel = QFrame(self.column)
        self.progress_panel.setProperty("card", "true")
        pp = QHBoxLayout(self.progress_panel)
        pp.setContentsMargins(12, 9, 12, 9)
        pp.setSpacing(10)
        self.progress_spinner = Spinner(ctx.theme, 18, self.progress_panel, line_width=2.4)
        pp.addWidget(self.progress_spinner)
        progress_text = QVBoxLayout()
        progress_text.setContentsMargins(0, 0, 0, 0)
        progress_text.setSpacing(2)
        self.progress_title = make_label("", "h3")
        progress_text.addWidget(self.progress_title)
        self.progress_detail = make_label("", "caption")
        progress_text.addWidget(self.progress_detail)
        pp.addLayout(progress_text, 1)
        self.progress_bar = QProgressBar(self.progress_panel)
        self.progress_bar.setFixedWidth(140)
        self.progress_bar.setTextVisible(False)
        pp.addWidget(self.progress_bar)
        self.btn_cancel = make_button("Cancelar", "secondary", theme=ctx.theme)
        self.btn_cancel.clicked.connect(self._on_cancel)
        pp.addWidget(self.btn_cancel)
        self.progress_panel.hide()
        self.col.addWidget(self.progress_panel)

        # --- Capturas --------------------------------------------------------
        self.shots_section = QWidget(self.column)
        shots_layout = QVBoxLayout(self.shots_section)
        shots_layout.setContentsMargins(0, 0, 0, 0)
        shots_layout.setSpacing(6)
        shots_layout.addWidget(make_label("Capturas de pantalla", "h3"))
        self.shots_scroll = HScrollArea(self.shots_section)
        self.shots_scroll.setFixedHeight(182)
        self.shots_container = QWidget()
        self.shots_row = QHBoxLayout(self.shots_container)
        self.shots_row.setContentsMargins(0, 0, 0, 0)
        self.shots_row.setSpacing(10)
        self.shots_row.addStretch(1)
        self.shots_scroll.setWidget(self.shots_container)
        shots_layout.addWidget(self.shots_scroll)
        self.col.addWidget(self.shots_section)

        # --- Descripción -------------------------------------------------------
        self.desc_section = QWidget(self.column)
        desc_layout = QVBoxLayout(self.desc_section)
        desc_layout.setContentsMargins(0, 0, 0, 0)
        desc_layout.setSpacing(6)
        desc_header = QHBoxLayout()
        desc_header.setContentsMargins(0, 0, 0, 0)
        desc_header.setSpacing(8)
        desc_header.addWidget(make_label("Descripción", "h3"))
        desc_header.addStretch(1)
        self.btn_translate = make_button("Traducir al español", "ghost", theme=ctx.theme)
        self.btn_translate.setToolTip("Traducir esta ficha al español")
        self.btn_translate.clicked.connect(self._on_translate_clicked)
        self.btn_translate.hide()
        desc_header.addWidget(self.btn_translate)
        desc_layout.addLayout(desc_header)
        self.desc_label = QLabel("", self.desc_section)
        self.desc_label.setWordWrap(True)
        self.desc_label.setTextFormat(Qt.TextFormat.RichText)
        self.desc_label.setOpenExternalLinks(True)
        self.desc_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        self.desc_label.setStyleSheet(f"font-size: 13px; color: {ctx.theme.text.name()};")
        self.desc_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        desc_layout.addWidget(self.desc_label)
        self.col.addWidget(self.desc_section)

        # --- Información --------------------------------------------------------
        self.info_section = QWidget(self.column)
        info_layout = QVBoxLayout(self.info_section)
        info_layout.setContentsMargins(0, 0, 0, 0)
        info_layout.setSpacing(6)
        info_layout.addWidget(make_label("Información", "h3"))
        self.info_card = QFrame(self.info_section)
        self.info_card.setObjectName("InfoCard")
        self.info_grid = QGridLayout(self.info_card)
        self.info_grid.setContentsMargins(16, 12, 16, 12)
        self.info_grid.setHorizontalSpacing(18)
        self.info_grid.setVerticalSpacing(6)
        self.info_grid.setColumnStretch(1, 1)
        info_layout.addWidget(self.info_card)
        self.col.addWidget(self.info_section)
        self.col.addStretch(1)

        # Señales
        store = ctx.store
        store.state_changed.connect(self._on_state_changed)
        store.task_started.connect(self._on_task_signal)
        store.task_updated.connect(self._on_task_signal)
        store.task_finished.connect(self._on_task_signal)

    # ------------------------------------------------------------------
    # API pública
    # ------------------------------------------------------------------
    def set_entry(self, entry: AppEntry, reset_scroll: bool = True) -> None:
        group_key = entry.group_key or entry.key
        same_group = (group_key == self.group_key)
        self.group_key = group_key
        self.selected_key = entry.key
        self._load_group(prefer_key=entry.key, rebuild_static=True)
        if reset_scroll or not same_group:
            self.scroll.verticalScrollBar().setValue(0)

    def refresh(self) -> None:
        if not self.group_key:
            return
        self._load_group(prefer_key=self.selected_key, rebuild_static=False)

    # ------------------------------------------------------------------
    # Carga del grupo / visualización
    # ------------------------------------------------------------------
    def _load_group(self, prefer_key: Optional[str], rebuild_static: bool) -> None:
        store = self.ctx.store
        catalog = store.catalog
        if catalog is None or not self.group_key:
            return
        members = list(catalog.group_members(self.group_key))
        if not members and self.entry is not None:
            members = [self.entry]
        if not members:
            return
        members.sort(key=lambda e: (
            0 if store.is_installed(e) else 1,
            source_priority(e.source),
            e.name.casefold(),
            e.key,
        ))
        self.members = members
        entry = None
        for member in members:
            if member.key == prefer_key:
                entry = member
                break
        if entry is None:
            entry = catalog.resolve_group(self.group_key, store.installed_keys) or members[0]
        self._display(entry, rebuild_static=rebuild_static)

    def _display(self, entry: AppEntry, rebuild_static: bool = True) -> None:
        self.entry = entry
        self.selected_key = entry.key
        store = self.ctx.store
        theme = self.ctx.theme

        # Icono y textos
        self.icon_tile.setPixmap(app_pixmap(entry, 92, theme))
        self.name_label.setText(entry.name)
        self.dev_label.setText(f"por {entry.developer}" if entry.developer else "")
        self.dev_label.setVisible(bool(entry.developer))
        # Selector de origen
        self.source_combo.blockSignals(True)
        self.source_combo.clear()
        for member in self.members:
            label = f"{member.source_label} ({'Flatpak' if member.is_flatpak else motor.FORMATO})"
            self.source_combo.addItem(label)
        selected_index = 0
        for idx, member in enumerate(self.members):
            if member.key == entry.key:
                selected_index = idx
                break
        self.source_combo.setCurrentIndex(selected_index)
        self.source_combo.blockSignals(False)
        self.source_box.setVisible(len(self.members) > 1)

        if rebuild_static:
            self._build_screenshots(entry)
            self._build_description(entry)
        self._prepare_translation(entry, rebuild_static=rebuild_static)
        self._maybe_fetch_permissions(entry)
        self._update_dynamic()
        self._maybe_fetch_dnf_info(entry)

    def _original_description_html(self, entry: AppEntry) -> str:
        html = entry.description or ""
        if not html and entry.summary:
            from html import escape
            html = f"<p>{escape(entry.summary)}</p>"
        return html or "Sin descripción disponible."

    def _build_description(self, entry: AppEntry) -> None:
        self.desc_label.setText(self._original_description_html(entry))
        self.desc_section.setVisible(True)

    # ------------------------------------------------------------------
    # Traducción de la ficha
    # ------------------------------------------------------------------
    def _entry_is_english(self, entry: AppEntry) -> bool:
        cached = self._english_cache.get(entry.key)
        if cached is None:
            plain = translations.html_to_text(entry.description or "")
            cached = translations.looks_english(entry.summary or "", plain)
            self._english_cache[entry.key] = cached
        return cached

    def _prepare_translation(self, entry: AppEntry, rebuild_static: bool = False) -> None:
        if self._translation_key != entry.key:
            self._translation_key = entry.key
            self._translation_data = translations.cached(entry)
            auto = get_bool("auto_translate", True)
            self._translation_view = bool(self._translation_data) and auto
            self._translation_auto_tried = False
        elif self._translation_data is None:
            self._translation_data = translations.cached(entry)
        self._apply_entry_texts()
        self._refresh_translation_ui(auto=rebuild_static)

    def _apply_entry_texts(self) -> None:
        entry = self.entry
        if entry is None:
            return
        tr = self._translation_data if (self._translation_view and self._translation_data) else None
        summary = (tr or {}).get("summary") or entry.summary or ""
        self.summary_label.setText(summary)
        self.summary_label.setVisible(bool(summary))
        html = (tr or {}).get("description") or self._original_description_html(entry)
        self.desc_label.setText(html)

    def _refresh_translation_ui(self, auto: bool = False) -> None:
        entry = self.entry
        if entry is None:
            return
        english = self._entry_is_english(entry)
        has_translation = self._translation_data is not None
        show_button = english or has_translation
        self.btn_translate.setVisible(show_button)
        if not show_button:
            return
        if self._translating_key == entry.key:
            self.btn_translate.setText("Traduciendo…")
            self.btn_translate.setEnabled(False)
            return
        if (not has_translation and auto and not self._translation_auto_tried
                and get_bool("auto_translate", True)):
            self._translation_auto_tried = True
            self._start_translation(entry)
            return
        self.btn_translate.setEnabled(True)
        if has_translation:
            if self._translation_view:
                self.btn_translate.setText("Ver original")
                self.btn_translate.setToolTip("Mostrar el texto original")
            else:
                self.btn_translate.setText("Traducir al español")
                self.btn_translate.setToolTip("Mostrar la traducción al español")
        else:
            self.btn_translate.setText("Traducir al español")
            self.btn_translate.setToolTip("Traducir esta ficha al español")

    def _start_translation(self, entry: AppEntry) -> None:
        key = entry.key
        self._translating_key = key
        self.btn_translate.setVisible(True)
        self.btn_translate.setEnabled(False)
        self.btn_translate.setText("Traduciendo…")

        def done(k: str, data: Optional[dict]) -> None:
            if self._translating_key == k:
                self._translating_key = None
            if self.entry is None or self.entry.key != key:
                return
            if data is None:
                self.ctx.store.toast.emit(
                    "No se pudo traducir la ficha. Comprueba la conexión a internet.", "error"
                )
                self._translation_data = None
                self._translation_view = False
            else:
                self._translation_data = data
                self._translation_view = True
            self._refresh_translation_ui(auto=False)
            self._apply_entry_texts()

        self.ctx.store.translate_entry_async(entry, done)

    def _on_translate_clicked(self) -> None:
        entry = self.entry
        if entry is None:
            return
        if self._translating_key == entry.key:
            return
        if self._translation_data is not None:
            self._translation_view = not self._translation_view
            self._refresh_translation_ui(auto=False)
            self._apply_entry_texts()
            return
        self._translation_auto_tried = True
        self._start_translation(entry)

    # ------------------------------------------------------------------
    # Permisos de Flatpak
    # ------------------------------------------------------------------
    def _maybe_fetch_permissions(self, entry: AppEntry) -> None:
        store = self.ctx.store
        if not entry.is_flatpak or entry.local_only or not entry.app_id:
            return
        if not store.is_installed(entry):
            return
        if entry.key in self._permissions or entry.key in self._permissions_started:
            return
        inst = store.installed_info(entry)
        installation = getattr(inst, "installation", "system") or "system"
        self._permissions_started.add(entry.key)
        key = entry.key

        def callback(text: str) -> None:
            self._permissions[key] = text or ""
            if self.entry is not None and self.entry.key == key and self.isVisible():
                self._fill_info()

        store.get_flatpak_permissions(entry.app_id, installation, entry.key, callback)

    def _build_screenshots(self, entry: AppEntry) -> None:
        for tile in self._shot_tiles:
            tile.setParent(None)
            tile.deleteLater()
        self._shot_tiles = []
        while self.shots_row.count():
            item = self.shots_row.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        for url in entry.screenshots:
            tile = ScreenshotTile(self.ctx, url, parent=self.shots_container)
            self._shot_tiles.append(tile)
            self.shots_row.addWidget(tile)
        self.shots_row.addStretch(1)
        self.shots_section.setVisible(bool(self._shot_tiles))
        self.shots_scroll.horizontalScrollBar().setValue(0)

    # ------------------------------------------------------------------
    # Estado dinámico (instalación, tareas, información)
    # ------------------------------------------------------------------
    def _update_dynamic(self) -> None:
        entry = self.entry
        if entry is None:
            return
        store = self.ctx.store

        # Pills
        self.source_pill.setText(
            entry.origin_label
        )
        set_prop(self.source_pill, "tone", source_tone(entry.source))
        installed = store.is_installed(entry)
        self.installed_pill.setVisible(installed)
        update = store.update_for_entry(entry) if installed else None
        self.update_pill.setVisible(update is not None)
        self.group_pill.setText(entry.group_desc or "")
        self.group_pill.setVisible(bool(entry.group_desc))

        # Botones
        task = store.active_task_for(entry.key)
        if task is not None:
            self.btn_primary.hide()
            self.btn_secondary.hide()
            self.btn_update.hide()
        else:
            self.btn_primary.show()
            if installed:
                self.btn_primary.setText("Abrir")
                self.btn_primary.setProperty("variant", "secondary")
                self.btn_primary.setIcon(icons.icon("open", self.ctx.theme.accent, 16))
                self.btn_primary.setIconSize(QSize(16, 16))
                self.btn_secondary.show()
                self.btn_update.setVisible(update is not None)
            else:
                self.btn_primary.setText("Instalar")
                self.btn_primary.setProperty("variant", "primary")
                self.btn_primary.setIcon(icons.icon("download", self.ctx.theme.on_accent, 15, prefer_theme=False))
                self.btn_primary.setIconSize(QSize(16, 16))
                self.btn_secondary.hide()
                self.btn_update.hide()
            for widget in (self.btn_primary, self.btn_secondary, self.btn_update):
                widget.style().unpolish(widget)
                widget.style().polish(widget)

        self._fill_info()
        self._update_progress()

    def _update_progress(self) -> None:
        entry = self.entry
        if entry is None:
            return
        task = self.ctx.store.active_task_for(entry.key)
        if task is None:
            self.progress_panel.hide()
            self.progress_spinner.stop()
            return
        self.progress_panel.show()
        if task.state == "queued":
            self.progress_title.setText(task.title)
            self.progress_detail.setText("En cola…")
            self.progress_bar.setRange(0, 0)
            self.btn_cancel.setVisible(task.cancellable)
        else:
            self.progress_title.setText(task_short_text(task) or task.title)
            status = task.status or "Procesando…"
            if status.startswith(task.title):
                status = {
                    "flatpak-install": "Descargando e instalando la aplicación…",
                    "flatpak-remove": "Eliminando la aplicación del sistema…",
                    "flatpak-update": "Descargando e instalando la actualización…",
                }.get(task.kind, "Procesando…")
            self.progress_detail.setText(status)
            if task.pct is not None and task.pct >= 0:
                self.progress_bar.setRange(0, 100)
                self.progress_bar.setValue(int(task.pct))
            else:
                self.progress_bar.setRange(0, 0)
            self.btn_cancel.setVisible(task.cancellable)
        self.progress_spinner.start()

    def _fill_info(self) -> None:
        entry = self.entry
        if entry is None:
            return
        store = self.ctx.store
        theme = self.ctx.theme
        info = self._dnf_info.get(entry.key, {})
        inst = store.installed_info(entry)
        is_inst = store.is_installed(entry)

        if entry.is_flatpak:
            version = (getattr(inst, "version", "") if inst is not None else "") or entry.version
            flatpak_installed_size = getattr(inst, "size", 0) if inst is not None else 0
            download_size = entry.size_download
            installed_size = flatpak_installed_size or entry.size_installed
            repository = entry.remote or entry.source_label
            identifier = entry.app_id
        else:
            version = (getattr(inst, "evr", "") if inst is not None else "") or entry.version or info.get("evr", "")
            download_size = entry.size_download or int(info.get("download_size") or 0)
            installed_size = (getattr(inst, "size", 0) if inst is not None else 0) or entry.size_installed or int(info.get("install_size") or 0)
            repository = info.get("repo_id") or motor.DISTRO.lower()
            identifier = entry.pkgname or entry.app_id

        rows: list[tuple[str, str, bool]] = []   # (etiqueta, valor, es_html)
        rows.append(("Estado", "Instalada" if is_inst else "No instalada", False))
        rows.append(("Versión", version or "—", False))
        rows.append(("Tamaño de descarga", format_size(download_size), False))
        rows.append(("Tamaño instalado", format_size(installed_size), False))
        rows.append(("Origen", entry.origin_label, False))
        if is_inst and entry.is_flatpak:
            installation = getattr(inst, "installation", "system") or "system"
            rows.append(("Instalación", "Sistema" if installation == "system" else "Usuario", False))
        rows.append(("Repositorio", repository, False))
        if is_inst and entry.is_flatpak and not entry.local_only:
            if entry.key in self._permissions:
                rows.append(("Permisos", summarize_flatpak_permissions(self._permissions[entry.key]), False))
            elif entry.key in self._permissions_started:
                rows.append(("Permisos", "Consultando…", False))
        if entry.license:
            rows.append(("Licencia", entry.license, False))
        if entry.homepage:
            from html import escape
            url = escape(entry.homepage, quote=True)
            rows.append(("Sitio web", f'<a href="{url}" style="color:{theme.accent.name()}; text-decoration:none;">{escape(entry.homepage)}</a>', True))
        if entry.release_timestamp:
            rows.append(("Actualizado", format_date(entry.release_timestamp), False))
        rows.append(("Identificador", identifier, False))
        rows.append(("Desarrollador", entry.developer or "—", False))

        clear_layout(self.info_grid)
        for r, (label, value, is_html) in enumerate(rows):
            key_label = make_label(label, "muted")
            key_label.setStyleSheet(f"font-size: 12px; color: {theme.muted.name()};")
            key_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
            val_label = QLabel(value)
            if is_html:
                val_label.setTextFormat(Qt.TextFormat.RichText)
                val_label.setOpenExternalLinks(True)
                val_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
            else:
                val_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                val_label.setWordWrap(True)
            val_label.setStyleSheet(f"font-size: 12px; color: {theme.text.name()}; background: transparent;")
            val_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            self.info_grid.addWidget(key_label, r, 0)
            self.info_grid.addWidget(val_label, r, 1)

    # ------------------------------------------------------------------
    # Información de paquetes DNF
    # ------------------------------------------------------------------
    def _maybe_fetch_dnf_info(self, entry: AppEntry) -> None:
        if entry.is_flatpak or not entry.pkgname or entry.key in self._dnf_info:
            return
        key = entry.key

        def callback(info: dict) -> None:
            self._dnf_info[key] = info or {}
            if self.entry is not None and self.entry.key == key:
                self._fill_info()

        self.ctx.store.get_dnf_info(entry.pkgname, callback)

    # ------------------------------------------------------------------
    # Eventos
    # ------------------------------------------------------------------
    def _on_source_changed(self, index: int) -> None:
        if 0 <= index < len(self.members):
            entry = self.members[index]
            if self.entry is not None and entry.key == self.entry.key:
                return
            self.selected_key = entry.key
            self.scroll.verticalScrollBar().setValue(0)
            self._display(entry, rebuild_static=True)

    def _on_primary(self) -> None:
        if self.entry is None:
            return
        if self.ctx.store.is_installed(self.entry):
            self.entry_action.emit(self.entry, "open")
        else:
            self.entry_action.emit(self.entry, "install")

    def _on_remove(self) -> None:
        if self.entry is not None:
            self.entry_action.emit(self.entry, "remove")

    def _on_update(self) -> None:
        if self.entry is not None:
            self.entry_action.emit(self.entry, "update")

    def _on_cancel(self) -> None:
        if self.entry is None:
            return
        task = self.ctx.store.active_task_for(self.entry.key)
        if task is not None:
            self.ctx.store.cancel_task(task)

    def _on_task_signal(self, task) -> None:
        if self.entry is None or not self.isVisible():
            return
        if task.entry_key == self.entry.key:
            self._update_dynamic()

    def _on_state_changed(self) -> None:
        if self.isVisible() and self.group_key:
            self.refresh()
