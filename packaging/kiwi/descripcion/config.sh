#!/bin/bash
# Ajustes de la imagen de demostración (se ejecuta dentro del sistema recién instalado)
set -euxo pipefail

# ---- Identidad: Oliba, a Fedora Remix (ID=fedora se mantiene por compatibilidad)
cat > /usr/lib/os-release <<'EOF'
NAME="Oliba"
VERSION="45"
RELEASE_TYPE=development
ID=fedora
VERSION_ID=45
PLATFORM_ID="platform:f45"
PRETTY_NAME="Oliba 45"
ANSI_COLOR="0;38;2;0;122;255"
LOGO=fedora-logo-icon
CPE_NAME="cpe:/o:fedoraproject:fedora:45"
DEFAULT_HOSTNAME="oliba"
HOME_URL="https://github.com/Madmanel/fedora-titan"
BUG_REPORT_URL="https://github.com/Madmanel/fedora-titan/issues"
VARIANT="Oliba"
VARIANT_ID=titan
EOF

# ---- Limpieza propia de cada equipo
echo uninitialized > /etc/machine-id
rm -f /var/lib/systemd/random-seed

# ---- Memoria: usar poco el intercambio
echo 'vm.swappiness = 10' > /etc/sysctl.d/90-titan-swappiness.conf

# ---- Sesión en vivo: usuario liveuser, entra solo en Titan
cat > /usr/libexec/livesys/sessions.d/livesys-titan <<'EOF'
#!/usr/bin/sh
# Sesión en vivo de Oliba
cat > /etc/sddm.conf.d/90-live.conf <<'SDDM'
[Autologin]
User=liveuser
Session=titan.desktop
SDDM
EOF
chmod 755 /usr/libexec/livesys/sessions.d/livesys-titan
echo 'livesys_session="titan"' > /etc/sysconfig/livesys

# ---- Solo la sesión Titan
find /usr/share/wayland-sessions /usr/share/xsessions -name '*.desktop' ! -name titan.desktop -delete 2>/dev/null || :

# ---- Dos capturas de pantalla personales que se colaron en el RPM de titan-desktop
rm -rf /usr/share/titan/backgrounds/imagenes/Capturas

# ---- RAM en reposo: el resto de recortes van en titan-desktop (desde la 1.3-28)
# Carpetas personales cifradas de systemd: Titan no las usa (4 MB). Solo en la ISO: en un Fedora
# ya instalado alguien puede estar usándolas.
systemctl mask systemd-homed.service systemd-userdbd.socket systemd-userdbd.service

# ---- Google Chrome: se instala desde el repositorio de Google (Tienda o primer arranque)
# El archivo del repositorio lo trae fedora-workstation-repositories, apagado; aquí solo se enciende
mkdir -p /etc/dnf/repos.override.d
printf '[google-chrome]\nenabled=1\n' > /etc/dnf/repos.override.d/50-titan.repo
dnf5 repo list --enabled | /usr/bin/grep -q google-chrome
cat > /usr/share/swcatalog/xml/google-chrome.xml <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<components version="0.14" origin="google-chrome">
  <component type="desktop">
    <id>google-chrome.desktop</id>
    <pkgname>google-chrome-stable</pkgname>
    <name>Google Chrome</name>
    <summary>Web browser by Google</summary>
    <summary xml:lang="es">Navegador web de Google</summary>
    <description><p>Web browser by Google, installed from its official repository.</p></description>
    <description xml:lang="es"><p>El navegador de Google, instalado desde su repositorio oficial.</p></description>
    <icon type="stock">google-chrome</icon>
    <categories><category>Network</category><category>WebBrowser</category></categories>
    <url type="homepage">https://www.google.com/chrome/</url>
    <launchable type="desktop-id">google-chrome.desktop</launchable>
  </component>
</components>
EOF

# ---- LibreOffice: abre directamente el documento, sin asistente de bienvenida ni consejos
cat > /usr/lib64/libreoffice/share/registry/titan.xcd <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<oor:data xmlns:oor="http://openoffice.org/2001/registry" xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
<dependency file="main"/>
<oor:component-data oor:package="org.openoffice" oor:name="Setup"><node oor:name="Product"><prop oor:name="ooSetupLastVersion"><value>26.8</value></prop><prop oor:name="WhatsNew"><value>false</value></prop><prop oor:name="WhatsNewDialog"><value>false</value></prop></node></oor:component-data>
<oor:component-data oor:package="org.openoffice.Office" oor:name="Common"><node oor:name="Misc"><prop oor:name="FirstRun"><value>false</value></prop><prop oor:name="ShowTipOfTheDay"><value>false</value></prop></node></oor:component-data>
</oor:data>
EOF

# ---- Animación de arranque (kiwi genera el initramfs después de este guion)
plymouth-set-default-theme linux-titan
# El menú de la ISO necesita un tipo de letra, y kiwi copia la carpeta del tema entera
cp /usr/share/grub/unicode.pf2 /usr/share/grub/themes/linux-titan/

passwd -d root
passwd -l root
systemctl set-default graphical.target
systemctl enable sddm.service NetworkManager.service livesys.service livesys-late.service

touch -r /usr /etc/.updated /var/.updated
