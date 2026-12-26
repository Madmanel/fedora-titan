"""Utilidades compartidas por las aplicaciones de Oliba."""
import json
import os
import sys
import subprocess

import os

from PySide6.QtCore import (QEvent, QLibraryInfo, QLocale, QPointF, QRect, QRectF, QSize, Qt,
                            QTranslator, Signal)
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPalette, QPen
from PySide6.QtWidgets import (QApplication, QFileDialog, QMessageBox, QProxyStyle, QStackedWidget,
                               QStyle, QTabBar, QTabWidget, QToolTip)

import oliba_idioma


class OlibaDialogStyle(QProxyStyle):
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
        name = fallback
        ic = QIcon.fromTheme(fallback)
    return _simbolico_claro(ic, name)


# Papirus-Dark trae los «-symbolic» en gris oscuro (cuenta con que los tiña el escritorio) y sobre
# fondo oscuro casi no se ven. Al teñirlos se pierde el nombre del icono: se apunta aquí para
# poder volver a pedirlo al cambiar de modo.
_TENIDOS = {}


def _simbolico_claro(ic, name):
    if ic.isNull() or not (name or "").endswith("-symbolic") or not is_dark():
        return ic
    out = QIcon()
    for lado in (16, 18, 20, 22, 24, 32, 48, 64):
        pm = ic.pixmap(QSize(lado, lado), 1.0)
        if pm.isNull():
            continue
        p = QPainter(pm)
        p.setCompositionMode(QPainter.CompositionMode_SourceIn)
        p.fillRect(pm.rect(), QColor("#dfdfe3"))
        p.end()
        out.addPixmap(pm)
    if out.isNull():
        return ic
    _TENIDOS[out.cacheKey()] = name
    return out


def oliba_icon_theme(dark=None):
    """Tema de iconos de Oliba (fijo): «Oliba» en modo claro y «Oliba-Dark» en oscuro."""
    if dark is None:
        dark = is_dark()
    return "Oliba-Dark" if dark else "Oliba"


def setup_icon_theme():
    """Pone el tema de iconos de Oliba en la app (no se puede cambiar: escritorio sólido)."""
    paths = list(QIcon.themeSearchPaths())
    # OLIBA_ICONS: carpeta extra de temas (pruebas desde el repositorio)
    extra = [os.environ.get("OLIBA_ICONS", ""), os.path.join(HOME, ".local/share/icons"),
             "/usr/share/icons", "/usr/share/pixmaps"]
    for p in extra:
        if p and p not in paths and os.path.isdir(p):
            paths.insert(0, p) if p == extra[0] else paths.append(p)
    try:
        QIcon.setThemeSearchPaths(paths)
    except Exception:
        pass
    theme = oliba_icon_theme()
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
    """Paleta de Oliba para los diálogos estándar de Qt (mensajes, archivos, entrada…)."""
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


def flechas(color):
    """Flechas de desplegables y campos numéricos (el QSS solo admite imágenes en archivo)."""
    base = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.join(HOME, ".cache"), "oliba", "ui")
    out = {}
    for k, d in (("abajo", "M2.5 4.5 L6 8 L9.5 4.5"), ("arriba", "M2.5 7.5 L6 4 L9.5 7.5")):
        out[k] = os.path.join(base, f"{k}-{color[1:]}.svg")
        if os.path.exists(out[k]):
            continue
        try:
            os.makedirs(base, exist_ok=True)
            tmp = f"{out[k]}.{os.getpid()}"
            with open(tmp, "w", encoding="utf-8") as fh:
                fh.write(f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 12 12">'
                         f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.6" '
                         f'stroke-linecap="round" stroke-linejoin="round"/></svg>')
            os.replace(tmp, out[k])
        except OSError:
            pass
    return out


