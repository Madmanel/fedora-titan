#!/bin/bash
# Construye oliba-desktop como .deb para Debian 14 (forky); también vale para el 13 (trixie).
# No toca nada de la versión de Fedora.
#   Uso: construir_deb.sh VERSION CARPETA_DE_TRABAJO      (dentro del Debian de destino)
#   En CARPETA_DE_TRABAJO/wayfire tienen que estar libdecoration.so y librounded-corners.so
#   (build_wayfire_plugins.sh), y en .../motores los de Escritorio remoto. Ver LEEME.md.
set -euo pipefail
version=${1:?falta la versión, por ejemplo 1.3-33}
B=$(realpath "${2:?falta la carpeta de trabajo}")
aqui=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$aqui/../.." && pwd)

# El generador del árbol es el mismo que en Fedora; solo cambian dos rutas propias de Debian.
gen="$repo/packaging/.build_payload_debian.py"
trap 'rm -f "$gen"' EXIT
sed -e 's#^PY_SITE = .*#PY_SITE = "/usr/lib/python3/dist-packages"#' \
    -e 's#usr/lib64/firefox/browser/defaults/preferences/#etc/firefox-esr/#' \
    "$repo/packaging/build_payload.py" >"$gen"
OLIBA_BUILD_DIR="$B" OLIBA_WAYFIRE_LIBS="$B/wayfire" OLIBA_MOTORES_HECHOS="$B/motores" python3 "$gen"

# Debian 13 trae Qt y PySide6 6.8: dos cosas que en Fedora (6.11) existen y aquí no.
if [ "$(. /etc/os-release; echo "${VERSION_CODENAME:-}")" = trixie ]; then
    sed -i 's/^font="Adwaita Sans,.*/font="Adwaita Sans,10,-1,5,400,0,0,0,0,0,0,0,0,0,0,1"/' "$B/payload/usr/share/oliba/skel/lxqt.conf"
    sed -i 's/^\( *\)self\.search_model\.statusChanged\.connect(/\1if hasattr(self.search_model, "statusChanged"): self.search_model.statusChanged.connect(/' \
        "$B/payload/usr/bin/oliba-pdf"
fi

# «Primeros pasos» en Debian solo instala Chrome: los códecs ya vienen con el sistema
sed -i -E "s/(Instalar|Instal·la|Install) (los|els|the) [^<]*decs[^<]*Google Chrome/\1 Google Chrome/" \
    "$B/payload/usr/share/applications/oliba-welcome.desktop" "$B/payload/usr/share/polkit-1/actions/org.oliba.welcome.policy"

# Motor apt de la Tienda: la parte que se ejecuta como administrador y sus permisos
install -Dm755 "$aqui/tienda/oliba-apt-helper" "$B/payload/usr/libexec/oliba-apt-helper"
install -Dm644 "$aqui/tienda/org.oliba.apt.policy" "$B/payload/usr/share/polkit-1/actions/org.oliba.apt.policy"
python3 - "$repo/packaging/idiomas" "$B/payload/usr/share/polkit-1/actions/org.oliba.apt.policy" <<'P'
import sys
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
import idiomas
s = idiomas.traducir_permiso(idiomas.leer(sys.argv[2]), idiomas.cargar("textos.json"))
open(sys.argv[2], "w", encoding="utf-8").write(s)
P
install -Dm644 "$aqui/sddm-oliba.conf" "$B/payload/etc/sddm.conf.d/oliba.conf"
install -Dm644 "$aqui/grub-oliba.cfg" "$B/payload/etc/default/grub.d/oliba.cfg"
install -Dm755 "$aqui/06_oliba" "$B/payload/etc/grub.d/06_oliba"
install -Dm644 "$aqui/dbus-idioma.conf" "$B/payload/etc/dbus-1/system.d/oliba-idioma.conf"

arbol="$B/oliba-desktop"
[ ! -e "$arbol" ] || { echo "Ya existe $arbol: quítalo o usa otra carpeta" >&2; exit 1; }
cp -a "$B/payload" "$arbol"
mkdir "$arbol/DEBIAN"
kib=$(du -sk --exclude=DEBIAN "$arbol" | cut -f1)
sed -e "s/@VERSION@/$version/" -e "s/@KIB@/$kib/" "$aqui/control" >"$arbol/DEBIAN/control"
install -m755 "$aqui/postinst" "$arbol/DEBIAN/postinst"
install -m755 "$aqui/postrm" "$arbol/DEBIAN/postrm"
printf '%s\n' /etc/sddm.conf.d/oliba.conf /etc/default/grub.d/oliba.cfg /etc/grub.d/06_oliba \
    /etc/firefox-esr/oliba-desktop.js \
    /etc/dbus-1/system.d/oliba-idioma.conf >"$arbol/DEBIAN/conffiles"
dpkg-deb --root-owner-group -Zxz -z1 --build "$arbol" "$B/oliba-desktop_${version}_amd64.deb"
