#!/bin/bash
# Personaliza el rootfs EROFS de Fedora LXQt 45 y genera new-squashfs.img (ejecutar como root)
set -uo pipefail
# Espacio de nombres de montajes privado: nunca tocar los montajes de la sesión
if [ "${TITAN_ISO_NS:-}" != "1" ]; then
    exec env TITAN_ISO_NS=1 unshare -m --propagation private "$0" "$@"
fi

W="${TITAN_BUILD_DIR:-$(cd "$(dirname "$0")/../.." && pwd)/fedora-titan-build}"
R=$W/rootfs
L=$W/ero-k
U=$W/ov-upper
K=$W/ov-work
LOG=$W/remaster-root.log

log() { echo "== $(date '+%H:%M:%S') $* ==" | tee -a "$LOG"; }

: > "$LOG"

# limpiar montajes previos
for m in "$R/proc" "$R/sys" "$R/dev" "$R"; do
    mountpoint -q "$m" 2>/dev/null && umount -R "$m" 2>/dev/null || true
done
mountpoint -q "$L" 2>/dev/null && umount "$L" 2>/dev/null || true
for d in "$R" "$L" "$U" "$K"; do rm -rf "$d"; mkdir -p "$d"; done

cleanup() {
    set +e
    for m in "$R/proc" "$R/sys" "$R/dev" "$R"; do
        mountpoint -q "$m" && umount -R "$m" 2>/dev/null
    done
    mountpoint -q "$L" && umount "$L" 2>/dev/null
}
trap cleanup EXIT

log "montando EROFS original"
mount -t erofs -o loop,ro "$W/iso-root/LiveOS/squashfs.img" "$L" || { log "ERROR montando erofs"; exit 1; }
log "montando overlay"
mount -t overlay overlay -o "lowerdir=$L,upperdir=$U,workdir=$K" "$R" || { log "ERROR montando overlay"; exit 1; }

# DNS para dnf dentro del chroot
rm -f "$R/etc/resolv.conf"
cp /etc/resolv.conf "$R/etc/resolv.conf"

mount --rbind /proc "$R/proc"
mount --rbind /sys "$R/sys"
mount --rbind /dev "$R/dev"

log "instalando dependencias con dnf (chroot)"
PKGS="quickshell wayfire labwc python3-pyside6 python3-psutil papirus-icon-theme adwaita-sans-fonts adwaita-mono-fonts grim slurp wl-clipboard swayidle wlopm 7zip swaylock python3-dbus-next lxqt-qtplugin xdg-desktop-portal-wlr xdg-desktop-portal-gtk libnotify xdg-user-dirs xdg-utils python3-dbus python3-gobject flatpak dnf5daemon-server glibc-langpack-es glibc-langpack-ca glibc-langpack-en firewalld udisks2"
chroot "$R" /usr/bin/dnf install -y --setopt=install_weak_deps=False $PKGS >> "$W/rootfs-dnf.log" 2>&1
RC=$?
log "dnf dependencias rc=$RC"
if [ $RC -ne 0 ]; then
    log "ERROR en dnf; últimas líneas:"
    tail -15 "$W/rootfs-dnf.log" | tee -a "$LOG"
    exit 1
fi

log "instalando titan-desktop.rpm"
mkdir -p "$R/var/tmp/titan-rpms"
cp "$W/rpmbuild/RPMS/x86_64/titan-desktop-1.0-1.fc45.x86_64.rpm" "$R/var/tmp/titan-rpms/"
chroot "$R" /usr/bin/dnf install -y --nogpgcheck /var/tmp/titan-rpms/titan-desktop-1.0-1.fc45.x86_64.rpm >> "$W/rootfs-dnf.log" 2>&1
RC=$?
log "dnf titan-desktop rc=$RC"
if [ $RC -ne 0 ]; then
    log "ERROR instalando titan-desktop; últimas líneas:"
    tail -20 "$W/rootfs-dnf.log" | tee -a "$LOG"
    exit 1
fi
rm -rf "$R/var/tmp/titan-rpms"

log "etiquetas SELinux de ejemplo tras dnf:"
getfattr -n security.selinux "$R/usr/bin/quickshell" 2>&1 | tail -2 | tee -a "$LOG"

# ---------------------------------------------------------------- identidad
log "escribiendo identidad Oliba"
cat > "$R/usr/lib/os-release" <<'EOF'
NAME="Oliba"
VERSION="45"
RELEASE_TYPE=stable
ID=fedora
VERSION_ID=45
VERSION_CODENAME=""
PRETTY_NAME="Oliba 45"
ANSI_COLOR="0;38;2;60;110;180"
LOGO=fedora-logo-icon
CPE_NAME="cpe:/o:fedoraproject:fedora:45"
DEFAULT_HOSTNAME="oliba"
HOME_URL="https://fedoraproject.org/"
DOCUMENTATION_URL="https://docs.fedoraproject.org/en-US/fedora/f45/"
SUPPORT_URL="https://ask.fedoraproject.org/"
BUG_REPORT_URL="https://bugzilla.redhat.com/"
REDHAT_BUGZILLA_PRODUCT="Fedora"
REDHAT_BUGZILLA_PRODUCT_VERSION=45
REDHAT_SUPPORT_PRODUCT="Fedora"
REDHAT_SUPPORT_PRODUCT_VERSION=45
SUPPORT_END=2027-12-08
VARIANT="Oliba"
VARIANT_ID=titan
EOF

cat > "$R/etc/anaconda/profile.d/fedora-titan.conf" <<'EOF'
# Anaconda configuration file for Oliba.