def qss_controles():
    """Controles comunes a todas las apps: desplegables, campos numéricos, barras de herramientas, de
    estado y de desplazamiento. Es la base: la hoja de cada ventana manda sobre ella."""
    c = _colores_dialogos()
    f = flechas(c["dim"])
    asa, asa2 = (("rgba(255,255,255,0.18)", "rgba(255,255,255,0.32)") if is_dark() else
                 ("rgba(0,0,0,0.18)", "rgba(0,0,0,0.32)"))
    return f"""
QComboBox, QAbstractSpinBox {{
    background: {c['card']}; color: {c['text']}; border: 1px solid {c['line']}; border-radius: 8px;
    padding: 5px 10px; selection-background-color: {c['sel']}; selection-color: {c['text']};
}}
QComboBox:focus, QAbstractSpinBox:focus {{ border: 1px solid {c['accent']}; }}
QComboBox:disabled, QAbstractSpinBox:disabled {{ color: {c['dim']}; }}
QComboBox::drop-down {{
    subcontrol-origin: padding; subcontrol-position: center right; width: 26px;
    border: none; background: transparent;
}}
QComboBox::down-arrow {{ image: url("{f['abajo']}"); width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{
    background: {c['card']}; color: {c['text']}; border: 1px solid {c['line']}; outline: 0;
    selection-background-color: {c['sel']}; selection-color: {c['text']};
}}
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{
    subcontrol-origin: border; width: 22px; border: none; background: transparent;
}}
QAbstractSpinBox::up-button {{ subcontrol-position: top right; margin-top: 2px; }}
QAbstractSpinBox::down-button {{ subcontrol-position: bottom right; margin-bottom: 2px; }}
QAbstractSpinBox::up-arrow {{ image: url("{f['arriba']}"); width: 10px; height: 10px; }}
QAbstractSpinBox::down-arrow {{ image: url("{f['abajo']}"); width: 10px; height: 10px; }}
QScrollBar:vertical {{ width: 10px; background: transparent; margin: 2px; }}
QScrollBar:horizontal {{ height: 10px; background: transparent; margin: 2px; }}
QScrollBar::handle {{ background: {asa}; border-radius: 3px; min-height: 30px; min-width: 30px; }}
QScrollBar::handle:hover {{ background: {asa2}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QToolBar {{
    background: {c['card']}; border: none; border-bottom: 1px solid {c['line']};
    spacing: 3px; padding: 4px 6px;
}}
QToolBar::separator {{ background: {c['line']}; width: 1px; margin: 6px 5px; }}
QToolBar QToolButton {{
    background: transparent; color: {c['text']}; border: none; border-radius: 8px; padding: 5px 6px;
}}
QToolBar QToolButton:hover {{ background: {c['hover']}; }}
QToolBar QToolButton:pressed, QToolBar QToolButton:checked {{ background: {c['sel']}; }}
QToolBar QToolButton:disabled {{ color: {c['dim']}; }}
QToolBar QToolButton::menu-indicator {{ image: none; }}
QToolButton#qt_toolbar_ext_button {{ image: url("{f['abajo']}"); width: 12px; padding: 5px 3px; }}
QStatusBar {{ background: {c['card']}; color: {c['dim']}; border-top: 1px solid {c['line']}; }}
QStatusBar::item {{ border: none; }}
QStatusBar QLabel {{ color: {c['dim']}; padding: 4px 10px; }}
"""


def qss_dialogos():
    """QSS de base de las apps: diálogos estándar de Qt, menús y controles comunes."""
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

    return f"""/* OLIBA_DIALOGOS */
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
""" + qss_controles()


def aplicar_estilo_dialogos(app=None, hoja=None):
    """Aplica paleta, traducción y estilos de Oliba a los diálogos estándar de Qt. hoja: la propia de
    la app, sin la parte común (si no se da, se usa la que ya tiene)."""
    app = app or QApplication.instance()
    if app is None:
        return
    if not getattr(app, "_oliba_estilo_dialogos", False):
        app._oliba_estilo_dialogos = True
        try:
            base = app.style()
            if not isinstance(base, OlibaDialogStyle):
                app.setStyle(OlibaDialogStyle(base))
        except Exception:
            pass
        try:
            directorio = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
            traductores = []
            for nombre in ("qtbase_" + oliba_idioma.actual(), "qt_" + oliba_idioma.actual()):
                ruta = os.path.join(directorio, nombre + ".qm")
                if os.path.isfile(ruta):
                    tr = QTranslator(app)
                    if tr.load(ruta):
                        app.installTranslator(tr)
                        traductores.append(tr)
            app._oliba_traductores = traductores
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
    hoja = (app.styleSheet() or "") if hoja is None else hoja
    if "OLIBA_DIALOGOS" not in hoja:
        app.setStyleSheet((hoja + "\n" + qss_dialogos()).strip())


