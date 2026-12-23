%global debug_package %{nil}
Name:           titan-release
Version:        45
Release:        1%{?dist}
Summary:        Identidad de la distribución Fedora Titan
License:        MIT
BuildArch:      noarch
URL:            https://github.com/Madmanel/fedora-titan
Provides:       system-release
Provides:       system-release(45)
Provides:       fedora-release = 45-14
Provides:       fedora-release-identity = 45-14
Provides:       fedora-release-variant = 45-14
Provides:       titan-release = 45-1
Conflicts:      fedora-release-identity-lxqt
Conflicts:      fedora-release-lxqt
Obsoletes:      fedora-release-identity-lxqt < 45-15
Obsoletes:      fedora-release-lxqt < 45-15

%description
Release e identidad de Fedora Titan, escritorio propio sobre Wayfire y Quickshell.

%install
mkdir -p %{buildroot}%{_prefix}/lib
install -m 0644 %{_sourcedir}/os-release %{buildroot}%{_prefix}/lib/os-release

%files
%{_prefix}/lib/os-release
