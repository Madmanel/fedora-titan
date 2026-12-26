#!/bin/bash
# Construye oliba-release: el nombre de la distribución (/usr/lib/os-release) sobre Debian.
#   Uso: construir.sh VERSION CARPETA_DE_DESTINO
# El archivo es de base-files. Con dpkg-divert, el de Debian queda aparte y sus actualizaciones no pisan el nuestro.
# ID y VERSION_CODENAME siguen siendo los de Debian: de ellos dependen apt, la Tienda y los programas de otros.
set -euo pipefail
version=${1:?falta la versión, por ejemplo 14-1}
destino=$(realpath -m "${2:?falta la carpeta de destino}")
aqui=$(cd "$(dirname "$0")" && pwd)
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT
chmod 755 "$T"
install -Dm644 "$aqui/os-release" "$T/usr/lib/os-release"
mkdir -p "$T/DEBIAN" "$destino"
cat >"$T/DEBIAN/control" <<C
Package: oliba-release
Version: $version
Architecture: all
Maintainer: Oliba <oliba@localhost>
Section: misc
Priority: optional
Pre-Depends: base-files
Conflicts: titan-release
Replaces: titan-release
Description: Nombre de la distribución Oliba
C
cat >"$T/DEBIAN/preinst" <<'C'
#!/bin/sh
set -e
case "$1" in install|upgrade)
    # Antes se llamaba titan-release: se queda con su desvío, que ya guarda el archivo de Debian
    if dpkg-divert --list titan-release | grep -q /usr/lib/os-release; then
        dpkg-divert --package titan-release --quiet --remove --no-rename --divert /usr/lib/os-release.debian /usr/lib/os-release
        dpkg-divert --package oliba-release --quiet --add --no-rename --divert /usr/lib/os-release.debian /usr/lib/os-release
    fi
    # base-files es esencial: se copia en vez de renombrar, para que el archivo no falte en ningún momento
    if ! dpkg-divert --list oliba-release | grep -q /usr/lib/os-release; then
        cp -p /usr/lib/os-release /usr/lib/os-release.debian
        dpkg-divert --package oliba-release --quiet --add --no-rename --divert /usr/lib/os-release.debian /usr/lib/os-release
    fi ;;
esac
C
cat >"$T/DEBIAN/postrm" <<'C'
#!/bin/sh
set -e
case "$1" in remove|abort-install|disappear)
    if dpkg-divert --list oliba-release | grep -q /usr/lib/os-release; then
        mv -f /usr/lib/os-release.debian /usr/lib/os-release
        dpkg-divert --package oliba-release --quiet --remove --no-rename --divert /usr/lib/os-release.debian /usr/lib/os-release
    fi ;;
esac
C
chmod 755 "$T/DEBIAN/preinst" "$T/DEBIAN/postrm"
dpkg-deb --root-owner-group -Zxz --build "$T" "$destino/oliba-release_${version}_all.deb"
