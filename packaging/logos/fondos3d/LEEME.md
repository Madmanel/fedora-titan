# Fondos en 3D

Se dibujan con Blender (5.3, motor Cycles) a partir de estos guiones; no se usa ninguna imagen ajena.

1. `python3 relieves.py && python3 luna.py` crea los relieves (`.npy`) y la luna. Necesita numpy, scipy, numba y Pillow.
2. `blender -b --python lago.py -- claro 3840 20 /tmp/salida/lago-claro.png` dibuja uno: modo (`claro` u `oscuro`), ancho, muestras y archivo.
   Escenas: `lago` (sale como `oliba-valle`), `nubes`, `bosque` (sale como `oliba-niebla`) y `plumas`. Entre 10 y 20 minutos cada una con 4 núcleos.
3. `python3 acabado.py /tmp/salida` ajusta el color y escribe los JPEG en `desktop/backgrounds/`.
