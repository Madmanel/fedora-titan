"""Utilidades compartidas por las aplicaciones de Titan."""
import json
import os
import sys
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


def titan_icon_theme(dark=None):
    """Tema de iconos de Titan (fijo): «Titan» en modo claro y «Titan-Dark» en oscuro."""
    if dark is None:
        dark = is_dark()
    return "Titan-Dark" if dark else "Titan"


def setup_icon_theme():
    """Pone el tema de iconos de Titan en la app (no se puede cambiar: escritorio sólido)."""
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
    theme = titan_icon_theme()
    if not any(os.path.isfile(os.path.join(p, theme, "index.theme")) for p in paths):
        theme = "Papirus-Dark" if theme.endswith("Dark") else "Papirus"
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
    seguir_modo()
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


# ---------------------------------------------------------------- una sola instancia
# En Titan cada aplicación se abre una sola vez. Si ya está abierta, la segunda copia le pasa sus
# argumentos (p. ej. un archivo para abrir) y termina; la primera los atiende y pide al shell que
# traiga su ventana al frente (en Wayland una aplicación no puede darse el foco a sí misma).

def activar_ventana(app_id):
    """Pide al shell de Titan que active la ventana de app_id."""
    import shutil
    import subprocess
    exe = shutil.which("qt-shell-labwc")
    if not exe:
        return
    try:
        subprocess.Popen([exe, "msg", "activar", app_id], stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    except Exception:
        pass


def instancia_unica(app_id, args=None, al_recibir=None):
    """Devuelve True si esta es la única copia (y se queda escuchando) o False si ya había otra
    abierta: en ese caso le ha enviado args y el llamante debe salir. al_recibir(args) se llama en
    la copia abierta con los argumentos de cada copia nueva; después se activa su ventana."""
    import json
    from PySide6.QtCore import QCoreApplication
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    sesion = os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY", "").replace(":", "x") or "0"
    nombre = f"titan-{app_id}-{os.getuid()}-{sesion}"   # una por sesión gráfica
    datos = json.dumps({"args": list(args or []), "cwd": os.getcwd()}).encode() + b"\n"

    sock = QLocalSocket()
    sock.connectToServer(nombre)
    if sock.waitForConnected(500):
        sock.write(datos)
        sock.flush()
        sock.waitForBytesWritten(1000)
        sock.waitForReadyRead(1000)       # la copia abierta confirma que lo ha recibido
        sock.disconnectFromServer()
        return False

    server = QLocalServer(QCoreApplication.instance())
    QLocalServer.removeServer(nombre)     # socket huérfano de una copia que se cerró mal
    server.listen(nombre)

    def nueva_conexion():
        c = server.nextPendingConnection()
        if c is None:
            return
        buf = bytearray()

        def leer():
            buf.extend(bytes(c.readAll()))
            if not buf.endswith(b"\n"):
                return
            c.write(b"ok\n")
            c.flush()
            try:
                d = json.loads(bytes(buf).decode())
            except Exception:
                d = {"args": [], "cwd": os.getcwd()}
            if al_recibir:
                try:
                    al_recibir(d["args"], d.get("cwd"))
                except Exception as e:
                    print(f"{app_id}: {e}", file=sys.stderr)
            activar_ventana(app_id)
        c.readyRead.connect(leer)
        c.disconnected.connect(c.deleteLater)
        if c.bytesAvailable():
            leer()
    server.newConnection.connect(nueva_conexion)
    QCoreApplication.instance()._titan_instancia = server   # que no lo recoja el GC
    return True


# ---------------------------------------------------------------- cambio de modo en vivo
# Al pasar a claro u oscuro (o cambiar el color de acento) desde el Centro de control o los
# ajustes rápidos, las apps abiertas se repintan al momento: cada app pasa una función que
# vuelve a calcular sus colores y hojas de estilo.

def refrescar_estilo_dialogos(app=None):
    """Vuelve a aplicar paleta, iconos y estilo de los diálogos tras un cambio de modo."""
    app = app or QApplication.instance()
    if app is None:
        return
    setup_icon_theme()
    hoja = app.styleSheet() or ""
    i = hoja.find("/* TITAN_DIALOGOS */")
    if i >= 0:
        hoja = hoja[:i].rstrip()
    app.setStyleSheet(hoja)
    aplicar_estilo_dialogos(app)


def _icono_de_nuevo(ic):
    """El mismo icono del tema, resuelto otra vez con el tema de iconos actual (o None)."""
    try:
        n = ic.name() if ic is not None and not ic.isNull() else ""
    except Exception:
        n = ""
    return QIcon.fromTheme(n) if n and QIcon.hasThemeIcon(n) else None


def refrescar_iconos():
    """Tras cambiar de tema de iconos (Titan ↔ Titan-Dark), vuelve a pedir cada icono por su nombre."""
    from PySide6.QtWidgets import (QAbstractButton, QListWidget, QTabBar, QTreeWidget,
                                   QTreeWidgetItemIterator, QWidget)
    hechas = set()
    for w in QApplication.allWidgets():
        for a in w.actions():
            if id(a) not in hechas:
                hechas.add(id(a))
                n = _icono_de_nuevo(a.icon())
                if n is not None:
                    a.setIcon(n)
        if isinstance(w, QAbstractButton):
            n = _icono_de_nuevo(w.icon())
            if n is not None:
                w.setIcon(n)
        elif isinstance(w, QListWidget):
            for i in range(w.count()):
                n = _icono_de_nuevo(w.item(i).icon())
                if n is not None:
                    w.item(i).setIcon(n)
        elif isinstance(w, QTreeWidget):
            it = QTreeWidgetItemIterator(w)
            while it.value():
                item = it.value()
                for col in range(w.columnCount()):
                    n = _icono_de_nuevo(item.icon(col))
                    if n is not None:
                        item.setIcon(col, n)
                it += 1
        elif isinstance(w, QTabBar):
            for i in range(w.count()):
                n = _icono_de_nuevo(w.tabIcon(i))
                if n is not None:
                    w.setTabIcon(i, n)


_AVISOS_MODO = []
_ESTILOS = []      # (widget, función que devuelve su hoja de estilo)


def estilo(widget, hoja):
    """Pone al widget la hoja que devuelve hoja() y la vuelve a generar en cada cambio de modo
    (para hojas que usan los colores del modo actual)."""
    widget.setStyleSheet(hoja())
    _ESTILOS.append((widget, hoja))


def vivo(fn):
    """Ejecuta fn() ahora y otra vez en cada cambio de modo (iconos teñidos, fondos pintados…)."""
    fn()
    seguir_modo(lambda oscuro: fn())


def reaplicar_estilos():
    try:
        from shiboken6 import isValid
    except Exception:
        isValid = lambda w: True  # noqa: E731
    vivos = []
    for w, hoja in _ESTILOS:
        if not isValid(w):
            continue
        try:
            w.setStyleSheet(hoja())
            vivos.append((w, hoja))
        except Exception as e:
            print(f"cambio de modo (estilo): {e}", file=sys.stderr)
    _ESTILOS[:] = vivos


def seguir_modo(al_cambiar=None):
    """Llama a al_cambiar(oscuro) cuando cambian el modo o el acento en theme.json. Se puede llamar
    varias veces (cada app añade su función); la vigilancia se prepara una sola vez (init_app ya la
    activa, así la paleta, los iconos y los diálogos cambian en todas las apps)."""
    from PySide6.QtCore import QFileSystemWatcher, QTimer, QCoreApplication
    if al_cambiar is not None and al_cambiar not in _AVISOS_MODO:
        _AVISOS_MODO.append(al_cambiar)
    app = QCoreApplication.instance()
    if app is None or getattr(app, "_titan_seguir_modo", None):
        return
    estado = {"clave": (is_dark(), str(load_theme().get("accent", "")))}
    vig = QFileSystemWatcher(app)
    carpeta = os.path.dirname(THEME_JSON)

    def vigilar():
        if os.path.isdir(carpeta) and carpeta not in vig.directories():
            vig.addPath(carpeta)
        if os.path.isfile(THEME_JSON) and THEME_JSON not in vig.files():
            vig.addPath(THEME_JSON)   # se reemplaza al guardar: hay que volver a añadirlo

    espera = QTimer(app)
    espera.setSingleShot(True)
    espera.setInterval(250)           # modo.py escribe varios archivos seguidos

    def comprobar():
        vigilar()
        clave = (is_dark(), str(load_theme().get("accent", "")))
        if clave == estado["clave"]:
            return
        estado["clave"] = clave
        refrescar_estilo_dialogos()
        for fn in list(_AVISOS_MODO):
            try:
                fn(clave[0])
            except Exception as e:
                print(f"cambio de modo: {e}", file=sys.stderr)
        reaplicar_estilos()
        refrescar_iconos()
        for w in QApplication.allWidgets():   # repintar con los colores recalculados
            w.update()
    espera.timeout.connect(comprobar)
    vig.directoryChanged.connect(lambda *_: espera.start())
    vig.fileChanged.connect(lambda *_: espera.start())
    vigilar()
    app._titan_seguir_modo = (vig, espera)
