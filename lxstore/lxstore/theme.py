"""Tema visual de la tienda.

Los colores se derivan de la paleta de Qt/LXQt (la del tema Lumina u otro que
tenga el usuario), de modo que la tienda se integra con el escritorio y
funciona también con paletas oscuras.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from string import Template

from PySide6.QtGui import QColor, QLinearGradient, QPalette
from PySide6.QtWidgets import QApplication


def blend(a: QColor | str, b: QColor | str, t: float) -> QColor:
    """Mezcla el color a (t=0) con b (t=1)."""
    ca = QColor(a)
    cb = QColor(b)
    t = max(0.0, min(1.0, t))
    return QColor(
        round(ca.red() + (cb.red() - ca.red()) * t),
        round(ca.green() + (cb.green() - ca.green()) * t),
        round(ca.blue() + (cb.blue() - ca.blue()) * t),
    )


def alpha(color: QColor | str, a: float) -> QColor:
    c = QColor(color)
    c.setAlphaF(max(0.0, min(1.0, a)))
    return c


def _shift(color: QColor, dh: int = 0, ds: int = 0, dl: int = 0) -> QColor:
    h, s, l, a = color.getHsl()
    hh = (h + dh) % 360 if h >= 0 else h
    c = QColor()
    c.setHsl(hh, max(0, min(255, s + ds)), max(0, min(255, l + dl)), a)
    return c


def rgba(color: QColor, a: float = 1.0) -> str:
    c = QColor(color)
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {a:.3f})"


@dataclass
class Theme:
    bg: QColor
    surface: QColor
    surface_alt: QColor
    surface_hover: QColor
    text: QColor
    muted: QColor
    faint: QColor
    border: QColor
    border_strong: QColor
    accent: QColor
    accent_hover: QColor
    accent_pressed: QColor
    accent_soft: QColor
    accent_soft_hover: QColor
    on_accent: QColor
    on_accent_muted: QColor
    success: QColor
    success_soft: QColor
    warning: QColor
    warning_soft: QColor
    danger: QColor
    danger_soft: QColor
    is_dark: bool
    font_family: str = "Adwaita Sans"
    _qss: str = field(default="", repr=False)

    # -- helpers ----------------------------------------------------------
    def hex(self, color: QColor | str) -> str:
        return QColor(color).name()

    @property
    def accent_text(self) -> QColor:
        """Acento para textos e iconos: más claro en oscuro, para que se lea bien."""
        return blend(self.accent, QColor("#ffffff"), 0.42) if self.is_dark else self.accent

    def hero_colors(self, variant: int) -> tuple[QColor, QColor]:
        """Tinte suave (inicio, fin) del banner: el acento con pequeños giros de tono."""
        dh = (0, 12, -12, 18, -18, 6)[variant % 6]
        tint = _shift(self.accent, dh, 0, 0)
        return blend(tint, self.surface, 0.90), blend(tint, self.surface, 0.70)

    def gradient(self, variant: int, rect) -> QLinearGradient:
        start, end = self.hero_colors(variant)
        grad = QLinearGradient(rect.topLeft(), rect.topRight())
        grad.setColorAt(0.0, start)
        grad.setColorAt(1.0, end)
        return grad

    def qss(self) -> str:
        if self._qss:
            return self._qss
        t = Template(_QSS_TEMPLATE)
        self._qss = t.safe_substitute(
            bg=self.hex(self.bg), surface=self.hex(self.surface),
            surface_alt=self.hex(self.surface_alt), surface_hover=self.hex(self.surface_hover),
            text=self.hex(self.text), muted=self.hex(self.muted), faint=self.hex(self.faint),
            border=self.hex(self.border), border_strong=self.hex(self.border_strong),
            accent=self.hex(self.accent), accent_hover=self.hex(self.accent_hover),
            accent_pressed=self.hex(self.accent_pressed), accent_soft=self.hex(self.accent_soft),
            accent_soft_hover=self.hex(self.accent_soft_hover),
            on_accent=self.hex(self.on_accent), accent_text=self.hex(self.accent_text),
            success=self.hex(self.success), success_soft=self.hex(self.success_soft),
            warning=self.hex(self.warning), warning_soft=self.hex(self.warning_soft),
            danger=self.hex(self.danger), danger_soft=self.hex(self.danger_soft),
            accent_a12=rgba(self.accent, 0.12), accent_a25=rgba(self.accent, 0.25),
        )
        return self._qss


def build_theme(app: QApplication) -> Theme:
    pal = app.palette()
    bg = pal.color(QPalette.ColorRole.Window)
    surface = pal.color(QPalette.ColorRole.Base)
    text = pal.color(QPalette.ColorRole.WindowText)
    accent = QColor(pal.color(QPalette.ColorRole.Highlight))
    is_dark = text.lightness() > bg.lightness()

    if not accent.isValid() or accent.lightness() > 235 or accent.lightness() < 20:
        accent = QColor("#2f6ac4") if not is_dark else QColor("#5a9bf0")
    if not bg.isValid():
        bg = QColor("#f4f6fa") if not is_dark else QColor("#1e2025")
    if not surface.isValid():
        surface = QColor("#ffffff") if not is_dark else QColor("#262930")
    if not text.isValid():
        text = QColor("#1b2430") if not is_dark else QColor("#f0f2f5")

    if is_dark and surface.lightness() <= bg.lightness():
        # En oscuro, las tarjetas deben quedar por encima del fondo, no hundidas.
        surface = blend(bg, text, 0.07)

    muted = blend(text, bg, 0.40)
    faint = blend(text, bg, 0.58)
    border = blend(text, surface, 0.87 if not is_dark else 0.82)
    border_strong = blend(text, surface, 0.76 if not is_dark else 0.68)
    secondary_bg = blend(bg, surface, 0.55)

    on_accent = QColor("#ffffff") if accent.lightness() < 175 else QColor("#10203a")
    accent_hover = _shift(accent, 0, 0, -14 if not is_dark else 14)
    accent_pressed = _shift(accent, 0, 0, -28 if not is_dark else 26)
    accent_soft = blend(accent, surface, 0.86)
    accent_soft_hover = blend(accent, surface, 0.78)

    if is_dark:
        success, success_soft = QColor("#5cc98a"), blend(QColor("#5cc98a"), surface, 0.80)
        warning, warning_soft = QColor("#f0b24a"), blend(QColor("#f0b24a"), surface, 0.82)
        danger, danger_soft = QColor("#ff7b72"), blend(QColor("#ff7b72"), surface, 0.82)
    else:
        success, success_soft = QColor("#227a4b"), blend(QColor("#227a4b"), surface, 0.88)
        warning, warning_soft = QColor("#a86412"), blend(QColor("#a86412"), surface, 0.88)
        danger, danger_soft = QColor("#c0362c"), blend(QColor("#c0362c"), surface, 0.90)

    font_family = app.font().family() or "Adwaita Sans"
    return Theme(
        bg=bg, surface=surface, surface_alt=secondary_bg,
        surface_hover=blend(surface, accent, 0.05),
        text=text, muted=muted, faint=faint, border=border, border_strong=border_strong,
        accent=accent, accent_hover=accent_hover, accent_pressed=accent_pressed,
        accent_soft=accent_soft, accent_soft_hover=accent_soft_hover,
        on_accent=on_accent, on_accent_muted=blend(on_accent, accent, 0.22),
        success=success, success_soft=success_soft, warning=warning, warning_soft=warning_soft,
        danger=danger, danger_soft=danger_soft, is_dark=is_dark, font_family=font_family,
    )


_QSS_TEMPLATE = """
* { outline: 0; }

