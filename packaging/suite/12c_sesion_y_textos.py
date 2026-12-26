#!/usr/bin/python3
"""Fallos comunes: textos cortados, claro/oscuro en vivo y una sola ventana por app (ver sesion.py)."""
import os
import re
import shutil
from rutas import SISTEMA

AQUI = os.path.dirname(os.path.abspath(__file__))
APPS = os.path.join(SISTEMA, "Apps")
shutil.copy2(os.path.join(AQUI, "sesion.py"), os.path.join(SISTEMA, "Python/comun/sesion.py"))


def cambiar(rel, pares):
    """pares: (texto, nuevo[, veces]). Se para si el texto no aparece las veces esperadas."""
    p = os.path.join(APPS, rel)
    s = open(p, encoding="utf-8").read()
    for a, b, *n in pares:
        n = n[0] if n else 1
        if s.count(a) != n:
            raise SystemExit(f"{rel}: {a[:70]!r} aparece {s.count(a)} veces y se esperaban {n}; revisar este paso")
        s = s.replace(a, b)
    open(p, "w", encoding="utf-8").write(s)


def arranque(slug, args="sys.argv[1:]"):
    return f"    import sesion\n    if not sesion.unica({slug!r}, {args}):\n        return\n"


# --- Música, Radio y Podcast: comparten el dibujo de las tarjetas
for app, slug in (("Music", "music"), ("Radio", "radio"), ("Podcast", "podcast")):
    rel = f"{app}/app/main.py"
    p = os.path.join(APPS, rel)
    s = open(p, encoding="utf-8").read()
    # La letra del sistema es más alta que la caja donde se dibujaba: que no la recorte
    s, n = re.subn(r"(p\.drawText\((?:linea|QRect\(x, medio [^\n]*?\)), Qt\.AlignLeft \| Qt\.Align\w+)(,)",
                   r"\1 | Qt.TextDontClip\2", s)
    if n < 4:
        raise SystemExit(f"{rel}: solo {n} textos de tarjeta encontrados; revisar este paso")
    open(p, "w", encoding="utf-8").write(s)
    cambiar(rel, [
        ("    app = QApplication(sys.argv)\n", "    app = QApplication(sys.argv)\n" + arranque(slug)),
        ("    ventana.show()\n    sys.exit(app.exec())",
         "    ventana.show()\n    sesion.lista(ventana)\n"
         "    sesion.seguir_tema(lambda: colores, ventana.aplicar_tema)\n    sys.exit(app.exec())"),
    ])
cambiar("Radio/app/main.py", [
    # Mezcla al revés: el botón elegido salía azul sobre azul
    ('tema_suite.mezcla(p["accent"], bg, 0.16)', 'tema_suite.mezcla(bg, p["accent"], 0.16)')])
# Los botones de la tarjeta grande no cabían, y el icono del botón principal no se veía en oscuro
for app, antes, ahora in (("Music", 112, 144), ("Radio", 112, 132), ("Podcast", 124, 140)):
    cambiar(f"{app}/app/main.py", [(f"self.setFixedHeight({antes})", f"self.setFixedHeight({ahora})"),
                                     # más redondeo que media altura: Qt los pintaba cuadrados
                                     ("border-radius: 13px; padding: 4px 12px", "border-radius: 8px; padding: 4px 12px", 2)])
cambiar("Music/app/main.py", [('icono("pausa" if sonando else "play", colores["texto_acento"], 13)',
                               'icono("pausa" if sonando else "play", colores["fondo"], 13)')])
cambiar("Radio/app/main.py", [('icono("stop" if sonando else "play", colores["texto_acento"], 13)',
                               'icono("stop" if sonando else "play", colores["fondo"], 13)')])

