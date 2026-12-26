#!/bin/bash
# Vuelve a la versión anterior al cambio de nombre (titan-desktop 1.3-48 o la que tengas), con tus ajustes.
#   sudo bash /usr/share/oliba/volver-atras.sh PAQUETES...
# PAQUETES: los RPM (o .deb) antiguos: titan-desktop y, si los tenías, titan-logos, plymouth-theme-linux-titan y las
# versiones antiguas de ConnorAi, Taskora, Chat, Máquinas y la suite. Guarda antes tu trabajo; al acabar, reinicia.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Hazlo con sudo." >&2; exit 1; }
[ $# -gt 0 ] || { sed -n '2,5s/^# \{0,1\}//p' "$0"; exit 1; }
printf '%s\n' "$@" | grep -q 'titan-desktop' || { echo "Falta el paquete titan-desktop entre los que has dicho." >&2; exit 1; }
for f in "$@"; do [ -f "$f" ] || { echo "No existe $f" >&2; exit 1; }; done
mapfile -t P < <(realpath -- "$@"); set -- "${P[@]}"
# Lo que hará falta después de quitar el paquete nuevo
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
cp /usr/libexec/oliba-traslado-sistema "$T/"

if command -v dnf >/dev/null; then
    dnf install --allowerasing -y --setopt=tsflags=test "$@" || { echo "No se ha cambiado nada." >&2; exit 1; }
fi
echo "Ajustes de cada usuario…"
getent passwd | awk -F: '$3 >= 1000 && $3 < 60000 {print $1 ":" $6}' | while IFS=: read -r u casa; do
    [ -d "$casa/.local/state/oliba" ] || continue
    runuser -u "$u" -- env HOME="$casa" XDG_CONFIG_HOME= XDG_DATA_HOME= XDG_STATE_HOME= XDG_CACHE_HOME= \
        python3 -s -m oliba_traslado volver </dev/null
done
echo "Sistema…"
if command -v dnf >/dev/null; then
    sh "$T/oliba-traslado-sistema" volver
    dnf install --allowerasing -y "$@"
else
    sh "$T/oliba-traslado-sistema" volver
    apt-get install -y --allow-downgrades "$@"
    # dpkg no repone los archivos de /etc de un paquete quitado si faltan: así, al actualizar otra vez, vuelven a ponerse
    dpkg --purge oliba-desktop oliba-release || :
fi
if grep -q '^Theme=linux-titan$' /etc/plymouth/plymouthd.conf 2>/dev/null; then
    if command -v dracut >/dev/null; then dracut -f --kver "$(uname -r)" || :; else update-initramfs -u || :; fi
fi
if [ -f /etc/debian_version ] && [ -f /boot/grub/grub.cfg ]; then update-grub || :; fi
echo "Hecho. Reinicia el equipo."
