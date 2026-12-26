%{!?oliba_logos_dir:%global oliba_logos_dir %{_sourcedir}/logos}

Name:           oliba-logos
Version:        46.1.0
Release:        5%{?dist}
Summary:        Logos e imágenes de Oliba
License:        MIT
BuildArch:      noarch
BuildRequires:  librsvg2-tools
BuildRequires:  ImageMagick
BuildRequires:  libicns-utils
Provides:       system-logos = %{version}-%{release}
Provides:       redhat-logos = %{version}-%{release}
Provides:       gnome-logos = %{version}-%{release}
# Antes se llamaba titan-logos
Obsoletes:      titan-logos < 46.1.0-5
Conflicts:      fedora-logos
Conflicts:      generic-logos

%description
Logo de Oliba en los formatos que buscan el sistema, el instalador y el arranque.
Sustituye a fedora-logos, que no se puede distribuir en una distribución derivada.

%package -n plymouth-theme-oliba
Summary:        Animación de arranque de Oliba
Requires:       plymouth-plugin-script
Requires:       plymouth-plugin-label
Requires:       plymouth-scripts
Obsoletes:      plymouth-theme-linux-titan < 46.1.0-5

%description -n plymouth-theme-oliba
Una lechuza abre los ojos mientras carga el sistema. Para activarla:
plymouth-set-default-theme oliba -R

%install
%{oliba_logos_dir}/construir.sh %{buildroot}

# Quien viene de la versión con el nombre antiguo tenía puesta esa animación, que ya no existe
%posttrans -n plymouth-theme-oliba
[ -x /usr/libexec/oliba-traslado-sistema ] && /usr/libexec/oliba-traslado-sistema animacion || :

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

%files -n plymouth-theme-oliba
%{_datadir}/plymouth/themes/oliba/
%dir %{_datadir}/grub
%dir %{_datadir}/grub/themes
%{_datadir}/grub/themes/oliba/

%changelog
* Sat Dec 26 2026 Oliba <oliba@localhost> - 46.1.0-5
- El paquete, el tema de arranque y los iconos pasan a llamarse «oliba».

* Fri Dec 25 2026 Oliba <oliba@localhost> - 46.1.0-4
- Logo nuevo, la lechuza con la luna, y animación de arranque en la que abre los ojos.

* Fri Dec 25 2026 Oliba <oliba@localhost> - 46.1.0-3
- Menú de arranque con el logo y el mismo fondo que la animación.

* Thu Dec 24 2026 Oliba <oliba@localhost> - 46.1.0-2
- La animación se vuelve a centrar y ajusta su tamaño si cambia la resolución durante el arranque.

* Thu Dec 24 2026 Oliba <oliba@localhost> - 46.1.0-1
- Primera versión, con el logo aprobado y la animación de arranque.
