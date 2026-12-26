#!/bin/bash
# maq.sh uefi|bios|sb DISCO [cd|usb ISO] : sb es UEFI con Secure Boot
H=$(dirname "$(readlink -f "$0")"); mkdir -p "${OLIBA_VM:=$HOME/.cache/oliba-vm}"; cd "$OLIBA_VM"
ulimit -c 0; O=/usr/share/edk2/ovmf
A=(-name oliba-prueba -enable-kvm -cpu host -smp 4 -m 4096 -vga virtio -display none -device qemu-xhci -device usb-tablet -device usb-kbd -audiodev none,id=s -device ich9-intel-hda -device hda-duplex,audiodev=s -nic user,model=virtio-net-pci -serial unix:consola.sock,server,nowait -qmp unix:qmp.sock,server,nowait -drive file=$2,format=raw,if=none,id=d,cache=unsafe -device virtio-blk-pci,drive=d,serial=PRUEBA,bootindex=1)
case $1 in
 bios) A+=(-machine q35);;
 uefi) A+=(-machine q35 -drive if=pflash,format=raw,readonly=on,file=$O/OVMF_CODE.fd -drive if=pflash,format=raw,file=$2.vars); [ -f $2.vars ] || cp $O/OVMF_VARS.fd $2.vars;;
 sb) A+=(-machine q35,smm=on -global driver=cfi.pflash01,property=secure,value=on -drive if=pflash,format=raw,readonly=on,file=$O/OVMF_CODE.secboot.fd -drive if=pflash,format=raw,file=$2.vars); [ -f $2.vars ] || cp $O/OVMF_VARS.secboot.fd $2.vars;;
esac
[ "$3" = cd ] && A+=(-drive file="$4",media=cdrom,if=none,id=c,readonly=on -device ide-cd,drive=c,bootindex=0)
[ "$3" = usb ] && A+=(-drive file="$4",format=raw,if=none,id=u,readonly=on -device usb-storage,drive=u,bootindex=0,removable=on)
exec nice -n 15 taskset -c 0-3 qemu-system-x86_64 "${A[@]}"
