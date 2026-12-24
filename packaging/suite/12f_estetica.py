#!/usr/bin/python3
"""Repaso estético: que las apps parezcan hermanas del Centro de control y de Archivos (estilo_comun.py),
más los arreglos propios de cada una."""
import os
import shutil
from rutas import SISTEMA

AQUI = os.path.dirname(os.path.abspath(__file__))
COMUN = os.path.join(SISTEMA, "Python/comun")
shutil.copy2(os.path.join(AQUI, "estilo_comun.py"), COMUN)
shutil.copytree(os.path.join(AQUI, "ui"), os.path.join(COMUN, "ui"), dirs_exist_ok=True)


FALLOS = []


def cambiar(rel, pares):
    p = os.path.join(SISTEMA, rel)
    s = open(p, encoding="utf-8").read()
    for par in pares:
        viejo, nuevo, veces = par if len(par) == 3 else (*par, 1)
        if s.count(viejo) != veces:
            FALLOS.append(f"{rel}: {viejo[:70]!r} aparece {s.count(viejo)} veces y se esperaban {veces}; revisar")
        s = s.replace(viejo, nuevo)
    open(p, "w", encoding="utf-8").write(s)


cambiar("Python/comun/tema_suite.py", [
    ("    QLabel#tituloVentana {{ color: {c['text']}; background: transparent; }}\n    \"\"\"\n",
     "    QLabel#tituloVentana {{ color: {c['text']}; background: transparent; }}\n    \"\"\" + qss_comun()\n"),
    ("def qss_ventana(", "def qss_comun() -> str:\n    import estilo_comun\n    return estilo_comun.qss(_titan_colores())\n\n\n"
                         "def qss_ventana("),
])

# ---- Música, Radio y Podcast: letra más grande, botón principal con el acento y márgenes
for app, caja in (("Music", "caja_izq"), ("Radio", "fila")):
    cambiar(f"Apps/{app}/app/main.py", [
        ('colores["fondo"], 13)', 'colores["texto_acento"], 13)'),
        ("fuente.setPixelSize(11)\n", "fuente.setPixelSize(13)\n"),
        ("fuente.setPixelSize(12 if grande else 11)", "fuente.setPixelSize(13)"),
        ("fuente.setPixelSize(10)\n", "fuente.setPixelSize(12)\n", 2),
        ("self.tam, 16 if grande else 14)", "self.tam, 18)"),
        ("QRect(x, medio - 15, ancho, 15)", "QRect(x, medio - 18, ancho, 18)"),
        ("QRect(x, medio + 1, ancho, 14)", "QRect(x, medio + 2, ancho, 16)"),
        ("ANCHO_TARJETA = 190", "ANCHO_TARJETA = 220"),
        ("caja.setContentsMargins(14, 10, 4, 0)", "caja.setContentsMargins(20, 14, 8, 0)"),
        ("        caja.setSpacing(6)\n        cabecera = QHBoxLayout()", "        caja.setSpacing(10)\n        cabecera = QHBoxLayout()"),
        (f"            textos.addWidget(w)\n        {caja}.addLayout(textos, ",
         "            textos.addWidget(w)\n        textos.insertStretch(0, 1)\n        textos.addStretch(1)\n"
         f"        {caja}.addLayout(textos, "),
    ])
cambiar("Apps/Music/app/main.py", [
    ("self.tam + (50 if self.tam < 110 else 54)", "self.tam + 54"),
    ('self.detalle_barra = QLabel(objectName="detalleBarra")',
     'self.detalle_barra = EtiquetaBarra(objectName="detalleBarra")')])
# La portada de la barra, solo cuando suena algo
cambiar("Apps/Music/app/main.py", [
    ("        pista = self.actual or self.destacada.pista\n        mapa = QPixmap(84, 84)", "        pista = self.actual\n        mapa = QPixmap(84, 84)"),
    ("        self.portada_barra.setPixmap(mapa)\n", "        self.portada_barra.setPixmap(mapa)\n        self.portada_barra.setVisible(bool(self.actual))\n")])
cambiar("Apps/Podcast/app/main.py", [
    ("        self.portada_barra.setPixmap(mapa)\n", "        self.portada_barra.setPixmap(mapa)\n        self.portada_barra.setVisible(bool(podcast))\n"),
    # Con reglas para :disabled Qt pinta el canal entero como un bloque
    ("            QSlider#progreso::add-page:horizontal {{ background: {c['borde']}; border-radius: 2px; }}\n", ""),
    ("            QSlider#progreso:disabled::handle:horizontal {{ background: {c['borde']}; }}\n", "")])