QMainWindow#MainWindow { background: $bg; }
QWidget#Central, QWidget#RootPage, QScrollArea#PageScroll, QScrollArea#PageScroll > QWidget > QWidget {
    background: transparent;
}
QWidget { color: $text; }

/* ---------- Barra superior ---------- */
QFrame#HeaderBar {
    background: $bg;
    border-bottom: 1px solid $border;
}
QPushButton#NavTab {
    background: transparent; border: 1px solid transparent; border-radius: 9px;
    padding: 5px 11px; font-size: 13px; color: $muted; min-height: 20px;
}
QPushButton#NavTab:hover { color: $text; background: $accent_a12; }
QPushButton#NavTab:focus { border-color: $accent; }
QPushButton#NavTab:checked { color: $accent_text; background: $accent_soft; }
QToolButton { border: none; border-radius: 8px; padding: 4px; background: transparent; }
QToolButton:hover { background: $accent_a12; }
QToolButton:pressed { background: $accent_a25; }
QToolButton:disabled { background: transparent; }
QToolButton::menu-indicator { image: none; width: 0px; }

QPushButton#NavTab[hasUpdates="true"] { color: $accent_text; }

QLineEdit#SearchEntry {
    background: $surface; border: 1px solid $border; border-radius: 15px;
    padding: 3px 8px; font-size: 13px; color: $text;
    selection-background-color: $accent; selection-color: $on_accent;
}
QLineEdit#SearchEntry:focus { border: 1px solid $accent; background: $surface; }

