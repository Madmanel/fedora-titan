#!/bin/bash
# Pasa a .deb los RPM de las apps que se construyen con el disco SuiteKey (../../suite) y los de ConnorAi y Chat.
# Son Python o programas ya compilados: los archivos son los mismos y solo cambian las dependencias.
#   Uso: rpm_a_deb.sh CARPETA_DE_DESTINO ARCHIVO.rpm…      (dentro de un Debian 14; necesita rpm, rpm2cpio y cpio)
set -euo pipefail
destino=$(realpath -m "${1:?falta la carpeta de destino}")
shift
mkdir -p "$destino"
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT

Q="python3, python3-pyside6.qtwidgets, python3-pyside6.qtnetwork, python3-pyside6.qtsvg"
MULTIMEDIA="python3-pyside6.qtmultimedia"
CLAVES="python3-cryptography, python3-keyring"
declare -A DEPENDE=(
    [suitekey-comun]="$Q, oliba-desktop"
    [musickey]="$MULTIMEDIA, python3-mutagen"
    [radiokey]="$MULTIMEDIA"
    [podcastkey]="$MULTIMEDIA"
    [agendakey]="$CLAVES"
    [gitkey]="$CLAVES, git"
    [torrentkey]="python3-libtorrent"
    [visorstl]="python3-pyside6.qtopengl, python3-pyside6.qtopenglwidgets"
    [pythonkey]="python3-jedi, python3-autopep8, python3-pyflakes"
    [pdfparade]="libnotify-bin, zlib1g"
    [taskora]="$Q, python3-olefile, libnotify-bin, xdg-utils, oliba-desktop"
    [chat-ligero]="$Q, python3-pyside6.qtwebenginewidgets, python3-pyside6.qtwebenginecore, hicolor-icon-theme, oliba-desktop"
    [connorai]="$Q, python3-pyside6.qtwebenginewidgets, python3-pyside6.qtwebenginecore, python3-pyside6.qtwebchannel, python3-tk, xdg-utils, oliba-desktop"
)

for r in "$@"; do
    r=$(realpath "$r")
    nombre=$(rpm -qp --qf '%{NAME}' "$r")
    version=$(rpm -qp --qf '%{VERSION}-%{RELEASE}' "$r")
    version=${version%.fc*}
    resumen=$(rpm -qp --qf '%{SUMMARY}' "$r")
    dep=${DEPENDE[$nombre]:?no sé qué necesita en Debian: añádelo a la tabla}
    # las de la suite comparten módulos
    [ "$(rpm -qp --requires "$r" | grep -c '^suitekey-comun')" = 0 ] || dep="suitekey-comun (>= 1.0-8), $dep"
    # y las anteriores a la 1.0-8 buscan esos módulos en /usr/share/titan
    rompe=
    if [ "$nombre" = suitekey-comun ]; then
        for x in agendakey gitkey musickey pdfparade podcastkey pythonkey radiokey torrentkey visorstl; do
            rompe+="${rompe:+, }$x (<< 1.0-8)"
        done
        rompe=$'\n'"Breaks: $rompe"
    fi
    a="$T/$nombre"
    mkdir "$a"
    (cd "$a" && rpm2cpio "$r" | cpio -idm --quiet)
    # la ayuda que sale si falta un programa
    { grep -rlIE 'sudo dnf install (git|python3-pyside6)\b' "$a" || true; } | while read -r f; do
        sed -i -E 's/sudo dnf install git\b/sudo apt install git/g; s/sudo dnf install python3-pyside6\b/sudo apt install python3-pyside6.qtwidgets/g' "$f"
    done
    kib=$(du -sk "$a" | cut -f1)
    mkdir "$a/DEBIAN"
    cat >"$a/DEBIAN/control" <<C
Package: $nombre
Version: $version
Architecture: $(find "$a" -type f -exec sh -c 'head -c4 "$1" | grep -q ELF' _ {} \; -print -quit | grep -q . && echo amd64 || echo all)
Maintainer: Oliba <oliba@localhost>
Installed-Size: $kib
Section: misc
Priority: optional
Depends: $dep$rompe
Description: $resumen
C
    dpkg-deb --root-owner-group -Zxz --build "$a" "$destino/"
done
