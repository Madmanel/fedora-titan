#!/bin/bash
# Escritorio de prueba invisible y aislado: Wayfire con la decoración de Titan, su propio libvirt y su
# propia carpeta personal. Nunca ve la pantalla, las máquinas ni los ajustes reales.
#   escritorio.sh CARPETA [orden…]     (CARPETA: ruta corta, para los sockets)
P="$1"; shift; mkdir -p "$P/r" "$P/h/.config/qt-shell"; chmod 700 "$P/r"
REAL="$HOME"; BIN="${TITAN_DESKTOP:?ruta de la carpeta desktop de fedora-titan}"
export HOME="$P/h" XDG_RUNTIME_DIR="$P/r" XDG_CONFIG_HOME="$P/h/.config" XDG_DATA_HOME="$P/h/.local/share" XDG_CACHE_HOME="$P/h/.cache"
unset WAYLAND_DISPLAY DISPLAY WAYFIRE_SOCKET DBUS_SESSION_BUS_ADDRESS
[ -f "$HOME/.config/qt-shell/theme.json" ] || echo '{"accent":"#007aff","mode":"light"}' > "$HOME/.config/qt-shell/theme.json"
mkdir -p "$HOME/Descargas"; echo 'XDG_DOWNLOAD_DIR="$HOME/Descargas"' > "$HOME/.config/user-dirs.dirs"
python3 - "$BIN/skel/wayfire.ini" "$P/w.ini" <<'F'
import re,sys
s=open(sys.argv[1]).read()
s=re.sub(r"(?m)^titan = .*$","",s); s=re.sub(r"(?m)^plugins = (.*)$",r"plugins = \1 stipc",s)
s=s.replace("duration = 250ms","duration = 1ms")
s+="\n[output:HEADLESS-1]\nmode = %s@60000\nscale = %s\nposition = 0,0\n" % (__import__("os").environ.get("MODO","1440x900"),__import__("os").environ.get("ESCALA","1"))
open(sys.argv[2],"w").write(s)
F
export WLR_BACKENDS=headless WLR_LIBINPUT_NO_DEVICES=1 QT_QPA_PLATFORM=wayland QT_WAYLAND_DISABLE_WINDOWDECORATION=1 XDG_CURRENT_DESKTOP=Titan
export WAYFIRE_PLUGIN_PATH=/usr/lib64/titan/wayfire WAYFIRE_PLUGIN_XML_PATH=/usr/share/titan/wayfire/metadata
export PYTHONPATH="$BIN/bin" PYTHONDONTWRITEBYTECODE=1 TITAN_ICONS="$BIN/icons/tema-titan"
export _ORDEN="$*"
exec dbus-run-session -- nice -n 10 wayfire -c "$P/w.ini"
