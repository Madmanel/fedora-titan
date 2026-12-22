%global appdir %{_datadir}/lxstore

Name:           lxstore
Version:        1.0.0
Release:        1%{?dist}
Summary:        Tienda de aplicaciones estilo GNOME Software para Fedora LXQt
License:        GPL-3.0-or-later
URL:            https://github.com/lxstore/lxstore
Source0:        %{name}-%{version}.tar.gz
BuildArch:      noarch

BuildRequires:  desktop-file-utils
BuildRequires:  python3-devel

Requires:       python3-pyside6
Requires:       python3-dbus
Requires:       python3-gobject
Requires:       flatpak
Requires:       appstream-data
Recommends:     dnf5daemon-server
Recommends:     gtk3

%description
Titan Store es una tienda de aplicaciones ligera y moderna para el escritorio
LXQt de Fedora, al estilo de GNOME Software. Reúne en una sola interfaz las
aplicaciones de Flathub, Fedora Flatpak y los repositorios RPM de Fedora
(a través de dnf5daemon): permite explorar por categorías, buscar, ver
capturas y detalles, instalar, desinstalar y mantener el sistema actualizado.

%prep
%autosetup -n %{name}-%{version}

%build
# Aplicación Python pura: no requiere compilación.

%install
install -d %{buildroot}%{_bindir}
install -d %{buildroot}%{appdir}
install -d %{buildroot}%{_datadir}/applications
install -d %{buildroot}%{_datadir}/icons/hicolor/scalable/apps

cp -r lxstore %{buildroot}%{appdir}/lxstore
find %{buildroot}%{appdir} -type d -name "__pycache__" -prune -exec rm -rf {} +

cat > %{buildroot}%{_bindir}/lxstore <<'EOF'
#!/bin/sh
export PYTHONPATH="%{appdir}${PYTHONPATH:+:$PYTHONPATH}"
exec python3 -m lxstore "$@"
EOF
chmod 0755 %{buildroot}%{_bindir}/lxstore

sed "s|^Exec=.*|Exec=%{_bindir}/lxstore|" data/lxstore.desktop \
    > %{buildroot}%{_datadir}/applications/lxstore.desktop
install -m 0644 data/lxstore.svg \
    %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/lxstore.svg

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/lxstore.desktop

%files
%license LICENSE
%doc README.md
%{_bindir}/lxstore
%{appdir}/lxstore
%{_datadir}/applications/lxstore.desktop
%{_datadir}/icons/hicolor/scalable/apps/lxstore.svg

%changelog
* Mon Dec 21 2026 Manel <manel@localhost> - 1.0.0-1
- Primera versión de Titan Store
