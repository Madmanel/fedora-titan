#!/bin/bash
# entra.sh : inicia sesión en el sistema instalado y abre consola de administrador en serie
H=$(dirname "$(readlink -f "$0")"); mkdir -p "${TITAN_VM:=$HOME/.cache/titan-vm}"; cd "$TITAN_VM"
(cd "$H/srv"; timeout 200 python3 -m http.server --bind 127.0.0.1 8791 >/dev/null 2>&1 &)
python3 "$H/q.py" foto=l1.png pulsa=0.47,0.675 espera=1 texto=clave1234 tecla=ret espera=18 foto=l2.png pulsa=0.388,0.614 espera=2 tecla=meta_l espera=2 texto=terminal espera=1 tecla=ret espera=6 >/dev/null
python3 "$H/tecl.py" "curl -o x 10.0.2.2:8791/x"; sleep 2; python3 "$H/tecl.py" "sudo sh x"; sleep 2; python3 "$H/tecl.py" "clave1234"; sleep 4; python3 "$H/q.py" foto=l3.png >/dev/null
