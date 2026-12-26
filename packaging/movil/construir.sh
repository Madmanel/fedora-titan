#!/bin/bash
# Construye los RPM de kcd y scrcpy, que la app «Móvil» necesita y Fedora no tiene.
# Uso: packaging/movil/construir.sh [carpeta de destino]   (por defecto ~/oliba-instalar)
# Antes, una sola vez:  sudo dnf builddep packaging/movil/kcd.spec packaging/movil/scrcpy.spec
set -euo pipefail
AQUI=$(cd "$(dirname "$0")" && pwd)
DESTINO=${1:-$HOME/oliba-instalar}
TOP=${OLIBA_MOVIL_TOP:-$HOME/.cache/oliba-movil-rpm}
mkdir -p "$TOP/SOURCES" "$DESTINO"

bajar() {   # bajar URL ARCHIVO SHA256
    local f="$TOP/SOURCES/$2"
    [ -f "$f" ] && echo "$3  $f" | sha256sum -c --quiet 2>/dev/null && return
    curl -fL --retry 3 -o "$f" "$1"
    echo "$3  $f" | sha256sum -c --quiet
}
G=https://github.com
C=31bc32365f48fff9b95c0db09b3d1a3ccc9edd66
bajar $G/bethropolis/kcd/archive/$C.tar.gz kcd-$C.tar.gz \
    0d934f35f53097ef2a46da02f294822c220331e6c4cfc5b95badb887fbaf5531
bajar $G/Genymobile/scrcpy/archive/refs/tags/v5.2.tar.gz scrcpy-5.2.tar.gz \
    c920f5d70b2eec242cf8f227e68ad01a8e75e2e7328ee579940d937986f2ff34
bajar $G/Genymobile/scrcpy/releases/download/v5.2/scrcpy-server-v5.2 scrcpy-server-v5.2 \
    24c077cb675b72adfa759e9d46a561585201a999fba172e196de85c71aae7e56

for p in ${OLIBA_MOVIL_PAQUETES:-kcd scrcpy}; do
    nice rpmbuild -bb --define "_topdir $TOP" --define "_smp_mflags -j4" ${RPMBUILD_OPTS:-} "$AQUI/$p.spec"
done
find "$TOP/RPMS" -name '*.rpm' -newer "$TOP/SOURCES" -exec cp -v {} "$DESTINO/" \;
