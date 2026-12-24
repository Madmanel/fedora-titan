#!/bin/bash
# Prepara los fuentes de Wayfire 0.11 y wf-config 0.11 para compilarlos como .deb en Debian 14.
#   preparar.sh CARPETA
# En CARPETA tienen que estar:
#   wayfire-0.11.0/    git clone -b v0.11.0 https://github.com/WayfireWM/wayfire, con los submódulos
#                      wf-config, wf-utils, wf-touch y wf-json
#   wayfire_0.10.0-1.debian.tar.xz y wf-config_0.10.0-1.debian.tar.xz, de deb.debian.org
# Se parte del empaquetado que tenía Debian (0.10) y se cambia lo justo para la 0.11.
set -euo pipefail
cd "${1:?falta la carpeta}"
fecha=$(date -R)

entrada() {   # entrada PAQUETE VERSIÓN TEXTO
    { printf '%s (%s) forky; urgency=medium\n\n  * %s\n\n -- Titan <titan@localhost>  %s\n\n' "$1" "$2" "$3" "$fecha"
      cat debian/changelog; } >debian/changelog.nuevo
    mv debian/changelog.nuevo debian/changelog
}

[ -d wf-config-0.11.0 ] || cp -r wayfire-0.11.0/subprojects/wf-config wf-config-0.11.0
tar xf wf-config_0.10.0-1.debian.tar.xz -C wf-config-0.11.0
(cd wf-config-0.11.0 && entrada wf-config 0.11.0-0titan1 "Versión 0.11.0.")

tar xf wayfire_0.10.0-1.debian.tar.xz -C wayfire-0.11.0
cd wayfire-0.11.0
# Los dos parches de la 0.10 ya están en la 0.11
rm -f debian/patches/*.patch
: >debian/patches/series
sed -i -e 's/libwlroots-0\.19-dev/libwlroots-0.20-dev/' -e 's/libwf-config-dev (>= 0\.10\.0)/libwf-config-dev (>= 0.11.0)/' \
    -e '0,/^ libyyjson-dev,$/s//&\n gettext,\n xwayland <!nocheck>,/' debian/control
# Los subproyectos ya vienen en su sitio: fuera las reglas que los enlazaban y los borraban
sed -i '/^execute_before_dh_autoreconf:/,$d' debian/rules
cat >>debian/wayfire-dev.install <<'I'
usr/include/wayfire/vulkan.hpp
I
echo 'usr/share/locale/' >>debian/wayfire.install
entrada wayfire 0.11.0-0titan1 "Versión 0.11.0, con wlroots 0.20. Debian la quitó de testing por depender de wlroots 0.19."
