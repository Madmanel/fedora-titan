#!/usr/bin/env bash
# Desinstala Titan Store de la instalación local del usuario.
set -euo pipefail

PREFIX="${PREFIX:-$HOME/.local}"
ICONDIR="$PREFIX/share/icons/hicolor"

rm -rf "$PREFIX/share/lxstore"
rm -f "$PREFIX/bin/lxstore"
rm -f "$PREFIX/share/applications/lxstore.desktop"
rm -f "$ICONDIR/scalable/apps/lxstore.svg"
rm -f "$ICONDIR/128x128/apps/lxstore.png"
rm -f "$ICONDIR/256x256/apps/lxstore.png"
rm -rf "${XDG_CACHE_HOME:-$HOME/.cache}/lxstore"

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$PREFIX/share/applications" >/dev/null 2>&1 || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -q -t -f "$ICONDIR" >/dev/null 2>&1 || true
fi

echo "Titan Store desinstalada de $PREFIX."
