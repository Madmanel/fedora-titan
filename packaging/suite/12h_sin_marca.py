#!/usr/bin/python3
"""Dentro de la ventana no se repite lo que ya dicen la barra de título y el menú: fuera el logo y el nombre
de la app, los lemas, la versión y las tarjetas «Acerca de». Lo útil que decían se queda, con un título claro."""
import os
from rutas import SISTEMA

FALLOS = []


def cambiar(rel, pares):
    p = os.path.join(SISTEMA, "Apps", rel)
    s = open(p, encoding="utf-8").read()
    for viejo, nuevo in pares:
        if s.count(viejo) != 1:
            FALLOS.append(f"{rel}: {viejo[:70]!r} aparece {s.count(viejo)} veces y se esperaba 1; revisar")
        s = s.replace(viejo, nuevo)
    open(p, "w", encoding="utf-8").write(s)


ACERCA = 'self.tarjeta_ajustes("Acerca de", acerca)'
cambiar("Radio/app/main.py", [
    ('QLabel("Radio · Las radios de España, con datos del directorio abierto Radio Browser "\n'
     '                        "(radio-browser.info).\\nSi una emisora',
     'QLabel("Las emisoras salen del directorio abierto Radio Browser "\n'
     '                        "(radio-browser.info).\\nSi una emisora'),
    (ACERCA, 'self.tarjeta_ajustes("De dónde salen las emisoras", acerca)')])
cambiar("Podcast/app/main.py", [
    ('"Podcast · Catálogo de Apple Podcasts', '"Catálogo de Apple Podcasts'),
    (ACERCA, 'self.tarjeta_ajustes("De dónde salen los podcasts", acerca)')])
cambiar("Music/app/main.py", [
    ('"Música · Reproductor de música local. Lee las etiquetas', '"Se leen las etiquetas'),
    (' Todo se guarda en el disco, en datos/.\\n"', '\\n"'),
    (ACERCA, 'self.tarjeta_ajustes("Cómo se organiza tu música", acerca)')])
cambiar("Torrent/app/main.py", [
    ('self._tarjeta(f"Acerca de Torrent {VERSION}")', 'self._tarjeta("Uso responsable")'),
    ('            "Gestor de descargas torrent con buscador integrado. Funciona en Linux y Windows "\n'
     '            "con el Python común del disco.\\n\\n"\n', ""),
    ("ORDENES, VERSION, a_portable", "ORDENES, a_portable")])
cambiar("Torrent/app/main.py", [
    ("Los cambios se guardan solos. El aspecto sigue el tema del escritorio.", "Los cambios se guardan solos."),
    ("Torrent usa libtorrent (incluido en la carpeta runtime de la app).", "Las descargas las hace libtorrent.")])
cambiar("Git/app/main.py", [
    ("Cuenta, carpetas, git y aspecto de Git.", "Cuenta, carpetas y opciones de git."),
    ("(la misma que usan Mail y Agenda); en Git/datos/ajustes.json ", "(la misma que usa Agenda); en los ajustes ")])
cambiar("Agenda/app/main.py", [
    ('''        cab = QHBoxLayout()
        cab.setSpacing(9)
        ico = QLabel()
        ico.setFixedSize(34, 34)
        ico.setPixmap(icono_app().pixmap(34, 34))
        cab.addWidget(ico)
        col = QVBoxLayout()
        col.setSpacing(0)
        col.addWidget(etiqueta("Agenda", "marca"))
        col.addWidget(etiqueta("Calendario y contactos", "subtituloMarca"))
        cab.addLayout(col, 1)
        vl.addLayout(cab)
        vl.addSpacing(12)
''', ""),
    ('QLabel(f"Agenda {VERSION} · Calendario + Contactos")', 'QLabel("Privacidad y atajos")'),
    ("se guardan en el disco, en Agenda/datos/agenda.db. La app solo", "se guardan en este equipo. La app solo"),
    (" Funciona en Linux y Windows con el Python del sistema.", "")])
cambiar("Git/app/main.py", [
    ('''        cab = QHBoxLayout()
        cab.setSpacing(8)
        ico = QLabel()
        ico.setPixmap(icono_app().pixmap(30, 30))
        cab.addWidget(ico)
        marca = QLabel("Git")
        marca.setObjectName("marca")
        cab.addWidget(marca)
        cab.addStretch(1)
        vl.addLayout(cab)
        sub = etiqueta("Tus proyectos de GitHub", "suave")
        vl.addWidget(sub)
        vl.addSpacing(12)
''', ""),
    ('fila_titulo("Inicio", "Tu GitHub y tus proyectos, explicado de forma sencilla.")', 'fila_titulo("Inicio")'),
    ('etiqueta("Acerca de Git", "titulo")', 'etiqueta("Cómo funciona GitHub, en corto", "titulo")'),
    ('            f"Git {VERSION} · Una aplicación para llevar GitHub y tus proyectos git en el disco.\\n\\n"\n'
     '            "Cómo funciona GitHub, en corto:\\n"\n', "")])
# Python: «Acerca de» se queda solo en el menú Ayuda (ahí van las licencias), sin logo ni nombre en grande
cambiar("Python/app/pythonkey/app.py", [
    ("from .icons import icon, logo_icon, logo_pixmap", "from .icons import icon, logo_icon"),
    ('''        self.logo_label = QLabel()
        self.logo_label.setPixmap(logo_pixmap(44).scaled(22, 22, Qt.AspectRatioMode.KeepAspectRatio,
                                                         Qt.TransformationMode.SmoothTransformation))
        bar.addWidget(self.logo_label)
        bar.addWidget(QLabel("Python", objectName="Brand"))
        bar.addSeparator()
''', ""),
    ('''        logo = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        logo.setPixmap(logo_pixmap(112))
        lay.addWidget(logo)
        title = QLabel("Python", objectName="Brand", alignment=Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("font-size: 20pt;")
        lay.addWidget(title)
''', ""),
    (',\n                ("info", "fg", "", lambda: self.show_about(), "Acerca de Python")):', '):')])
# ---- Menús laterales con el tono de los del escritorio y zonas de trabajo en blanco
for app in ("Agenda", "Git"):
    cambiar(f"{app}/app/main.py", [
        ("QFrame#lateral {{ background: {c['lateral']};", "QFrame#lateral {{ background: {c['menu_lateral']};"),
        ('"lateral": p["side"],', '"lateral": p["side"], "menu_lateral": "#222633" if p.get("oscuro") else "#f0f3f8",')])
cambiar("Python/app/pythonkey/themes.py", [
    ('        "bg": bg, "panel": p["side"],',
     '        "bg": bg if p.get("oscuro") else "#ffffff", "panel": p["side"] if p.get("oscuro") else "#f0f3f8",'),
    ('"current_line": p["card"],', '"current_line": p["card"] if p.get("oscuro") else "#f3f5fa",')])
# Git: los iconos y los números de los pasos, con el acento elegido y legibles en oscuro
p = os.path.join(SISTEMA, "Apps/Git/app/main.py")
s = open(p, encoding="utf-8").read()
if s.count('"#3b82f6"') != 4:
    FALLOS.append("Git: han cambiado los iconos azules; revisar")
s = s.replace('"#3b82f6"', 'tema_suite.colores("suite")["accent"]')
open(p, "w", encoding="utf-8").write(s)
cambiar("Git/app/main.py", [("color: {c['acento']}; border-radius: 11px; font-weight: 400; font-size: 12px;",
                             "color: {c['texto']}; border-radius: 11px; font-weight: 400; font-size: 12px;")])
if FALLOS:
    raise SystemExit("\n".join(FALLOS))
print("sin marca ok")
