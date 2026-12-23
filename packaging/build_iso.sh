#!/bin/bash
# Construye Fedora-Titan-45-x86_64.iso a partir de iso-root/ y new-squashfs.img.
# Mantiene el arranque híbrido de la ISO oficial de Fedora LXQt 45:
#   - El Torito BIOS (eltorito.img con grub2-boot-info) + UEFI (partición EFI adjunta)
#   - MBR híbrido + GPT (partición 2 EFI adjunta), válido para USB con dd/Media Writer
set -euo pipefail

REPO_DIR=$(cd "$(dirname "$0")/.." && pwd)
W="${TITAN_BUILD_DIR:-$(dirname "$REPO_DIR")/fedora-titan-build}"
VERSION="${1:-$(cat "$REPO_DIR/VERSION")}"
ORIG="$W/Fedora-LXQt-Live-45-1.4.x86_64.iso"
ISO="$W/Fedora-Titan-45-x86_64.iso"
LABEL="Fedora_Titan_45"     # etiqueta ISO 9660 / CDLABEL

[ -f "$W/new-squashfs.img" ] || { echo "Falta $W/new-squashfs.img (ejecuta finish_iso_root.sh como root)" >&2; exit 1; }
[ -f "$W/iso-root/boot/grub2/grub.cfg" ] || { echo "Falta el árbol extraído en $W/iso-root" >&2; exit 1; }
[ -f "$ORIG" ] || { echo "Falta la ISO base $ORIG" >&2; exit 1; }

cp -f "$W/new-squashfs.img" "$W/iso-root/LiveOS/squashfs.img"
sed -i -e "s/CDLABEL=[^ ]*/CDLABEL=${LABEL}/g" "$W/iso-root/boot/grub2/grub.cfg"

# Imagen EFI adjunta (partición 2 de la ISO original, LBA 4907960, 61440 sectores)
if [ ! -f "$W/efiboot.img" ]; then
    dd if="$ORIG" bs=512 skip=4907960 count=61440 of="$W/efiboot.img" status=none
fi
# Código MBR de GRUB2 (boot_hybrid.img de la propia ISO)
[ -f "$W/mbr.bin" ] || cp -f "$W/iso-root/boot/x86_64/loader/boot_hybrid.img" "$W/mbr.bin"

rm -f "$ISO"
xorriso \
    -outdev "$ISO" \
    -volid "$LABEL" \
    -map "$W/iso-root" / \
    -boot_image grub grub2_mbr="$W/mbr.bin" \
    -boot_image any partition_table=on \
    -boot_image any partition_cyl_align=off \
    -boot_image any partition_offset=16 \
    -append_partition 2 28732ac11ff8d211ba4b00a0c93ec93b "$W/efiboot.img" \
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
    -boot_image any efi_path='--interval:appended_partition_2:all::' \
    -boot_image any platform_id=0xef \
    -boot_image any emul_type=no_emulation \
    -commit -end

implantisomd5 "$ISO" >/dev/null 2>&1 || true
( cd "$W" && sha256sum "$(basename "$ISO")" > "$(basename "$ISO").sha256" )
ls -la "$ISO"
