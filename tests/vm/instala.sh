#!/bin/bash
# instala.sh : disco vacío, todo el disco (cuenta prueba / clave1234)
H=$(dirname "$(readlink -f "$0")"); mkdir -p "${OLIBA_VM:=$HOME/.cache/oliba-vm}"; cd "$OLIBA_VM"
python3 "$H/q.py" pulsa=0.626,0.695 espera=3 foto=p1.png pulsa=0.626,0.68 espera=2 texto=prueba tecla=tab tecla=tab texto=clave1234 tecla=tab texto=clave1234 espera=1 foto=p2.png pulsa=0.626,0.777 espera=2 foto=p3.png pulsa=0.63,0.713 espera=3 foto=p4.png >/dev/null
