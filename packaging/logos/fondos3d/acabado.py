"""Ajusta el color de lo que sale de Blender y lo guarda en desktop/backgrounds. Uso: acabado.py CARPETA"""
import os
import sys

import numpy as np
from PIL import Image, ImageEnhance

SALIDA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../desktop/backgrounds")
NOMBRES = {"lago": "valle", "nubes": "nubes", "bosque": "niebla", "plumas": "plumas"}
ruido = np.random.default_rng(1)

for escena, nombre in NOMBRES.items():
    for modo in ("claro", "oscuro"):
        im = Image.open(f"{sys.argv[1]}/{escena}-{modo}.png").convert("RGB")
        if escena == "bosque":      # la niebla deja la imagen lavada: más contraste y color
            negro, blanco, color = (.13, .84, 1.5) if modo == "claro" else (.02, .95, 1.1)
            tabla = [int(255 * max(0, min(1, (i / 255 - negro) / blanco)) ** 1.05) for i in range(256)]
            im = ImageEnhance.Color(im.point(tabla * 3)).enhance(color)
            if modo == "claro":
                im = Image.merge("RGB", [c.point([min(255, int(i * g)) for i in range(256)])
                                         for c, g in zip(im.split(), (1.03, 1, .95))])
        # un grano que no se ve evita escalones en los cielos
        grano = ruido.integers(-1, 2, (im.height, im.width, 1), dtype=np.int16)
        im = Image.fromarray(np.clip(np.asarray(im).astype(np.int16) + grano, 0, 255).astype(np.uint8))
        im.save(f"{SALIDA}/oliba-{nombre}-{modo}.jpg", quality=90, subsampling=0, optimize=True)
