%global __os_install_post %{nil}
%global debug_package %{nil}
# Directorio con payload/ (lo pasa release.sh; por defecto, junto al repositorio)
%{!?oliba_build_dir:%global oliba_build_dir %{_sourcedir}/../..}

Name:           oliba-desktop
Version:        %{?oliba_version}%{!?oliba_version:1.0}
Release:        %{?oliba_release}%{!?oliba_release:1}%{?dist}
Summary:        Escritorio de Oliba para Fedora (Wayfire + Quickshell)
License:        MIT
BuildArch:      x86_64
Requires:       quickshell
# QtQuick.Effects, que usan la pantalla de entrada, la de bloqueo y el widget
Requires:       qt6-qtdeclarative >= 6.9
Requires:       wayfire
Requires:       bluez
Requires:       python3-pyside6
Requires:       python3-psutil
Requires:       papirus-icon-theme
# Papirus-Dark va en paquete aparte: sin él, en modo oscuro casi no se ven los iconos
Requires:       papirus-icon-theme-dark
Requires:       adwaita-sans-fonts
Requires:       adwaita-mono-fonts
Requires:       adwaita-cursor-theme
Requires:       grim
Requires:       slurp
Requires:       wl-clipboard
Requires:       swayidle
Requires:       wlopm
Requires:       7zip
Requires:       swaylock
Requires:       python3-dbus-next
Requires:       gnome-online-accounts
Requires:       rclone
Requires:       gnome-keyring-pam
Requires:       lxqt-qtplugin
Requires:       xdg-desktop-portal-wlr
Requires:       xdg-desktop-portal-gtk
Requires:       libnotify
# Explorador de archivos, con papelera, USB, móviles por cable y carpetas de red
Requires:       nautilus
Requires:       gvfs-mtp
Requires:       gvfs-smb
# Sin él, nuestras apps no pueden abrir un archivo de una carpeta de red
Requires:       gvfs-fuse
# sysctl: oliba-reserva.service
Requires:       procps-ng
Requires:       iproute
Requires:       xdg-user-dirs
Requires:       xdg-utils
Requires:       python3-dbus
Requires:       python3-gobject
Requires:       dnf5daemon-server
Requires:       flatpak
# dbus-update-activation-environment: sin ella no arrancan los portales
Requires:       dbus-tools
# Catálogo de aplicaciones de Fedora para la Tienda
Requires:       appstream-data
Requires:       udisks2
# Los idiomas del escritorio: castellano, catalán e inglés
Requires:       glibc-langpack-es
Requires:       glibc-langpack-ca
Requires:       glibc-langpack-en
# Corrector ortográfico de Correo y ConnorAi (oliba_corrector.py): castellano, catalán e inglés
Requires:       hunspell
Requires:       hunspell-es-ES
Requires:       hunspell-ca
Requires:       hunspell-en-US
Requires:       hunspell-en-GB
# Particiones
Requires:       polkit
Requires:       util-linux
Requires:       e2fsprogs
Requires:       btrfs-progs
Requires:       xfsprogs
Requires:       dosfstools
Requires:       exfatprogs
Requires:       ntfsprogs
Requires:       smartmontools
# Instalador: añade el sistema a la lista de arranque del equipo (UEFI)
Requires:       efibootmgr
# Vídeos
Requires:       mpv-libs
# Móvil Android: kcd (conexión), scrcpy (pantalla y apps) y sshfs (ver sus archivos).
# kcd y scrcpy no están en Fedora: se construyen con packaging/movil/construir.sh
Requires:       kcd
Requires:       scrcpy
Requires:       android-tools
Requires:       fuse-sshfs
# Escritorio remoto: RDP, VNC, SSH y contraseñas en el llavero (secret-tool)
Requires:       freerdp-libs
Requires:       libwinpr
Requires:       libvncserver
Requires:       openssh-clients
Requires:       libsecret
# Primeros pasos: clave con la que se comprueba RPM Fusion antes de añadirlo
Requires:       distribution-gpg-keys
# USB de arranque (wimlib: instaladores de Windows con install.wim de más de 4 GB)
Requires:       wimlib-utils
# Hardware: nombres de los dispositivos y firmware del fabricante (fwupd se despierta solo al buscar)
Requires:       hwdata
Requires:       fwupd

# Antes se llamaba titan-desktop. A propósito no lleva «Provides: titan-desktop»: las apps que lo pidan son anteriores al
# cambio de nombre y no encontrarían lo que buscan; así dnf avisa y no deja actualizar a medias
Obsoletes:      titan-desktop < 1.4

%description
Escritorio de Oliba: shell Quickshell (panel, lanzador, widget nativo, notificaciones,
pantalla de bloqueo), aplicaciones propias (Archivos, Terminal, Calculadora, Bloc de
notas, Visor de imágenes, Visor de PDF, Compresor, Captura, Monitor, Volumen, Tienda,
Centro de control, Correo, Escritorio remoto, Red, Cortafuegos, Bluetooth y sesión Wayfire con esquinas redondeadas y efectos.

%install
mkdir -p %{buildroot}
cp -a %{oliba_build_dir}/payload/. %{buildroot}/

%pre
[ -e /usr/share/wayland-sessions/titan.desktop ] && touch /run/oliba-traslado || :

%post
gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor 2>/dev/null || :
update-desktop-database -q /usr/share/applications 2>/dev/null || :
# fwupd se instala antes que este paquete: se le aplica aquí 80-oliba-hardware.preset
systemctl --no-reload preset fwupd-refresh.timer &>/dev/null || :
systemctl stop fwupd-refresh.timer &>/dev/null || :
# fwupd se cierra solo a los 5 minutos, salvo si tardó más de medio segundo en arrancar: entonces se
# quedaba siempre abierto (50 MB). Si alguien ya ha elegido un valor, se respeta
_f=/etc/fwupd/fwupd.conf
if [ -f $_f ] && ! grep -q '^IdleInhibitStartupThreshold' $_f; then
    sed -i '/^\[fwupd\]/a IdleInhibitStartupThreshold=0' $_f || :
fi

%postun
gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor 2>/dev/null || :
update-desktop-database -q /usr/share/applications 2>/dev/null || :

%posttrans
if [ -e /run/oliba-traslado ]; then rm -f /run/oliba-traslado; nuevo=nuevo; else nuevo=; fi
/usr/libexec/oliba-traslado-sistema escritorio $nuevo || :

%files -f %{_sourcedir}/files.list
%config(noreplace) /etc/sddm.conf.d/oliba.conf

%changelog
* Tue Dec 22 2026 Oliba <oliba@localhost> - 1.0-1
- Primera versión del escritorio