# --- Agenda
cambiar("Agenda/app/main.py", [
    ("def icono(nombre: str,", "@__import__(\"sesion\").recordar\ndef icono(nombre: str,"),
    ("    ventana = Ventana(argumento)\n    ventana.show()\n",
     "    ventana = Ventana(argumento)\n    ventana.show()\n\n"
     "    def aplicar_tema():\n"
     "        COL.clear()\n"
     "        COL.update(adaptar(tema_suite.colores(\"suite\")))\n"
     "        tema_suite.poner_hoja(app, construir_qss(COL, fam) + tema_suite.qss_ventana(COL))\n\n"
     "    def recibir(args):\n"
     "        for a in args:\n"
     "            if a.startswith(\"--evento=\"):\n"
     "                ventana._abrir_evento_argumento(a.split(\"=\", 1)[1])\n\n"
     "    sesion.lista(ventana, recibir)\n"
     "    sesion.seguir_tema(lambda: COL, aplicar_tema)\n"),
    ("def main():\n    app = QApplication(sys.argv)\n", "def main():\n    app = QApplication(sys.argv)\n" + arranque("agenda")),
])

# --- Git
cambiar("Git/app/main.py", [
    ("def icono(nombre, color=None, tam=18):", "@__import__(\"sesion\").recordar\ndef icono(nombre, color=None, tam=18):"),
    ("def ejecutar():\n    app = QApplication(sys.argv)\n", "def ejecutar():\n    app = QApplication(sys.argv)\n" + arranque("git")),
    ("    ventana.show()\n    codigo = app.exec()",
     "    ventana.show()\n    sesion.lista(ventana)\n"
     "    sesion.seguir_tema(lambda: colores, lambda: poner_tema(ventana.ajustes.get(\"tema\", \"suite\")))\n"
     "    codigo = app.exec()"),
])

# --- Torrent (ya se abría una sola vez con su propio sistema)
cambiar("Torrent/app/main.py", [
    ("def ic(nombre, color=None, tam=18):", "@__import__(\"sesion\").recordar\ndef ic(nombre, color=None, tam=18):"),
    ("    ventana.show()\n    if argumentos:",
     "    ventana.show()\n    import sesion\n"
     "    sesion.seguir_tema(lambda: COL, ventana._cargar_tema)\n    if argumentos:"),
])

# --- Visor STL
cambiar("VisorSTL/app/main.py", [
    ("def main():\n    app = QApplication(sys.argv)\n", "def main():\n    app = QApplication(sys.argv)\n" + arranque("visorstl")),
    ("    ventana = Ventana(argumento)\n    ventana.show()\n",
     "    ventana = Ventana(argumento)\n    ventana.show()\n"
     "    sesion.lista(ventana, lambda args: [ventana.abrir_archivo(a) for a in args[:1] if os.path.isfile(a)])\n"
     "    sesion.seguir_tema(lambda: tema_suite.colores(\"suite\"), ventana._aplicar_tema)\n"),
])

# --- Python
cambiar("Python/app/pythonkey/themes.py", [
    ('_ts.mezcla(p["warn"], bg, 0.30)', '_ts.mezcla(bg, p["warn"], 0.30)'),
    ('_ts.mezcla(p["accent"], bg, 0.18)', '_ts.mezcla(bg, p["accent"], 0.18)'),
    ('_ts.mezcla(p["accent"], bg, 0.36)', '_ts.mezcla(bg, p["accent"], 0.36)')])
cambiar("Python/app/pythonkey/app.py", [
    ("    qapp = QApplication(sys.argv[:1])\n", "    qapp = QApplication(sys.argv[:1])\n" + arranque("python", "files")),
    ("    app.start()\n    sys.exit(qapp.exec())",
     "    app.start()\n"
     "    sesion.lista(app.window, lambda args: [app.open_file(a) for a in args if os.path.isfile(a)])\n"
     "    sesion.seguir_tema(lambda: app.theme, app.apply_theme)\n    sys.exit(qapp.exec())"),
])
print("sesión única, tema en vivo y textos ok")
