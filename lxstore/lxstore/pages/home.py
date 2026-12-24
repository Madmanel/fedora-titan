"""Página de inicio: banner destacado, categorías y carruseles."""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .. import icons, motor
from ..context import AppContext
from ..models import CATEGORIES, Category
from ..widgets import (
    Carousel,
    ClickableFrame,
    FlowLayout,
    HeroCarousel,
    Spinner,
    VScrollArea,
    make_label,
)


class CategoryTile(ClickableFrame):
    """Baldosa de categoría (icono + nombre)."""

    def __init__(self, ctx: AppContext, category: Category, parent: Optional[QWidget] = None):
        super().__init__(parent, object_name="CategoryTile")
        self.ctx = ctx
        self.category = category
        self.setMinimumWidth(148)
        self.setFixedHeight(46)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 5, 10, 5)
        layout.setSpacing(8)
        icon_label = QLabel(self)
        icon_label.setFixedSize(30, 30)
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_label.setPixmap(icons.pixmap_auto(category.icon, ctx.theme.accent, 18))
        icon_label.setStyleSheet(f"background: {ctx.theme.accent_soft.name()}; border-radius: 15px;")
        layout.addWidget(icon_label)
        text = QLabel(category.label, self)
        text.setWordWrap(True)
        text.setStyleSheet("font-size: 12px; background: transparent;")
        layout.addWidget(text, 1)
        self.setToolTip(f"{category.label}: {category.description}")


