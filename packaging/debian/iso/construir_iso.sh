#!/bin/bash
# Construye la ISO de Oliba sobre Debian 14: arranca en vivo, desde BIOS o UEFI (con Secure Boot), e instala.
#   Uso: construir_iso.sh CARPETA_DE_DEBS CARPETA_DE_TRABAJO SALIDA.iso     (como administrador, en un Debian 14)
#   CARPETA_DE_DEBS: titan-desktop, wayfire, libwf-config1, libwf-utils0t64, titan-release (../release),
#   kcd, scrcpy (../movil) y las apps (../apps).
#   Ver ../LEEME.md.
#   Necesita: mmdebstrap squashfs-tools xorriso mtools dosfstools apt-utils grub-common grub-pc-bin librsvg2-bin imagemagick icnsutils
# La imagen se monta igual que la de Fedora (dracut, LiveOS/squashfs.img), porque de ahí copia el instalador.
set -euo pipefail
debs=$(realpath "${1:?falta la carpeta de los .deb}")
W=$(realpath -m "${2:?falta la carpeta de trabajo}")
salida=$(realpath -m "${3:?falta el nombre de la ISO}")
aqui=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$aqui/../../.." && pwd)
ETIQUETA=OLIBA
R="$W/raiz"
[ ! -e "$W" ] || { echo "Ya existe $W: usa otra carpeta" >&2; exit 1; }
mkdir -p "$W/iso/LiveOS" "$W/iso/boot/grub" "$W/iso/EFI/BOOT"

