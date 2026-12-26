#!/bin/bash
# espera a que el instalador acabe: el botón azul «Reiniciar» en su sitio
H=$(dirname "$(readlink -f "$0")"); mkdir -p "${OLIBA_VM:=$HOME/.cache/oliba-vm}"; cd "$OLIBA_VM"
for i in $(seq 36); do sleep 12; python3 "$H/q.py" foto=e.png >/dev/null; python3 -c "
from PIL import Image
p=Image.open('e.png').convert('RGB').getpixel((765,545)); import sys; sys.exit(0 if p[2]>220 and p[0]<60 else 1)" && break; done; date
