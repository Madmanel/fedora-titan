#!/bin/bash
# Prepara en DESTINO los archivos de titan-logos y del tema de arranque a partir de los SVG.
# Uso: construir.sh DESTINO      Necesita rsvg-convert, ImageMagick y png2icns.
# Los nombres «fedora-*» son los que buscan los programas de Fedora; el dibujo es el nuestro.
set -euo pipefail
cd "$(dirname "$0")"
D=${1:?falta la carpeta de destino}
S=$D/usr/share
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
IM=$(command -v magick || command -v convert)
mkdir -p "$S"/{pixmaps/bootloader,anaconda/{pixmaps,boot},plymouth/themes/{linux-titan,spinner}} "$D/etc"

png() { rsvg-convert "${@:3}" "svg/$1.svg" -o "$2"; }
# lienzo ANCHOxALTO COLOR svg ancho_del_dibujo salida: el dibujo centrado sobre un color
lienzo() {
    png "$3" "$T/d.png" -w "$4"
    "$IM" -size "$1" "xc:$2" "$T/d.png" -gravity center -composite -strip "PNG24:$5"
}

# --- Iconos ---
H=$S/icons/hicolor
for t in 16 22 24 32 36 48 96 256; do
    mkdir -p "$H/${t}x$t"/{apps,places}
    v=icono-placa
    [ "$t" -lt 48 ] && v=icono-placa-32
    [ "$t" -lt 32 ] && v=icono-placa-16
    png $v "$H/${t}x$t/apps/linux-titan.png" -w "$t"
    ln -s linux-titan.png "$H/${t}x$t/apps/fedora-logo-icon.png"
    ln -s ../apps/linux-titan.png "$H/${t}x$t/places/start-here.png"
done
mkdir -p "$H/scalable"/{apps,places}
install -m 644 svg/icono-placa.svg "$H/scalable/apps/linux-titan.svg"
for n in fedora-logo-icon start-here anaconda org.fedoraproject.AnacondaInstaller; do
    ln -s linux-titan.svg "$H/scalable/apps/$n.svg"
done
ln -s ../apps/linux-titan.svg "$H/scalable/places/start-here.svg"
png icono-placa-32 "$D/etc/favicon.png" -w 32

# --- Logos sueltos ---
P=$S/pixmaps
install -m 644 svg/logo-horizontal-claro.svg "$P/linux-titan-logo.svg"
install -m 644 svg/logo-horizontal-oscuro.svg "$P/linux-titan-logo-oscuro.svg"
install -m 644 svg/mono-horizontal-blanco.svg "$P/fedora_whitelogo.svg"
install -m 644 svg/icono-placa.svg "$P/fedora-logo-sprite.svg"
png logo-vertical-claro "$P/fedora-logo.png" -w 320
png icono-placa "$P/fedora-logo-small.png" -w 128
png icono-placa "$P/fedora-logo-sprite.png" -w 252
png logo-horizontal-oscuro "$P/fedora-gdm-logo.png" -w 200
png mono-horizontal-blanco "$P/system-logo-white.png" -w 240
png icono-placa "$T/i128.png" -w 128
png2icns "$P/bootloader/fedora.icns" "$T/i128.png" >/dev/null

# --- Instalador ---
A=$S/anaconda
png simbolo-oscuro "$A/pixmaps/sidebar-logo.png" -w 150
"$IM" -size 406x767 xc:'#0f0f13' -strip "PNG24:$A/pixmaps/sidebar-bg.png"
"$IM" -size 1040x132 xc:'#0f0f13' -strip "PNG24:$A/pixmaps/topbar-bg.png"
lienzo 800x88 '#0f0f13' logo-horizontal-oscuro 270 "$A/pixmaps/anaconda_header.png"
lienzo 416x265 '#0f0f13' logo-vertical-oscuro 270 "$A/pixmaps/splash.png"
cp "$A/pixmaps/splash.png" "$A/pixmaps/progress_first.png"
lienzo 640x300 '#0f0f13' logo-vertical-oscuro 320 "$A/boot/syslinux-splash.png"
lienzo 640x480 '#0f0f13' logo-vertical-oscuro 320 "$A/boot/splash.png"

# --- Arranque ---
B=$S/plymouth/themes
png logo-horizontal-oscuro "$B/spinner/watermark.png" -w 220
install -m 644 plymouth/linux-titan.{plymouth,script} "$B/linux-titan/"
for j in a:0.34 b:0.46 c:0.62 d:0.92; do
    for p in lechuza ojo-0 ojo-1 ojo-2 ojo-3 letras; do png anim/$p "$B/linux-titan/$p-${j%:*}.png" -z "${j#*:}"; done
done
# Menú de arranque: el que lo use copia la carpeta entera a /boot/grub*/themes
mkdir -p "$S/grub/themes/linux-titan"
install -m 644 grub/theme.txt "$S/grub/themes/linux-titan/"
# Con los ojos cerrados, como empieza la animación
lienzo 270x220 '#0f0f13' logo-vertical-dormida 270 "$S/grub/themes/linux-titan/logo.png"
for p in campo punto; do rsvg-convert plymouth/$p.svg -o "$B/linux-titan/$p.png"; done
