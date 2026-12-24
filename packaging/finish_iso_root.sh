#!/bin/bash
# Actualiza titan-desktop a 1.1 en el rootfs ya personalizado y genera new-squashfs.img (lz4)
set -uo pipefail
# Ejecutar en un espacio de nombres de montajes privado para no tocar la sesión del escritorio
if [ "${TITAN_ISO_NS:-}" != "1" ]; then
    exec env TITAN_ISO_NS=1 unshare -m --propagation private "$0" "$@"
fi
W="${TITAN_BUILD_DIR:-$(cd "$(dirname "$0")/../.." && pwd)/fedora-titan-build}"
R=$W/rootfs
L=$W/ero-k
U=$W/ov-upper
K=$W/ov-work
LOG=$W/finish-iso.log
RPM=$W/rpmbuild/RPMS/x86_64/titan-desktop-1.2-1.fc45.x86_64.rpm
log() { echo "== $(date '+%H:%M:%S') $*" | tee -a "$LOG"; }
: > "$LOG"

for m in "$R/run" "$R/dev" "$R/sys" "$R/proc" "$R"; do mountpoint -q "$m" 2>/dev/null && umount -R "$m" 2>/dev/null || true; done
mountpoint -q "$L" 2>/dev/null && umount "$L" 2>/dev/null || true
mkdir -p "$R" "$L"
log "montando EROFS + overlay con el upper existente"
mount -t erofs -o loop,ro "$W/iso-root/LiveOS/squashfs.img" "$L" || { log "ERROR erofs"; exit 1; }
mount -t overlay overlay -o "lowerdir=$L,upperdir=$U,workdir=$K" "$R" || { log "ERROR overlay"; exit 1; }

cleanup() {
    set +e
    for m in "$R/run" "$R/dev" "$R/sys" "$R/proc" "$R"; do mountpoint -q "$m" && umount -R "$m" 2>/dev/null; done
    mountpoint -q "$L" && umount "$L" 2>/dev/null
}
trap cleanup EXIT

rm -f "$R/etc/resolv.conf"
cp /etc/resolv.conf "$R/etc/resolv.conf"
mount --rbind /proc "$R/proc"
mount --rbind /sys "$R/sys"
mount --rbind /dev "$R/dev"

log "instalando titan-desktop 1.2 en el rootfs"
cp -f "$RPM" "$R/var/tmp/titan-desktop-1.2.rpm"
chroot "$R" /usr/bin/dnf install -y --nogpgcheck /var/tmp/titan-desktop-1.2.rpm > "$W/finish-dnf.log" 2>&1
RC=$?
log "dnf rc=$RC"
if [ $RC -ne 0 ]; then tail -12 "$W/finish-dnf.log" | tee -a "$LOG"; exit 1; fi
rm -f "$R/var/tmp/titan-desktop-1.2.rpm"

log "re-etiquetando SELinux"
chroot "$R" /usr/sbin/restorecon -RF /usr/bin /usr/lib/titan /usr/lib64/titan /usr/lib/sysctl.d /usr/share/titan /usr/share/applications /usr/share/wayland-sessions /usr/share/icons/hicolor/scalable/apps /usr/share/sddm/themes/titan /usr/src/titan /etc/sddm.conf.d /usr/share/lxstore /usr/share/backgrounds >> "$W/finish-selinux.log" 2>&1 || true

log "limpiando"
chroot "$R" /usr/bin/dnf clean all >> "$W/finish-dnf.log" 2>&1 || true
rm -rf "$R"/var/cache/dnf/* "$R"/var/cache/PackageKit/* "$R"/var/tmp/* "$R"/tmp/* 2>/dev/null || true

umount -R "$R/proc" 2>/dev/null || true
umount -R "$R/sys" 2>/dev/null || true
umount -R "$R/dev" 2>/dev/null || true
rm -f "$R/etc/resolv.conf"

log "generando new-squashfs.img (EROFS lz4 rapido)"
rm -f "$W/new-squashfs.img"
mkfs.erofs -zlz4 --preserve-mtime -L "Fedora-Titan-45" "$W/new-squashfs.img" "$R" > "$W/mkfs-erofs.log" 2>&1
RC=$?
log "mkfs.erofs rc=$RC"
if [ $RC -ne 0 ]; then tail -10 "$W/mkfs-erofs.log" | tee -a "$LOG"; exit 1; fi
ls -la "$W/new-squashfs.img" | tee -a "$LOG"
log "LISTO"