cambiar("Apps/Radio/app/main.py", [
    ("        if e or self.destacada.emisora:\n", "        if e:\n"), ("e or self.destacada.emisora, self.logos, 8)", "e, self.logos, 8)"),
    ("        self.portada_barra.setPixmap(mapa)\n", "        self.portada_barra.setPixmap(mapa)\n        self.portada_barra.setVisible(bool(e))\n"),
    ("self.tam + (36 if self.tam < 110 else 42)", "self.tam + 48"),
    ('self.estado_barra = QLabel(objectName="estadoBarra")',
     'self.estado_barra = EtiquetaBarra(objectName="estadoBarra")'),
    ("            self.estado_barra.show()\n", "            self.estado_barra.setVisible(bool(self.estado_barra.text()))\n"),
    ("            self.cancion_barra.setText(\"\")\n", "            self.cancion_barra.setText(\"\")\n            self.cancion_barra.hide()\n")])
cambiar("Apps/Podcast/app/main.py", [
    ("icono(nombre_icono, colores[\"fondo\"], 12)", "icono(nombre_icono, colores[\"texto_acento\"], 12)", 2),
    ("icono(nombre_icono, colores[\"fondo\"], 13)", "icono(nombre_icono, colores[\"texto_acento\"], 13)"),
    ("fuente.setPixelSize(12)\n", "fuente.setPixelSize(13)\n"),
    ("fuente.setPixelSize(13 if grande else 12)", "fuente.setPixelSize(13)"),
    ("fuente.setPixelSize(10)\n", "fuente.setPixelSize(12)\n", 2),
    ("fuente_desc.setPixelSize(11)", "fuente_desc.setPixelSize(12)"),
    ("QRectF(x, r.y() + 28, ancho, 28)", "QRectF(x, r.y() + 27, ancho, 32)"),
    ("fuente_meta.setPixelSize(10)", "fuente_meta.setPixelSize(12)"),
    ("int(r.bottom()) - 24, max(80, ancho_meta), 14)", "int(r.bottom()) - 25, max(80, ancho_meta), 17)"),
    ("return QSize(self.ancho, 90)", "return QSize(self.ancho, 98)"),
    ("self.tam, 17 if grande else 16)", "self.tam, 18)"),
    ("self.tam + (38 if self.tam < 120 else 42)", "self.tam + 48"),
    ("QRect(x, medio - 16, ancho, 16)", "QRect(x, medio - 18, ancho, 18)"),
    ("QRect(x, medio + 1, ancho, 14)", "QRect(x, medio + 2, ancho, 16)"),
    ("caja.setContentsMargins(14, 10, 4, 0)", "caja.setContentsMargins(20, 14, 8, 0)", 2),
])
ETIQUETA = '''class EtiquetaBarra(QLabel):
    """Línea de la barra del reproductor: sin texto no ocupa sitio, y así el nombre queda centrado."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.hide()

    def setText(self, texto):
        super().setText(texto)
        if self.parent() is not None:
            self.setVisible(bool(texto))


'''
for app in ("Music", "Radio", "Podcast"):
    cambiar(f"Apps/{app}/app/main.py", [
        # En la ventana compacta, el mismo botón redondo (con 30 px su radio no vale y salía cuadrado)
        ("self.boton_play.setFixedSize(30, 30)", "self.boton_play.setFixedSize(34, 34)"),
        ("class VuMeter(QWidget):", (ETIQUETA if app != "Podcast" else "") + "class VuMeter(QWidget):"),
        # Sin sonido el vúmetro no pinta nada
        ("        n = self.segmentos\n        ancho, alto",
         "        if not self.reloj.isActive() and not any(self.mostrado):\n            p.end()\n            return\n"
         "        n = self.segmentos\n        ancho, alto"),
        ("QLineEdit {{ background: {c['tarjeta']}; border: 1px solid transparent; border-radius: 7px; padding: 5px 6px; }}",
         "QLineEdit {{ background: {c['tarjeta']}; border: 1px solid {c['borde']}; border-radius: 8px; padding: 5px 8px; }}"),
        ("QLineEdit:focus {{ border-color: {c['borde']}; }}", "QLineEdit:focus {{ border-color: {c['acento']}; }}"),
        ("QToolButton#icono, QToolButton#flecha {{ background: transparent; border: none; border-radius: 6px; padding: 4px; }}",
         "QToolButton#icono, QToolButton#flecha {{ background: transparent; border: none; border-radius: 8px; padding: 6px; }}"),
        ("#destacadaNombre {{ font-size: 14pt; font-weight: 400; }}", "#destacadaNombre {{ font-size: 15pt; font-weight: 600; }}"),
    ])

