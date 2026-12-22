#!/usr/bin/env bash
# Instalador local de Titan Store para el usuario actual (no necesita root).
#
#   ./install.sh              → instala en ~/.local
#   PREFIX=/otra/ruta ./install.sh
#
set -euo pipefail

SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PREFIX="${PREFIX:-$HOME/.local}"
APPDIR="$PREFIX/share/lxstore"
BINDIR="$PREFIX/bin"
APPSDIR="$PREFIX/share/applications"
ICONDIR="$PREFIX/share/icons/hicolor"

echo "==> Instalando Tienda en $PREFIX"

# --- Comprobaciones ---------------------------------------------------------
if ! command -v python3 >/dev/null 2>&1; then
    echo "Error: se necesita python3." >&2
    exit 1
fi
if ! python3 -c "import PySide6" >/dev/null 2>&1; then
    echo "Aviso: no se encontró PySide6 (Qt 6 para Python)."
    echo "       Instálalo con: sudo dnf install python3-pyside6 python3-dbus python3-gobject flatpak"
fi

# --- 1. Copiar la aplicación -------------------------------------------------
rm -rf "$APPDIR/lxstore"
mkdir -p "$APPDIR"
cp -r "$SRC_DIR/lxstore" "$APPDIR/lxstore"
find "$APPDIR/lxstore" -type d -name "__pycache__" -prune -exec rm -rf {} + 2>/dev/null || true
cp "$SRC_DIR/data/lxstore.svg" "$APPDIR/lxstore.svg"

# --- 2. Lanzador ---------------------------------------------------------------
mkdir -p "$BINDIR"
cat > "$BINDIR/lxstore" <<EOF
#!/bin/sh
# Lanzador de Titan Store
export PYTHONPATH="$APPDIR\${PYTHONPATH:+:\$PYTHONPATH}"
exec python3 -m lxstore "\$@"
EOF
chmod +x "$BINDIR/lxstore"

# --- 3. Iconos (SVG + PNG generados con Qt si está disponible) ---------------
install -d "$ICONDIR/scalable/apps" "$ICONDIR/128x128/apps" "$ICONDIR/256x256/apps"
cp "$SRC_DIR/data/lxstore.svg" "$ICONDIR/scalable/apps/lxstore.svg"
cp "$SRC_DIR/data/titan-store.svg" "$ICONDIR/scalable/apps/titan-store.svg"
ICONDIR="$ICONDIR" QT_QPA_PLATFORM=offscreen PYTHONPATH="$APPDIR" python3 - <<'PY' >/dev/null 2>&1 || true
import os
from PySide6.QtGui import QGuiApplication
from lxstore import icons

app = QGuiApplication([])
base = os.environ["ICONDIR"]
for size in (128, 256):
    target = os.path.join(base, f"{size}x{size}", "apps", "lxstore.png")
    icons.app_icon_pixmap(size).save(target, "PNG")
PY

# --- 4. Archivo .desktop ---------------------------------------------------------
install -d "$APPSDIR"
sed "s|^Exec=.*|Exec=$BINDIR/lxstore|" "$SRC_DIR/data/lxstore.desktop" > "$APPSDIR/titan-store.desktop"
rm -f "$APPSDIR/lxstore.desktop"
if command -v desktop-file-validate >/dev/null 2>&1; then
    desktop-file-validate "$APPSDIR/titan-store.desktop" || true
fi
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$APPSDIR" >/dev/null 2>&1 || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -q -t -f "$ICONDIR" >/dev/null 2>&1 || true
fi

echo
echo "Tienda instalada correctamente."
echo "  Lanzador:  $BINDIR/lxstore"
echo "  Menú:      «Tienda» (categoría Sistema)"
case ":$PATH:" in
    *":$BINDIR:"*) ;;
    *) echo "  Aviso: $BINDIR no está en tu PATH; añádelo a tu ~/.profile o usa la ruta completa." ;;
esac
echo "También puedes ejecutarla sin instalar desde el código:  python3 -m lxstore"
