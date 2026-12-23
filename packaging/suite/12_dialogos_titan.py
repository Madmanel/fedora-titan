#!/usr/bin/python3
import os, re, glob
ROOT = "/tmp/opencode/titan-suite-stage/usr/share/titan/suite/Sistema"
APPS = os.path.join(ROOT, "Apps")
p = os.path.join(ROOT, "Python/comun/tema_suite.py")
s = open(p, encoding="utf-8").read()
if "def aplicar_estilo_dialogos" not in s:
    bloque = '''

# --------------------------------------------------------------------------- diálogos estándar de Qt
_TITAN_ESTILO_DLG = None


def _colores_dialogos():
    c = _titan_colores()
    return {
        "bg": c["bg"], "card": c["card"], "line": c["line"], "text": c["text"],
        "dim": c["dim"], "hover": c["hover"], "sel": c["sel"], "err": c["err"],
        "accent": c["accent"], "accent_hover": c["accent2"],
        "on_accent": c["onaccent"],
    }


def qss_dialogos() -> str:
    """Estilo acotado a los diálogos estándar de Qt (mensajes, archivos, entrada, color)."""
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


def _clase_estilo_dialogos():
    global _TITAN_ESTILO_DLG
    if _TITAN_ESTILO_DLG is None:
        from PySide6.QtWidgets import QProxyStyle, QStyle

        class _TitanDialogStyle(QProxyStyle):
            def styleHint(self, hint, option=None, widget=None, data=None):
                if hint == QStyle.StyleHint.SH_DialogButtonBox_ButtonsHaveIcons:
                    return 0
                if option is None:
                    return super().styleHint(hint)
                return super().styleHint(hint, option, widget, data)

        _TITAN_ESTILO_DLG = _TitanDialogStyle
    return _TITAN_ESTILO_DLG


def aplicar_estilo_dialogos(app=None):
    """Paleta, traducción al español y QSS de Titan para los diálogos estándar de Qt."""
    if app is None:
        try:
            from PySide6.QtWidgets import QApplication
            app = QApplication.instance()
        except Exception:
            return
    if app is None:
        return
    try:
        cls = _clase_estilo_dialogos()
        base = app.style()
        if not isinstance(base, cls):
            app.setStyle(cls(base))
    except Exception:
        pass
    if not getattr(app, "_titan_traductores", None):
        try:
            from PySide6.QtCore import QLibraryInfo, QTranslator
            directorio = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
            trs = []
            for nombre in ("qtbase_es", "qt_es"):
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
        from PySide6.QtGui import QColor, QPalette
        c = _colores_dialogos()
        pal = app.palette()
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
        app.setStyleSheet((hoja + "\\n" + qss_dialogos()).strip())


def poner_hoja(app, hoja):
    """Hoja de estilo de la app + estilos de los diálogos de Titan (no se pierden al cambiar de tema)."""
    if app is None:
        return
    aplicar_estilo_dialogos(app)
    app.setStyleSheet((hoja or "") + "\\n" + qss_dialogos())
'''
    s = s.rstrip() + bloque + "\n"
    open(p, "w", encoding="utf-8").write(s)

# apps SuiteKey
for f in glob.glob(os.path.join(APPS, "*", "app", "main.py")) + [os.path.join(APPS, "ConnorAi", "connorai.py"),
                                                                 os.path.join(APPS, "Python", "app", "pythonkey", "app.py")]:
    if not os.path.isfile(f):
        continue
    s = open(f, encoding="utf-8").read()
    o = s

    # imports para ConnorAi / PythonKey
    if "import tema_suite" not in s:
        if f.endswith("ConnorAi/connorai.py"):
            s = s.replace("AQUI = Path(__file__).resolve().parent\n", '''AQUI = Path(__file__).resolve().parent
try:
    import tema_suite
except Exception:
    sys.path.insert(0, str(AQUI.parents[1] / "Python" / "comun"))
    import tema_suite
''', 1)
        elif f.endswith("pythonkey/app.py"):
            s = s.replace("from .themes import ETIQUETAS, THEMES, tema_para\n", '''from .themes import ETIQUETAS, THEMES, tema_para


def _comun_titan():
    p = os.path.abspath(__file__)
    for _ in range(5):
        p = os.path.dirname(p)
    return os.path.join(p, "Python", "comun")


try:
    import tema_suite
except Exception:
    sys.path.insert(0, _comun_titan())
    import tema_suite
''', 1)

    # insertar aplicación tras QApplication(...)
    def ins_qapp(m):
        indent, var = m.group(1), m.group(2)
        call = None
        if call:
            return m.group(0) + f"\n{indent}{call}\n{indent}try:\n{indent}    tema_suite.aplicar_estilo_dialogos({var})\n{indent}except Exception:\n{indent}    pass"
        return m.group(0) + f"\n{indent}try:\n{indent}    tema_suite.aplicar_estilo_dialogos({var})\n{indent}except Exception:\n{indent}    pass"
    s = re.sub(r'^(\s*)([A-Za-z_]\w*)\s*=\s*QApplication\([^\n]*\)$', ins_qapp, s, count=1, flags=re.M)

    # tras setStyle("Fusion") volver a aplicar (idempotente) para envolver el estilo final
    def ins_style(m):
        indent, var = m.group(1), m.group(2)
        return m.group(0) + f"\n{indent}try:\n{indent}    tema_suite.aplicar_estilo_dialogos({var})\n{indent}except Exception:\n{indent}    pass"
    s = re.sub(r'^(\s*)([A-Za-z_]\w*)\.setStyle\(["\']Fusion["\']\)$', ins_style, s, flags=re.M)

    # hojas de estilo de app -> poner_hoja
    def repl_hoja(m):
        indent, var, expr = m.group(1), m.group(2), m.group(3)
        if var in ("app", "application", "qapp", "self.app", "self.qapp"):
            return f"{indent}tema_suite.poner_hoja({var}, {expr})"
        return m.group(0)
    s = re.sub(r'^(\s*)((?:self\.)?(?:app|application|qapp))\.setStyleSheet\((.*)\)\s*$', repl_hoja, s, flags=re.M)

    if s != o:
        open(f, "w", encoding="utf-8").write(s)
        print("parcheado", os.path.relpath(f, APPS))
print("dialogos suite ok")
