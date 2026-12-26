#!/bin/bash
# Compila la extensión de Nautilus. Uso: compilar.sh CARPETA_DESTINO
# Fedora: dnf install gcc nautilus-devel gtk4-devel     Debian: apt install gcc libnautilus-extension-dev libgtk-4-dev
set -euo pipefail
destino=${1:?falta la carpeta de destino}
aqui=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$destino"
# shellcheck disable=SC2046
${CC:-gcc} -O2 -Wall -Wextra -fPIC -shared -D_FORTIFY_SOURCE=3 -fstack-protector-strong -Wl,-z,relro,-z,now -s \
    -o "$destino/liboliba-nautilus.so" "$aqui/oliba-nautilus.c" $(pkg-config --cflags --libs libnautilus-extension-4 gtk4)
