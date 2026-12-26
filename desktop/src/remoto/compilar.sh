#!/bin/bash
# Compila los motores de Escritorio remoto en la carpeta indicada: compilar.sh CARPETA
#   Necesita: sudo dnf install gcc freerdp-devel libwinpr-devel libvncserver-devel
set -euo pipefail
aqui=$(cd "$(dirname "$0")" && pwd)
: "${1:?falta la carpeta de destino}"
mkdir -p "$1"
op=(-O2 -std=gnu11 -Wall -Wextra -D_FORTIFY_SOURCE=3 -fstack-protector-strong -fPIE -pie -Wl,-z,relro,-z,now,--as-needed -pthread -s)
# shellcheck disable=SC2046
"${CC:-gcc}" "${op[@]}" -o "$1/oliba-remote-vnc" "$aqui/vnc.c" $(pkg-config --cflags --libs libvncclient)
# shellcheck disable=SC2046
"${CC:-gcc}" "${op[@]}" -o "$1/oliba-remote-rdp" "$aqui/rdp.c" $(pkg-config --cflags --libs freerdp-client3 freerdp3 winpr3 | sed "s/-I/-isystem /g")
