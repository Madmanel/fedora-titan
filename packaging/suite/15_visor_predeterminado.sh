#!/bin/sh
# Deja el nuevo Visor de imágenes como predeterminado y retira la app antigua del usuario.
set -e
rm -f "$HOME/.local/share/applications/oliba-images.desktop" \
      "$HOME/.local/share/qt-desktop/bin/oliba-images" \
      "$HOME/.local/share/icons/hicolor/scalable/apps/oliba-images.svg"
python3 - <<'PY'
import os
p = os.path.expanduser("~/.config/mimeapps.list")
lineas = []
try:
    lineas = open(p, encoding="utf-8").read().splitlines()
except OSError:
    pass
lineas = [l.replace("oliba-images.desktop", "visor-imagenes.desktop").replace("=fotos.desktop", "=visor-imagenes.desktop")
          for l in lineas]
if "[Default Applications]" not in lineas:
    lineas += ["[Default Applications]"]
open(p, "w", encoding="utf-8").write("\n".join(lineas) + "\n")
PY
for m in image/png image/jpeg image/jpg image/webp image/gif image/bmp image/tiff image/svg+xml \
         image/avif image/heic image/heif image/x-icon image/vnd.microsoft.icon \
         image/x-portable-pixmap image/x-portable-anymap image/x-xbitmap image/x-xpixmap; do
    xdg-mime default visor-imagenes.desktop "$m" 2>/dev/null || true
done
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