paquetes=(
    # sistema y arranque
    systemd-sysv dbus dbus-user-session libpam-systemd sudo locales keyboard-configuration console-setup tzdata ca-certificates
    libnss-myhostname gnome-keyring upower fwupd-signed
    linux-image-amd64 dracut zstd plymouth plymouth-label systemd-zram-generator cron-daemon-common
    grub-efi-amd64 grub-efi-amd64-signed shim-signed grub-pc-bin efibootmgr os-prober
    # escritorio
    sddm network-manager firewalld rtkit pipewire pipewire-pulse wireplumber libspa-0.2-bluetooth xwayland adb wtype
    libgl1-mesa-dri mesa-vulkan-drivers mesa-va-drivers va-driver-all fonts-dejavu-core firefox-esr firefox-esr-l10n-es-es firefox-esr-l10n-ca
    iputils-ping wget nano less
    # lo que solo se echa en falta en un equipo real: Wi-Fi, sonido de los portátiles, hora por internet y energía
    # (son «recomendados» de otros paquetes, y mmdebstrap no los pone)
    wpasupplicant alsa-ucm-conf alsa-topology-conf pipewire-alsa systemd-timesyncd power-profiles-daemon usb-modeswitch
    fonts-noto-color-emoji unzip
    # las aplicaciones aprobadas que no van dentro de titan-desktop. Chrome lo pone «Primeros pasos»
    libreoffice-writer libreoffice-calc libreoffice-impress libreoffice-gtk3 libreoffice-l10n-es libreoffice-l10n-ca
    hunspell-es hyphen-es mythes-es fonts-liberation fonts-crosextra-carlito fonts-crosextra-caladea
    musickey radiokey podcastkey agendakey taskora torrentkey gitkey pythonkey visorstl pdfparade connorai chat-ligero kcd scrcpy titan-release
    # firmware de Wi-Fi, Bluetooth, sonido y gráficas, y arreglos de los procesadores: sin él, en un equipo real no habría red
    firmware-iwlwifi firmware-atheros firmware-ath9k-htc firmware-brcm80211 firmware-realtek firmware-mediatek firmware-libertas
    firmware-amd-graphics firmware-intel-graphics firmware-nvidia-graphics firmware-sof-signed firmware-intel-sound firmware-cirrus
    firmware-misc-nonfree intel-microcode amd64-microcode bluez-firmware wireless-regdb
)
echo "== sistema"
mkdir "$W/debs"; cp "$debs"/*.deb "$W/debs/"
# preguntas que harían los paquetes: el arranque de Secure Boot se mantiene al día también en EFI/BOOT
cat >"$W/respuestas" <<'R'
grub-efi-amd64 grub2/force_efi_extra_removable boolean true
grub-efi-amd64 grub2/update_nvram boolean false
locales locales/default_environment_locale select es_ES.UTF-8
locales locales/locales_to_be_generated multiselect ca_ES.UTF-8 UTF-8, en_GB.UTF-8 UTF-8, en_US.UTF-8 UTF-8, es_ES.UTF-8 UTF-8
keyboard-configuration keyboard-configuration/layoutcode string es
keyboard-configuration keyboard-configuration/xkb-keymap select es
tzdata tzdata/Areas select Europe
tzdata tzdata/Zones/Europe select Madrid
R
# nuestros paquetes, en un repositorio local que solo se usa para construir
(cd "$W/debs" && apt-ftparchive packages . >Packages && apt-ftparchive release . >"$W/Release" && mv "$W/Release" .)
chmod -R a+rX "$W/debs"
lista=$(IFS=,; echo "${paquetes[*]},titan-desktop")
mmdebstrap --mode=root --variant=important --include="$lista" \
    --essential-hook="chroot \"\$1\" debconf-set-selections <'$W/respuestas'" \
    forky "$R" \
    "deb [signed-by=/usr/share/keyrings/debian-archive-keyring.gpg] https://deb.debian.org/debian forky main contrib non-free-firmware" \
    "deb [trusted=yes] copy:$W/debs ./" >"$W/sistema.log" 2>&1 || { tail -30 "$W/sistema.log" >&2; exit 1; }

echo "== ajustes"
chroot "$R" dpkg --purge vim-tiny vim-common >/dev/null     # Debian lo trae de serie y sale en el menú; queda nano
"$repo/packaging/logos/construir.sh" "$W/logos" >/dev/null
cp -a "$W/logos/usr/share/plymouth/themes/linux-titan" "$R/usr/share/plymouth/themes/"
mkdir -p "$R/usr/share/grub/themes"; cp -a "$W/logos/usr/share/grub/themes/linux-titan" "$R/usr/share/grub/themes/"
cp -an "$W/logos/usr/share/icons/hicolor/." "$R/usr/share/icons/hicolor/"
chroot "$R" plymouth-set-default-theme linux-titan
printf '[zram0]\nzram-size = min(ram, 8192)\n' >"$R/etc/systemd/zram-generator.conf"
# gzip, lo de serie, tarda varios minutos en equipos lentos cada vez que se actualiza el núcleo
# Los drivers de gráficas se cargan ya desde el disco: con su firmware, el arranque pesaría 220 MB en vez de 70
printf 'compress="zstd"\nomit_drivers+=" amdgpu radeon nouveau i915 xe "\n' >"$R/etc/dracut.conf.d/10-titan.conf"
printf 'Oliba 14 \\n \\l\n\n' >"$R/etc/issue"
printf 'LANG=es_ES.UTF-8\n' >"$R/etc/locale.conf"
printf 'XKBMODEL="pc105"\nXKBLAYOUT="es"\nXKBVARIANT=""\nXKBOPTIONS=""\n' >"$R/etc/default/keyboard"
printf 'oliba\n' >"$R/etc/hostname"
printf '127.0.0.1 localhost\n::1 localhost ip6-localhost ip6-loopback\n' >"$R/etc/hosts"
install -Dm755 "$aqui/titan-vivo" "$R/usr/libexec/titan-vivo"
install -Dm644 "$aqui/titan-vivo.service" "$R/etc/systemd/system/titan-vivo.service"
chroot "$R" firewall-offline-cmd -q --zone=public --add-service=mdns    # firewalld se instala después de titan-desktop
chroot "$R" systemctl enable -q titan-vivo.service sddm.service NetworkManager.service firewalld.service
chroot "$R" systemctl set-default -q graphical.target
chroot "$R" passwd -l root >/dev/null
: >"$R/etc/machine-id"
# el origen de paquetes, en un solo archivo y sin nada del equipo que construye
printf 'Types: deb\nURIs: https://deb.debian.org/debian\nSuites: forky\nComponents: main contrib non-free-firmware\nSigned-By: /usr/share/keyrings/debian-archive-keyring.gpg\n' \
    >"$R/etc/apt/sources.list.d/debian.sources"
: >"$R/etc/apt/sources.list"
find "$R/etc/apt/sources.list.d" -name '*.list' -delete

echo "== arranque de la ISO"
nucleo=$(ls "$R/usr/lib/modules")
[ "$(wc -w <<<"$nucleo")" = 1 ] || { echo "Se esperaba un solo núcleo: $nucleo" >&2; exit 1; }
for d in proc sys dev; do mount --rbind "/$d" "$R/$d"; mount --make-rslave "$R/$d"; done
trap 'for d in proc sys dev; do umount -R -l "$R/$d" 2>/dev/null || true; done' EXIT
chroot "$R" dracut --force --quiet --no-hostonly --add "dmsquash-live overlayfs plymouth" --omit "network" \
    /boot/vivo.img "$nucleo"
mkdir "$W/iso/boot/vivo"
mv "$R/boot/vivo.img" "$W/iso/boot/vivo/initrd.img"
cp "$R/boot/vmlinuz-$nucleo" "$W/iso/boot/vivo/vmlinuz"
for d in proc sys dev; do umount -R -l "$R/$d"; done
trap - EXIT

opciones="root=live:CDLABEL=$ETIQUETA rd.live.image rd.live.overlay.overlayfs=1 quiet splash transparent_hugepage=madvise loglevel=3 vt.global_cursor_default=0 vt.default_red=15 vt.default_grn=15 vt.default_blu=19"
cp -a "$W/logos/usr/share/grub/themes" "$W/iso/boot/grub/"
mkdir -p "$W/iso/boot/grub/fonts"; cp "$R/usr/share/grub/unicode.pf2" "$W/iso/boot/grub/fonts/"
cat >"$W/iso/boot/grub/grub.cfg" <<G
search --no-floppy --set=root --label $ETIQUETA
# Con Secure Boot no se pueden cargar módulos sueltos, y «all_video» no va en el GRUB firmado
if [ "\$grub_platform" = pc ]; then insmod all_video; else insmod efi_gop; fi
insmod gfxterm
insmod gfxterm_background
insmod gfxmenu
insmod png
# Menú con el fondo de la animación, y sin cambiar de resolución hasta que entra la gráfica
if [ "\$grub_platform" = pc ]; then set gfxmode=1280x800,1024x768,auto; else set gfxmode=auto; fi
set gfxpayload=keep
if loadfont unicode; then
    terminal_output gfxterm
    background_color "#0f0f13"
    if [ -f /boot/grub/themes/linux-titan/theme.txt ]; then
        set theme=/boot/grub/themes/linux-titan/theme.txt
        # GRUB escribe «Booting…» al arrancar solo: en negro no se ve. Cada opción vuelve a encender el texto, por si hay un error
        set color_normal=black/black
    fi
fi
set timeout=5
set default=0
menuentry "Probar o instalar Oliba" {
    set color_normal=light-gray/black
    linux /boot/vivo/vmlinuz $opciones
    initrd /boot/vivo/initrd.img
}
menuentry "Probar o instalar Oliba (gráficos básicos)" {
    set color_normal=light-gray/black
    linux /boot/vivo/vmlinuz $opciones nomodeset
    initrd /boot/vivo/initrd.img
}
G
# UEFI: los archivos firmados por Debian. El de los CD (gcdx64) busca su menú en /boot/grub del propio disco.
cp "$R/usr/lib/shim/shimx64.efi.signed" "$W/iso/EFI/BOOT/BOOTX64.EFI"
cp "$R/usr/lib/shim/mmx64.efi.signed" "$W/iso/EFI/BOOT/mmx64.efi" 2>/dev/null || cp "$R/usr/lib/shim/mmx64.efi" "$W/iso/EFI/BOOT/"
cp "$R/usr/lib/grub/x86_64-efi-signed/gcdx64.efi.signed" "$W/iso/EFI/BOOT/grubx64.efi"
mkdir -p "$W/iso/boot/grub/x86_64-efi"
cp "$R"/usr/lib/grub/x86_64-efi/*.{mod,lst} "$W/iso/boot/grub/x86_64-efi/"
truncate -s 12M "$W/efi.img"
mkfs.fat -n EFI "$W/efi.img" >/dev/null
mcopy -s -i "$W/efi.img" "$W/iso/EFI" ::/
# BIOS
mkdir -p "$W/iso/boot/grub/i386-pc"
cp "$R"/usr/lib/grub/i386-pc/*.{mod,lst} "$W/iso/boot/grub/i386-pc/"
grub-mkimage -d "$R/usr/lib/grub/i386-pc" -O i386-pc-eltorito -p /boot/grub -o "$W/iso/boot/grub/bios.img" \
    biosdisk iso9660 part_gpt part_msdos search search_label normal configfile

echo "== compresión"
mksquashfs "$R" "$W/iso/LiveOS/squashfs.img" -comp zstd -Xcompression-level "${NIVEL:-15}" -b 1M -noappend -quiet -no-progress \
    -wildcards -e 'proc/*' 'sys/*' 'dev/*' 'run/*' 'tmp/*' 'var/tmp/*' 'var/cache/apt/archives/*.deb' 'var/cache/apt/*.bin' \
    'var/lib/apt/lists/*_*' 'var/log/*.log' 'var/log/apt/*' 'etc/ssh/ssh_host_*'
xorriso -as mkisofs -quiet -iso-level 3 -r -J -joliet-long -V "$ETIQUETA" -o "$salida" \
    --grub2-mbr "$R/usr/lib/grub/i386-pc/boot_hybrid.img" -partition_offset 16 --mbr-force-bootable \
    -append_partition 2 0xef "$W/efi.img" -appended_part_as_gpt \
    -b boot/grub/bios.img -no-emul-boot -boot-load-size 4 -boot-info-table --grub2-boot-info \
    -eltorito-alt-boot -e --interval:appended_partition_2:all:: -no-emul-boot "$W/iso"
ls -lh "$salida" "$W/iso/LiveOS/squashfs.img"
