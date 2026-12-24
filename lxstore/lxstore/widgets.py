"""Widgets reutilizables de la interfaz (tarjetas, filas, carruseles, avisos…)."""
from __future__ import annotations

from typing import Callable, Iterable, Optional

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QPoint,
    QPointF,
    QPropertyAnimation,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFontMetrics,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QMenu,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from . import icons, motor, translations
from .context import AppContext
from .images import app_pixmap
from .models import FEATURED_TAGLINES, AppEntry, UpdateItem, format_size


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------


def set_prop(widget: QWidget, name: str, value) -> None:
    """Cambia una propiedad dinámica de QSS y fuerza el repintado."""
    if widget.property(name) == value:
        return
    widget.setProperty(name, value)
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()


def clear_layout(layout: QLayout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.setParent(None)
            widget.deleteLater()
        else:
            child = item.layout()
            if child is not None:
                clear_layout(child)
                child.setParent(None)
                child.deleteLater()


def hline() -> QFrame:
    line = QFrame()
    line.setObjectName("Separator")
    line.setFixedHeight(1)
    line.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    return line


def make_label(text: str = "", role: Optional[str] = None, *, wrap: bool = False,
               selectable: bool = False, align=None) -> QLabel:
    label = QLabel(text)
    if role:
        label.setProperty("role", role)
    if wrap:
        label.setWordWrap(True)
    if selectable:
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    if align is not None:
        label.setAlignment(align)
    return label


class ElidedLabel(QLabel):
    """QLabel de una sola línea que recorta el texto con «…» según su ancho."""

    def __init__(self, text: str = "", parent: Optional[QWidget] = None, mode=Qt.TextElideMode.ElideRight):
        super().__init__(parent)
        self._full_text = ""
        self._mode = mode
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(0)
        self.setFullText(text)

    def setFullText(self, text: str) -> None:
        self._full_text = text or ""
        self._apply_elide()
        self.updateGeometry()

    def fullText(self) -> str:
        return self._full_text

    def sizeHint(self) -> QSize:  # noqa: N802
        metrics = QFontMetrics(self.font())
        width = metrics.horizontalAdvance(self._full_text) + 6
        return QSize(width, super().sizeHint().height())

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(24, super().sizeHint().height())

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._apply_elide()

    def changeEvent(self, event) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self._apply_elide()

    def _apply_elide(self) -> None:
        width = max(0, self.width())
        metrics = QFontMetrics(self.font())
        if width <= 0 or self._full_text == "":
            shown = self._full_text
        else:
            shown = metrics.elidedText(self._full_text, self._mode, width)
        super().setText(shown)
        self.setToolTip(self._full_text if shown != self._full_text else "")


def elide_lines(text: str, metrics: QFontMetrics, width: int, max_lines: int = 2) -> str:
    """Reparte el texto en como mucho `max_lines` líneas que quepan en `width`."""
    words = (text or "").split()
    if not words or width <= 0:
        return ""
    lines: list[str] = []
    i = 0
    total = len(words)
    while i < total:
        line = ""
        while i < total:
            trial = f"{line} {words[i]}".strip()
            if metrics.horizontalAdvance(trial) <= width:
                line = trial
                i += 1
            else:
                break
        if not line:
            line = metrics.elidedText(words[i], Qt.TextElideMode.ElideRight, width)
            i += 1
        lines.append(line)
        if len(lines) == max_lines:
            break
    if i < total and lines:
        remainder = " ".join([lines[-1]] + words[i:])
        lines[-1] = metrics.elidedText(remainder, Qt.TextElideMode.ElideRight, width)
    return "\n".join(lines[:max_lines])


class MultiLineElidedLabel(QLabel):
    """QLabel de varias líneas que recorta con «…» sin cortar texto a medias."""

    def __init__(self, text: str = "", max_lines: int = 2, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._full_text = text or ""
        self._max_lines = max_lines
        self.setWordWrap(True)
        self._apply()

    def setFullText(self, text: str) -> None:
        self._full_text = text or ""
        self._apply()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._apply()

    def changeEvent(self, event) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self._apply()

    def _apply(self) -> None:
        metrics = QFontMetrics(self.font())
        width = max(20, self.width() - 2) if self.width() > 40 else 100000
        shown = elide_lines(self._full_text, metrics, width, self._max_lines)
        super().setText(shown)
        self.setFixedHeight(metrics.lineSpacing() * self._max_lines + 2)


class ComboBox(QComboBox):
    """QComboBox con una flecha dibujada por nosotros (independiente del tema)."""

    def __init__(self, ctx, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.ctx = ctx
        self.setFixedHeight(30)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pm = icons.pixmap("chevron_down", self.ctx.theme.muted, 12)
        p.drawPixmap(self.width() - 21, (self.height() - 12) // 2, pm)
        p.end()


class FilterEntry(QLineEdit):
    """Campo de búsqueda compacto para listas (con icono y botón de borrar)."""

    def __init__(self, ctx: AppContext, placeholder: str = "Buscar…",
                 parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.ctx = ctx
        self.setObjectName("SearchEntry")
        self.setPlaceholderText(placeholder)
        self.setClearButtonEnabled(False)
        self.addAction(icons.icon("search", ctx.theme.muted, 16),
                       QLineEdit.ActionPosition.LeadingPosition)
        self.clear_action = self.addAction(icons.icon("close", ctx.theme.muted, 14),
                                           QLineEdit.ActionPosition.TrailingPosition)
        self.clear_action.setToolTip("Borrar búsqueda")
        self.clear_action.setVisible(False)
        self.clear_action.triggered.connect(self._clear_text)
        self.textChanged.connect(lambda text: self.clear_action.setVisible(bool(text)))
        self.setFixedHeight(30)
        self.setMinimumWidth(180)
        self.setMaximumWidth(280)
        self.setAccessibleName(placeholder)

    def _clear_text(self) -> None:
        self.clear()
        self.setFocus(Qt.FocusReason.ShortcutFocusReason)


class Pill(QLabel):
    """Etiqueta pequeña de colores (origen, estado, etc.)."""

    def __init__(self, text: str = "", tone: str = "neutral", parent: Optional[QWidget] = None):
        super().__init__(text, parent)
        self.setProperty("pill", "true")
        self.setProperty("tone", tone)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def set_tone(self, tone: str) -> None:
        set_prop(self, "tone", tone)


def source_tone(source: str) -> str:
    return {"flathub": "accent", "fedora-flatpak": "neutral", "dnf": "outline"}.get(source, "neutral")


def source_pill(entry: AppEntry) -> Pill:
    return Pill(entry.source_label, source_tone(entry.source))


def make_button(text: str, variant: str = "primary", *, icon_name: Optional[str] = None,
                theme=None, icon_color: Optional[QColor] = None, tooltip: str = "",
                cursor: bool = True) -> QPushButton:
    btn = QPushButton(text)
    btn.setProperty("variant", variant)
    btn.setCursor(Qt.CursorShape.PointingHandCursor if cursor else Qt.CursorShape.ArrowCursor)
    if tooltip:
        btn.setToolTip(tooltip)
    if icon_name and theme is not None:
        if icon_color is None:
            icon_color = theme.on_accent if variant == "primary" else theme.accent_text
        btn.setIcon(icons.icon(icon_name, icon_color, 14))
        btn.setIconSize(QSize(14, 14))
    return btn


def icon_button(icon_name: str, color: QColor, *, size: int = 30, icon_size: int = 18,
                tooltip: str = "", object_name: str = "", theme=None,
                disabled_color: Optional[QColor] = None) -> QToolButton:
    btn = QToolButton()
    if object_name:
        btn.setObjectName(object_name)
    btn.setIcon(icons.icon(icon_name, color, icon_size, disabled_color=disabled_color))
    btn.setIconSize(QSize(icon_size, icon_size))
    btn.setFixedSize(size, size)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    btn.setAutoRaise(True)
    if tooltip:
        btn.setToolTip(tooltip)
    btn.setFocusPolicy(Qt.FocusPolicy.TabFocus)
    return btn


button = make_button  # alias corto


# ---------------------------------------------------------------------------
# FlowLayout (para que las tarjetas de categoría se adapten al ancho)
# ---------------------------------------------------------------------------


class FlowLayout(QLayout):
    def __init__(self, parent: Optional[QWidget] = None, h_spacing: int = 12, v_spacing: int = 12,
                 fill_width: int = 0):
        """Con `fill_width`, reparte el ancho en columnas iguales de al menos esa medida."""
        super().__init__(parent)
        self._fill = fill_width
        self._items: list = []
        self._h = h_spacing
        self._v = v_spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item) -> None:  # noqa: N802
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int):  # noqa: N802
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index: int):  # noqa: N802
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self):  # noqa: N802
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return self._do_layout(QRect(0, 0, width, 0), True)

    def setGeometry(self, rect: QRect) -> None:  # noqa: N802
        super().setGeometry(rect)
        self._do_layout(rect, False)

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.minimumSize()

    def minimumSize(self) -> QSize:  # noqa: N802
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        return size

    def _do_layout(self, rect: QRect, test_only: bool) -> int:
        margins = self.contentsMargins()
        eff = rect.adjusted(margins.left(), margins.top(), -margins.right(), -margins.bottom())
        x = eff.x()
        y = eff.y()
        line_height = 0
        right = eff.right()
        cols = max(1, (eff.width() + self._h) // (self._fill + self._h)) if self._fill else 0
        for index, item in enumerate(self._items):
            hint = item.sizeHint()
            if cols:
                # Ancho exacto por columna, sin perder píxeles por el redondeo.
                total = eff.width() - (cols - 1) * self._h
                c = index % cols
                left, end = total * c // cols, total * (c + 1) // cols
                if c == 0 and index:
                    y += line_height + self._v
                    line_height = 0
                if not test_only:
                    item.setGeometry(QRect(eff.x() + left + c * self._h, y, end - left, hint.height()))
                line_height = max(line_height, hint.height())
                continue
            next_x = x + hint.width() + self._h
            if next_x - self._h > right + 1 and line_height > 0:
                x = eff.x()
                y += line_height + self._v
                next_x = x + hint.width() + self._h
                line_height = 0
            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x = next_x
            line_height = max(line_height, hint.height())
        return y + line_height - rect.y() + margins.bottom()


# ---------------------------------------------------------------------------
# Áreas de desplazamiento
# ---------------------------------------------------------------------------


class HScrollArea(QScrollArea):
    """QScrollArea horizontal que además permite desplazar con la rueda."""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.viewport().setAutoFillBackground(False)
        self.viewport().setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

    def wheelEvent(self, event) -> None:  # noqa: N802
        delta = event.angleDelta()
        amount = delta.y() if abs(delta.y()) >= abs(delta.x()) else delta.x()
        if amount:
            bar = self.horizontalScrollBar()
            bar.setValue(bar.value() - amount)
            event.accept()
        else:
            super().wheelEvent(event)


class VScrollArea(QScrollArea):
    """QScrollArea vertical con fondo transparente."""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("PageScroll")
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.viewport().setAutoFillBackground(False)
        self.verticalScrollBar().setSingleStep(56)


# ---------------------------------------------------------------------------
# Marco pulsable
# ---------------------------------------------------------------------------


class ClickableFrame(QFrame):
    clicked = Signal()

    def __init__(self, parent: Optional[QWidget] = None, object_name: str = "", card: bool = False):
        super().__init__(parent)
        if object_name:
            self.setObjectName(object_name)
        if card:
            self.setProperty("card", "true")
            self.setProperty("clickable", "true")
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.clicked.emit()
            event.accept()
            return
        super().keyPressEvent(event)


# ---------------------------------------------------------------------------
# Texto de estado de una tarea
# ---------------------------------------------------------------------------

TASK_VERBS = {
    "flatpak-install": "Instalando", "dnf-install": "Instalando",
    "flatpak-remove": "Desinstalando", "dnf-remove": "Desinstalando",
    "flatpak-update": "Actualizando", "dnf-upgrade": "Actualizando",
}


def task_short_text(task) -> str:
    if task.state == "queued":
        return "En cola…"
    if task.state == "running":
        name = task.meta.get("short_name") or task.title
        verb = TASK_VERBS.get(task.kind)
        base = f"{verb} {name}" if verb else name
        if task.pct is not None and task.pct >= 0:
            return f"{base}… {int(task.pct)} %"
        return f"{base}…"
    return ""


# ---------------------------------------------------------------------------
# Tarjeta de aplicación (para carruseles y cuadrículas)
# ---------------------------------------------------------------------------


class AppCard(ClickableFrame):
    activated = Signal(object)

    def __init__(self, ctx: AppContext, entry: AppEntry, parent: Optional[QWidget] = None,
                 width: int = 148, height: int = 146):
        super().__init__(parent, object_name="AppCard", card=True)
        self.ctx = ctx
        self.entry = entry
        self.setMinimumWidth(width)
        self.setFixedHeight(height)
        self.setToolTip(f"{entry.name}\n{entry.summary}")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 12, 10, 8)
        layout.setSpacing(3)

        # Icono con insignia de "instalado"
        icon_wrap = QWidget(self)
        icon_wrap.setFixedHeight(64)
        icon_layout = QHBoxLayout(icon_wrap)
        icon_layout.setContentsMargins(0, 0, 0, 0)
        icon_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon_label = QLabel(icon_wrap)
        self.icon_label.setFixedSize(60, 60)
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon_label.setPixmap(app_pixmap(entry, 54, ctx.theme))
        icon_layout.addWidget(self.icon_label)
        self.badge = QLabel(self)
        self.badge.setPixmap(icons.pixmap("check_circle_filled", ctx.theme.accent, 18))
        self.badge.setFixedSize(18, 18)
        self.badge.setToolTip("Instalada")
        self.badge.hide()
        layout.addWidget(icon_wrap)

        self.name_label = ElidedLabel(entry.name, self, mode=Qt.TextElideMode.ElideRight)
        self.name_label.setFixedHeight(18)
        self.name_label.setProperty("role", "h3")
        self.name_label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.name_label.setStyleSheet("font-size: 12px;")
        layout.addWidget(self.name_label)

        self.summary_label = MultiLineElidedLabel(entry.summary or "", 2, self)
        self.summary_label.setProperty("role", "caption")
        self.summary_label.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        self.summary_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        layout.addWidget(self.summary_label)

        self.status_label = QLabel("", self)
        self.status_label.setProperty("role", "caption")
        self.status_label.setStyleSheet(f"color: {ctx.theme.accent_text.name()};")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.status_label.setFixedHeight(28)
        self.status_label.setWordWrap(True)
        self.status_label.hide()
        layout.addWidget(self.status_label)
        layout.addStretch(1)

        self.clicked.connect(lambda: self.activated.emit(self.entry))
        self.refresh()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self.badge.move(self.width() - 27, 9)

    def refresh(self) -> None:
        store = self.ctx.store
        installed = store.is_installed(self.entry)
        self.badge.setVisible(installed)
        task = store.active_task_for(self.entry.key)
        if task is not None:
            set_prop(self, "busy", "true")
            text = task_short_text(task)
            self.summary_label.hide()
            self.status_label.setText(text)
            self.status_label.show()
        else:
            set_prop(self, "busy", "false")
            self.status_label.hide()
            self.summary_label.show()


# ---------------------------------------------------------------------------
# Fila de aplicación (búsqueda, instaladas, actualizaciones)
# ---------------------------------------------------------------------------


class AppRow(QFrame):
    activated = Signal(object)
    action = Signal(object, str)

    MODE_INSTALL = "install"
    MODE_INSTALLED = "installed"
    MODE_NONE = "none"

    def __init__(self, ctx: AppContext, entry: AppEntry, parent: Optional[QWidget] = None,
                 mode: str = MODE_INSTALL):
        super().__init__(parent)
        self.ctx = ctx
        self.entry = entry
        self.mode = mode
        self.setObjectName("AppRow")
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(60)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 7, 12, 7)
        layout.setSpacing(12)

        self.icon_label = QLabel(self)
        self.icon_label.setFixedSize(42, 42)
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon_label.setPixmap(app_pixmap(entry, 40, ctx.theme))
        layout.addWidget(self.icon_label)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(2)
        title_row = QHBoxLayout()
        title_row.setContentsMargins(0, 0, 0, 0)
        title_row.setSpacing(8)
        self.name_label = ElidedLabel(entry.name, self)
        self.name_label.setProperty("role", "h3")
        self.name_label.setStyleSheet("font-size: 13px;")
        self.name_label.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        title_row.addWidget(self.name_label, 1)
        self.source_pill = source_pill(entry)
        self.state_pill = Pill("", "success")
        self.state_pill.hide()
        text_col.addLayout(title_row)

        self.summary_label = ElidedLabel(translations.cached_summary(entry) or entry.summary or "", self)
        self.summary_label.setProperty("role", "muted")
        text_col.addWidget(self.summary_label)
        layout.addLayout(text_col, 1)
        layout.addWidget(self.state_pill, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self.source_pill, 0, Qt.AlignmentFlag.AlignVCenter)

        # Zona de acciones
        self.actions_widget = QWidget(self)
        actions = QHBoxLayout(self.actions_widget)
        actions.setContentsMargins(0, 0, 0, 0)
        actions.setSpacing(6)

        # -- progreso (cuando hay una tarea en curso para esta app) --------
        self.progress_widget = QWidget(self.actions_widget)
        progress_layout = QHBoxLayout(self.progress_widget)
        progress_layout.setContentsMargins(0, 0, 0, 0)
        progress_layout.setSpacing(8)
        self.progress_label = QLabel("", self.progress_widget)
        self.progress_label.setProperty("role", "caption")
        self.progress_label.setMinimumWidth(90)
        self.progress_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        progress_layout.addWidget(self.progress_label)
        self.progress_bar = QProgressBar(self.progress_widget)
        self.progress_bar.setFixedWidth(84)
        self.progress_bar.setTextVisible(False)
        progress_layout.addWidget(self.progress_bar)
        self.progress_widget.hide()
        actions.addWidget(self.progress_widget)

        # -- botones ----------------------------------------------------------
        self.btn_primary = make_button("Instalar", "primary", theme=ctx.theme)
        self.btn_primary.clicked.connect(self._on_primary)

        self.btn_remove = make_button("", "danger", icon_name="trash", theme=ctx.theme,
                                      icon_color=ctx.theme.danger,
                                      tooltip="Desinstalar aplicación")
        self.btn_remove.clicked.connect(lambda: self.action.emit(self.entry, "remove"))
        self.btn_remove.setAccessibleName(f"Desinstalar {entry.name}")
        if mode == self.MODE_INSTALLED:   # reserva el hueco para que «Abrir» quede alineado
            policy = self.btn_remove.sizePolicy()
            policy.setRetainSizeWhenHidden(True)
            self.btn_remove.setSizePolicy(policy)
        actions.addWidget(self.btn_remove)
        actions.addWidget(self.btn_primary)
        layout.addWidget(self.actions_widget, 0)

        self.refresh()

    # -- eventos ------------------------------------------------------------
    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.activated.emit(self.entry)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def contextMenuEvent(self, event) -> None:  # noqa: N802
        store = self.ctx.store
        installed = store.is_installed(self.entry)
        theme = self.ctx.theme
        menu = QMenu(self)
        menu.addAction(icons.icon("info", theme.text, 14), "Ver detalles",
                       lambda: self.activated.emit(self.entry))
        if installed:
            menu.addAction(icons.icon("open", theme.text, 14), "Abrir",
                           lambda: self.action.emit(self.entry, "open"))
            if not self.entry.local_only:
                menu.addAction(icons.icon("trash", theme.danger, 14), "Desinstalar…",
                               lambda: self.action.emit(self.entry, "remove"))
        else:
            menu.addAction(icons.icon("download", theme.text, 14), "Instalar",
                           lambda: self.action.emit(self.entry, "install"))
        menu.addSeparator()
        menu.addAction(icons.icon("package", theme.muted, 14), "Copiar nombre",
                       lambda: QApplication.clipboard().setText(self.entry.name))
        if self.entry.app_id:
            menu.addAction(icons.icon("tag", theme.muted, 14), "Copiar identificador",
                           lambda: QApplication.clipboard().setText(self.entry.app_id))
        menu.exec(event.globalPos())

    def _on_primary(self) -> None:
        store = self.ctx.store
        if store.active_task_for(self.entry.key) is not None:
            return
        if store.is_installed(self.entry):
            self.action.emit(self.entry, "open")
        else:
            self.action.emit(self.entry, "install")

    # -- estado -------------------------------------------------------------
    def refresh(self) -> None:
        store = self.ctx.store
        installed = store.is_installed(self.entry)
        task = store.active_task_for(self.entry.key)

        if task is not None:
            self.progress_widget.show()
            self.btn_primary.hide()
            self.btn_remove.hide()
            self.progress_label.setText(task_short_text(task))
            if task.state == "running" and task.pct is not None and task.pct >= 0:
                self.progress_bar.setRange(0, 100)
                self.progress_bar.setValue(int(task.pct))
            else:
                self.progress_bar.setRange(0, 0)
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        else:
            self.progress_widget.hide()
            self.btn_primary.show()
            # Las entradas locales (sin metadatos AppStream) solo se muestran:
            # no se ofrecen para desinstalar desde la tienda.
            removable = not self.entry.local_only
            if self.mode == self.MODE_INSTALLED and removable:
                self.btn_remove.show()
            else:
                self.btn_remove.hide()

        if self.mode == self.MODE_INSTALLED:
            self.btn_primary.setText("Abrir")
            self.btn_primary.setProperty("variant", "secondary")
            self.btn_primary.setIcon(icons.icon("open", self.ctx.theme.accent_text, 13))
            self.btn_primary.setIconSize(QSize(13, 13))
            self.state_pill.hide()
        elif self.mode == self.MODE_INSTALL:
            if installed:
                self.btn_primary.setText("Abrir")
                self.btn_primary.setProperty("variant", "secondary")
                self.btn_primary.setIcon(icons.icon("open", self.ctx.theme.accent_text, 13))
                self.btn_primary.setIconSize(QSize(13, 13))
                self.state_pill.setText("Instalada")
                self.state_pill.set_tone("success")
                self.state_pill.show()
            else:
                self.btn_primary.setText("Instalar")
                self.btn_primary.setProperty("variant", "primary")
                self.btn_primary.setIcon(icons.icon("download", self.ctx.theme.on_accent, 13, prefer_theme=False))
                self.btn_primary.setIconSize(QSize(13, 13))
                self.state_pill.hide()
        else:
            self.btn_primary.hide()
        for widget in (self.btn_primary, self.btn_remove):
            widget.style().unpolish(widget)
            widget.style().polish(widget)


