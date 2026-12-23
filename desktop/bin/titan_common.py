"""Utilidades compartidas por las aplicaciones de Titan."""
import json
import os
import subprocess

import os

from PySide6.QtCore import QLibraryInfo, QLocale, QSize, Qt, QTranslator
from PySide6.QtGui import QColor, QFont, QIcon, QPalette
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QProxyStyle, QStyle


class TitanDialogStyle(QProxyStyle):
    """Estilo base que quita los iconos viejos de los botones de los diálogos estándar."""

    def styleHint(self, hint, option=None, widget=None, data=None):
        if hint == QStyle.StyleHint.SH_DialogButtonBox_ButtonsHaveIcons:
            return 0
        if option is None:
            return super().styleHint(hint)
        return super().styleHint(hint, option, widget, data)

HOME = os.path.expanduser("~")
THEME_JSON = os.path.join(HOME, ".config/qt-shell/theme.json")


def load_theme():
    try:
        with open(THEME_JSON, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return {}


def is_dark():
    return load_theme().get("mode") == "dark"


def accent():
    t = load_theme()
    c = QColor(t.get("accent", "#007aff"))
    return c if c.isValid() else QColor("#007aff")


def theme_icon(name, fallback="qt-appearance"):
    ic = QIcon.fromTheme(name) if name else QIcon()
    if ic.isNull():
        ic = QIcon.fromTheme(fallback)
    return ic


def setup_icon_theme():
    """Asegura que Qt use el tema de iconos configurado en LXQt/Titan."""
    theme = "Papirus"
    try:
        import configparser
        cp = configparser.ConfigParser(interpolation=None, strict=False)
        cp.read(os.path.join(HOME, ".config/lxqt/lxqt.conf"), encoding="utf-8")
        if cp.has_section("General"):
            theme = cp.get("General", "icon_theme", fallback=theme) or theme
    except Exception:
        pass
    paths = list(QIcon.themeSearchPaths())
    # TITAN_ICONS: carpeta extra de temas (pruebas desde el repositorio)
    extra = [os.environ.get("TITAN_ICONS", ""), os.path.join(HOME, ".local/share/icons"),
             "/usr/share/icons", "/usr/share/pixmaps"]
    for p in extra:
        if p and p not in paths and os.path.isdir(p):
            paths.insert(0, p) if p == extra[0] else paths.append(p)
    try:
        QIcon.setThemeSearchPaths(paths)
    except Exception:
        pass
    # «Titan» = carpetas con el estilo de los iconos de Titan + todo lo demás de Papirus
    if theme == "Papirus" and any(os.path.isfile(os.path.join(p, "Titan", "index.theme")) for p in paths):
        theme = "Titan"
    try:
        QIcon.setThemeName(theme)
    except Exception:
        pass


def init_app(app, name, icon_name):
    setup_icon_theme()
    app.setApplicationName(name)
    app.setDesktopFileName(name)
    ic = theme_icon(icon_name)
    if not ic.isNull():
        app.setWindowIcon(ic)
    f = QFont("Adwaita Sans", 10)
    app.setFont(f)
    aplicar_estilo_dialogos(app)
    return app


def _colores_dialogos():
    """Paleta de Titan para los diálogos estándar de Qt (mensajes, archivos, entrada…)."""
    t = load_theme()
    oscuro = str(t.get("mode") or "light").lower() == "dark"
    acento = QColor(str(t.get("accent") or "#007aff"))
    if not acento.isValid():
        acento = QColor("#007aff")
    luma = 0.2126 * acento.redF() + 0.7152 * acento.greenF() + 0.0722 * acento.blueF()
    sobre = "#1d1d1f" if luma > 0.62 else "#ffffff"
    if oscuro:
        c = {"bg": "#171922", "card": "#222633", "line": "#343a4a", "text": "#f2f5fb",
             "dim": "#9aa5b8", "hover": "#2c303d", "sel": "#2c3a52", "err": "#ff6b60"}
    else:
        c = {"bg": "#f3f5fa", "card": "#ffffff", "line": "#dce2ec", "text": "#1d1d1f",
             "dim": "#6d7582", "hover": "#eef3fb", "sel": "#d8e7ff", "err": "#c62828"}
    c.update({"accent": acento.name(),
              "accent_hover": acento.lighter(112).name() if oscuro else acento.darker(106).name(),
              "on_accent": sobre})
    return c


def qss_dialogos():
    """QSS acotado a los diálogos estándar de Qt (no toca ventanas ni diálogos propios)."""
    c = _colores_dialogos()
    cajas = "QMessageBox, QInputDialog, QFileDialog, QColorDialog, QErrorMessage, QProgressDialog"
    botones_l = ["QMessageBox QPushButton", "QInputDialog QPushButton", "QFileDialog QPushButton",
                 "QColorDialog QPushButton", "QErrorMessage QPushButton", "QProgressDialog QPushButton"]
    entradas_l = ["QInputDialog QLineEdit", "QFileDialog QLineEdit", "QColorDialog QLineEdit",
                  "QInputDialog QSpinBox", "QInputDialog QDoubleSpinBox", "QInputDialog QComboBox",
                  "QFileDialog QComboBox"]
    listas = ("QFileDialog QTreeView, QFileDialog QListView, QFileDialog QTableView, "
              "QInputDialog QListView, QColorDialog QListView")

    def sels(base, pseudo=""):
        return ", ".join(b + pseudo for b in base)

    return f"""/* TITAN_DIALOGOS */
{cajas} {{ background: {c['bg']}; color: {c['text']}; font-family: "Adwaita Sans"; font-weight: 400; }}
QMessageBox QLabel, QInputDialog QLabel, QFileDialog QLabel, QColorDialog QLabel, QProgressDialog QLabel {{
    color: {c['text']}; font-weight: 400; background: transparent;
}}
{sels(botones_l)} {{
    background: {c['card']}; color: {c['text']}; border: 1px solid {c['line']};
    border-radius: 9px; padding: 7px 16px; min-width: 76px; font-weight: 400;
}}
{sels(botones_l, ":hover")} {{ background: {c['hover']}; }}
{sels(botones_l, ":pressed")} {{ background: {c['sel']}; }}
{sels(botones_l, ":focus")} {{ border: 1.5px solid {c['accent']}; }}
{sels(botones_l, ":default")} {{
    background: {c['accent']}; color: {c['on_accent']}; border: 1px solid {c['accent']};
}}
{sels(botones_l, ":default:hover")} {{ background: {c['accent_hover']}; }}
{sels(botones_l, ":disabled")} {{ color: {c['dim']}; background: {c['bg']}; }}
{sels(entradas_l)} {{
    background: {c['card']}; color: {c['text']}; border: 1px solid {c['line']};
    border-radius: 9px; padding: 6px 10px; selection-background-color: {c['sel']};
    selection-color: {c['text']};
}}
{sels(entradas_l, ":focus")} {{ border: 1.5px solid {c['accent']}; }}
{listas} {{
    background: {c['card']}; color: {c['text']}; border: 1px solid {c['line']};
    border-radius: 10px; alternate-background-color: {c['bg']};
    selection-background-color: {c['sel']}; selection-color: {c['text']};
}}
QFileDialog QHeaderView::section {{
    background: {c['bg']}; color: {c['dim']}; border: none;
    border-bottom: 1px solid {c['line']}; padding: 6px; font-weight: 400;
}}
QFileDialog QToolButton {{
    background: transparent; color: {c['text']}; border: 1px solid transparent;
    border-radius: 8px; padding: 5px;
}}
QFileDialog QToolButton:hover {{ background: {c['hover']}; border-color: {c['line']}; }}
QFileDialog QSplitter::handle {{ background: {c['line']}; }}
QInputDialog QComboBox QAbstractItemView, QFileDialog QComboBox QAbstractItemView {{
    background: {c['card']}; color: {c['text']}; border: 1px solid {c['line']};
    selection-background-color: {c['sel']}; selection-color: {c['text']}; outline: 0;
}}
QMenu {{
    background: {c['card']}; color: {c['text']}; border: 1px solid {c['line']};
    border-radius: 8px; padding: 4px;
}}
QMenu::item {{ padding: 6px 14px; border-radius: 6px; background: transparent; }}
QMenu::item:selected {{ background: {c['sel']}; color: {c['text']}; }}
QMenu::item:disabled {{ color: {c['dim']}; }}
QMenu::separator {{ height: 1px; background: {c['line']}; margin: 4px 6px; }}
QToolTip {{ background: {c['card']}; color: {c['text']}; border: 1px solid {c['line']}; padding: 4px 7px; }}
"""


def aplicar_estilo_dialogos(app=None):
    """Aplica paleta, traducción y estilos de Titan a los diálogos estándar de Qt."""
    app = app or QApplication.instance()
    if app is None:
        return
    if not getattr(app, "_titan_estilo_dialogos", False):
        app._titan_estilo_dialogos = True
        try:
            base = app.style()
            if not isinstance(base, TitanDialogStyle):
                app.setStyle(TitanDialogStyle(base))
        except Exception:
            pass
        try:
            directorio = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
            traductores = []
            for nombre in ("qtbase_es", "qt_es"):
                ruta = os.path.join(directorio, nombre + ".qm")
                if os.path.isfile(ruta):
                    tr = QTranslator(app)
                    if tr.load(ruta):
                        app.installTranslator(tr)
                        traductores.append(tr)
            app._titan_traductores = traductores
        except Exception:
            pass
    c = _colores_dialogos()
    pal = app.palette()
    try:
        for rol, clave in ((QPalette.Window, "bg"), (QPalette.WindowText, "text"),
                           (QPalette.Base, "card"), (QPalette.AlternateBase, "bg"),
                           (QPalette.Text, "text"), (QPalette.Button, "card"),
                           (QPalette.ButtonText, "text"), (QPalette.Highlight, "accent"),
                           (QPalette.HighlightedText, "on_accent"), (QPalette.ToolTipBase, "card"),
                           (QPalette.ToolTipText, "text"), (QPalette.PlaceholderText, "dim")):
            pal.setColor(rol, QColor(c[clave]))
        app.setPalette(pal)
    except Exception:
        pass
    hoja = app.styleSheet() or ""
    if "TITAN_DIALOGOS" not in hoja:
        app.setStyleSheet((hoja + "\n" + qss_dialogos()).strip())


def poner_hoja(app, hoja):
    """Sustituye la hoja de estilo de la app conservando el estilo de los diálogos de Titan."""
    if app is None:
        return
    aplicar_estilo_dialogos(app)
    app.setStyleSheet((hoja or "") + "\n" + qss_dialogos())


def icon_for(name, size=20, fallback="qt-appearance"):
    return theme_icon(name, fallback).pixmap(QSize(size, size))


def human_size(n):
    try:
        n = float(n)
    except Exception:
        return "--"
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024 or unit == "TB":
            return (f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}")
        n /= 1024.0


def open_path(path):
    try:
        subprocess.Popen(["xdg-open", path], start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass


def fmt_duration(seconds):
    try:
        seconds = int(seconds)
    except Exception:
        return "--"
    d, seconds = divmod(seconds, 86400)
    h, seconds = divmod(seconds, 3600)
    m, s = divmod(seconds, 60)
    if d:
        return f"{d} d {h} h"
    if h:
        return f"{h} h {m} min"
    if m:
        return f"{m} min {s} s"
    return f"{s} s"
