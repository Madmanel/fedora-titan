#!/bin/bash
# Dentro de un contenedor de Fedora, con la carpeta de trabajo en /w: pone en win.img (90 GB, vacío) un Windows de mentira
dnf5 -y -q install gdisk ntfsprogs dosfstools mtools util-linux >/dev/null 2>&1; cd /w
sgdisk -Z win.img >/dev/null; sgdisk -n1:2048:+100M -t1:ef00 -c1:"EFI system partition" -n2:0:+16M -t2:0c01 -c2:"Microsoft reserved partition" -n3:0:+80G -t3:0700 -c3:"Basic data partition" -n4:0:0 -t4:2700 -c4:Recovery win.img
parte(){ sgdisk -i $1 win.img | sed -n "s/^$2 sector: \([0-9]*\).*/\1/p"; }
for n in 1 3 4; do i=$(parte $n First); f=$(parte $n Last); s=$(( (f-i+1)*512 )); truncate -s $s /tmp/p$n
 if [ $n = 1 ]; then mkfs.vfat -F32 /tmp/p1 >/dev/null; export MTOOLS_SKIP_CHECK=1; mmd -i /tmp/p1 ::/EFI ::/EFI/Microsoft ::/EFI/Microsoft/Boot; echo falso > b; mcopy -i /tmp/p1 b ::/EFI/Microsoft/Boot/bootmgfw.efi; mcopy -i /tmp/p1 b ::/EFI/Microsoft/Boot/BCD; rm b
 else mkntfs -F -Q -L $([ $n = 3 ] && echo Windows || echo Recovery) -s 512 -p $i -H 255 -S 63 /tmp/p$n >/dev/null 2>&1; mkdir -p /t; dd if=/dev/urandom of=/tmp/foto.bin bs=1M count=40 status=none; ntfscp -f /tmp/p$n /tmp/foto.bin foto-$n.bin 2>/dev/null; [ $n = 3 ] && ntfscp -f /tmp/p$n /etc/os-release explorer.exe 2>/dev/null; sha256sum /tmp/foto.bin >> sumas.txt; fi
 dd if=/tmp/p$n of=win.img bs=1M seek=$((i*512)) oflag=seek_bytes conv=notrunc,sparse status=none; done
sgdisk -p win.img | tail -6