def poner_hoja(app, hoja):
    """Sustituye la hoja de estilo de la app conservando el estilo de los diálogos de Oliba."""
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
# En Oliba cada aplicación se abre una sola vez. Si ya está abierta, la segunda copia le pasa sus
# argumentos (p. ej. un archivo para abrir) y termina; la primera los atiende y pide al shell que
# traiga su ventana al frente (en Wayland una aplicación no puede darse el foco a sí misma).

def activar_ventana(app_id):
    """Pide al shell de Oliba que active la ventana de app_id."""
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
    nombre = f"oliba-{app_id}-{os.getuid()}-{sesion}"   # una por sesión gráfica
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
    QCoreApplication.instance()._oliba_instancia = server   # que no lo recoja el GC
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
    i = hoja.find("/* OLIBA_DIALOGOS */")
    if i >= 0:
        hoja = hoja[:i].rstrip()
    aplicar_estilo_dialogos(app, hoja)      # una sola vez: cada cambio de hoja repasa todas las piezas


def _icono_de_nuevo(ic):
    """El mismo icono del tema, resuelto otra vez con el tema de iconos actual (o None)."""
    try:
        n = (_TENIDOS.get(ic.cacheKey()) or ic.name()) if ic is not None and not ic.isNull() else ""
    except Exception:
        n = ""
    return _simbolico_claro(QIcon.fromTheme(n), n) if n and QIcon.hasThemeIcon(n) else None


