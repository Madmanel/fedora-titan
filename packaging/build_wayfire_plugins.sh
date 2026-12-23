#!/bin/bash
# Compila los plugins de Wayfire de Titan y deja los .so en <build>/wayfire,
# donde los recoge build_payload.py.
#   Necesita: sudo dnf install meson gcc-c++ wayfire-devel wlroots0.19-devel wf-config-devel glm-devel
# De momento solo rounded-corners (decoration no tiene meson.build propio: se usa
# el libdecoration.so ya instalado).
set -euo pipefail

REPO_DIR=$(cd "$(dirname "$0")/.." && pwd)
BUILD_DIR="${TITAN_BUILD_DIR:-$(dirname "$REPO_DIR")/fedora-titan-build}"
OUT="$BUILD_DIR/wayfire"
mkdir -p "$OUT"

src="$REPO_DIR/desktop/wayfire/rounded-corners"
bdir="$BUILD_DIR/wayfire-build/rounded-corners"
if [ -d "$bdir" ]; then
    meson setup --reconfigure "$bdir" "$src"
else
    meson setup "$bdir" "$src"
fi
ninja -C "$bdir"
cp -f "$bdir/src/librounded-corners.so" "$OUT/"
echo "OK: $OUT/librounded-corners.so"

# Decoración: la versión instalada, mientras no haya build propio
if [ ! -f "$OUT/libdecoration.so" ] && [ -f /usr/lib64/titan/wayfire/libdecoration.so ]; then
    cp -f /usr/lib64/titan/wayfire/libdecoration.so "$OUT/"
    echo "Copiado libdecoration.so instalado"
fi
