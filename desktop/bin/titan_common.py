"""Utilidades compartidas por las aplicaciones de Titan."""
import json
import os
import subprocess

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QFont, QIcon
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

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
    try:
        QIcon.setThemeName(theme)
    except Exception:
        pass
    paths = list(QIcon.themeSearchPaths())
    for p in (os.path.join(HOME, ".local/share/icons"), "/usr/share/icons", "/usr/share/pixmaps"):
        if p not in paths and os.path.isdir(p):
            paths.append(p)
    try:
        QIcon.setThemeSearchPaths(paths)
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
    return app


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
