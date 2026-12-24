#!/usr/bin/python3
"""png.py icono.svg salida.png lado — para lo que no admite SVG (ConnorAi, MediaNAS)."""
import os
import sys
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer
app = QGuiApplication([])
lado = int(sys.argv[3])
im = QImage(lado, lado, QImage.Format.Format_ARGB32)
im.fill(Qt.GlobalColor.transparent)
p = QPainter(im)
p.setRenderHint(QPainter.RenderHint.Antialiasing)
QSvgRenderer(sys.argv[1]).render(p, QRectF(0, 0, lado, lado))
p.end()
if not im.save(sys.argv[2]):
    sys.exit("no se pudo guardar " + sys.argv[2])
