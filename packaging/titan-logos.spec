%{!?titan_logos_dir:%global titan_logos_dir %{_sourcedir}/logos}

Name:           titan-logos
Version:        46.1.0
Release:        4%{?dist}
Summary:        Logos e imágenes de Oliba
License:        MIT
URL:            https://github.com/Madmanel/fedora-titan
BuildArch:      noarch
BuildRequires:  librsvg2-tools
BuildRequires:  ImageMagick
BuildRequires:  libicns-utils
Provides:       system-logos = %{version}-%{release}
Provides:       redhat-logos = %{version}-%{release}
Provides:       gnome-logos = %{version}-%{release}
Conflicts:      fedora-logos
Conflicts:      generic-logos

%description
Logo de Oliba en los formatos que buscan el sistema, el instalador y el arranque.
Sustituye a fedora-logos, que no se puede distribuir en una distribución derivada.

%package -n plymouth-theme-linux-titan
Summary:        Animación de arranque de Oliba
Requires:       plymouth-plugin-script
Requires:       plymouth-plugin-label
Requires:       plymouth-scripts

%description -n plymouth-theme-linux-titan
Una lechuza abre los ojos mientras carga el sistema. Para activarla:
plymouth-set-default-theme linux-titan -R

%install
%{titan_logos_dir}/construir.sh %{buildroot}

%files
%config(noreplace) %{_sysconfdir}/favicon.png
%{_datadir}/icons/hicolor/*/*/*
%{_datadir}/pixmaps/*
%dir %{_datadir}/anaconda
%{_datadir}/anaconda/boot/
%{_datadir}/anaconda/pixmaps/
%dir %{_datadir}/plymouth
%dir %{_datadir}/plymouth/themes
%{_datadir}/plymouth/themes/spinner/watermark.png

%files -n plymouth-theme-linux-titan
%{_datadir}/plymouth/themes/linux-titan/
%dir %{_datadir}/grub
%dir %{_datadir}/grub/themes
%{_datadir}/grub/themes/linux-titan/

%changelog
* Fri Dec 25 2026 Oliba <titan@localhost> - 46.1.0-4
- Logo nuevo, la lechuza con la luna, y animación de arranque en la que abre los ojos.

* Fri Dec 25 2026 Linux Titan <titan@localhost> - 46.1.0-3
- Menú de arranque con el logo y el mismo fondo que la animación.

* Thu Dec 24 2026 Linux Titan <titan@localhost> - 46.1.0-2
- La animación se vuelve a centrar y ajusta su tamaño si cambia la resolución durante el arranque.

* Thu Dec 24 2026 Linux Titan <titan@localhost> - 46.1.0-1
- Primera versión, con el logo aprobado y la animación de arranque.
