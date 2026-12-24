Name:           maquinas
Version:        1.0
Release:        2%{?dist}
Summary:        Crear y usar máquinas virtuales con muy pocos pasos
License:        MIT
BuildArch:      noarch
Source0:        maquinas
Source1:        maquinas_motor.py
Source2:        maquinas_pantalla.py
Source3:        maquinas.desktop
Source4:        maquinas.svg
BuildRequires:  desktop-file-utils
Requires:       titan-desktop
Requires:       python3-pyside6
Requires:       python3-gobject
Requires:       hicolor-icon-theme
# Motor: libvirt en la sesión del usuario y QEMU, solo con las piezas que usa la aplicación
Requires:       libvirt-gobject
Requires:       libvirt-daemon-driver-qemu
Requires:       qemu-system-x86-core
Requires:       qemu-img
Requires:       qemu-char-spice
Requires:       qemu-audio-spice
Requires:       qemu-ui-spice-core
Requires:       qemu-ui-opengl
Requires:       qemu-device-display-qxl
Requires:       qemu-device-display-virtio-vga
Requires:       qemu-device-display-virtio-vga-gl
Requires:       qemu-device-usb-redirect
# Arranque UEFI y TPM (Windows 11)
Requires:       edk2-ovmf
Requires:       swtpm
# Pantalla, sonido y reconocer las ISO
Requires:       spice-glib
Requires:       gstreamer1-plugins-good
Requires:       libosinfo
Requires:       osinfo-db
# Mandar los discos a la papelera
Requires:       glib2
Requires:       xdg-user-dirs

%description
Elige una imagen ISO o descarga un sistema y úsalo dentro de una ventana, con sonido,
portapapeles compartido, dispositivos USB e instantáneas. Usa libvirt y QEMU/KVM en la
sesión del usuario: sin permisos de administrador y sin nada en marcha al cerrarla.

%prep
%build
%install
install -Dm644 %{SOURCE0} %{buildroot}%{_datadir}/maquinas/maquinas
install -m644 %{SOURCE1} %{SOURCE2} %{buildroot}%{_datadir}/maquinas/
install -Dm755 /dev/stdin %{buildroot}%{_libexecdir}/maquinas <<'FIN'
#!/bin/sh
exec /usr/bin/python3 -s /usr/share/maquinas/maquinas "$@"
FIN
install -Dm644 %{SOURCE3} %{buildroot}%{_datadir}/applications/maquinas.desktop
install -Dm644 %{SOURCE4} %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/maquinas.svg
sed -i '1{/^#!/d}' %{buildroot}%{_datadir}/maquinas/maquinas

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/maquinas.desktop

%files
%{_datadir}/maquinas
%{_libexecdir}/maquinas
%{_datadir}/applications/maquinas.desktop
%{_datadir}/icons/hicolor/scalable/apps/maquinas.svg