[Profile]
profile_id = fedora-titan
base_profile = fedora

[Profile Detection]
os_id = fedora
variant_id = titan

[User Interface]
# Live spin default browser for the Web UI.
webui_web_engine = slitherer
EOF

# ---------------------------------------------------------------- live setup
log "configurando livesys para Oliba"
cat > "$R/usr/libexec/livesys/sessions.d/livesys-titan" <<'EOF'
#!/usr/bin/sh
#
# live-titan: Titan specific setup for livesys
#
DEFAULT_DESKTOP="titan.desktop"

# set up autologin for user liveuser
if [ -f /etc/sddm.conf ]; then
    sed -i 's/^#User=.*/User=liveuser/' /etc/sddm.conf
    sed -i "s/^#Session=.*/Session=${DEFAULT_DESKTOP}/" /etc/sddm.conf
    grep -q '^User=' /etc/sddm.conf || sed -i "/^\[Autologin\]/a User=liveuser" /etc/sddm.conf
    grep -q '^Session=' /etc/sddm.conf || sed -i "/^\[Autologin\]/a Session=${DEFAULT_DESKTOP}" /etc/sddm.conf
else
    printf '[Autologin]\nUser=liveuser\nSession=%s\n' "$DEFAULT_DESKTOP" > /etc/sddm.conf
fi

# show liveinst.desktop in menu and desktop folders
if [ -f /usr/share/applications/liveinst.desktop ]; then
    sed -i 's/NoDisplay=true/NoDisplay=false/' /usr/share/applications/liveinst.desktop
    mkdir -p /home/liveuser/Escritorio /home/liveuser/Desktop
    cp -a /usr/share/applications/liveinst.desktop /home/liveuser/Escritorio/ 2>/dev/null || :
    cp -a /usr/share/applications/liveinst.desktop /home/liveuser/Desktop/ 2>/dev/null || :
    chmod +x /home/liveuser/Escritorio/liveinst.desktop /home/liveuser/Desktop/liveinst.desktop 2>/dev/null || :
fi

# no updater applet in live environment
rm -f /etc/xdg/autostart/org.mageia.dnfdragora-updater.desktop
EOF
chmod 755 "$R/usr/libexec/livesys/sessions.d/livesys-titan"
printf 'livesys_session="titan"\n' > "$R/etc/sysconfig/livesys"

# ---------------------------------------------------------------- solo Titan
log "eliminando sesiones y autostart ajenos"
find "$R/usr/share/wayland-sessions" -maxdepth 1 -type f -name '*.desktop' ! -name 'titan.desktop' -delete 2>/dev/null || true
find "$R/usr/share/xsessions" -maxdepth 1 -type f -name '*.desktop' -delete 2>/dev/null || true
rm -f "$R"/etc/xdg/autostart/lxqt-*.desktop \
      "$R"/etc/xdg/autostart/xscreensaver-autostart.desktop \
      "$R"/etc/xdg/autostart/nm-applet.desktop \
      "$R"/etc/xdg/autostart/org.mageia.dnfdragora-updater.desktop \
      "$R"/etc/xdg/autostart/localsearch-3.desktop \
      "$R"/etc/xdg/autostart/geoclue-demo-agent.desktop

# ---------------------------------------------------------------- SELinux
log "re-etiquetando archivos nuevos (SELinux)"
chroot "$R" /usr/sbin/restorecon -RF \
    /usr/bin \
    /usr/lib/titan \
    /usr/lib64/titan \
    /usr/libexec/livesys \
    /usr/lib/python3.15/site-packages \
    /usr/lib/os-release \
    /usr/lib/sysctl.d \
    /usr/share/titan \
    /usr/share/lxstore \
    /usr/share/backgrounds \
    /usr/share/sddm/themes/titan \
    /usr/share/applications \
    /usr/share/wayland-sessions \
    /usr/share/icons/hicolor/scalable/apps \
    /usr/src/titan \
    /etc/sddm.conf.d \
    /etc/sysconfig \
    /etc/anaconda \
    >> "$W/rootfs-selinux.log" 2>&1 || log "aviso: restorecon devolvió error (ver rootfs-selinux.log)"

# ---------------------------------------------------------------- limpieza
log "limpiando cachés y temporales"
chroot "$R" /usr/bin/dnf clean all >> "$W/rootfs-dnf.log" 2>&1 || true
rm -rf "$R"/var/cache/dnf/* "$R"/var/cache/PackageKit/* "$R"/var/tmp/* "$R"/tmp/* 2>/dev/null || true
rm -rf "$R"/var/log/dnf* "$R"/var/log/hawkey* 2>/dev/null || true

# desmontar binds antes de empaquetar
umount -R "$R/proc" 2>/dev/null || true
umount -R "$R/sys" 2>/dev/null || true
umount -R "$R/dev" 2>/dev/null || true
rm -f "$R/etc/resolv.conf"

# ---------------------------------------------------------------- empaquetar EROFS
log "creando new-squashfs.img (EROFS lzma)"
OUT=$W/new-squashfs.img
rm -f "$OUT"
mkfs.erofs -zlzma --preserve-mtime -L "Oliba-45" "$OUT" "$R" > "$W/mkfs-erofs.log" 2>&1
RC=$?
log "mkfs.erofs rc=$RC"
if [ $RC -ne 0 ]; then
    tail -15 "$W/mkfs-erofs.log" | tee -a "$LOG"
    exit 1
fi
ls -la "$OUT" | tee -a "$LOG"
log "LISTO"