# ---- Agenda y Git: aire entre icono y texto, y la barra de estado solo cuando dice algo
ESPACIO = ("\n    b = QPushButton(texto)\n", '\n    b = QPushButton(" " + texto if {0} and texto else texto)\n')
cambiar("Apps/Agenda/app/main.py", [
    (ESPACIO[0], ESPACIO[1].format("icono_nombre")),
    ("            b = QPushButton(texto)\n            b.setObjectName(\"nav\")", "            b = QPushButton(\" \" + texto)\n            b.setObjectName(\"nav\")"),
    # Los bordes de la ventana ya son del escritorio: sobra el asa de la esquina
    ("            visible = not (self.isMaximized() or self.isFullScreen())\n            self.grip", "            visible = False\n            self.grip"),
    ('b_aj = QPushButton("Ajustes")', 'b_aj = QPushButton(" Ajustes")'),
    ('etiqueta("Listo.", "suave")', 'etiqueta("", "suave")'),
    ("        vd.addWidget(pie)\n", "        vd.addWidget(pie)\n        self.pie = pie\n        pie.hide()\n"),
    ('        self.lbl_estado.setText("Listo.")\n', '        self.lbl_estado.setText("")\n        self.pie.hide()\n'),
    ("        self.lbl_estado.setText(texto)\n", "        self.lbl_estado.setText(texto)\n        self.pie.setVisible(bool(texto))\n"),
    # Día de hoy: número en un círculo, y las celdas como tarjetas
    ('        self.lbl_dia.setObjectName("diaNumero")\n',
     '        self.lbl_dia.setObjectName("diaNumero")\n        self.lbl_dia.setAlignment(Qt.AlignmentFlag.AlignCenter)\n'),
    ("border-radius: 10px; padding: 1px 6px; font-weight: 400;", "border-radius: 11px; font-weight: 600;"),
    ("color: {COL['dim']}; padding: 1px 6px;", "color: {COL['dim']};"),
    ('            estilo += " padding: 1px 6px;"\n        estilo += " }"',
     '            pass\n        estilo += " min-width: 22px; max-width: 22px; min-height: 22px; max-height: 22px; }"'),
    ("QFrame#diaCelda {{ background: {c['fondo']}; border: 1px solid {c['borde']}; border-radius: 9px; }}",
     "QFrame#diaCelda {{ background: {c['tarjeta']}; border: 1px solid {c['borde']}; border-radius: 10px; }}"),
    ("QFrame#diaCelda[hoy=\"si\"] {{ background: {c['acento_suave']}; }}\n", ""),
    ("QFrame#diaCelda[sel=\"si\"] {{ border: 2px solid {c['acento']}; }}",
     "QFrame#diaCelda[sel=\"si\"] {{ background: {c['acento_suave']}; border: 1px solid {c['acento']}; }}"),
    ("QFrame#tarjeta {{ background: {c['tarjeta']}; border: 1px solid {c['borde']}; border-radius: 13px; }}",
     "QFrame#tarjeta {{ background: {c['tarjeta']}; border: 1px solid {c['borde']}; border-radius: 12px; }}"),
])
cambiar("Apps/Git/app/main.py", [
    (ESPACIO[0], ESPACIO[1].format("nombre_icono")),
    ("            b = QPushButton(texto)\n            b.setObjectName(\"nav\")", "            b = QPushButton(\" \" + texto)\n            b.setObjectName(\"nav\")"),
    ('        pie.setObjectName("tarjetaPlana")\n        vp = QHBoxLayout(pie)', '        pie.setObjectName("pieEstado")\n        vp = QHBoxLayout(pie)'),
    ("QFrame#fila {{", "QFrame#pieEstado {{ background: {c['lateral']}; border: none; border-top: 1px solid {c['borde']}; }}\nQFrame#fila {{"),
    ('etiqueta("Listo.", "suave")', 'etiqueta("", "suave")'),
    ("        vd.addWidget(pie)\n", "        vd.addWidget(pie)\n        self.pie = pie\n        pie.hide()\n"),
    ('        self.lbl_estado.setText("Listo.")\n', '        self.lbl_estado.setText("")\n        self.pie.hide()\n'),
    ('        self.lbl_estado.setText(texto)\n        self.lbl_estado.setProperty("rol", "error"',
     '        self.lbl_estado.setText(texto)\n        self.pie.setVisible(bool(texto))\n        self.lbl_estado.setProperty("rol", "error"'),
    ("border-radius: 14px; }}", "border-radius: 12px; }}", 2),
    ('b.setText("Notificaciones" + ', 'b.setText(" Notificaciones" + '),
])

# ---- Torrent
cambiar("Apps/Torrent/app/main.py", [
    ('QPushButton("Buscar", objectName="primario")', 'QPushButton(" Buscar", objectName="primario")'),
    ('QPushButton("Abrir .torrent…", objectName="secundario")', 'QPushButton(" Abrir .torrent…", objectName="secundario")', 3),
    ("#tituloVacio {{ font-size: 15pt; font-weight: 400; }}", "#tituloVacio {{ font-size: 15pt; font-weight: 600; }}"),
])

