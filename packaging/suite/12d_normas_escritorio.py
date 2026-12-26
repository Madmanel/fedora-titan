#!/usr/bin/python3
"""Normas del escritorio: solo claro u oscuro y el color de acento (sin selector de temas en las apps)
e iconos con el estilo de Oliba (iconos/generar.py)."""
import os
import re
import shutil
from rutas import SISTEMA

AQUI = os.path.dirname(os.path.abspath(__file__))
APPS = os.path.join(SISTEMA, "Apps")


def cambiar(p, pares):
    p = os.path.join(SISTEMA, p)
    s = open(p, encoding="utf-8").read()
    for patron, nuevo in pares:
        s, n = re.subn(patron, lambda _m, t=nuevo: t, s, flags=re.S)
        if n != 1:
            raise SystemExit(f"{p}: {patron[:70]!r} aparece {n} veces y se esperaba 1; revisar este paso")
    open(p, "w", encoding="utf-8").write(s)


# Cualquier tema guardado de antes (Arena, Medianoche…) pasa a ser el del escritorio
cambiar("Python/comun/tema_suite.py", [
    (r'    k = str\(clave or ""\)\.strip\(\)\.lower\(\) or "suite"\n    k = ALIAS_APP\.get\(k, k\)\n'
     r'    if k in \("suite".*?return _con_apariencia\(_copiar\(p, nombre\)\)\n', "    return _oliba_colores()\n"),
    (r'    filas = \[\("suite", "auto", "Según el escritorio"\).*?\("sistema", "auto", "Según el sistema"\)\]\n',
     '    filas = [("suite", "auto", "Según el escritorio")]\n')])
for app in ("Music", "Radio", "Podcast"):
    cambiar(f"Apps/{app}/app/main.py", [
        (r'        fila, self\.botones_tema = self\.fila_chips\(.*?tarjeta_ajustes\("Tema", fila\)\)\n',
         "        self.botones_tema = {}\n")])
cambiar("Apps/Git/app/main.py", [(r"        # Apariencia\n        tarjeta = marco_tarjeta\(\).*?(?=        # Acerca de\n)", "")])
cambiar("Apps/Python/app/pythonkey/settings_dialog.py", [
    (r'        self\.theme = QComboBox\(\)\n.*?form\.addRow\("Tema", self\.theme\)\n', ""),
    (r"theme=self\.theme\.currentData\(\), ", "")])
cambiar("Apps/Python/app/pythonkey/app.py", [
    (r'        act\(m, "Cambiar tema claro/oscuro", self\.toggle_theme, \["Ctrl\+T"\]\)\n', "")])

# Iconos: el mismo dentro de la app y en el menú
DESTINOS = {
    "musickey": "Music/app/recursos/musickey.svg", "radiokey": "Radio/app/recursos/radiokey.svg",
    "podcastkey": "Podcast/app/recursos/podcastkey.svg", "agendakey": "Agenda/app/recursos/agendakey.svg",
    "gitkey": "Git/app/recursos/gitkey.svg", "torrentkey": "Torrent/app/recursos/torrentkey.svg",
    "visorstl": "VisorSTL/app/recursos/visorstl.svg", "pythonkey": "Python/app/pythonkey/assets/logo.svg",
}
for nombre, destino in DESTINOS.items():
    shutil.copy2(os.path.join(AQUI, "iconos", nombre + ".svg"), os.path.join(APPS, destino))
for sobra in ("Git/app/recursos/gitkey.ico", "Git/app/recursos/gitkey.png", "Python/app/pythonkey/assets/logo.png"):
    if os.path.exists(os.path.join(APPS, sobra)):
        os.remove(os.path.join(APPS, sobra))
print("normas del escritorio ok")