/* ---------- Menú ---------- */
QMenu {
    background: $surface; border: 1px solid $border; border-radius: 8px; padding: 4px;
}
QMenu::item {
    padding: 5px 14px 5px 10px; border-radius: 5px; color: $text; font-size: 12px;
}
QMenu::item:selected { background: $accent_soft; color: $text; }
QMenu::item:disabled { color: $faint; }
QMenu::separator { height: 1px; background: $border; margin: 4px 6px; }
QMenu::icon { padding-left: 8px; }

/* ---------- Tipografía por rol ---------- */
QLabel[role="h1"] { font-size: 21px; color: $text; }
QLabel[role="h2"] { font-size: 16px; color: $text; }
QLabel[role="h3"] { font-size: 13px; color: $text; }
QLabel[role="body"] { font-size: 13px; color: $text; }
QLabel[role="muted"] { font-size: 12px; color: $muted; }
QLabel[role="caption"] { font-size: 11px; color: $muted; }
QLabel[role="link"] { font-size: 12px; color: $accent_text; }
QLabel[role="eyebrow"] { font-size: 10px; color: $muted; }
QLabel[role="section"] { font-size: 16px; color: $text; }
QLabel[role="count"] { font-size: 12px; color: $muted; }

/* ---------- Etiquetas (pills) ---------- */
QLabel[pill="true"] {
    border-radius: 7px; padding: 1px 7px; font-size: 10px; min-height: 15px;
}
QLabel[pill="true"][tone="neutral"] { background: $surface_alt; color: $muted; border: 1px solid $border; }
QLabel[pill="true"][tone="accent"] { background: $accent_soft; color: $accent_text; }
QLabel[pill="true"][tone="success"] { background: $success_soft; color: $success; }
QLabel[pill="true"][tone="warning"] { background: $warning_soft; color: $warning; }
QLabel[pill="true"][tone="danger"] { background: $danger_soft; color: $danger; }
QLabel[pill="true"][tone="outline"] { background: transparent; color: $muted; border: 1px solid $border_strong; }

/* ---------- Botones ---------- */
QPushButton {
    border-radius: 8px; padding: 5px 12px; font-size: 12px;
    border: 1px solid transparent; background: transparent; color: $text;
    min-height: 18px;
}
QPushButton:focus { border: 1px solid $accent; }
QPushButton[variant="primary"] { background: $accent; color: $on_accent; }
QPushButton[variant="primary"]:hover { background: $accent_hover; }
QPushButton[variant="primary"]:pressed { background: $accent_pressed; }
QPushButton[variant="primary"]:focus { border: 1px solid $accent_pressed; }
QPushButton[variant="primary"]:disabled { background: $accent_soft; color: $faint; border: 1px solid transparent; }

QPushButton[variant="secondary"] { background: $surface; color: $text; border: 1px solid $border_strong; }
QPushButton[variant="secondary"]:hover { background: $accent_soft; border-color: $accent; }
QPushButton[variant="secondary"]:pressed { background: $accent_soft_hover; }
QPushButton[variant="secondary"]:focus { border-color: $accent; }
QPushButton[variant="secondary"]:disabled { color: $faint; border-color: $border; background: $surface; }

QPushButton[variant="ghost"] { background: transparent; color: $accent_text; padding: 5px 8px; }
QPushButton[variant="ghost"]:hover { background: $accent_soft; }
QPushButton[variant="ghost"]:pressed { background: $accent_soft_hover; }
QPushButton[variant="ghost"]:focus { border: 1px solid $accent; }
QPushButton[variant="ghost"]:disabled { color: $faint; }