# ---- Visor STL: el fondo del visor sigue el modo y el cubo se lee entero
cambiar("Apps/VisorSTL/app/main.py", [
    ("        gl.glClear(0x00004000 | 0x00000100)",
     "        gl.glClearColor(*((0.090, 0.098, 0.133, 1.0) if tema_suite.colores('suite').get('oscuro')\n"
     "                          else (0.906, 0.925, 0.953, 1.0)))\n        gl.glClear(0x00004000 | 0x00000100)"),
    ("p.drawText(rect, Qt.AlignmentFlag.AlignCenter, texto)",
     "p.drawText(rect, int(Qt.AlignmentFlag.AlignCenter) | int(Qt.TextFlag.TextDontClip), texto.capitalize())"),
    ('QLabel("Transp.", objectName="detalle")', 'QLabel("Transparencia", objectName="detalle")'),
])

# ---- Python: iconos de un solo color (verde ejecutar, rojo detener) y las mismas esquinas
cambiar("Apps/Python/app/pythonkey/app.py", [
    ("            b = QToolButton(text=text, toolTip=tip, objectName=obj)", "            b = QToolButton(text=\" \" + text if obj or text in (\"Mis programas\",) else text, toolTip=tip, objectName=obj)"),
    ("            b = QToolButton(text=text or tip, toolTip=tip)", "            b = QToolButton(text=\" \" + text if text else tip, toolTip=tip)"),
    ("tema_suite.poner_hoja(self.qapp, stylesheet(th))", "tema_suite.poner_hoja(self.qapp, stylesheet(th) + tema_suite.qss_comun())"),
    ('("file-new", "accent",', '("file-new", "fg",'), ('("folder-open", "orange",', '("folder-open", "fg",'),
    ('("save", "accent",', '("save", "fg",'), ('("bug", "purple",', '("bug", "fg",'), ('("search", "muted",', '("search", "fg",'),
    ('("home", "orange",', '("home", "fg",'), ('("package", "orange",', '("package", "fg",'), ('("chip", "teal",', '("chip", "fg",'),
    ('("key", "yellow", "",', '("key", "fg", "",'), ('("info", "muted", "",', '("info", "fg", "",'),
    ('icon("key", th["yellow"])', 'icon("key", th["muted"])'),
])
cambiar("Apps/Python/app/pythonkey/assistant.py", [
    ('icon("sparkles", th["purple"])', 'icon("sparkles", th["accent"])', 2), ('icon("chip", th["teal"])', 'icon("chip", th["muted"])'),
    ('icon("sparkles", self.app.theme["purple"])', 'icon("sparkles", self.app.theme["accent"])'),
    ('("bulb", "yellow"), ("shield", "green")', '("bulb", "muted"), ("shield", "muted")'),
    ('("wand", "purple"), ("bug", "red")', '("wand", "muted"), ("bug", "muted")')])
cambiar("Apps/Python/app/pythonkey/assistant.py", [
    ("            b = QToolButton(text=label)", "            b = QToolButton(text=\" \" + label)")])
cambiar("Apps/Python/app/pythonkey/console.py", [
    ("        b = QToolButton(text=text, toolTip=tip)", "        b = QToolButton(text=\" \" + text, toolTip=tip)")])
cambiar("Apps/Python/app/pythonkey/debugger.py", [('icon("search", self.app.theme["purple"])', 'icon("search", self.app.theme["muted"])')])
cambiar("Apps/Python/app/pythonkey/outline.py", [('icon("terminal", self.app.theme["teal"])', 'icon("terminal", self.app.theme["muted"])')])
cambiar("Apps/Python/app/pythonkey/explorer.py", [('icon("folder", th["orange"]).pixmap', 'icon("folder", th["muted"]).pixmap')])
p = os.path.join(SISTEMA, "Apps/Python/app/pythonkey/style.py")
s = open(p, encoding="utf-8").read()
s = s.replace("border-radius: 6px", "border-radius: 8px").replace("QToolButton {{ background: transparent; border: none; border-radius: 8px;\n        padding: 4px 8px; color: {muted}; }}",
              "QToolButton {{ background: transparent; border: none; border-radius: 8px;\n        padding: 5px 8px; color: {fg}; }}")
s = s.replace("QToolButton#Run {{ color: {green}; font-weight: 400; }}", "").replace("QToolButton#Stop {{ color: {red}; }}", "").replace(
    "QToolButton#Debug {{ color: {purple}; font-weight: 400; }}", "").replace("QLabel#Brand {{ color: {brand};", "QLabel#Brand {{ color: {fg};")
open(p, "w", encoding="utf-8").write(s)
if FALLOS:
    raise SystemExit("\n".join(FALLOS))
print("estética ok")
