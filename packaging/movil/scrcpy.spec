# scrcpy: la pantalla y las aplicaciones del móvil en ventanas del PC. No está en Fedora.
# La parte que se ejecuta en el móvil (scrcpy-server) es la oficial ya compilada: hacerla aquí
# exigiría el SDK de Android.
%global debug_package %{nil}

Name:           scrcpy
Version:        5.2
Release:        1%{?dist}
Summary:        Pantalla y aplicaciones de un móvil Android en el PC
License:        Apache-2.0
URL:            https://github.com/Genymobile/scrcpy
Source0:        %{url}/archive/refs/tags/v%{version}.tar.gz#/scrcpy-%{version}.tar.gz
Source1:        %{url}/releases/download/v%{version}/scrcpy-server-v%{version}
BuildRequires:  gcc
BuildRequires:  meson >= 0.49
BuildRequires:  pkgconfig(libavcodec)
BuildRequires:  pkgconfig(libavdevice)
BuildRequires:  pkgconfig(libavformat)
BuildRequires:  pkgconfig(libavutil)
BuildRequires:  pkgconfig(libswresample)
BuildRequires:  pkgconfig(libdrm)
BuildRequires:  pkgconfig(libusb-1.0)
BuildRequires:  pkgconfig(libva-drm)
BuildRequires:  pkgconfig(sdl3)
Requires:       android-tools

%description
Muestra y maneja un móvil Android desde el PC, por cable o por la red, sin instalar
nada en el teléfono.

%prep
%autosetup -n scrcpy-%{version}

%build
%meson -Dprebuilt_server=%{SOURCE1}
%meson_build

%install
%meson_install
# Se abre desde la app «Móvil»: fuera del menú
rm -rf %{buildroot}%{_datadir}/applications

%files
%license LICENSE
%{_bindir}/scrcpy
%{_datadir}/scrcpy/
%{_datadir}/icons/hicolor/*/apps/*
%{_datadir}/bash-completion/completions/scrcpy
%{_datadir}/zsh/site-functions/_scrcpy
%{_mandir}/man1/scrcpy.1*

%changelog
* Thu Dec 24 2026 Oliba <oliba@localhost> - 5.2-1
- Primer paquete para la app «Móvil»
