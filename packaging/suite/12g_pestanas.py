#!/usr/bin/python3
"""Pestañas estilo Chrome del escritorio (oliba_common) en Radio, Música, Podcast, Torrent y Python."""
import os
import re
import shutil
from rutas import SISTEMA

shutil.copy2(os.path.join(os.path.dirname(os.path.abspath(__file__)), "pestanas_suite.py"),
             os.path.join(SISTEMA, "Python/comun"))
FALLOS = []


def cambiar(rel, pares):
    """pares: (expresión regular, texto nuevo[, veces])."""
    p = os.path.join(SISTEMA, rel)
    s = open(p, encoding="utf-8").read()
    for par in pares:
        viejo, nuevo, veces = par if len(par) == 3 else (*par, 1)
        s, n = re.subn(viejo, lambda _m, nuevo=nuevo: nuevo, s, flags=re.S | re.M)
        if n != veces:
            FALLOS.append(f"{rel}: {viejo[:70]!r} aparece {n} veces y se esperaban {veces}; revisar")
    open(p, "w", encoding="utf-8").write(s)


for app in ("Radio", "Music", "Podcast"):
    cambiar(f"Apps/{app}/app/main.py", [
        (r"^class Pestana\(QPushButton\):.*?(?=^class Destacada\()", ""),
        # La tira entera es el componente: pestañas a la izquierda y buscador a la derecha
        (r'        self\.barra_superior = BarraSuperior\(.*?(?=        self\.buscador = QLineEdit\()',
         '        self.barra_superior = BarraSecciones([(c, t) for c, t, _i in SECCIONES],\n'
         '                                             lambda: (colores["fondo"], colores["texto"], colores["suave"]))\n'
         '        self.barra_superior.setObjectName("barraSuperior")\n'
         '        self.barra_superior.elegida.connect(self.ir)\n'
         '        self.secciones = {c: (self.barra_superior.secciones[c], i) for c, _t, i in SECCIONES}\n'),
        (r"        fila\.addWidget\(self\.buscador\)\n(?=\n    def (construir_paginas|_texto_buscador_cambiado))",
         "        self.barra_superior.poner_derecha(self.buscador)\n"),
        (r"^ +self\.grupo_pestanas\.setExclusive\((True|False)\)\n", "", 2),
        (r"^SECCIONES = ", "from pestanas_suite import BarraSecciones  # noqa: E402\n\nSECCIONES = "),
    ])

cambiar("Apps/Torrent/app/main.py", [
    (r"^class Pestana\(QFrame\):.*?(?=^class FilaResultado\()", ""),
    (r'        self\.barra_tabs = QFrame\(objectName="barraTabs"\)\n.*?        vel = QHBoxLayout\(\)\n',
     '        secciones = (("buscar", "Buscar", "Ctrl+1"), ("descargas", "Descargas", "Ctrl+2"),\n'
     '                     ("archivos", "Archivos", "Ctrl+3"), ("ajustes", "Ajustes", "Ctrl+4"))\n'
     '        self.barra_tabs = BarraSecciones([(c, t) for c, t, _a in secciones],\n'
     '                                         lambda: (COL["bg"], COL["text"], COL["sub"]))\n'
     '        self.barra_tabs.elegida.connect(self.ir)\n'
     '        self.nav = self.barra_tabs.secciones\n'
     '        for clave, texto, atajo in secciones:\n'
     '            self.nav[clave].setProperty("icono", clave)\n'
     '            self.nav[clave].setToolTip(f"{texto} ({atajo})")\n'
     '        derecha = QWidget(objectName="velocidad")\n'
     '        vel = QHBoxLayout(derecha)\n        vel.setContentsMargins(0, 0, 4, 0)\n'),
    (r"        bt\.addLayout\(vel\)\n", "        self.barra_tabs.poner_derecha(derecha)\n"),
    (r"^    QFrame#barraTabs \{\{.*?\}\}\n", "    QWidget#velocidad {{ background: transparent; }}\n"),
    (r"^    QFrame#pestana \{\{.*?(?=^    #velValor)", ""),
    (r'COL\["accent"\] if activo else COL\["sub"\], 15\)', 'COL["accent"] if activo else COL["sub"], 16)'),
    (r"^import tema_suite\b.*?$", "import tema_suite\nfrom pestanas_suite import BarraSecciones"),
])

cambiar("Apps/Python/app/pythonkey/app.py", [
    (r"        self\.tabs = QTabWidget\(documentMode=True, movable=True\)\n        self\.tabs\.tabBar\(\)\.setDrawBase\(False\)\n",
     '        self.tabs = Pestanas(colores=lambda: (self.theme["bg"], self.theme["fg"], self.theme["muted"]),\n'
     '                             con_nueva=True)\n'
     '        self.tabs.setTabsClosable(True)\n        self.tabs.setMovable(True)\n'
     '        self.tabs.tabCloseRequested.connect(lambda i: self.close_tab(self.tabs.widget(i)))\n'
     '        self.tabs.tabBar().nueva_pestana.connect(lambda: self.new_tab())\n'),
    (r'        self\.close_icon = icon\("close", th\["muted"\]\)\n        for ed in self\.editors\(\):\n'
     r'            self\._style_close_button\(ed\.close_button\)\n', "        self.tabs.tabBar().update()\n"),
    (r"    def _style_close_button\(self, button\):.*?(?=    def _cycle_tab)", ""),
    (r'        ed\.close_button = QToolButton\(.*?        ed\.close_button\.clicked\.connect\([^\n]*\n', ""),
    (r"        self\.tabs\.tabBar\(\)\.setTabButton\([^\n]*\n", ""),
    (r", QTabWidget,", ","),
    (r"^from PySide6\.QtCore import", "from oliba_common import Pestanas\nfrom PySide6.QtCore import"),
])
cambiar("Apps/Python/app/pythonkey/style.py", [
    (r"    QTabWidget::pane \{\{ border: none; \}\}\n    QTabBar \{\{.*?(?=\n    QSplitter::handle)",
     "    QTabWidget::pane {{ border: none; }}\n"),
])
if FALLOS:
    raise SystemExit("\n".join(FALLOS))
print("pestañas ok")