def refrescar_iconos():
    """Tras cambiar de tema de iconos (Oliba ↔ Oliba-Dark), vuelve a pedir cada icono por su nombre."""
    from PySide6.QtWidgets import (QAbstractButton, QListWidget, QTreeWidget,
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
    if app is None or getattr(app, "_oliba_seguir_modo", None):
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
    app._oliba_seguir_modo = (vig, espera)


# ---------------------------------------------------------------- pestañas
# Las pestañas de todas las apps tienen la forma y la altura de las de Chrome: esquinas de
# arriba redondeadas, curva hacia fuera abajo y la activa del mismo color que el contenido.
# Se dibujan aquí (no con QSS, que no sabe hacer esas curvas); las apps solo dan sus colores.
# Las medidas son las de Chromium (chrome/browser/ui/tabs/tab_style.cc y layout_constants.cc).

def mezclar(a, b, t):
    """Color entre a (t=0) y b (t=1)."""
    a, b = QColor(a), QColor(b)
    return QColor(*(round(x + (y - x) * t) for x, y in
                    zip((a.red(), a.green(), a.blue()), (b.red(), b.green(), b.blue()))))


def color_tira(fondo):
    """Fondo de la tira de pestañas: el de la app teñido con el acento."""
    oscuro = QColor(fondo).lightness() < 128
    return mezclar(mezclar(fondo, "#ffffff", 0.07) if oscuro else fondo, accent(),
                   0.16 if oscuro else 0.18)


class BarraPestanas(QTabBar):
    """Tira de pestañas estilo Chrome.

    colores: función que devuelve (fondo del contenido, texto, texto tenue) del modo actual; se
    consulta al pintar, así el cambio de claro a oscuro y de acento es inmediato. Sin ella se usan
    los colores comunes de Oliba.
    Con setTabsClosable(True) llevan «x», miden todas lo mismo y se estrechan al llenarse la tira,
    como en Chrome (no hay flechas de desplazamiento); si no, se ajustan al texto. set_fija(i)
    quita la «x» a una sola. con_nueva=True añade el botón «+» (señal nueva_pestana).
    poner_izquierda(w) y poner_derecha(w) colocan un widget de la app (nombre, buscador…) en los
    extremos de la tira, sobre su mismo fondo."""

    nueva_pestana = Signal()

    ALTO, AIRE = 41, 6                 # tira completa y hueco sobre las pestañas (pestaña: 35)
    RADIO, CURVA = 10, 12              # esquinas de arriba y curva hacia fuera de abajo
    ANCHO, ANCHO_MIN = 232, 20         # pestañas que se cierran
    HUECO = 6                          # entre pestañas (dentro va el separador de 2x16)
    MARGEN = 10                        # a la izquierda de la primera
    BOTON = 28                         # «+»

    def __init__(self, parent=None, colores=None, con_nueva=False):
        super().__init__(parent)
        self._colores = colores
        self._con_nueva = con_nueva
        self._cerrables = self._movibles = False
        self._sobre = None             # (parte, índice) bajo el ratón: "pestana", "x" o "nueva"
        self._pulsada = None           # «x» o «+» pulsados, a la espera de soltar
        self._arrastre = None          # {"i": índice, "x": origen, "dx": desplazamiento}
        self._foco = False
        self._fijas = []               # por índice: True si esa pestaña no lleva «x»
        self._izquierda = self._derecha = None
        self.sin_activa = False        # True: ninguna marcada (secciones de una app)
        super().setDocumentMode(True)
        self.setDrawBase(False)
        self.setExpanding(False)
        self.setMouseTracking(True)
        self.setUsesScrollButtons(False)
        self.tabMoved.connect(lambda a, b: self._fijas.insert(b, self._fijas.pop(a)))

    # -- opciones (las de QTabBar pondrían sus propios botones y dibujo al arrastrar)
    def setTabsClosable(self, si):
        self._cerrables = bool(si)
        self._recolocar()

    def tabsClosable(self):
        return self._cerrables

    def setMovable(self, si):
        self._movibles = bool(si)

    def isMovable(self):
        return self._movibles

    def set_fija(self, i, si=True):
        """Deja la pestaña i sin «x» y con el ancho de su texto (secciones junto a documentos)."""
        self._fijas[i] = bool(si)
        self._recolocar()

    def _se_cierra(self, i):
        return self._cerrables and not (i < len(self._fijas) and self._fijas[i])

    def poner_izquierda(self, w):
        self._izquierda = w
        self._poner_extremo(w)

    def poner_derecha(self, w):
        self._derecha = w
        self._poner_extremo(w)

    def _poner_extremo(self, w):
        w.setParent(self)
        w.installEventFilter(self)     # si cambia de tamaño, se recolocan las pestañas
        w.show()
        self._recolocar()

    def eventFilter(self, w, e):
        if e.type() in (QEvent.LayoutRequest, QEvent.ShowToParent, QEvent.HideToParent):
            self._recolocar()
        return super().eventFilter(w, e)

    def _ancho_extremo(self, w):
        if w is None or w.isHidden():
            return 0
        return max(w.minimumWidth(), min(w.sizeHint().width(), w.maximumWidth())) + 8

    def _margen(self):
        return self.MARGEN + self._ancho_extremo(self._izquierda)

    def _colocar_extremos(self):
        for w, izq in ((self._izquierda, True), (self._derecha, False)):
            if w is None:
                continue
            ancho = self._ancho_extremo(w) - 8
            alto = max(w.minimumHeight(), min(w.sizeHint().height(), w.maximumHeight(), self.ALTO - 4))
            w.setGeometry(8 if izq else self.width() - ancho - 8, (self.ALTO - alto) // 2, ancho, alto)
            w.raise_()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._colocar_extremos()

    def set_sin_activa(self, si):
        self.sin_activa = bool(si)
        self.update()

    def _recolocar(self):
        self.setIconSize(self.iconSize())      # obliga a QTabBar a volver a medir
        self.updateGeometry()
        self._colocar_extremos()
        self.update()

    # -- medidas
    def _ancho_texto(self, i):
        ancho = self.fontMetrics().horizontalAdvance(self.tabText(i).replace("&", "")) + 32
        if not self.tabIcon(i).isNull():
            ancho += 24
        return max(72, ancho)

    def _disponible(self):
        libre = self.width() - self._margen() - self.CURVA - self._ancho_extremo(self._derecha)
        return libre - (self.BOTON + 4 if self._con_nueva else 0)

    def _anchos(self):
        """Ancho de cada pestaña, con su hueco. Primero encogen las que se cierran."""
        n = self.count()
        cierran = [self._se_cierra(i) for i in range(n)]
        anchos = [(self.ANCHO if cierran[i] else self._ancho_texto(i)) + self.HUECO for i in range(n)]
        libre = self._disponible()
        if sum(anchos) > libre and any(cierran):
            resto = libre - sum(a for a, c in zip(anchos, cierran) if not c)
            cada = max(48, resto // sum(cierran))
            anchos = [cada if c else a for a, c in zip(anchos, cierran)]
        total = sum(anchos)
        if total > libre:
            anchos = [max(self.ANCHO_MIN, a * libre // total) for a in anchos]
        return anchos

    def tabSizeHint(self, i):
        return QSize(int(self._anchos()[i]) + (self._margen() if i == 0 else 0), self.ALTO)

    def minimumTabSizeHint(self, i):
        return self.tabSizeHint(i)

    def sizeHint(self):
        ancho = sum((self.ANCHO if self._se_cierra(i) else self._ancho_texto(i)) + self.HUECO
                    for i in range(self.count()))
        ancho += self._margen() + self.CURVA + self._ancho_extremo(self._derecha)
        return QSize(ancho + (self.BOTON + 4 if self._con_nueva else 0), self.ALTO)

    def minimumSizeHint(self):
        return QSize(80, self.ALTO)

    def cuerpo(self, i):
        """Rectángulo visible de la pestaña, sin la curva de abajo."""
        r = QRectF(self.tabRect(i))
        izq = self.HUECO / 2 + (self._margen() if i == 0 else 0)
        r = r.adjusted(izq, 0, -self.HUECO / 2, 0)
        r.setTop(self.AIRE)
        r.setBottom(self.ALTO)
        if self._arrastre and self._arrastre["i"] == i:
            r.translate(self._arrastre["dx"], 0)
        return r

    def _rect_x(self, i):
        """Zona de la «x», o None si no cabe (como en Chrome, la activa la conserva)."""
        c = self.cuerpo(i)
        if not self._se_cierra(i) or (c.width() < 72 and i != self.currentIndex()):
            return None
        lado = 18
        margen = 7 if c.width() >= 72 else max(0, (c.width() - lado) / 2)
        return QRectF(c.right() - lado - margen, self._centro() - lado / 2, lado, lado)

    def _centro(self):
        return self.ALTO / 2           # Chrome centra el contenido en la tira, no en la pestaña

    def rect_nueva(self):
        n = self.count()
        x = self.cuerpo(n - 1).right() + self.CURVA if n else self._margen()
        x = min(x, self.width() - self._ancho_extremo(self._derecha) - self.BOTON - 4)
        return QRectF(x, self._centro() - self.BOTON / 2, self.BOTON, self.BOTON)

    # -- ratón
    def _parte(self, pos):
        pos = QPointF(pos)
        if self._con_nueva and self.rect_nueva().contains(pos):
            return "nueva", -1
        i = self.tabAt(pos.toPoint())
        if i < 0 or not self.cuerpo(i).contains(pos):
            return None
        x = self._rect_x(i)
        return ("x" if x is not None and x.contains(pos) else "pestana"), i

    def _poner_sobre(self, parte):
        if parte != self._sobre:
            self._sobre = parte
            self.update()

    def mousePressEvent(self, e):
        parte = self._parte(e.position())
        if e.button() == Qt.LeftButton and parte and parte[0] in ("x", "nueva"):
            self._pulsada = parte
            return
        if e.button() == Qt.MiddleButton and parte and parte[1] >= 0 and self._se_cierra(parte[1]):
            self._pulsada = ("x", parte[1])
            return
        if parte is None:              # tabRect(0) incluye el margen y el widget de la izquierda
            return
        super().mousePressEvent(e)
        if e.button() == Qt.LeftButton and self._movibles:
            self._arrastre = {"i": parte[1], "x": e.position().x(), "dx": 0, "ya": False}

    def mouseDoubleClickEvent(self, e):
        parte = self._parte(e.position())
        if parte and parte[0] in ("x", "nueva"):      # cerrar varias seguidas no es doble clic
            self.mousePressEvent(e)
        elif parte is None:
            self.tabBarDoubleClicked.emit(-1)
        else:
            super().mouseDoubleClickEvent(e)

    def wheelEvent(self, e):
        e.ignore()                     # QTabBar cambia de pestaña con la rueda; Chrome no

    def mouseMoveEvent(self, e):
        a = self._arrastre
        if a and e.buttons() & Qt.LeftButton:
            dx = e.position().x() - a["x"]
            if not a["ya"] and abs(dx) < QApplication.startDragDistance():
                return
            a["ya"] = True
            self._arrastrar(e.position().x())
            return
        self._poner_sobre(self._parte(e.position()))
        super().mouseMoveEvent(e)

    def _arrastrar(self, x):
        a = self._arrastre
        while True:
            i = a["i"]
            a["dx"] = 0
            fijo = self.cuerpo(i)
            dx = x - a["x"]
            otro = None
            if dx > 0 and i < self.count() - 1 and fijo.right() + dx > self.cuerpo(i + 1).center().x():
                otro = i + 1
            elif dx < 0 and i > 0 and fijo.left() + dx < self.cuerpo(i - 1).center().x():
                otro = i - 1
            if otro is None:
                break
            a["i"] = otro
            self.moveTab(i, otro)
            a["x"] += self.cuerpo(otro).left() - fijo.left()
        primera, ultima = self.cuerpo(0).left(), self.cuerpo(self.count() - 1).right()
        a["dx"] = max(primera - fijo.left(), min(dx, ultima - fijo.right()))
        self.update()

    def mouseReleaseEvent(self, e):
        pulsada, self._pulsada = self._pulsada, None
        self._arrastre = None
        self.update()
        if pulsada:
            parte = self._parte(e.position())
            if parte and pulsada[0] == "nueva" and parte[0] == "nueva":
                self.nueva_pestana.emit()
            elif parte and pulsada[0] == "x" and parte[1] == pulsada[1] and (
                    parte[0] == "x" or e.button() == Qt.MiddleButton):
                self.tabCloseRequested.emit(pulsada[1])
            return
        super().mouseReleaseEvent(e)

    def leaveEvent(self, e):
        self._poner_sobre(None)
        super().leaveEvent(e)

    def event(self, e):
        if e.type() == QEvent.ToolTip:
            parte = self._parte(e.pos())
            texto = ""
            if parte:
                texto = {"x": "Cerrar pestaña", "nueva": "Nueva pestaña"}.get(parte[0]) or (
                    self.tabToolTip(parte[1]) or (self.tabText(parte[1]) if self._cerrables else ""))
            QToolTip.showText(e.globalPos(), texto, self)
            return True
        return super().event(e)

    def focusInEvent(self, e):
        self._foco = e.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason, Qt.ShortcutFocusReason)
        super().focusInEvent(e)

    def focusOutEvent(self, e):
        self._foco = False
        super().focusOutEvent(e)

    def tabInserted(self, i):
        super().tabInserted(i)
        self._fijas.insert(i, False)
        self._sobre = self._arrastre = None

    def tabRemoved(self, i):
        super().tabRemoved(i)
        del self._fijas[i]
        self._sobre = self._arrastre = None
        self._recolocar()              # las demás se ensanchan

    # -- dibujo
    def paleta(self):
        """Colores de la tira según el modo, el acento y el fondo de la app."""
        if self._colores:
            fondo, texto, tenue = (QColor(c) for c in self._colores())
        else:
            c = _colores_dialogos()
            fondo, texto, tenue = QColor(c["bg"]), QColor(c["text"]), QColor(c["dim"])
        oscuro = fondo.lightness() < 128
        tira = color_tira(fondo)
        return {"activa": fondo, "texto": texto, "tenue": mezclar(tenue, texto, 0.35), "tira": tira,
                "sobre": mezclar(tira, fondo if not oscuro else "#ffffff", 0.5 if not oscuro else 0.10),
                "separador": mezclar(tira, texto, 0.25), "circulo": mezclar(fondo, texto, 0.14)}

    @classmethod
    def forma(cls, c):
        """Contorno de la pestaña activa: c es el cuerpo; la curva de abajo sale por los lados."""
        r = min(cls.RADIO, c.width() / 2)
        k = cls.CURVA
        p = QPainterPath(QPointF(c.left() - k, c.bottom()))
        p.arcTo(QRectF(c.left() - 2 * k, c.bottom() - 2 * k, 2 * k, 2 * k), 270, 90)
        p.arcTo(QRectF(c.left(), c.top(), 2 * r, 2 * r), 180, -90)
        p.arcTo(QRectF(c.right() - 2 * r, c.top(), 2 * r, 2 * r), 90, -90)
        p.arcTo(QRectF(c.right(), c.bottom() - 2 * k, 2 * k, 2 * k), 180, 90)
        p.closeSubpath()
        return p

    def paintEvent(self, _e):
        col = self.paleta()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), col["tira"])
        actual = -1 if self.sin_activa else self.currentIndex()
        sobre = self._sobre[1] if self._sobre and not self._arrastre else -1
        n = self.count()
        p.setPen(Qt.NoPen)
        # Separadores: no se ven junto a la activa ni junto a la que tiene el ratón encima
        p.setBrush(col["separador"])
        for i in range(n):
            juntas = (i, i + 1)
            if actual in juntas or (sobre >= 0 and sobre in juntas) or (i == n - 1 and not self._con_nueva):
                continue
            x = self.tabRect(i).right() + 1
            p.drawRoundedRect(QRectF(x - 1, self._centro() - 8, 2, 16), 1, 1)
        for i in range(n):
            if i != actual:
                if i == sobre and self.isTabEnabled(i):
                    p.setPen(Qt.NoPen)
                    p.setBrush(col["sobre"])
                    p.drawRoundedRect(self.cuerpo(i).adjusted(0, 0, 0, -self.AIRE), self.RADIO, self.RADIO)
                self._pintar_contenido(p, i, col, False)
        if 0 <= actual < n:            # la última, por encima de las vecinas
            c = self.cuerpo(actual)
            p.setPen(Qt.NoPen)
            p.setBrush(col["activa"])
            p.drawPath(self.forma(c))
            if self._foco and self.hasFocus():
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(accent(), 2))
                p.drawRoundedRect(c.adjusted(4, 4, -4, -5), self.RADIO - 3, self.RADIO - 3)
            self._pintar_contenido(p, actual, col, True)
        if self._con_nueva:
            r = self.rect_nueva()
            if self._sobre and self._sobre[0] == "nueva":
                p.setPen(Qt.NoPen)
                p.setBrush(col["sobre"])
                p.drawEllipse(r)
            p.setPen(QPen(col["tenue"], 1.6, Qt.SolidLine, Qt.RoundCap))
            m = r.center()
            p.drawLine(QPointF(m.x() - 5, m.y()), QPointF(m.x() + 5, m.y()))
            p.drawLine(QPointF(m.x(), m.y() - 5), QPointF(m.x(), m.y() + 5))
        p.end()

    def _pintar_contenido(self, p, i, col, activa):
        c = self.cuerpo(i)
        y = self._centro()
        x = self._rect_x(i)
        zona = c.adjusted(12, 0, -12, 0)
        if x is not None:
            zona.setRight(x.left() - 4)
            encima = self._sobre == ("x", i)
            if encima:
                p.setPen(Qt.NoPen)
                p.setBrush(col["circulo"])
                p.drawEllipse(x)
            p.setPen(QPen(col["texto"] if encima or activa else col["tenue"], 1.4,
                          Qt.SolidLine, Qt.RoundCap))
            m, d = x.center(), 3.6
            p.drawLine(QPointF(m.x() - d, m.y() - d), QPointF(m.x() + d, m.y() + d))
            p.drawLine(QPointF(m.x() - d, m.y() + d), QPointF(m.x() + d, m.y() - d))
        if zona.width() < 8:
            return
        icono = self.tabIcon(i)
        if not icono.isNull():
            icono.paint(p, QRect(int(zona.left()), round(y - 8), 16, 16))
            zona.setLeft(zona.left() + 24)
        color = QColor(col["texto"] if activa else col["tenue"])
        if not self.isTabEnabled(i):
            color.setAlphaF(0.45)
        p.setPen(color)
        p.setFont(self.font())
        texto = self.fontMetrics().elidedText(self.tabText(i).replace("&", ""), Qt.ElideRight,
                                              int(zona.width()) + 1)
        zona = QRectF(zona.left(), y - 12, zona.width() + 1, 24)
        lado = Qt.AlignLeft if self._se_cierra(i) else Qt.AlignHCenter
        p.drawText(zona, lado | Qt.AlignVCenter | Qt.TextSingleLine, texto)


class Pestanas(QTabWidget):
    """QTabWidget con la tira de pestañas estilo Chrome. Debe ir de lado a lado de la ventana
    (sin márgenes) y su contenido llevar el mismo fondo que devuelve colores(). margen: (izquierda,
    arriba, derecha, abajo) de las páginas, para que la tira llegue a los bordes y ellas no."""

    def __init__(self, parent=None, colores=None, con_nueva=False, barra=None, margen=None):
        super().__init__(parent)
        if margen:
            self.findChild(QStackedWidget).setContentsMargins(*margen)
        self.setTabBar(barra or BarraPestanas(self, colores, con_nueva))
        self.setDocumentMode(True)
        self.tabBar().setDrawBase(False)       # setDocumentMode vuelve a activar esa línea

    def setTabsClosable(self, si):
        barra = self.tabBar()
        if bool(si) != barra.tabsClosable():
            barra.setTabsClosable(si)
            (barra.tabCloseRequested.connect if si else barra.tabCloseRequested.disconnect)(
                self.tabCloseRequested)

    def tabsClosable(self):
        return self.tabBar().tabsClosable()

    def setMovable(self, si):
        self.tabBar().setMovable(si)

    def isMovable(self):
        return self.tabBar().isMovable()
