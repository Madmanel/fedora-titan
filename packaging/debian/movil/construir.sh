#!/bin/bash
# Construye los .deb de kcd y scrcpy, que la app «Móvil» necesita. Las versiones, las mismas que en Fedora (../../movil).
#   Uso: construir.sh CARPETA_DE_DESTINO      (dentro de un Debian 14)
#   Necesita: golang-1.26-go gcc meson pkgconf curl libavcodec-dev libavdevice-dev libavformat-dev libavutil-dev
#             libswresample-dev libdrm-dev libusb-1.0-0-dev libva-dev libsdl3-dev
# Debian trae scrcpy 5.0.1, que no vale: no tiene --vd-name y al instalarse descarga la parte del móvil.
set -euo pipefail
destino=$(realpath -m "${1:?falta la carpeta de destino}")
T=$(mktemp -d)
trap 'chmod -R u+w "$T"; rm -rf "$T"' EXIT
mkdir -p "$destino"
export PATH=/usr/lib/go-1.26/bin:$PATH

bajar() {   # bajar URL ARCHIVO SHA256
    curl -fsSL --retry 3 -o "$T/$2" "$1"
    echo "$3  $T/$2" | sha256sum -c --quiet
}
empaquetar() {   # empaquetar NOMBRE VERSION DEPENDENCIAS DESCRIPCIÓN
    local a="$T/$1" kib
    kib=$(du -sk "$a" | cut -f1)
    mkdir "$a/DEBIAN"
    cat >"$a/DEBIAN/control" <<C
Package: $1
Version: $2
Architecture: amd64
Maintainer: Oliba <oliba@localhost>
Installed-Size: $kib
Section: net
Priority: optional
Depends: $3
Description: $4
C
    dpkg-deb --root-owner-group -Zxz --build "$a" "$destino/$1_$2_amd64.deb"
}

G=https://github.com
C=31bc32365f48fff9b95c0db09b3d1a3ccc9edd66
bajar $G/bethropolis/kcd/archive/$C.tar.gz kcd.tar.gz 0d934f35f53097ef2a46da02f294822c220331e6c4cfc5b95badb887fbaf5531
bajar $G/Genymobile/scrcpy/archive/refs/tags/v5.2.tar.gz scrcpy.tar.gz \
    c920f5d70b2eec242cf8f227e68ad01a8e75e2e7328ee579940d937986f2ff34
bajar $G/Genymobile/scrcpy/releases/download/v5.2/scrcpy-server-v5.2 scrcpy-server \
    24c077cb675b72adfa759e9d46a561585201a999fba172e196de85c71aae7e56
cd "$T"
tar xf kcd.tar.gz
tar xf scrcpy.tar.gz

(cd kcd-$C
 CGO_ENABLED=0 GOFLAGS="-trimpath -mod=readonly" GOPATH="$T/go" GOCACHE="$T/gocache" GOTOOLCHAIN=local \
     go build -ldflags "-s -w -X main.version=2.2.0" -o kcd ./cmd/kcd
 install -Dm755 kcd "$T/kcd/usr/bin/kcd"
 # sin activar: lo arranca la app «Móvil»
 install -Dm644 packaging/kcd-pkg.service "$T/kcd/usr/lib/systemd/user/kcd.service"
 install -Dm644 packaging/kcd-pkg.socket "$T/kcd/usr/lib/systemd/user/kcd.socket"
 install -Dm644 LICENSE "$T/kcd/usr/share/doc/kcd/copyright")
empaquetar kcd 2.2.0+git31bc323-1 sshfs "Conexión con móviles Android por el protocolo de KDE Connect"

(cd scrcpy-5.2
 meson setup b --prefix=/usr --buildtype=release --strip -Dprebuilt_server="$T/scrcpy-server" >/dev/null
 ninja -C b >/dev/null
 DESTDIR="$T/scrcpy" meson install -C b >/dev/null
 install -Dm644 LICENSE "$T/scrcpy/usr/share/doc/scrcpy/copyright")
rm -r "$T/scrcpy/usr/share/applications"      # se abre desde la app «Móvil»: fuera del menú
mkdir debian
printf 'Source: scrcpy\n\nPackage: scrcpy\nArchitecture: any\n' >debian/control
libs=$(dpkg-shlibdeps -O "$T/scrcpy/usr/bin/scrcpy" | sed 's/^shlibs:Depends=//')
empaquetar scrcpy 5.2-0oliba1 "$libs, adb" "Pantalla y aplicaciones de un móvil Android en el PC"