# ---------------------------------------------------------------------------
# Fila de actualización
# ---------------------------------------------------------------------------


class UpdateRow(QFrame):
    action = Signal(object, str)  # (UpdateItem, "update" | "details")
    activated = Signal(object)     # clic en la fila → (UpdateItem,)

    def __init__(self, ctx: AppContext, item: UpdateItem, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.ctx = ctx
        self.item = item
        self.setObjectName("AppRow")
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setMinimumHeight(58)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Haz clic para ver los detalles")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 7, 12, 7)
        layout.setSpacing(12)

        icon_label = QLabel(self)
        icon_label.setFixedSize(38, 38)
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        entry = ctx.store.entry_for_key(item.entry_key) if item.entry_key else None
        if entry is not None:
            icon_label.setPixmap(app_pixmap(entry, 36, ctx.theme))
        else:
            from .images import generic_pixmap
            tone = "accent" if item.kind == "flatpak" else "muted"
            name = "layers" if item.kind == "flatpak" else "package"
            icon_label.setPixmap(generic_pixmap(name, 36, ctx.theme, tone))
        layout.addWidget(icon_label)

        col = QVBoxLayout()
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(2)
        row1 = QHBoxLayout()
        row1.setContentsMargins(0, 0, 0, 0)
        row1.setSpacing(8)
        name = ElidedLabel(item.name, self)
        name.setProperty("role", "h3")
        name.setStyleSheet("font-size: 13px;")
        name.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        row1.addWidget(name, 1)
        tone = source_tone(item.source if item.source != "flatpak-runtime" else "fedora-flatpak")
        pill = Pill("Flatpak" if item.kind == "flatpak" and item.source == "flatpak-runtime" else
                    ("Flathub" if item.source == "flathub" else
                     ("Fedora Flatpak" if item.source == "fedora-flatpak" else motor.DISTRO)), tone)
        col.addLayout(row1)

        parts = []
        if item.current_version and item.new_version and item.current_version != item.new_version:
            parts.append(f"{item.current_version} → {item.new_version}")
        elif item.new_version:
            parts.append(f"Versión {item.new_version}")
        if item.size:
            parts.append(format_size(item.size))
        detail = ElidedLabel(" · ".join(parts), self)
        detail.setProperty("role", "muted")
        col.addWidget(detail)
        layout.addLayout(col, 1)
        layout.addWidget(pill, 0, Qt.AlignmentFlag.AlignVCenter)

        self.btn = make_button("Actualizar", "secondary", theme=ctx.theme)
        self.btn.clicked.connect(lambda: self.action.emit(self.item, "update"))
        layout.addWidget(self.btn)

        self.progress_widget = QWidget(self)
        pl = QHBoxLayout(self.progress_widget)
        pl.setContentsMargins(0, 0, 0, 0)
        pl.setSpacing(8)
        self.progress_label = QLabel("", self.progress_widget)
        self.progress_label.setProperty("role", "caption")
        self.progress_label.setMinimumWidth(86)
        self.progress_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        pl.addWidget(self.progress_label)
        self.progress_bar = QProgressBar(self.progress_widget)
        self.progress_bar.setFixedWidth(80)
        self.progress_bar.setTextVisible(False)
        pl.addWidget(self.progress_bar)
        self.progress_widget.hide()
        layout.addWidget(self.progress_widget)
        self.refresh()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.activated.emit(self.item)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def refresh(self) -> None:
        task = self.ctx.store.active_task_for(self.item.key)
        if task is not None:
            self.btn.hide()
            self.progress_widget.show()
            self.progress_label.setText(task_short_text(task))
            if task.state == "running" and task.pct is not None and task.pct >= 0:
                self.progress_bar.setRange(0, 100)
                self.progress_bar.setValue(int(task.pct))
            else:
                self.progress_bar.setRange(0, 0)
        else:
            self.progress_widget.hide()
            self.btn.show()


# ---------------------------------------------------------------------------
# Cabecera de sección y carrusel horizontal
# ---------------------------------------------------------------------------


class SectionHeader(QWidget):
    def __init__(self, title: str, subtitle: str = "", parent: Optional[QWidget] = None,
                 nav: bool = False, ctx: Optional[AppContext] = None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(0)
        self.title_label = make_label(title, "section")
        text_col.addWidget(self.title_label)
        self.subtitle_label = make_label(subtitle, "caption")
        self.subtitle_label.hide()
        if subtitle:
            self.subtitle_label.setText(subtitle)
            self.subtitle_label.show()
        text_col.addWidget(self.subtitle_label)
        layout.addLayout(text_col)
        layout.addStretch(1)
        self.prev_btn: Optional[QToolButton] = None
        self.next_btn: Optional[QToolButton] = None
        if nav and ctx is not None:
            self.prev_btn = icon_button("chevron_left", ctx.theme.muted, size=26, icon_size=15,
                                        tooltip="Desplazar a la izquierda",
                                        disabled_color=ctx.theme.border_strong)
            self.next_btn = icon_button("chevron_right", ctx.theme.muted, size=26, icon_size=15,
                                        tooltip="Desplazar a la derecha",
                                        disabled_color=ctx.theme.border_strong)
            layout.addWidget(self.prev_btn)
            layout.addWidget(self.next_btn)


class Carousel(QWidget):
    entry_activated = Signal(object)

    def __init__(self, ctx: AppContext, parent: Optional[QWidget] = None,
                 card_width: int = 148, card_height: int = 146):
        super().__init__(parent)
        self.ctx = ctx
        self.card_width = card_width
        self.card_height = card_height
        self.cards: list[AppCard] = []
        self._page = 1
        self._shown_width = card_width
        self._anim: Optional[QPropertyAnimation] = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(6)
        self.header = SectionHeader("", nav=True, ctx=ctx)
        outer.addWidget(self.header)

        self.scroll = HScrollArea(self)
        self.scroll.setFixedHeight(card_height + 2)
        self.scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        outer.addWidget(self.scroll)

        self.container = QWidget()
        self.row = QHBoxLayout(self.container)
        self.row.setContentsMargins(0, 0, 0, 0)
        self.row.setSpacing(10)
        self.row.addStretch(1)
        self.scroll.setWidget(self.container)

        if self.header.prev_btn is not None:
            self.header.prev_btn.clicked.connect(lambda: self.scroll_by(-1))
            self.header.next_btn.clicked.connect(lambda: self.scroll_by(1))
        self.scroll.horizontalScrollBar().valueChanged.connect(self._update_nav)
        self.scroll.horizontalScrollBar().rangeChanged.connect(lambda *_: self._update_nav())

    def set_title(self, title: str, subtitle: str = "") -> None:
        self.header.title_label.setText(title)
        if subtitle:
            self.header.subtitle_label.setText(subtitle)
            self.header.subtitle_label.show()
        else:
            self.header.subtitle_label.hide()

    def set_entries(self, entries: Iterable[AppEntry]) -> None:
        for card in self.cards:
            card.setParent(None)
            card.deleteLater()
        self.cards = []
        # Quitamos el estirón final, añadimos tarjetas y lo volvemos a poner.
        while self.row.count():
            item = self.row.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        for entry in entries:
            card = AppCard(self.ctx, entry, self.container, width=self.card_width, height=self.card_height)
            card.activated.connect(self.entry_activated)
            self.cards.append(card)
            self.row.addWidget(card)
        self.row.addStretch(1)
        self._fit_cards()
        self.scroll.horizontalScrollBar().setValue(0)
        QTimer.singleShot(0, self._update_nav)

    def refresh(self) -> None:
        for card in self.cards:
            card.refresh()
        QTimer.singleShot(0, self._update_nav)

    def _fit_cards(self) -> None:
        """Ajusta el ancho para que quepan tarjetas enteras, sin una cortada al borde."""
        available = self.width()
        gap = self.row.spacing()
        count = max(1, (available + gap) // (self.card_width + gap))
        self._page = count
        self._shown_width, spare = divmod(max(self.card_width * count, available - (count - 1) * gap), count)
        for i, card in enumerate(self.cards):
            card.setFixedWidth(self._shown_width + (1 if i % count < spare else 0))

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._fit_cards()

    def _update_nav(self) -> None:
        if self.header.prev_btn is None:
            return
        bar = self.scroll.horizontalScrollBar()
        self.header.prev_btn.setEnabled(bar.value() > 2)
        self.header.next_btn.setEnabled(bar.value() < bar.maximum() - 2)
        has_overflow = bar.maximum() > 2
        self.header.prev_btn.setVisible(has_overflow)
        self.header.next_btn.setVisible(has_overflow)

    def scroll_by(self, direction: int) -> None:
        bar = self.scroll.horizontalScrollBar()
        step = (self._shown_width + self.row.spacing()) * max(1, self._page - 1)
        target = max(0, min(bar.maximum(), bar.value() + direction * step))
        if self._anim is not None:
            self._anim.stop()
        self._anim = QPropertyAnimation(bar, b"value", self)
        self._anim.setDuration(260)
        self._anim.setStartValue(bar.value())
        self._anim.setEndValue(target)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.start()


# ---------------------------------------------------------------------------
# Carrusel destacado (banner principal)
# ---------------------------------------------------------------------------


class DotsIndicator(QWidget):
    dot_clicked = Signal(int)

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._count = 0
        self._current = 0
        self._hover = -1
        self.setMouseTracking(True)
        self.setFixedHeight(18)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_state(self, count: int, current: int) -> None:
        self._count = count
        self._current = current
        self.setFixedWidth(max(20, count * 13 + 6))
        self.update()

    def _dot_rect(self, index: int) -> QRectF:
        spacing = 13
        total = self._count * spacing
        x = (self.width() - total) / 2 + index * spacing + (spacing - 7) / 2
        return QRectF(x, (self.height() - 7) / 2, 7, 7)

    def paintEvent(self, event) -> None:  # noqa: N802
        theme = self.parent().ctx.theme if hasattr(self.parent(), "ctx") else None
        if theme is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(self._count):
            rect = self._dot_rect(i)
            if i == self._current:
                p.setBrush(theme.accent)
                p.drawRoundedRect(QRectF(rect.x() - 3, rect.y(), 13, 7), 3.5, 3.5)
            else:
                p.setBrush(QColor(theme.border_strong) if i != self._hover else theme.muted)
                p.drawEllipse(rect)
        p.end()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        hover = -1
        for i in range(self._count):
            if self._dot_rect(i).adjusted(-4, -6, 4, 6).contains(event.position()):
                hover = i
                break
        if hover != self._hover:
            self._hover = hover
            self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            for i in range(self._count):
                if self._dot_rect(i).adjusted(-6, -8, 6, 8).contains(event.position()):
                    self.dot_clicked.emit(i)
                    break

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = -1
        self.update()


class HeroSlide(QWidget):
    details_clicked = Signal(object)
    action_clicked = Signal(object, str)

    def __init__(self, ctx: AppContext, entry: AppEntry, variant: int = 0, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.ctx = ctx
        self.entry = entry
        self.variant = variant
        self.setMinimumHeight(156)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(26, 18, 36, 18)
        layout.setSpacing(16)

        left = QVBoxLayout()
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(3)
        eyebrow = QLabel("Destacada", self)
        eyebrow.setStyleSheet(f"color: {ctx.theme.accent_text.name()}; font-size: 12px;")
        left.addWidget(eyebrow)

        self.name_label = QLabel(entry.name, self)
        self.name_label.setWordWrap(True)
        self.name_label.setStyleSheet(f"color: {ctx.theme.text.name()}; font-size: 23px;")
        self.name_label.setMaximumHeight(54)
        left.addWidget(self.name_label)

        self.summary_label = QLabel(FEATURED_TAGLINES.get(entry.name.casefold(), entry.summary), self)
        self.summary_label.setWordWrap(True)
        self.summary_label.setStyleSheet(f"color: {ctx.theme.muted.name()}; font-size: 13px;")
        self.summary_label.setMaximumHeight(34)
        self.summary_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        left.addWidget(self.summary_label)
        left.addStretch(1)

        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.setSpacing(8)
        self.action_btn = make_button("Instalar", "primary", theme=None)
        self.action_btn.clicked.connect(self._on_action)
        buttons.addWidget(self.action_btn)
        self.details_btn = make_button("Ver detalles", "secondary", theme=None)
        self.details_btn.clicked.connect(lambda: self.details_clicked.emit(self.entry))
        buttons.addWidget(self.details_btn)
        buttons.addStretch(1)
        left.addLayout(buttons)

        layout.addLayout(left, 1)

        # Icono grande, directamente sobre el tinte
        self.tile = QLabel(self)
        self.tile.setFixedSize(106, 106)
        self.tile.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.tile.setPixmap(app_pixmap(entry, 104, ctx.theme))
        layout.addWidget(self.tile, 0, Qt.AlignmentFlag.AlignVCenter)
        self.refresh()

    def _on_action(self) -> None:
        store = self.ctx.store
        if store.active_task_for(self.entry.key) is not None:
            return
        if store.is_installed(self.entry):
            self.action_clicked.emit(self.entry, "open")
        else:
            self.action_clicked.emit(self.entry, "install")

    def refresh(self) -> None:
        store = self.ctx.store
        installed = store.is_installed(self.entry)
        task = store.active_task_for(self.entry.key)
        if task is not None:
            text = task_short_text(task)
            self.action_btn.setText(text)
            self.action_btn.setEnabled(False)
        else:
            self.action_btn.setEnabled(True)
            self.action_btn.setText("Abrir" if installed else "Instalar")

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        radius = 16
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)
        grad = self.ctx.theme.gradient(self.variant, self.rect())
        p.fillPath(path, grad)

        p.end()


class HeroCarousel(QWidget):
    entry_details = Signal(object)
    entry_action = Signal(object, str)

    def __init__(self, ctx: AppContext, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.ctx = ctx
        self.slides: list[HeroSlide] = []
        self._index = 0

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(2)

        self.stack = QStackedWidget(self)
        self.stack.setMinimumHeight(156)
        outer.addWidget(self.stack)

        nav = QHBoxLayout()
        nav.setContentsMargins(0, 0, 0, 0)
        nav.setSpacing(4)
        nav.addStretch(1)
        self.prev_btn = icon_button("chevron_left", ctx.theme.muted, size=24, icon_size=14,
                                    tooltip="Anterior")
        self.next_btn = icon_button("chevron_right", ctx.theme.muted, size=24, icon_size=14,
                                    tooltip="Siguiente")
        self.dots = DotsIndicator(self)
        self.dots.dot_clicked.connect(self.go_to)
        nav.addWidget(self.prev_btn)
        nav.addWidget(self.dots)
        nav.addWidget(self.next_btn)
        nav.addStretch(1)
        outer.addLayout(nav)
        self.prev_btn.clicked.connect(lambda: self.go_to(self._index - 1))
        self.next_btn.clicked.connect(lambda: self.go_to(self._index + 1))

        self._timer = QTimer(self)
        self._timer.setInterval(8000)
        self._timer.timeout.connect(lambda: self.go_to(self._index + 1))

    def set_entries(self, entries: Iterable[AppEntry]) -> None:
        self._timer.stop()
        for slide in self.slides:
            self.stack.removeWidget(slide)
            slide.deleteLater()
        self.slides = []
        for i, entry in enumerate(entries):
            slide = HeroSlide(self.ctx, entry, variant=i, parent=self.stack)
            slide.details_clicked.connect(self.entry_details)
            slide.action_clicked.connect(self.entry_action)
            self.slides.append(slide)
            self.stack.addWidget(slide)
        self._index = 0
        if self.slides:
            self.stack.setCurrentIndex(0)
        self.dots.set_state(len(self.slides), 0)
        multi = len(self.slides) > 1
        self.dots.setVisible(multi)
        self.prev_btn.setVisible(multi)
        self.next_btn.setVisible(multi)
        if multi and self.isVisible():
            self._timer.start()

    def go_to(self, index: int) -> None:
        if not self.slides:
            return
        self._index = index % len(self.slides)
        self.stack.setCurrentIndex(self._index)
        self.dots.set_state(len(self.slides), self._index)
        if self._timer.isActive():
            self._timer.start()  # reinicia la cuenta atrás

    def refresh(self) -> None:
        for slide in self.slides:
            slide.refresh()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if len(self.slides) > 1:
            self._timer.start()

    def hideEvent(self, event) -> None:  # noqa: N802
        super().hideEvent(event)
        self._timer.stop()


# ---------------------------------------------------------------------------
# Indicadores de carga y estados vacíos
# ---------------------------------------------------------------------------


class Spinner(QWidget):
    def __init__(self, theme, size: int = 22, parent: Optional[QWidget] = None, line_width: float = 2.6):
        super().__init__(parent)
        self.theme = theme
        self._size = size
        self._line = line_width
        self._angle = 0
        self._active = False
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)
        self.setFixedSize(size, size)

    def start(self) -> None:
        if not self._active:
            self._active = True
            self._timer.start()

    def stop(self) -> None:
        self._active = False
        self._timer.stop()
        self.update()

    def _tick(self) -> None:
        self._angle = (self._angle + 6) % 360
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self._line + 1, self._line + 1, self._size - 2 * self._line - 2, self._size - 2 * self._line - 2)
        pen = QPen(self.theme.border_strong, self._line)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawArc(rect, 0, 360 * 16)
        pen.setColor(self.theme.accent)
        p.setPen(pen)
        if self._active:
            p.drawArc(rect, -self._angle * 16, 110 * 16)
        else:
            p.drawArc(rect, 90 * 16, 110 * 16)
        p.end()


class EmptyState(QWidget):
    def __init__(self, ctx: AppContext, icon_name: str, title: str, description: str = "",
                 button_text: str = "", parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.ctx = ctx
        self._button_cb: Optional[Callable[[], None]] = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 24, 16, 24)
        layout.setSpacing(6)
        layout.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)

        icon_label = QLabel(self)
        icon_label.setFixedSize(64, 64)
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_label.setPixmap(icons.pixmap_auto(icon_name, ctx.theme.accent, 32))
        icon_label.setStyleSheet(f"background: {ctx.theme.accent_soft.name()}; border-radius: 32px;")
        layout.addWidget(icon_label, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addSpacing(6)

        self.title_label = make_label(title, "h2", align=Qt.AlignmentFlag.AlignHCenter)
        self.title_label.setWordWrap(True)
        layout.addWidget(self.title_label)
        self.desc_label = make_label(description, "muted", wrap=True, align=Qt.AlignmentFlag.AlignHCenter)
        self.desc_label.setFixedWidth(420)   # con ancho fijo Qt calcula bien el alto del texto
        self.desc_label.setVisible(bool(description))
        layout.addWidget(self.desc_label, 0, Qt.AlignmentFlag.AlignHCenter)
        self.button: Optional[QPushButton] = None
        if button_text:
            layout.addSpacing(8)
            self.button = make_button(button_text, "secondary", theme=ctx.theme)
            self.button.clicked.connect(self._on_clicked)
            layout.addWidget(self.button, 0, Qt.AlignmentFlag.AlignHCenter)

    def set_title(self, text: str) -> None:
        self.title_label.setText(text)

    def set_description(self, text: str) -> None:
        self.desc_label.setText(text)
        self.desc_label.setVisible(bool(text))

    def _on_clicked(self) -> None:
        if self._button_cb is not None:
            self._button_cb()

    def set_button_callback(self, cb: Callable[[], None]) -> None:
        self._button_cb = cb


# ---------------------------------------------------------------------------
# Aviso flotante (toast)
# ---------------------------------------------------------------------------


class Toast(QFrame):
    def __init__(self, ctx: AppContext, parent: QWidget):
        super().__init__(parent)
        self.ctx = ctx
        self.setObjectName("ToastFrame")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 14, 8)
        layout.setSpacing(8)
        self.icon_label = QLabel(self)
        self.icon_label.setFixedSize(16, 16)
        layout.addWidget(self.icon_label)
        self.label = QLabel("", self)
        self.label.setObjectName("ToastLabel")
        self.label.setWordWrap(False)
        layout.addWidget(self.label)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._fade_out)
        self._effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._effect)
        self._anim = QPropertyAnimation(self._effect, b"opacity", self)
        self._anim.setDuration(180)
        self.hide()

    def show_message(self, message: str, kind: str = "info", timeout: int = 4200) -> None:
        theme = self.ctx.theme
        set_prop(self, "kind", kind)
        if self._anim:
            self._anim.stop()
        icon_name = {"success": "check_circle", "error": "warning", "info": "info"}.get(kind, "info")
        self.icon_label.setPixmap(icons.pixmap(icon_name, QColor("#ffffff"), 15))
        self.label.setText(message)
        self.label.setMaximumWidth(min(620, max(200, self.parentWidget().width() - 140)))
        self.adjustSize()
        self.reposition()
        self._effect.setOpacity(1.0)
        self.show()
        self.raise_()
        self._timer.start(timeout)

    def reposition(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        self.adjustSize()
        x = (parent.width() - self.width()) // 2
        y = parent.height() - self.height() - 18
        bar = getattr(parent, "task_bar", None)
        if bar is not None and bar.isVisible():
            y -= bar.height() + 8
        self.move(max(8, x), max(8, y))

    def _fade_out(self) -> None:
        self._anim.stop()
        self._anim.setStartValue(1.0)
        self._anim.setEndValue(0.0)
        self._anim.finished.connect(self._on_fade_done)
        self._anim.start()

    def _on_fade_done(self) -> None:
        try:
            self._anim.finished.disconnect(self._on_fade_done)
        except (RuntimeError, TypeError):
            pass
        if self._effect.opacity() <= 0.05:
            self.hide()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        self._timer.stop()
        self.hide()


# ---------------------------------------------------------------------------
# Barra de tareas en segundo plano
# ---------------------------------------------------------------------------


class TaskBar(QFrame):
    cancel_requested = Signal(object)

    def __init__(self, ctx: AppContext, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.ctx = ctx
        self.setObjectName("TaskBar")
        self.task = None
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 6, 12, 6)
        layout.setSpacing(10)
        self.spinner = Spinner(ctx.theme, 16, self, line_width=2.2)
        layout.addWidget(self.spinner)
        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(1)
        self.title_label = QLabel("", self)
        self.title_label.setProperty("role", "h3")
        self.title_label.setStyleSheet("font-size: 12px;")
        text_col.addWidget(self.title_label)
        self.status_label = QLabel("", self)
        self.status_label.setProperty("role", "caption")
        text_col.addWidget(self.status_label)
        layout.addLayout(text_col)
        layout.addStretch(1)
        self.queue_label = QLabel("", self)
        self.queue_label.setProperty("role", "caption")
        layout.addWidget(self.queue_label)
        self.progress = QProgressBar(self)
        self.progress.setFixedWidth(130)
        self.progress.setTextVisible(False)
        layout.addWidget(self.progress)
        self.cancel_btn = make_button("Cancelar", "secondary", theme=ctx.theme)
        self.cancel_btn.clicked.connect(self._on_cancel)
        layout.addWidget(self.cancel_btn)
        self.hide()

    def set_task(self, task, queued: int = 0) -> None:
        self.task = task
        self.show()
        self.update_task(task, queued)

    def update_task(self, task, queued: int = 0) -> None:
        if self.task is not task:
            return
        self.title_label.setText(task.title)
        self.spinner.start()
        self.queue_label.setText(f"+{queued} en cola" if queued > 0 else "")
        if task.state == "queued":
            self.status_label.setText("En cola…")
            self.progress.setRange(0, 0)
        else:
            self.status_label.setText(task.status or "Procesando…")
            if task.pct is not None and task.pct >= 0:
                self.progress.setRange(0, 100)
                self.progress.setValue(int(task.pct))
            else:
                self.progress.setRange(0, 0)
        self.cancel_btn.setVisible(bool(task.cancellable) and task.state in ("queued", "running"))

    def _on_cancel(self) -> None:
        if self.task is not None:
            self.cancel_requested.emit(self.task)

    def clear(self) -> None:
        self.task = None
        self.spinner.stop()
        self.hide()