QPushButton[variant="danger"] { background: transparent; color: $danger; border: 1px solid $border_strong; }
QPushButton[variant="danger"]:hover { background: $danger_soft; border-color: $danger; }
QPushButton[variant="danger"]:focus { border-color: $danger; }

QPushButton[variant="chip"] {
    background: $surface; border: 1px solid $border; border-radius: 12px;
    padding: 4px 10px; font-size: 12px; color: $muted; min-height: 16px;
}
QPushButton[variant="chip"]:hover { border-color: $accent; color: $text; }
QPushButton[variant="chip"]:checked { background: $accent_soft; border-color: $accent; color: $accent_text; }

QPushButton[variant="icon"] { background: transparent; border: none; border-radius: 14px; padding: 4px; }
QPushButton[variant="icon"]:hover { background: $accent_soft; }

/* ---------- Tarjetas y filas ---------- */
QFrame[card="true"] {
    background: $surface; border: 1px solid $border; border-radius: 12px;
}
QFrame[clickable="true"]:hover { border-color: $accent; background: $surface_hover; }
QFrame[clickable="true"]:focus { border-color: $accent; }

QFrame#AppRow { background: $surface; border: 1px solid $border; border-radius: 12px; }
QFrame#AppRow:hover { background: $surface_hover; border-color: $accent; }
QFrame#AppRow[selected="true"] { background: $accent_soft; border-color: $accent; }

QFrame#CategoryTile { background: $surface; border: 1px solid $border; border-radius: 11px; }
QFrame#CategoryTile:hover { border-color: $accent; background: $accent_soft; }

QFrame#ScreenshotFrame { background: $surface_alt; border: 1px solid $border; border-radius: 9px; }

QFrame#InfoCard { background: $surface; border: 1px solid $border; border-radius: 12px; }

QListWidget#PackageList {
    background: $surface; border: 1px solid $border; border-radius: 12px;
    padding: 4px; color: $text; outline: 0;
}
QListWidget#PackageList::item {
    padding: 5px 8px; border-radius: 8px; color: $text;
}
QListWidget#PackageList::item:hover { background: $surface_hover; }
QListWidget#PackageList::item:selected { background: $accent_soft; color: $text; }

QFrame#TaskBar { background: $surface; border-top: 1px solid $border; }
QFrame#ToastFrame { border-radius: 10px; background: $text; }
QLabel#ToastLabel { color: $surface; font-size: 12px; }
QFrame#ToastFrame[kind="error"] { background: $danger; }
QFrame#ToastFrame[kind="error"] QLabel#ToastLabel { color: #ffffff; }
QFrame#ToastFrame[kind="success"] { background: $success; }
QFrame#ToastFrame[kind="success"] QLabel#ToastLabel { color: #ffffff; }

/* ---------- Varios ---------- */
QProgressBar {
    background: $surface_alt; border: none; border-radius: 2px; max-height: 5px; min-height: 5px;
    text-align: center; color: transparent;
}
QProgressBar::chunk { background: $accent; border-radius: 2px; }

QScrollArea, QScrollArea > QWidget > QWidget { border: none; background: transparent; }
QAbstractScrollArea::corner { background: transparent; }

QScrollBar:vertical { background: transparent; width: 8px; margin: 2px 2px 2px 0; }
QScrollBar::handle:vertical { background: $border_strong; border-radius: 3px; min-height: 28px; }
QScrollBar::handle:vertical:hover { background: $muted; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; background: transparent; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }

QScrollBar:horizontal { background: transparent; height: 8px; margin: 0 2px 2px 2px; }
QScrollBar::handle:horizontal { background: $border_strong; border-radius: 3px; min-width: 28px; }
QScrollBar::handle:horizontal:hover { background: $muted; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0px; background: transparent; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: transparent; }

QComboBox {
    background: $surface; border: 1px solid $border_strong; border-radius: 8px;
    padding: 4px 26px 4px 9px; font-size: 12px; color: $text; min-height: 18px;
}
QComboBox:hover { border-color: $accent; }
QComboBox:focus { border-color: $accent; }
QComboBox::drop-down { border: none; width: 22px; subcontrol-origin: padding; subcontrol-position: center right; }
QComboBox::down-arrow { image: none; width: 0; height: 0; }
QComboBox QAbstractItemView {
    background: $surface; border: 1px solid $border; border-radius: 8px; padding: 3px;
    selection-background-color: $accent_soft; selection-color: $text; outline: 0;
}

