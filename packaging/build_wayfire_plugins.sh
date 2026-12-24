#!/bin/bash
# Compila los plugins de Wayfire de Titan y deja los .so en <build>/wayfire,
# donde los recoge build_payload.py.
#   Necesita: sudo dnf install meson gcc-c++ wayfire-devel wlroots0.19-devel wf-config-devel glm-devel cairo-devel pango-devel
set -euo pipefail

REPO_DIR=$(cd "$(dirname "$0")/.." && pwd)
BUILD_DIR="${TITAN_BUILD_DIR:-$(dirname "$REPO_DIR")/fedora-titan-build}"
OUT="$BUILD_DIR/wayfire"
mkdir -p "$OUT"

for plugin in rounded-corners decoration; do
    src="$REPO_DIR/desktop/wayfire/$plugin"
    bdir="$BUILD_DIR/wayfire-build/$plugin"
    if [ -d "$bdir" ]; then
        meson setup --reconfigure "$bdir" "$src"
    else
        meson setup "$bdir" "$src"
    fi
    ninja -C "$bdir"
    cp -f "$(find "$bdir" -name "lib$plugin.so" -print -quit)" "$OUT/"
    echo "OK: $OUT/lib$plugin.so"
done