class HomePage(QWidget):
    category_selected = Signal(str)
    entry_activated = Signal(object)
    entry_action = Signal(object, str)

    def __init__(self, ctx: AppContext, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.ctx = ctx
        self.setObjectName("RootPage")
        self._built = False

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Estado de carga (mientras se construye/lee el catálogo)
        self.loading_widget = QWidget(self)
        loading_layout = QVBoxLayout(self.loading_widget)
        loading_layout.setContentsMargins(24, 24, 24, 24)
        loading_layout.setSpacing(12)
        loading_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.spinner = Spinner(ctx.theme, 38, self.loading_widget, line_width=3.4)
        loading_layout.addWidget(self.spinner, 0, Qt.AlignmentFlag.AlignHCenter)
        loading_title = make_label("Preparando la tienda…", "h2", align=Qt.AlignmentFlag.AlignHCenter)
        loading_layout.addWidget(loading_title)
        self.loading_label = make_label("Cargando el catálogo de aplicaciones…", "muted",
                                        align=Qt.AlignmentFlag.AlignHCenter, wrap=True)
        self.loading_label.setMaximumWidth(520)
        loading_layout.addWidget(self.loading_label, 0, Qt.AlignmentFlag.AlignHCenter)
        root.addWidget(self.loading_widget, 1)

        # Contenido real
        self.scroll = VScrollArea(self)
        root.addWidget(self.scroll, 1)
        self.scroll.hide()
        scroller_content = QWidget()
        scroller_content.setObjectName("PageContent")
        outer = QHBoxLayout(scroller_content)
        outer.setContentsMargins(18, 14, 18, 24)
        outer.setSpacing(0)
        outer.addStretch(1)
        self.column = QWidget(scroller_content)
        self.column.setMaximumWidth(1004)
        self.column.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.col_layout = QVBoxLayout(self.column)
        self.col_layout.setContentsMargins(0, 0, 0, 0)
        self.col_layout.setSpacing(18)
        outer.addWidget(self.column, 1000)
        outer.addStretch(1)
        self.scroll.setWidget(scroller_content)

        # --- Banner destacado ------------------------------------------------
        self.hero = HeroCarousel(ctx, self.column)
        self.hero.entry_details.connect(self.entry_activated)
        self.hero.entry_action.connect(self.entry_action)
        self.col_layout.addWidget(self.hero)

        # --- Categorías --------------------------------------------------------
        cat_section = QVBoxLayout()
        cat_section.setContentsMargins(0, 0, 0, 0)
        cat_section.setSpacing(8)
        cat_header = QHBoxLayout()
        cat_header.setContentsMargins(0, 0, 0, 0)
        cat_header.addWidget(make_label("Explora por categorías", "section"))
        cat_header.addStretch(1)
        cat_section.addLayout(cat_header)
        self.categories_host = QWidget(self.column)
        self.categories_layout = FlowLayout(self.categories_host, h_spacing=10, v_spacing=10, fill_width=148)
        self.categories_layout.setContentsMargins(0, 0, 0, 0)
        for category in CATEGORIES:
            tile = CategoryTile(ctx, category, self.categories_host)
            tile.clicked.connect(lambda c=category: self.category_selected.emit(c.id))
            self.categories_layout.addWidget(tile)
        cat_section.addWidget(self.categories_host)
        self.col_layout.addLayout(cat_section)

        # --- Carruseles --------------------------------------------------------
        self.popular = Carousel(ctx, self.column)
        self.popular.set_title("Populares", "Las aplicaciones más queridas por la comunidad")
        self.popular.entry_activated.connect(self.entry_activated)
        self.col_layout.addWidget(self.popular)

        self.recent = Carousel(ctx, self.column)
        self.recent.set_title("Novedades", "Aplicaciones actualizadas recientemente")
        self.recent.entry_activated.connect(self.entry_activated)
        self.col_layout.addWidget(self.recent)

        self.fedora = Carousel(ctx, self.column)
        self.fedora.set_title(f"Aplicaciones de {motor.DISTRO}", f"Paquetes {motor.FORMATO} de los repositorios de {motor.DISTRO}")
        self.fedora.entry_activated.connect(self.entry_activated)
        self.col_layout.addWidget(self.fedora)

        # --- Pie ---------------------------------------------------------------
        self.footer_label = make_label("", "caption", align=Qt.AlignmentFlag.AlignHCenter)
        self.footer_label.setWordWrap(True)
        self.col_layout.addSpacing(2)
        self.col_layout.addWidget(self.footer_label)

        # Señales
        ctx.store.catalog_progress.connect(self._on_catalog_progress)
        ctx.store.catalog_loading.connect(self._on_catalog_loading)
        ctx.store.catalog_ready.connect(self._on_catalog_ready)
        ctx.store.state_changed.connect(self.refresh)
        self._task_timer = QTimer(self)
        self._task_timer.setSingleShot(True)
        self._task_timer.setInterval(90)
        self._task_timer.timeout.connect(self._refresh_busy)
        ctx.store.task_started.connect(self._on_task_signal)
        ctx.store.task_updated.connect(self._on_task_signal)
        ctx.store.task_finished.connect(self._on_task_signal)

        self._update_loading_visibility()

    def _on_task_signal(self, _task) -> None:
        if self._built:
            self._task_timer.start()

    def _refresh_busy(self) -> None:
        if not self._built:
            return
        self.hero.refresh()
        self.popular.refresh()
        self.recent.refresh()
        self.fedora.refresh()

    # -- señales ------------------------------------------------------------
    def _on_catalog_progress(self, message: str) -> None:
        self.loading_label.setText(message)

    def _on_catalog_loading(self, loading: bool) -> None:
        self._update_loading_visibility()
        if loading and self.ctx.store.catalog is None:
            self.spinner.start()
        else:
            self.spinner.stop()

    def _update_loading_visibility(self) -> None:
        has_catalog = self.ctx.store.catalog is not None
        self.scroll.setVisible(has_catalog)
        self.loading_widget.setVisible(not has_catalog)

    def _on_catalog_ready(self) -> None:
        self._update_loading_visibility()
        self.spinner.stop()
        self._populate()

    def _populate(self) -> None:
        store = self.ctx.store
        catalog = store.catalog
        if catalog is None:
            return
        installed = store.installed_keys
        featured = catalog.featured(installed, limit=6)
        self.hero.set_entries(featured)

        featured_groups = {e.group_key for e in featured}
        popular_entries = catalog.popular(installed, limit=14)
        self.popular.set_entries(popular_entries)

        exclude = featured_groups | {e.group_key for e in popular_entries}
        recent_entries = catalog.recent(installed, limit=12, exclude_groups=exclude)
        if len(recent_entries) < 6:
            recent_entries = catalog.recent(installed, limit=12)
        self.recent.set_entries(recent_entries)

        fedora_entries = catalog.fedora_apps(installed, limit=12)
        self.fedora.set_entries(fedora_entries)

        stats = catalog.stats()
        total = sum(stats.values())
        parts = []
        if stats.get("flathub"):
            parts.append(f"Flathub: {stats['flathub']}")
        if stats.get("fedora-flatpak"):
            parts.append(f"Fedora Flatpak: {stats['fedora-flatpak']}")
        if stats.get("dnf"):
            parts.append(f"{motor.DISTRO} {motor.FORMATO}: {stats['dnf']}")
        self.footer_label.setText(
            f"Catálogo con {total:,} aplicaciones  ·  ".replace(",", ".") + "  ·  ".join(parts)
        )
        self._built = True
        self._update_section_visibility()

    def _update_section_visibility(self) -> None:
        self.hero.setVisible(bool(self.hero.slides))
        self.popular.setVisible(bool(self.popular.cards))
        self.recent.setVisible(bool(self.recent.cards))
        self.fedora.setVisible(bool(self.fedora.cards))

    def refresh(self) -> None:
        if not self._built:
            return
        self.hero.refresh()
        self.popular.refresh()
        self.recent.refresh()
        self.fedora.refresh()
