# kcd: habla con el móvil Android (protocolo KDE Connect). No está en Fedora.
# Se usa el commit siguiente a la 2.2.0 porque la 2.2.0 corta «Ver archivos» nada más montarlos.
%global commit 31bc32365f48fff9b95c0db09b3d1a3ccc9edd66
%global debug_package %{nil}

Name:           kcd
Version:        2.2.0
Release:        2.git31bc323%{?dist}
Summary:        Conexión con móviles Android por el protocolo de KDE Connect
License:        MIT
URL:            https://github.com/bethropolis/kcd
Source0:        %{url}/archive/%{commit}.tar.gz#/kcd-%{commit}.tar.gz
BuildRequires:  golang >= 1.26
BuildRequires:  systemd-rpm-macros
Recommends:     fuse-sshfs
Recommends:     wl-clipboard

%description
Servicio pequeño que recibe del móvil notificaciones, mensajes, archivos, portapapeles
y batería. Lo arranca el escritorio solo cuando hay un móvil emparejado.

%prep
%autosetup -n kcd-%{commit}

%build
export CGO_ENABLED=0 GOFLAGS="-trimpath -mod=readonly"
go build -ldflags "-s -w -X main.version=%{version}" -o kcd ./cmd/kcd

%install
install -Dm755 kcd %{buildroot}%{_bindir}/kcd
install -Dm644 packaging/kcd-pkg.service %{buildroot}%{_userunitdir}/kcd.service
install -Dm644 packaging/kcd-pkg.socket %{buildroot}%{_userunitdir}/kcd.socket

# Sin %%systemd_user_post a propósito: no se activa solo, lo arranca la app «Móvil»

%files
%license LICENSE
%{_bindir}/kcd
%{_userunitdir}/kcd.service
%{_userunitdir}/kcd.socket

%changelog
* Thu Dec 24 2026 Titan <titan@localhost> - 2.2.0-2
- Primer paquete para la app «Móvil»
