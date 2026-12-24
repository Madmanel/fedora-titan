#!/usr/bin/python3
"""Radio es una herramienta: ventana compacta, con las emisoras en tarjetas pequeñas si no se elige otro tamaño."""
import os
from rutas import SISTEMA

p = os.path.join(SISTEMA, "Apps/Radio/app/main.py")
s = open(p, encoding="utf-8").read()
for viejo, nuevo, veces in [
    ('return TAMANOS["pequeno"] if alto < 850 else TAMANOS["mediano"] if alto < 1150 else TAMANOS["grande"]',
     'return TAMANOS["pequeno"]', 1),
    ("        pantalla = QGuiApplication.primaryScreen()\n"
     "        alto = pantalla.availableGeometry().height() if pantalla else 1080\n", "", 1),
    ("self.resize(min(1280, int(disponible.width() * 0.9)), min(820, int(disponible.height() * 0.9)))\n"
     "            if disponible.width() < 1500:\n"
     '                self.ajustes["maximizada"] = True\n', "self.resize(780, 520)\n", 1),
    # nombres nuevos: el tamaño guardado era el de la ventana grande
    ('"geometria"', '"ventana"', 2),
    ('self.ajustes.get("maximizada")', 'self.ajustes.get("ventana_max")', 1),
    ('self.ajustes["maximizada"]', 'self.ajustes["ventana_max"]', 1),
    ("self.buscador.setFixedWidth(210)", "self.buscador.setFixedWidth(170)", 1),
]:
    if s.count(viejo) != veces:
        raise SystemExit(f"Radio: {viejo[:70]!r} aparece {s.count(viejo)} veces y se esperaban {veces}")
    s = s.replace(viejo, nuevo)
open(p, "w", encoding="utf-8").write(s)
