#!/bin/bash
# Pone la pantalla de inicio de Titan (SDDM) con el modo, el acento y el fondo actuales.
#   pantalla-inicio.sh [claro|oscuro]     sin nada: el modo que tengas puesto
#   pantalla-inicio.sh quitar             vuelve a la anterior
set -e
AQUI=$(dirname "$(readlink -f "$0")"); DEST=${DEST:-/usr/share/sddm/themes/titan}; CONF=${CONF:-/etc/sddm.conf.d/titan.conf}
if [ "$1" = quitar ]; then
    ${SUDO-sudo} rm -f "$CONF" /etc/sddm.conf.d/brisa.conf
    ${SUDO-sudo} rm -rf /usr/share/sddm/themes/titan
    echo "Quitada: al reiniciar volverá la pantalla anterior."; exit
fi
INFO=$(python3 - <<'PY'
import json, os, re
try: t = json.load(open(os.path.expanduser("~/.config/qt-shell/theme.json")))
except Exception: t = {}
a = str(t.get("accent", ""))
if not re.fullmatch(r"#[0-9a-fA-F]{6}", a): a = "#007aff"
modo = "oscuro" if t.get("mode") == "dark" else "claro"
claro = t.get("wallpaper") or os.path.expanduser("~/.local/share/backgrounds/oliba-bosque-claro.png")
oscuro = t.get("wallpaper_dark") or claro
print("\t".join((modo, a, claro, oscuro)))
PY
)
IFS=$'\t' read -r modo acento fondo_claro fondo_oscuro <<< "$INFO"
case "$1" in claro|oscuro) modo=$1 ;; "") ;; *) echo "Uso: $0 [claro|oscuro|quitar]"; exit 2 ;; esac
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
python3 - "$fondo_claro" "$fondo_oscuro" "$TMP/fondo-claro.png" "$TMP/fondo-oscuro.png" <<'PY'
import os, shutil, sys
srcs, outs = sys.argv[1:3], sys.argv[3:5]
try:
    from PIL import Image
    for s, o in zip(srcs, outs):
        if os.path.isfile(s):
            Image.open(s).convert("RGB").save(o, "PNG")
        else:
            Image.new("RGB", (1920, 1080), (233, 236, 245)).save(o, "PNG")
except Exception:
    for s, o in zip(srcs, outs):
        if os.path.isfile(s): shutil.copyfile(s, o)
PY
SUDO=${SUDO-sudo}
$SUDO mkdir -p "$DEST/iconos" "$(dirname "$CONF")"
$SUDO install -m 644 "$AQUI"/sddm/titan/Main.qml "$DEST/Main.qml"
$SUDO install -m 644 "$AQUI"/sddm/titan/metadata.desktop "$DEST/metadata.desktop"
$SUDO install -m 644 "$TMP/fondo-claro.png" "$DEST/fondo-claro.png"
$SUDO install -m 644 "$TMP/fondo-oscuro.png" "$DEST/fondo-oscuro.png"
$SUDO install -m 644 "$AQUI"/sddm/titan/iconos/*.svg "$DEST/iconos/"
printf '[General]\nmodo=%s\nacento=%s\n' "$modo" "$acento" | $SUDO tee "$DEST/theme.conf" >/dev/null
printf '[Theme]\nCurrent=titan\n' | $SUDO tee "$CONF" >/dev/null
$SUDO rm -f /etc/sddm.conf.d/brisa.conf
$SUDO restorecon -R "$DEST" "$CONF" 2>/dev/null || true
echo "Listo: pantalla de inicio de Titan en modo $modo. Se verá al cerrar sesión o reiniciar."
