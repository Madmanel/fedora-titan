#!/bin/bash
# Construye Fedora-Titan-45-x86_64.iso a partir de iso-root/ y new-squashfs.img.
# Requiere: xorriso, implantisomd5 y la ISO original de Fedora LXQt 45 en el directorio de trabajo.
set -euo pipefail

REPO_DIR=$(cd "$(dirname "$0")/.." && pwd)
W="${TITAN_BUILD_DIR:-$HOME/Proyectos/fedora-titan-build}"
VERSION="${1:-$(cat "$REPO_DIR/VERSION")}"
ORIG="$W/Fedora-LXQt-Live-45-1.4.x86_64.iso"
ISO="$W/Fedora-Titan-45-x86_64.iso"
LABEL="Fedora-Titan-45"

[ -f "$W/new-squashfs.img" ] || { echo "Falta $W/new-squashfs.img (ejecuta remaster_root.sh como root)" >&2; exit 1; }
[ -f "$W/iso-root/boot/grub2/grub.cfg" ] || { echo "Falta el árbol extraído en $W/iso-root" >&2; exit 1; }
[ -f "$ORIG" ] || { echo "Falta la ISO base $ORIG" >&2; exit 1; }

cp -f "$W/new-squashfs.img" "$W/iso-root/LiveOS/squashfs.img"

CFG="$W/iso-root/boot/grub2/grub.cfg"
sed -i \
    -e 's/CDLABEL=Fedora-LXQt-Live-45/CDLABEL=Fedora-Titan-45/g' \
    -e 's/menuentry "Start Fedora-LXQt-Live"/menuentry "Iniciar Fedora Titan 45"/g' \
    -e 's/menuentry "Test this media & start Fedora-LXQt-Live"/menuentry "Probar el medio e iniciar Fedora Titan 45"/g' \
    -e 's/menuentry "Start Fedora-LXQt-Live in basic graphics mode"/menuentry "Iniciar Fedora Titan 45 (gráficos básicos)"/g' \
    "$CFG"

rm -f "$ISO"
xorriso \
    -outdev "$ISO" \
    -volid "$LABEL" \
    -boot_image grub grub2_mbr="--interval:imported_iso:0s-15s:zero_mbrpt,zero_gpt:'$ORIG'" \
    -boot_image any partition_table=on \
    -boot_image any partition_cyl_align=off \
    -boot_image any partition_offset=16 \
    -append_partition 2 28732ac11ff8d211ba4b00a0c93ec93b "--interval:imported_iso:4907960d-4969399d::'$ORIG'" \
    -boot_image any appended_part_as=gpt \
    -boot_image any iso_mbr_part_type=a2a0d0ebe5b9334487c068b6b72699c7 \
    -boot_image any cat_hidden=on \
    -boot_image grub bin_path='/boot/x86_64/loader/eltorito.img' \
    -boot_image any platform_id=0x00 \
    -boot_image any emul_type=no_emulation \
    -boot_image any load_size=2048 \
    -boot_image any boot_info_table=on \
    -boot_image grub grub2_boot_info=on \
    -boot_image any next \
    -boot_image any efi_path='--interval:appended_partition_2_start_1226990s_size_61440d:all::' \
    -boot_image any platform_id=0xef \
    -boot_image any emul_type=no_emulation \
    -map "$W/iso-root" / \
    -commit -end

implantisomd5 "$ISO" >/dev/null 2>&1 || true
ls -la "$ISO"
