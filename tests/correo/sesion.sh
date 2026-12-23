#!/bin/bash
# Sesión D-Bus aislada con depósito de claves propio
export HOME=/tmp/correo-prueba/home XDG_RUNTIME_DIR=/tmp/correo-prueba/xdg; mkdir -p -m 700 $HOME $XDG_RUNTIME_DIR
exec dbus-run-session -- bash -c 'echo -n prueba | gnome-keyring-daemon --unlock --components=secrets >/dev/null; "$@"' _ "$@"
