#!/bin/sh
# Reconstruye el árbol de staging y los RPM de las apps de la suite desde el disco SuiteKey.
# Requiere /run/media/manel/SuitKey montado y las dependencias instaladas (ver README.md).
set -e
D="$(dirname "$0")"
for paso in 01_crear_arbol.py 02_adaptar_tema_y_decoracion.py 03_sin_negritas.py \
            04_fuentes_adwaita.py 05_marca_datos_boveda.py 06_python_y_pdfdesktop.py \
            07_frameless.py 08_python_sin_dialogo.py 09_nombres_limpios.py \
            10_textos_limpios.py 11_visor_imagenes.py 12_dialogos_titan.py \
            13_lanzadores_iconos_desktop.py 14_construir_rpms.py; do
    echo "== $paso"
    python3 "$D/$paso"
done
find /tmp/opencode/titan-suite-stage -type d -name __pycache__ -prune -exec rm -rf {} + 2>/dev/null || true
