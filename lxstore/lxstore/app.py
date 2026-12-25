"""Arranque de la aplicación."""
from __future__ import annotations

import os
import signal
import sys

import json
from PySide6.QtCore import QCoreApplication, QEvent, QLibraryInfo, QObject, QTimer, Qt, QTranslator
from PySide6.QtGui import QColor, QIcon, QPalette
from PySide6.QtWidgets import QApplication, QProxyStyle, QStyle


class TitanDialogStyle(QProxyStyle):
    """Evita los iconos antiguos en los botones de los diálogos estándar."""

    def styleHint(self, hint, option=None, widget=None, data=None):
        if hint == QStyle.StyleHint.SH_DialogButtonBox_ButtonsHaveIcons:
            return 0
        if option is None:
            return super().styleHint(hint)
        return super().styleHint(hint, option, widget, data)


def aplicar_tema_dialogos_titan(app: QApplication) -> None:
    """Paleta de Titan (claro/oscuro), traducción de los botones de Qt y estilo de diálogos."""
    try:
        base = app.style()
        if not isinstance(base, TitanDialogStyle):
            app.setStyle(TitanDialogStyle(base))
    except Exception:
        pass
    try:
        if not getattr(app, "_titan_traductores", None):
            directorio = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
            trs = []
            for nombre in ("qtbase_" + titan_idioma.actual(), "qt_" + titan_idioma.actual()):
                ruta = os.path.join(directorio, nombre + ".qm")
                if os.path.isfile(ruta):
                    tr = QTranslator(app)
                    if tr.load(ruta):
                        app.installTranslator(tr)
                        trs.append(tr)
            app._titan_traductores = trs
    except Exception:
        pass
    try:
        ruta = os.path.join(os.path.expanduser("~"), ".config/qt-shell/theme.json")
        datos = json.load(open(ruta, encoding="utf-8"))
    except Exception:
        datos = {}
    oscuro = str(datos.get("mode") or "light").lower() == "dark"
    acento = QColor(str(datos.get("accent") or "#007aff"))
    if not acento.isValid():
        acento = QColor("#007aff")
    luma = 0.2126 * acento.redF() + 0.7152 * acento.greenF() + 0.0722 * acento.blueF()
    sobre = "#1d1d1f" if luma > 0.62 else "#ffffff"
    if oscuro:
        col = {"bg": "#171922", "card": "#222633", "line": "#343a4a", "text": "#f2f5fb",
               "dim": "#9aa5b8", "sel": "#2c3a52"}
    else:
        col = {"bg": "#f3f5fa", "card": "#ffffff", "line": "#dce2ec", "text": "#1d1d1f",
               "dim": "#6d7582", "sel": "#d8e7ff"}
    try:
        pal = app.palette()
        pal.setColor(QPalette.Window, QColor(col["bg"]))
        pal.setColor(QPalette.WindowText, QColor(col["text"]))
        pal.setColor(QPalette.Base, QColor(col["card"]))
        pal.setColor(QPalette.Text, QColor(col["text"]))
        pal.setColor(QPalette.Button, QColor(col["card"]))
        pal.setColor(QPalette.ButtonText, QColor(col["text"]))
        pal.setColor(QPalette.Highlight, acento)
        pal.setColor(QPalette.HighlightedText, QColor(sobre))
        pal.setColor(QPalette.PlaceholderText, QColor(col["dim"]))
        app.setPalette(pal)
    except Exception:
        pass

import titan_idioma
from titan_common import seguir_modo

from . import APP_DESKTOP_ID, APP_ID, APP_NAME, APP_VERSION, icons
from .context import AppContext
from .images import ImageLoader, clear_icon_cache
from .main_window import MainWindow
from .store import Store
from .theme import build_theme


def apply_compact_font(app: QApplication, font_state: dict) -> None:
    """Usa un punto menos que la fuente del escritorio (interfaz compacta).

    Si el sistema cambia la fuente (por ejemplo al cambiar de tema en LXQt),
    se vuelve a calcular a partir de la nueva fuente del sistema.
    """
    try:
        font = app.font()
        size = font.pointSizeF()
        if size <= 0:
            return
        last = font_state.get("applied")
        if last is None or abs(size - last) > 0.01:
            target = max(8.0, size - 1.0)
        else:
            target = last
        if abs(size - target) > 0.01:
            font.setPointSizeF(target)
            app.setFont(font)
        font_state["applied"] = target
    except Exception:  # pragma: no cover
        pass


def create_context(app: QApplication) -> AppContext:
    font_state: dict = {}
    apply_compact_font(app, font_state)
    theme = build_theme(app)
    app.setStyleSheet(theme.qss())
    images = ImageLoader(app)
    store = Store(app)
    ctx = AppContext(theme=theme, store=store, images=images, font_state=font_state,
                     icon_theme=QIcon.themeName())
    return ctx