QToolTip {
    background: $text; color: $surface; border: none; padding: 4px 6px; font-size: 11px;
}

QDialog { background: $bg; }
QCheckBox { font-size: 12px; spacing: 6px; }
QCheckBox::indicator { width: 14px; height: 14px; border-radius: 3px; border: 1px solid $border_strong; background: $surface; }
QCheckBox::indicator:checked { background: $accent; border-color: $accent; }

QFrame#Separator { background: $border; max-height: 1px; min-height: 1px; border: none; }

/* ---------- Diálogos estándar de Qt con el estilo de Titan ---------- */
QMessageBox, QInputDialog, QFileDialog, QColorDialog, QErrorMessage, QProgressDialog {
    background: $bg; color: $text; font-family: "$font_family"; font-weight: 400;
}
QMessageBox QLabel, QInputDialog QLabel, QFileDialog QLabel, QColorDialog QLabel, QProgressDialog QLabel {
    color: $text; font-weight: 400; background: transparent;
}
QMessageBox QPushButton, QInputDialog QPushButton, QFileDialog QPushButton,
QColorDialog QPushButton, QErrorMessage QPushButton, QProgressDialog QPushButton {
    background: $surface; color: $text; border: 1px solid $border; border-radius: 9px;
    padding: 7px 16px; min-width: 76px; font-weight: 400;
}
QMessageBox QPushButton:hover, QInputDialog QPushButton:hover, QFileDialog QPushButton:hover,
QColorDialog QPushButton:hover, QErrorMessage QPushButton:hover, QProgressDialog QPushButton:hover {
    background: $accent_soft;
}
QMessageBox QPushButton:pressed, QInputDialog QPushButton:pressed, QFileDialog QPushButton:pressed,
QColorDialog QPushButton:pressed, QErrorMessage QPushButton:pressed, QProgressDialog QPushButton:pressed {
    background: $accent_soft_hover;
}
QMessageBox QPushButton:default, QInputDialog QPushButton:default, QFileDialog QPushButton:default,
QColorDialog QPushButton:default, QErrorMessage QPushButton:default, QProgressDialog QPushButton:default {
    background: $accent; color: $on_accent; border: 1px solid $accent;
}
QMessageBox QPushButton:default:hover, QInputDialog QPushButton:default:hover, QFileDialog QPushButton:default:hover {
    background: $accent_hover;
}
QMessageBox QPushButton:disabled, QInputDialog QPushButton:disabled, QFileDialog QPushButton:disabled,
QProgressDialog QPushButton:disabled { color: $faint; background: $bg; }
QInputDialog QLineEdit, QFileDialog QLineEdit, QColorDialog QLineEdit, QInputDialog QSpinBox,
QInputDialog QDoubleSpinBox, QInputDialog QComboBox, QFileDialog QComboBox {
    background: $surface; color: $text; border: 1px solid $border_strong; border-radius: 9px;
    padding: 6px 10px; selection-background-color: $accent; selection-color: $on_accent;
}
QInputDialog QLineEdit:focus, QFileDialog QLineEdit:focus, QInputDialog QSpinBox:focus,
QInputDialog QComboBox:focus, QFileDialog QComboBox:focus { border: 1.5px solid $accent; }
QFileDialog QTreeView, QFileDialog QListView, QFileDialog QTableView,
QInputDialog QListView, QColorDialog QListView {
    background: $surface; color: $text; border: 1px solid $border; border-radius: 10px;
    alternate-background-color: $bg; selection-background-color: $accent_soft; selection-color: $text;
}
QFileDialog QHeaderView::section {
    background: $bg; color: $muted; border: none; border-bottom: 1px solid $border;
    padding: 6px; font-weight: 400;
}
QFileDialog QToolButton {
    background: transparent; color: $text; border: 1px solid transparent; border-radius: 8px; padding: 5px;
}
QFileDialog QToolButton:hover { background: $accent_soft; border-color: $border; }
QFileDialog QSplitter::handle { background: $border; }
QInputDialog QComboBox QAbstractItemView, QFileDialog QComboBox QAbstractItemView {
    background: $surface; color: $text; border: 1px solid $border;
    selection-background-color: $accent_soft; selection-color: $text; outline: 0;
}
"""
