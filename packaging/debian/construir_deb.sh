#!/bin/bash
# Construye titan-desktop como .deb para Debian 14 (forky); también vale para el 13 (trixie).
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
    -e 's#usr/lib64/firefox/browser#usr/lib/firefox-esr/browser#' \
    "$repo/packaging/build_payload.py" >"$gen"
TITAN_BUILD_DIR="$B" TITAN_WAYFIRE_LIBS="$B/wayfire" TITAN_MOTORES_HECHOS="$B/motores" python3 "$gen"

# Debian 13 trae Qt y PySide6 6.8: dos cosas que en Fedora (6.11) existen y aquí no.
if [ "$(. /etc/os-release; echo "${VERSION_CODENAME:-}")" = trixie ]; then
    sed -i 's/^font="Adwaita Sans,.*/font="Adwaita Sans,10,-1,5,400,0,0,0,0,0,0,0,0,0,0,1"/' "$B/payload/usr/share/titan/skel/lxqt.conf"
    sed -i 's/^\( *\)self\.search_model\.statusChanged\.connect(/\1if hasattr(self.search_model, "statusChanged"): self.search_model.statusChanged.connect(/' \
        "$B/payload/usr/bin/titan-pdf"
fi

# «Primeros pasos» instala con dnf y RPM Fusion: hasta adaptarla, que no salga sola al entrar.
sesion="$B/payload/usr/bin/titan-wayfire-session"
sed -i '/titan\/primeros-pasos" \] ||$/,/titan-welcome --inicio/d' "$sesion"
! grep -q titan-welcome "$sesion" || { echo "titan-welcome sigue en $sesion" >&2; exit 1; }

arbol="$B/titan-desktop"
[ ! -e "$arbol" ] || { echo "Ya existe $arbol: quítalo o usa otra carpeta" >&2; exit 1; }
cp -a "$B/payload" "$arbol"
mkdir "$arbol/DEBIAN"
kib=$(du -sk --exclude=DEBIAN "$arbol" | cut -f1)
sed -e "s/@VERSION@/$version/" -e "s/@KIB@/$kib/" "$aqui/control" >"$arbol/DEBIAN/control"
echo /etc/sddm.conf.d/titan.conf >"$arbol/DEBIAN/conffiles"
dpkg-deb --root-owner-group -Zxz -z1 --build "$arbol" "$B/titan-desktop_${version}_amd64.deb"
