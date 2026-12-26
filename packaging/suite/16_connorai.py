#!/usr/bin/python3
"""RPM de ConnorAi adaptado al escritorio: sigue el claro/oscuro y el acento, y se abre una sola vez.

Trabaja sobre una copia: Proyectos/ConnorAi no se modifica."""
import os
import re
import shutil
import subprocess
import sys
from rutas import LOCALES, REPO, TRABAJO

ORIGEN = os.path.join(os.path.dirname(REPO), "ConnorAi")
COPIA = os.path.join(TRABAJO, "connorai")
PUBLICACION = "20"
if not os.path.isdir(ORIGEN):
    raise SystemExit(f"No está {ORIGEN}")
shutil.rmtree(COPIA, ignore_errors=True)
os.makedirs(COPIA)
for n in ("connorai.py", "LEEME.md", "suite.json", "nucleo", "recursos", "packaging"):
    o, d = os.path.join(ORIGEN, n), os.path.join(COPIA, n)
    shutil.copytree(o, d, ignore=shutil.ignore_patterns("__pycache__")) if os.path.isdir(o) else shutil.copy2(o, d)
shutil.copy2(os.path.join(os.path.dirname(os.path.abspath(__file__)), "sesion.py"), os.path.join(COPIA, "nucleo"))
shutil.copy2(os.path.join(os.path.dirname(os.path.abspath(__file__)), "estilo_comun.py"), os.path.join(COPIA, "nucleo"))
shutil.copy2(os.path.join(os.path.dirname(os.path.abspath(__file__)), "pestanas_suite.py"), os.path.join(COPIA, "nucleo"))
shutil.copytree(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui"), os.path.join(COPIA, "nucleo/ui"), dirs_exist_ok=True)


def cambiar(rel, pares):
    p = os.path.join(COPIA, rel)
    s = open(p, encoding="utf-8").read()
    for a, b, n in pares:
        if s.count(a) != n:
            raise SystemExit(f"{rel}: {a[:70]!r} aparece {s.count(a)} veces y se esperaban {n}; revisar este paso")
        s = s.replace(a, b)
    open(p, "w", encoding="utf-8").write(s)


# Sin repetir el logo ni la versión dentro de la ventana: ya están en la barra de título y en el menú
cambiar("connorai.py", [
    ('''        logo = QLabel()
        pm = pixmap_ancho(RECURSOS / "logo.png", 260)
        if not pm.isNull():
            logo.setPixmap(pm)
            logo.setAlignment(Qt.AlignCenter)
            lay.addWidget(logo)
            lay.addSpacing(18)
''', "", 1),
    ('''        logo = QLabel()
        pm_logo = pixmap_ancho(RECURSOS / "logo.png", 260, self)
        if pm_logo.isNull():
            logo.setText(NOMBRE)
            logo.setObjectName("marca")
        else:
            logo.setPixmap(pm_logo)
        logo.setAlignment(Qt.AlignCenter)
        vi.addWidget(logo, 0, Qt.AlignHCenter)
        vi.addSpacing(18)
''', "", 1),
    ('self._tarjeta("Perfil y versión",', 'self._tarjeta("Copia de seguridad",', 1),
    ('f"ConnorAi {VERSION} · Copia de seguridad de proveedores, ajustes y conversaciones.")',
     '"Guarda en un archivo tus proveedores, ajustes y conversaciones, o recupéralos.")', 1),
])

# La barra de título la pone el escritorio, que ahora se llama Oliba
cambiar("connorai.py", [
    ("En el escritorio Titan la ventana", "En el escritorio Oliba la ventana", 1),
    ('return "titan" in os.environ.get("XDG_CURRENT_DESKTOP"', 'return "oliba" in os.environ.get("XDG_CURRENT_DESKTOP"', 1),
])

cambiar("connorai.py", [
    ('# Claves retiradas → tema actual más parecido', '''
def _colores_escritorio() -> dict:
    """«Como sistema» en el escritorio Oliba: los mismos colores y acento que las demás apps."""
    import json as _json
    try:
        with open(os.path.expanduser("~/.config/qt-shell/theme.json"), encoding="utf-8") as f:
            d = _json.load(f)
    except (OSError, ValueError):
        d = {}
    a = str(d.get("accent") or "#007aff")
    if d.get("mode") == "dark":
        return _tema("#171922", "#222633", "#222633", "#343a4a", "#f2f5fb", "#9aa5b8", a, a, "#ffffff", "#2c303d",
                     "#2c3a52", "#111318", "#e6e8ef", "#30d158", "#ff9f0a", "#ff453a", "#7e8aa0", "#1b1e28")
    return _tema("#f3f5fa", "#f0f3f8", "#ffffff", "#dce2ec", "#1d1d1f", "#6d7582", a, a, "#ffffff", "#eef3fb",
                 "#d8e7ff", "#ffffff", "#1d1d1f", "#2e7d32", "#b25000", "#c62828", "#858899", "#ffffff")


def _tema_inicial(ajustes: dict, tema) -> str:
    """En Oliba, el del escritorio: solo claro u oscuro y el acento."""
    if MARCO_SISTEMA:
        return "sistema"
    return tema if tema in TEMAS else "grafito"


# Claves retiradas → tema actual más parecido''', 1),
    ('self.tema = tema_guardado if tema_guardado in TEMAS else "grafito"',
     'self.tema = _tema_inicial(self.settings, tema_guardado)', 1),
    ('self.tema = tema if tema in TEMAS else "grafito"', 'self.tema = _tema_inicial(self.settings, tema)', 1),
    # Medidas del escritorio y sin las esquinas redondeadas de su marco propio
    ("    QMenu::separator {{ height: 1px; background: {c['line']}; margin: 4px 8px; }}\n    \"\"\"\n",
     "    QMenu::separator {{ height: 1px; background: {c['line']}; margin: 4px 8px; }}\n    \"\"\" + _hoja_escritorio(c)\n", 1),
    ("def hoja_estilo(c: dict,", '''def _hoja_escritorio(c: dict) -> str:
    if not MARCO_SISTEMA:
        return ""
    import estilo_comun
    suave = _mezcla(c["card"], c["accent"], 0.16).name()
    elegido = _mezcla(c["accent"], "#ffffff" if QColor(c["bg"]).lightness() < 128 else "#000000", 0.5).name()
    return estilo_comun.qss(c) + f"""
    #principal {{ border: none; border-radius: 0; }}
    #lateral, #ajustesnav {{ border-bottom-left-radius: 0; }}
    #tarjeta {{ border-radius: 12px; }}
    #ajustesnavlista::item:selected {{ background: {suave}; color: {elegido}; }}
    """


def hoja_estilo(c: dict,''', 1),
    ('        self._pintar_previo_tema()\n        cv.addWidget(self.previo_tema)\n',
     '        self._pintar_previo_tema()\n        cv.addWidget(self.previo_tema)\n'
     '        f.setVisible(not MARCO_SISTEMA)\n', 1),
    ('    def toggle_theme(self) -> None:\n', '    def toggle_theme(self) -> None:\n        if MARCO_SISTEMA:\n'
     '            return\n', 1),
    ('"Colores de toda la aplicación. El tema se aplica al momento."',
     '"Tamaño y aspecto del texto." if MARCO_SISTEMA else\n'
     '                         "Colores de toda la aplicación. El tema se aplica al momento."', 1),
    ('        if c is None:\n            esquema', '        if c is None:\n            if MARCO_SISTEMA:\n'
     '                return _colores_escritorio()\n            esquema', 1),
    ('    app = QApplication(sys.argv)\n    app.setApplicationName(NOMBRE)\n',
     '    app = QApplication(sys.argv)\n    if MARCO_SISTEMA:\n        import sesion\n'
     '        if not sesion.unica(APP_ID, sys.argv[1:]):\n            return\n    app.setApplicationName(NOMBRE)\n', 1),
    ('    w.inp.setFocus()\n    sys.exit(app.exec())',
     '    w.inp.setFocus()\n    if MARCO_SISTEMA:\n        sesion.lista(w)\n'
     '        sesion.seguir_tema(w.colores, lambda: w.tema == "sistema" and w.aplicar_tema())\n'
     '    sys.exit(app.exec())', 1),
])
# Pestañas estilo Chrome del escritorio: primero las secciones fijas, luego las conversaciones y «+»
p = os.path.join(COPIA, "connorai.py")
s = open(p, encoding="utf-8").read()
for viejo, nuevo, *veces in (
    (r"^class TooltipPestana\(QWidget\):.*?(?=^class FilaConversacion\()", ""),
    (r"^class PestanaTerminal\(QFrame\):.*?(?=^class _SesionTerminal)", ""),
    (r'        self\.barra_tabs = QFrame\(\)\n.*?(?=        vroot\.addWidget\(self\.barra_tabs\))',
     '''        self.barra_tabs = BarraFichas(self.colores())
        self.barra_tabs.nueva_pestana.connect(self._nueva_conversacion_tab)
        fijas = {}
        for tipo, texto in (("historial", "Historial"), ("proveedores", "Proveedores"),
                            ("terminal", "CMD" if os.name == "nt" else "Terminal"), ("ajustes", "Ajustes")):
            fijas[tipo] = Pestana(self.barra_tabs, texto, "fija")
            fijas[tipo].clic.connect(lambda t=tipo: self._ir_a_fija(t))
        self.pestana_hist, self.pestana_prov = fijas["historial"], fijas["proveedores"]
        self.pestana_term, self.pestana_aj = fijas["terminal"], fijas["ajustes"]
'''),
    (r"    def _ajustar_ancho_pestanas\(self\) -> None:\n.*?(?=    def )",
     '''    def _ajustar_ancho_pestanas(self) -> None:
        """La tira se ajusta sola: como en Chrome, las pestañas encogen hasta caber."""

'''),
    (r'        if hasattr\(self, "b_nueva_tab"\):\n[^\n]*\n        if hasattr\(self, "pestanas_scroll"\):\n[^\n]*\n', ""),
    (r'Pestana\(titulo or "Nuevo chat", "chat", cerrable=True\)',
     'Pestana(self.barra_tabs, titulo or "Nuevo chat", "chat", cerrable=True)'),
    (r"        self\.pestanas_chat_lay\.addWidget\(p\)\n", ""),
    (r"        if p is not None:\n            QTimer\.singleShot\(0, lambda p=p: self\.pestanas_scroll[^\n]*\n", ""),
    (r"        self\.pestanas_chat_lay\.removeWidget\(p\)\n        p\.setParent\(None\)\n        p\.deleteLater\(\)\n",
     "        p.quitar()\n"),
    # Terminales
    (r"        v\.setContentsMargins\(12, 12, 12, 10\)\n        v\.setSpacing\(8\)\n        cab = QHBoxLayout\(\)\n"
     r".*?(?=        self\.b_limpiar = QPushButton\(\"Limpiar\"\))",
     '''        v.setContentsMargins(0, 8, 0, 0)   # la pestaña «Terminal» se une a la página
        v.setSpacing(0)
        self.barra = BarraFichas(self.app.colores())
        self.barra.nueva_pestana.connect(self._nueva_terminal)
'''),
    (r"        cab\.addWidget\(self\.b_limpiar, 0, Qt\.AlignVCenter\)\n        v\.addLayout\(cab\)\n",
     "        self.barra.poner_derecha(self.b_limpiar)\n        v.addWidget(self.barra)\n"),
    (r"        v\.addWidget\(self\.caja, 1\)\n        self\.b_nueva\.setEnabled\(False\)\n",
     "        marco = QVBoxLayout()\n        marco.setContentsMargins(12, 12, 12, 10)\n"
     "        marco.addWidget(self.caja, 1)\n        v.addLayout(marco, 1)\n"),
    (r"^        self\.b_nueva\.setEnabled\(True\)\n", ""),
    (r"    def resizeEvent\(self, e\) -> None:  # noqa: N802\n        super\(\)\.resizeEvent\(e\)\n"
     r"        self\._ajustar_ancho_tabs\(\)\n\n    def _ajustar_ancho_tabs\(self\) -> None:.*?(?=    # ---------- vista web)", ""),
    (r"^ +self\._ajustar_ancho_tabs\(\)\n", "", 3),
    (r"PestanaTerminal\(titulo\)", 'Pestana(self.barra, titulo, "terminal", cerrable=True)'),
    (r"        self\.tabs_lay\.addWidget\(tab\)\n", ""),
    (r"            self\.tabs_lay\.removeWidget\(tab\)\n            tab\.setParent\(None\)\n            tab\.deleteLater\(\)\n",
     "            tab.quitar()\n"),
    (r'^sys\.path\.insert\(0, str\(AQUI / "nucleo"\)\)\n',
     'sys.path.insert(0, str(AQUI / "nucleo"))\nfrom pestanas_suite import BarraFichas, Ficha as Pestana  # noqa: E402\n'),
    (r"dict\[str, PestanaTerminal\]", "dict[str, Pestana]"),
    (r"    def repintar\(self\) -> None:\n        if self\._vista is None:\n",
     "    def repintar(self) -> None:\n        self.barra.poner_colores(self.app.colores())\n        if self._vista is None:\n"),
    (r"^    QFrame#pestana \{\{.*?(?=^    QLineEdit#pestanaEdit)", ""),
    (r"^    QPushButton#pestanaCerrar \{\{.*?(?=^    #marca)", ""),
    (r"^    QFrame#pestanaTerm \{\{.*?^    QPushButton#pestanaTermCerrar:hover[^\n]*\n", ""),
    (r"^    #barraTabs \{\{[^\n]*\n    #sepTabs[^\n]*\n", ""),
    # El «+» de la lista de proveedores quedaba tapado por el relleno del botón
    (r"        self\.b_nuevo\.setFixedSize\(28, 24\)\n",
     '        self.b_nuevo.setFixedSize(28, 28)\n        self.b_nuevo.setStyleSheet("padding: 0;")\n'),
    ("Pulsa el botón ＋ de las pestañas para abrir", "Pulsa ＋ en las pestañas para abrir"),
):
    s, n = re.subn(viejo, lambda _m, nuevo=nuevo: nuevo, s, flags=re.S | re.M)
    if n != (veces[0] if veces else 1):
        raise SystemExit(f"connorai.py: {viejo[:70]!r} aparece {n} veces; revisar")
open(p, "w", encoding="utf-8").write(s)

import connorai_sobria  # noqa: E402
connorai_sobria.aplicar(COPIA)
import connorai_sesiones  # noqa: E402
connorai_sesiones.aplicar(COPIA)
import connorai_cuentas  # noqa: E402
connorai_cuentas.aplicar(COPIA)
import connorai_proyectos  # noqa: E402
connorai_proyectos.aplicar(COPIA)
import connorai_limites  # noqa: E402
connorai_limites.aplicar(COPIA)
import connorai_inicio  # noqa: E402
connorai_inicio.aplicar(COPIA)
import connorai_archivos  # noqa: E402
connorai_archivos.aplicar(COPIA)
import connorai_corrector  # noqa: E402
connorai_corrector.aplicar(COPIA)

AQUI = os.path.dirname(os.path.abspath(__file__))
for png, lado in (("icono-512.png", 512), ("icono.png", 256), ("icono-64.png", 64)):
    subprocess.run([sys.executable, os.path.join(AQUI, "iconos/png.py"), os.path.join(AQUI, "iconos/connorai.svg"),
                    os.path.join(COPIA, "recursos", png), str(lado)], check=True)
cambiar("packaging/rpm/connorai.spec", [("Requires:       xdg-utils\n", "Requires:       xdg-utils\nRequires:       oliba-desktop >= 1.3-27\n", 1),
                                         ("Release:        1%{?dist}", f"Release:        {PUBLICACION}%{{?dist}}", 1)])
# Siempre el Qt de Fedora: con -s, Python no mira lo instalado con pip en ~/.local. No afecta a lo que lanza ConnorAi
cambiar("packaging/rpm/connorai-lanzador.sh", [('"$p" -c "import PySide6"', '"$p" -s -c "import PySide6"', 1),
                                               ('"$PY" "$APP/connorai.py"', '"$PY" -s "$APP/connorai.py"', 2)])
for f in os.listdir(LOCALES):
    if f.startswith("connorai-") and f.endswith(".rpm"):
        os.remove(os.path.join(LOCALES, f))
subprocess.run(["bash", os.path.join(COPIA, "packaging/rpm/crear-rpm.sh"), LOCALES], check=True)
