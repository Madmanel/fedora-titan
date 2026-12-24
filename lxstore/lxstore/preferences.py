"""Diálogos de preferencias y atajos de la Tienda."""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from . import APP_NAME, backends, motor
from .context import AppContext
from .settings import get_bool, set_bool
from .widgets import make_button, make_label


def _section_label(text: str) -> QLabel:
    return make_label(text, "h3")


class PreferencesDialog(QDialog):
    def __init__(self, ctx: AppContext, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.ctx = ctx
        self.setWindowTitle(f"Preferencias de {APP_NAME}")
        self.setModal(True)
        self.setMinimumWidth(520)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(12)

        title = make_label("Preferencias", "h2")
        layout.addWidget(title)

        # Actualizaciones
        layout.addWidget(_section_label("Actualizaciones"))
        self.chk_auto_updates = QCheckBox(
            "Comprobar actualizaciones automáticamente al abrir la tienda"
        )
        self.chk_auto_updates.setChecked(get_bool("auto_check_updates", True))
        layout.addWidget(self.chk_auto_updates)
        hint = make_label(
            "La comprobación se hace en segundo plano usando los metadatos locales de Flatpak y DNF.",
            "caption",
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)

        # Contenido
        layout.addWidget(_section_label("Contenido"))
        self.chk_auto_translate = QCheckBox(
            "Traducir automáticamente al español las fichas que estén en inglés"
        )
        self.chk_auto_translate.setChecked(get_bool("auto_translate", True))
        layout.addWidget(self.chk_auto_translate)
        trans_hint = make_label(
            "La traducción se hace bajo demanda con el servicio de Google y se guarda en caché local. "
            "También puedes traducir o volver al texto original desde cada ficha.",
            "caption",
        )
        trans_hint.setWordWrap(True)
        layout.addWidget(trans_hint)

        # Repositorios
        layout.addWidget(_section_label("Repositorios"))
        card = QFrame(self)
        card.setObjectName("InfoCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(14, 10, 14, 10)
        card_layout.setSpacing(5)
        remotes = []
        try:
            remotes = backends.flatpak_remotes_info() if ctx.store.has_flatpak else []
        except Exception:
            remotes = []
        if remotes:
            for name, title_text, url in remotes:
                text = f"Flatpak · {title_text}"
                if url:
                    text += f" — {url}"
                lbl = make_label(text, "muted")
                lbl.setWordWrap(True)
                lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                card_layout.addWidget(lbl)
        elif ctx.store.has_flatpak:
            card_layout.addWidget(make_label("No hay remotos Flatpak configurados.", "muted"))
        else:
            card_layout.addWidget(make_label("Flatpak no está instalado en el sistema.", "muted"))
        dnf_lbl = make_label(
            f"Paquetes {motor.FORMATO} · repositorios de {motor.DISTRO} configurados en el sistema ({motor.GESTOR})",
            "muted",
        )
        dnf_lbl.setWordWrap(True)
        card_layout.addWidget(dnf_lbl)
        layout.addWidget(card)

        # Botones de acción rápida
        quick = QHBoxLayout()
        quick.setContentsMargins(0, 0, 0, 0)
        quick.setSpacing(8)
        btn_refresh = make_button("Actualizar catálogo", "secondary", theme=ctx.theme, icon_name="refresh")
        btn_refresh.clicked.connect(self._refresh_catalog)
        quick.addWidget(btn_refresh)
        btn_updates = make_button("Comprobar actualizaciones", "secondary", theme=ctx.theme, icon_name="updates")
        btn_updates.clicked.connect(self._check_updates)
        quick.addWidget(btn_updates)
        quick.addStretch(1)
        layout.addLayout(quick)

        layout.addSpacing(4)
        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.setSpacing(8)
        buttons.addStretch(1)
        btn_cancel = make_button("Cancelar", "secondary", theme=ctx.theme)
        btn_cancel.clicked.connect(self.reject)
        buttons.addWidget(btn_cancel)
        btn_save = make_button("Guardar", "primary", theme=ctx.theme)
        btn_save.setDefault(True)
        btn_save.clicked.connect(self._save)
        buttons.addWidget(btn_save)
        layout.addLayout(buttons)

    def _save(self) -> None:
        set_bool("auto_check_updates", self.chk_auto_updates.isChecked())
        set_bool("auto_translate", self.chk_auto_translate.isChecked())
        self.accept()

    def _refresh_catalog(self) -> None:
        self._save()
        self.ctx.store.refresh_catalog()

    def _check_updates(self) -> None:
        self._save()
        self.ctx.store.check_updates(silent=False)


class ShortcutsDialog(QDialog):
    SHORTCUTS = [
        ("Ctrl+F  /  Ctrl+K  /  Ctrl+L", "Ir al cuadro de búsqueda"),
        ("↑  /  ↓", "Moverse por los resultados de búsqueda"),
        ("Intro", "Abrir el resultado seleccionado"),
        ("Esc", "Borrar la búsqueda o volver atrás"),
        ("Alt+←  /  Alt+→", "Atrás / Adelante"),
        ("Alt+Inicio", "Ir al inicio (Explorar)"),
        ("F5", "Comprobar actualizaciones"),
        ("Ctrl+Shift+R", "Actualizar catálogo"),
        ("Ctrl+Q", "Cerrar la tienda"),
    ]

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowTitle("Atajos de teclado")
        self.setModal(True)
        self.setMinimumWidth(440)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(12)
        layout.addWidget(make_label("Atajos de teclado", "h2"))
        card = QFrame(self)
        card.setObjectName("InfoCard")
        grid = QGridLayout(card)
        grid.setContentsMargins(14, 12, 14, 12)
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(7)
        theme = self.parent().ctx.theme if hasattr(self.parent(), "ctx") else None
        for row, (keys, description) in enumerate(self.SHORTCUTS):
            key_label = make_label(keys, "body")
            key_label.setStyleSheet("font-family: monospace; font-size: 12px;")
            desc_label = make_label(description, "muted")
            desc_label.setWordWrap(True)
            if theme is not None:
                key_label.setStyleSheet(
                    f"font-family: monospace; font-size: 12px; color: {theme.text.name()};"
                )
            grid.addWidget(key_label, row, 0, Qt.AlignmentFlag.AlignTop)
            grid.addWidget(desc_label, row, 1, Qt.AlignmentFlag.AlignTop)
        grid.setColumnStretch(1, 1)
        layout.addWidget(card)
        close_row = QHBoxLayout()
        close_row.addStretch(1)
        btn = make_button("Cerrar", "primary", theme=theme)
        btn.setDefault(True)
        btn.clicked.connect(self.accept)
        close_row.addWidget(btn)
        layout.addLayout(close_row)
