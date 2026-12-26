#!/bin/sh
# Reconstruye el árbol de staging y los RPM de las apps de la suite desde el disco SuiteKey.
# Requiere /run/media/manel/SuitKey montado y las dependencias instaladas (ver README.md).
set -e
export PYTHONDONTWRITEBYTECODE=1
D="$(dirname "$0")"
# Sin agobiar al PC mientras se usa: prioridad mínima y pocos hilos (HILOS=8 para ir más rápido)
renice -n 19 $$ >/dev/null 2>&1 || :
ionice -c 3 -p $$ 2>/dev/null || :
export HILOS="${HILOS:-4}"
export RPM_BUILD_NCPUS="$HILOS"
for paso in 01_crear_arbol.py 02_adaptar_tema_y_decoracion.py 03_sin_negritas.py \
            04_fuentes_adwaita.py 05_marca_datos_boveda.py 06_python_y_pdfdesktop.py \
            07_frameless.py 08_python_sin_dialogo.py 09_nombres_limpios.py \
            10_textos_limpios.py 11_visor_imagenes.py 12_dialogos_oliba.py 12b_carpetas_personales.py \
            12c_sesion_y_textos.py 12d_normas_escritorio.py 12f_estetica.py 12g_pestanas.py 12h_sin_marca.py 12i_musica_archivos.py 12j_ventanas_compactas.py 12k_pdfparade_memoria.py 12e_medianas.py \
            13_lanzadores_iconos_desktop.py 14_construir_rpms.py 16_connorai.py; do
    echo "== $paso"
    python3 "$D/$paso"
done