class ThemeWatcher(QObject):
    """Sigue el tema del sistema (LXQt) y reconstruye la interfaz si cambia.

    La paleta y el tema de iconos se leen al arrancar; si el usuario cambia el
    tema mientras la tienda está abierta, LXQt envía un evento de cambio de
    paleta/tema y aquí se regenera la hoja de estilos, los iconos cacheados y
    la ventana, conservando la página actual y el historial de navegación.
    """

    def __init__(self, app: QApplication, ctx: AppContext, holder: dict, parent: QObject | None = None):
        super().__init__(parent or app)
        self._app = app
        self._ctx = ctx
        self._holder = holder
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self.apply_now)
        app.installEventFilter(self)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if obj is self._app and event.type() in (
            QEvent.Type.ApplicationPaletteChange, QEvent.Type.ThemeChange,
        ):
            self._timer.start()
        return False

    def apply_now(self) -> bool:
        """Reaplica el tema del sistema. Devuelve True si hubo cambios."""
        app, ctx, holder = self._app, self._ctx, self._holder
        apply_compact_font(app, ctx.font_state)
        new_theme = build_theme(app)
        icon_theme = QIcon.themeName()
        if new_theme.qss() == ctx.theme.qss() and icon_theme == ctx.icon_theme:
            return False
        ctx.theme = new_theme
        ctx.icon_theme = icon_theme
        # Esperamos a que la ventana antigua termine de procesar el evento y
        # reconstruimos la interfaz con el tema nuevo.
        QTimer.singleShot(0, lambda: self._rebuild(new_theme, icon_theme))
        return True

    def _rebuild(self, new_theme, icon_theme: str) -> None:
        app, ctx, holder = self._app, self._ctx, self._holder
        if ctx.theme is not new_theme:
            return  # ya se reconstruyó con un tema más reciente
        old = holder.get("window")
        app.setStyleSheet(new_theme.qss())
        icons.clear_theme_cache()
        clear_icon_cache()
        if old is None:
            return
        history = list(getattr(old, "history", [("home",)]))
        index = int(getattr(old, "history_index", 0))
        geometry = old.geometry()
        window = MainWindow(ctx)
        window.history = history
        window.history_index = max(0, min(index, len(history) - 1))
        window.setGeometry(geometry)
        window.show()
        window._show_route(window.current_route(), update_history=False)
        holder["window"] = window
        old.hide()
        old.deleteLater()


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    QCoreApplication.setApplicationName(APP_ID)
    QCoreApplication.setApplicationVersion(APP_VERSION)
    QCoreApplication.setOrganizationName("lxstore")

    QApplication.setAttribute(Qt.ApplicationAttribute.AA_DontShowIconsInMenus, False)
    app = QApplication(argv)
    aplicar_tema_dialogos_titan(app)
    # Claro/oscuro y acento en vivo: la paleta nueva hace que ThemeWatcher rehaga la ventana
    seguir_modo(lambda _oscuro: aplicar_tema_dialogos_titan(app))
    app.setApplicationDisplayName(APP_NAME)
    # Nombre de escritorio (para que Wayland asocie la ventana con titan-store.desktop)
    try:
        app.setDesktopFileName(APP_ID)
    except AttributeError:  # pragma: no cover
        pass

    ctx = create_context(app)
    window = MainWindow(ctx)
    holder: dict = {"window": window}
    watcher = ThemeWatcher(app, ctx, holder)
    # En pantallas pequeñas (portátiles compactos) la ventana se adapta al
    # área disponible en lugar de superar el tamaño de la pantalla.
    screen = app.primaryScreen()
    if screen is not None:
        try:
            avail = screen.availableGeometry()
            if avail.width() > 0 and avail.height() > 0:
                width = min(1000, max(780, avail.width() - 24))
                height = min(660, max(520, avail.height() - 48))
                window.resize(width, height)
        except Exception:  # pragma: no cover
            pass
    window.show()

    # Arrancamos la carga del catálogo cuando la ventana ya está visible.
    QTimer.singleShot(0, ctx.store.start)

    # Ctrl+C en la terminal cierra la aplicación limpiamente.
    try:
        signal.signal(signal.SIGINT, signal.SIG_DFL)
    except (ValueError, OSError):
        pass
    exit_code = app.exec()
    # Esperamos brevemente a los hilos de fondo; si alguno sigue consultando
    # repositorios, salimos sin destruir QThread en marcha (evita abortos).
    if not ctx.store.shutdown(2500):
        try:
            sys.stdout.flush()
            sys.stderr.flush()
        finally:
            os._exit(exit_code)
    return exit_code


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
