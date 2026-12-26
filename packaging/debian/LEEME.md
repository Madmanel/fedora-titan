# Oliba sobre Debian

La versión de Debian va sobre **Debian 14 (forky)**, en paralelo con la de Fedora y sin cambiarla.
Más abajo está la primera prueba, sobre Debian 13.

## Debian 14: construirlo

Dentro de un Debian 14, con `TRABAJO` como carpeta de trabajo:

1. Wayfire 0.11. Debian 14 no lo trae, así que el paquete es nuestro. `wayfire/preparar.sh CARPETA` deja listos los
   fuentes de `wf-config` y `wayfire` a partir del empaquetado que tenía Debian (lo que hay que bajar está al
   principio del guion). Después, primero en `wf-config-0.11.0` y luego en `wayfire-0.11.0`:
   `apt-get build-dep .`, `dpkg-buildpackage -b -uc -us`, e instalar sus paquetes antes de seguir.
2. `OLIBA_BUILD_DIR=TRABAJO packaging/build_wayfire_plugins.sh`. Es el mismo guion que en Fedora: elige el código
   según la versión de Wayfire instalada.
3. `desktop/src/remoto/compilar.sh TRABAJO/motores`
4. `packaging/debian/construir_deb.sh 1.3-51+deb1 TRABAJO`. Compila la extensión de Nautilus: `apt install gcc pkg-config
   libnautilus-extension-dev libgtk-4-dev`
5. `sudo apt install ./libwf-config1_*.deb ./libwf-utils0t64_*.deb ./wayfire_*.deb ./oliba-desktop_*.deb`

Todo lo demás sale de Debian 14: Quickshell 0.3.2, PySide6 6.11, FreeRDP 3.34, wlroots 0.20 y Adwaita Sans.

### Los plugins con Wayfire 0.11

La 0.11 usa coordenadas con decimales y otra API, y no compila el código de la 0.10.

- `rounded-corners`: un solo archivo, con la diferencia detrás de `OLIBA_WAYFIRE_011`.
- `decoration`: `src/` es la 0.10 (Fedora) y `src-0.11/` la 0.11. **Un cambio en la barra de título hay que hacerlo en
  las dos** hasta que Fedora pase a la 0.11; entonces se borra `src/`.
- En `src-0.11/` no está el rodeo del cursor de redimensionar (`update_cursor(true)`): el fallo de la 0.10.1 está
  corregido en `src/core/seat/cursor.cpp`.
- La 0.11 maximiza en vertical u horizontal con los botones central y derecho. Se ha quitado, para que se comporte
  como en Fedora. El tamaño del título sigue fijo y no usa la opción nueva `font_scale`.

### Comprobado (24-12-2026, máquina virtual, oliba-desktop 1.3-36)

- Wayfire 0.11: pasan sus 19 pruebas. Los dos plugins compilan aquí y también con Wayfire 0.10 y wlroots 0.19.
- RAM en reposo a los 3 minutos, 4 GB, 1920x1080, virtio con 3D, `free -m`: **423 MB** con la 1.3-43+deb1 instalada
  desde la ISO. Eran 488: el núcleo de Debian usa páginas grandes para todo, y el de Fedora solo para quien las pide. Lo
  iguala `grub-oliba.cfg` (opción de arranque; escribirlo en `/sys` en marcha aumenta la reserva del núcleo). Ojo al repetirlo: QEMU
  pone la pantalla del tamaño de su ventana, y a 640x480 salen unos 35 MB menos (seguramente, los 435 que se dieron antes).
  Mirarlo en `/sys/kernel/debug/dri/*/framebuffer`.
- Abren las 20 apps. Van el menú, maximizar, mover, estirar por la esquina, las flechas de los bordes (también al
  volver desde la app), el modo oscuro con la app abierta, el bloqueo a los 10 minutos y el desbloqueo.
- Sin probar: equipo real, Wi-Fi, Bluetooth, sonido, impresión, suspensión, Captura, táctil.

### Sin tarjeta gráfica

`libdecoration.so` espera a que termine el dibujo cuando lo hace el procesador (llvmpipe). En Fedora arregla una imagen a
trozos; en Debian, con la 1.3-52+deb2 en una máquina virtual sin 3D, ese fallo no se ha podido reproducir (33 capturas
arrastrando una ventana, todas enteras), y con el arreglo tampoco sale (24). Al cambiar los plugins hay que repetir el paso 2.

### Archivos (Nautilus)

Es el Nautilus de Debian, sin modificar; el aspecto y «Abrir en el terminal» son los mismos que en Fedora. Suma unos
92 MB en disco. Aquí hay que pedir aparte lo que Debian da como «recomendado» o no trae:

- `gvfs-fuse`: sin él, nuestras apps no pueden abrir un archivo de una carpeta de red (se abría con LibreOffice).
- `libmtp-runtime`, con el que udev reconoce los móviles por cable.
- `avahi-daemon` y `libnss-mdns`, para ver los equipos de la red y abrir direcciones `.local`. El cortafuegos de Debian
  no deja pasar mDNS y el de Fedora sí: lo permiten `postinst` y `construir_iso.sh`.

### Tienda, desinstalar y Primeros pasos

Son los mismos programas que en Fedora. En la Tienda, `lxstore/lxstore/motor.py` detecta el sistema y elige el
ayudante, `dnf_helper.py` o `apt_helper.py`, que aceptan las mismas órdenes y devuelven los mismos eventos. Los nombres
internos «dnf» significan «paquetes del sistema» en los dos.

- Lo que cambia el sistema lo hace `/usr/libexec/oliba-apt-helper` como administrador (`packaging/debian/tienda/`). No
  quita `oliba-desktop`, Wayfire ni lo esencial, y al instalar no quita otros programas. Registro:
  `/var/log/oliba-tienda.log`.
- `oliba-app-remove` (Desinstalar del menú) y «Primeros pasos» usan ese mismo ayudante. Que exista es también la señal
  que usan las demás apps para saber que están en Debian.
- «Primeros pasos» solo ofrece Chrome: el ffmpeg de Debian ya trae H.264, H.265 y AAC. Escribe los mismos archivos de
  repositorio que el paquete de Google, para que este los sustituya y no los duplique.
- `LXSTORE_MOTOR=apt|dnf` fuerza un motor en las pruebas (`lxstore/tests`).

Comprobado con la 1.3-37 en la máquina virtual: buscar, instalar y cancelar en la Tienda, desinstalar desde el menú, y
«Primeros pasos» al arrancar, sin conexión, con una firma falsa, cancelando e instalando. **Chrome, solo con un
repositorio de prueba**: desde la nube no se llega a dl.google.com.

### Cortafuegos

Debian pide la contraseña hasta para leer el estado; lo permite la misma regla que en Fedora
(`desktop/polkit/org.oliba.cortafuegos.rules`). Además, desde firewalld 2.5 `firewall-cmd --state` pide permiso de administrador en cualquier distribución: las apps usan
`--get-default-zone` para saber si está encendido.

### Hardware

La misma página que en Fedora. `oliba_hardware.py` elige los nombres de paquetes (`FIRMWARE_DEBIAN`) y el ayudante usa
`HardwareDebian`, que instala con el motor apt de la Tienda, sin paquetes recomendados.

- NVIDIA: el driver 550 de Debian, con `nvidia-kernel-dkms`. Vale de la serie GTX 900 (y GTX 750) a la RTX 40; a las
  RTX 50 no se les ofrece, porque son posteriores. **Debian lo trae con `modeset` apagado y bloquea el libre**: sin
  `/etc/modprobe.d/oliba-nvidia.conf`, que pone el ayudante, el escritorio no arrancaría.
- Broadcom: `broadcom-sta-dkms`. Al quitarlo hay que purgarlo, porque su configuración bloquea los drivers libres.
- Al volver al driver libre se nombran también los paquetes de `NVIDIA_RESTOS`: apt los conserva aunque nadie los use.
- dkms crea la clave de Secure Boot y firma los drivers (`/var/lib/dkms/mok.pub`); la página pide aprobarla.
- Si faltan secciones de Debian (`non-free`…), se añaden en `/etc/apt/sources.list.d/oliba-drivers.sources`.
- `postinst` hace lo mismo que el `%post` del RPM: fwupd solo se despierta al buscar.

Comprobado con el núcleo 7.3.9, en un disco de máquina virtual y con los aparatos fingidos: instalar NVIDIA (unos 4
minutos), Broadcom y un firmware, arrancar después, pedir la clave, volver al libre, y deshacerlo si no compila.
También la pantalla azul de Secure Boot, hasta que el driver firmado carga. **Sin probar con una gráfica o una Wi-Fi de
verdad**, ni actualizar firmware de placa.

### Instalador e ISO

`iso/construir_iso.sh DEBS TRABAJO SALIDA.iso` hace la imagen, en un Debian 14 y como administrador. Con `NIVEL=3`
comprime menos y tarda menos, para pruebas. Usa dracut y `LiveOS/squashfs.img`, como la de Fedora: así el Instalador
encuentra el sistema limpio en `/run/rootfsbase` en las dos.

- El motor (`desktop/bin/oliba_instalador.py`) es el mismo. Lo distinto está en las funciones acabadas en `_debian` y
  `_fedora`, y en los nombres de `CARPETA_EFI`, `GRUB`, `INITRD` y `ADMIN`.
- `iso/oliba-vivo` crea en cada arranque el usuario `liveuser`; el Instalador lo quita del sistema instalado.
- Arranque firmado de Debian (shim y GRUB): vale con Secure Boot. La carpeta de la EFI tiene que llamarse `debian`.
- Lleva el firmware de Wi-Fi, Bluetooth, sonido y gráficas (unos 500 MB más). Los drivers de gráficas no van en el arranque
  (`omit_drivers` en `/etc/dracut.conf.d/10-oliba.conf`): con su firmware pasaría de 70 a 220 MB, en la ISO y en cada núcleo
  instalado. Se cargan enseguida, ya desde el disco.
- `mmdebstrap` no instala los paquetes «recomendados», y varios no se echan en falta en una máquina virtual: `wpasupplicant`
  (sin él no hay Wi-Fi), `alsa-ucm-conf` (sonido de muchos portátiles), `systemd-timesyncd` (la hora) y `power-profiles-daemon`.
  Van en la lista de `construir_iso.sh`; al añadir algo de hardware, mirar qué recomienda. Falta `cups` (impresión).
- Instalada junto a un Windows simulado (EFI, MSR, NTFS y recuperación): sus archivos y particiones quedan idénticos y los dos
  arrancan desde el menú. Con un Windows de verdad, sin probar.
- Wi-Fi comprobado con `mac80211_hwsim` (dos antenas simuladas): ve la red y se conecta con contraseña.
- En QEMU sin KVM, usar `-cpu Nehalem`: con `-cpu max` el dibujado por software se cae (hilos de llvmpipe).

Comprobado con la 1.3-39, solo en máquina virtual: instalar en un disco vacío y arrancar después sin la ISO, en UEFI con
Secure Boot y en BIOS. Entrada automática, idioma, teclado, usuario y discos correctos; ningún servicio con fallos.
`tests/probar_instalador.py`, 6 de 6 en Debian. **Sin probar**: eligiendo la partición con el arranque de
Debian, y el motor en una ISO de Fedora después de separarlo.

Repetido el 26-12-2026 con la 1.3-51+deb1, la primera ISO con los nombres `oliba-*`: en vivo e instalada en un disco vacío (UEFI) con
la ventana del Instalador. 417 MB en reposo a los 5 minutos, ningún servicio con fallos y las aplicaciones abren con un usuario
normal. **Probar siempre también una cuenta nueva**: el arreglo de `~/.cache` en `oliba-session` salió de ahí, y al actualizar no se veía.

### Arranque sin saltos

El diseño está en `packaging/arranque/LEEME.md`. Lo propio de Debian: `grub-oliba.cfg` pone las opciones del núcleo, quita
«Loading Linux…», pasa a español las entradas y pone el tema con el logo, que en un sistema instalado solo se ve si hay otro
además de este. `grub-mkconfig` no tiene opciones para eso: se le da una copia corregida de `/etc/grub.d` en
`/run/oliba-grub.d`. Los archivos de Debian no se tocan. No ejecutar dos `update-grub` a la vez: se pierde la entrada de Windows.

Junto a otro sistema, el menú enseña solo los sistemas. «Opciones avanzadas» (los núcleos anteriores) aparece cuando el último
arranque no terminó, y el menú espera entonces 10 segundos, aunque no haya otro sistema. Es el `recordfail` de GRUB, que Debian
trae apagado. Para probarlo: apagar de golpe la máquina virtual durante la animación.

### La pantalla de entrada

SDDM va sobre Weston (`sddm-oliba.conf` y `desktop/arranque/oliba-entrada`, el mismo que en Fedora). Con Xorg, lo de serie en Debian, el servidor se queda
abierto toda la sesión al entrar con contraseña: 50 MB. Weston no lee el teclado del sistema: `oliba-entrada` se lo pasa.
Con la 1.3-50+deb1, instalada desde la ISO y entrando con contraseña, 397 MB en reposo a 1920x1080 a los 5 minutos.

### Idiomas

Los textos y cómo añadirlos: `packaging/idiomas/idiomas.py`. Lo propio de Debian (`tienda/`, la parte de `apt`) está en la misma
lista. Debian solo lleva hechos los idiomas que se piden: el `postinst`, la ISO y el instalador hacen `es_ES`, `ca_ES`, `en_GB` y
`en_US`. Además Debian prohíbe por D-Bus cambiar el idioma con `localectl`, que es lo que usa el Centro de control:
`dbus-idioma.conf` permite solo eso, con la contraseña de siempre. El menú de arranque coge el idioma en el siguiente `update-grub`.

### Las demás aplicaciones

- `movil/construir.sh DESTINO` hace los .deb de kcd y scrcpy, con las mismas versiones que en Fedora. Debian trae scrcpy
  5.0.1, que no vale: Móvil usa `--vd-name`, y ese paquete descarga la parte del teléfono al instalarse.
- `apps/rpm_a_deb.sh DESTINO *.rpm` pasa a .deb los RPM de `packaging/suite` (Música, Radio, Podcast, Agenda, Taskora,
  Torrent, Git, Python, Visor STL, PdfParade) y los de ConnorAi y Chat (su motor web, 210 MB, es el mismo que ya lleva ConnorAi). Su código sale del disco SuiteKey, así que hacen falta los
  RPM ya construidos. Debian reparte Qt en muchos paquetes: lo que use una app nueva va en la tabla del guion.
- Writer, Calc e Impress son los de Debian, con `libreoffice-gtk3` para que sigan el tema del escritorio.
- Firefox: los ajustes van en `/etc/firefox-esr`. En Debian `/usr/lib/firefox-esr/browser/defaults` es un enlace, y un
  archivo puesto ahí lo tapa: Firefox pierde sus ajustes de serie y sale en inglés.
- La ISO los lleva todos: sus .deb van en la misma carpeta que `oliba-desktop`.

### El nombre

La distribución se llama Oliba; los nombres internos (`oliba-*`, tema `oliba`) no cambian. `release/construir.sh 14-1
DESTINO` hace `oliba-release`, que pone nuestro `/usr/lib/os-release` con `dpkg-divert`: el de Debian queda en
`os-release.debian` y sus actualizaciones no lo pisan. `ID=debian` y `VERSION_CODENAME` no se tocan: los usan apt y la Tienda.

### Falta

Impresión, Adwaita Mono, repositorio apt firmado y probar en un equipo real.

# Prueba sobre Debian 13 (24-12-2026)

Prueba para decidir si merece la pena una base Debian. **No cambia nada de la versión de Fedora.**
Probado en una máquina virtual sin aceleración de CPU, con código de la rama `claude/version-1.3-31` (554726a).

## Piezas que no salen de Debian 13

| Pieza | En Debian 13 | Lo que se ha hecho |
|---|---|---|
| Wayfire | 0.9.0 | 0.10.0 de Debian sid, recompilado sin cambios (con wlroots 0.19.3 y wf-config 0.10.0) |
| Quickshell | no está | 0.3.0 de `trixie-backports` |
| FreeRDP | 3.15, demasiado antiguo para `rdp.c` | 3.34 de `trixie-backports` |
| Adwaita Sans | no está | paquete `fonts-adwaita-sans` de Debian 14 |
| Adwaita Mono | no está en ninguna versión | sin resolver |
| kcd y scrcpy (Móvil) | no están | sin hacer |

## Repetirla

En un Debian 13 con `trixie-backports`:

1. Bajar de `pool/main/w/` de deb.debian.org los fuentes `wlroots 0.19.3-1`, `wf-config 0.10.0-1` y
   `wayfire 0.10.0-1`. En ese orden: `apt-get build-dep ./carpeta`, `dpkg-buildpackage -b -uc -us` e
   instalar los paquetes `-dev` antes de pasar al siguiente. Unos 4 minutos con 4 hilos.
2. Compilar `desktop/wayfire/rounded-corners` con meson, y `desktop/wayfire/decoration/src` como módulo
   compartido con el `config.h` que genera la compilación de Wayfire. Dejar los dos `.so` en `TRABAJO/wayfire/`.
3. `desktop/src/remoto/compilar.sh TRABAJO/motores` (con `freerdp3-dev` y `libwinpr3-dev` de backports).
4. `packaging/debian/construir_deb.sh 1.3-33 TRABAJO`
5. `sudo apt install ./oliba-desktop_*.deb` junto con los paquetes del paso 1 y `fonts-adwaita-sans`.

## Diferencias que hubo que salvar

- Los módulos QML van en paquetes sueltos (`qml6-module-*`): sin ellos el escritorio no arranca.
- Qt 6.8 no entiende la descripción de fuente que escribe Qt 6.11 en `lxqt.conf`.
- `QPdfSearchModel.statusChanged` no existe en PySide6 6.8: el visor de PDF se cerraba al abrir.

`construir_deb.sh` corrige las dos últimas al empaquetar. Sin corregir:

- El Cortafuegos sale como «firewalld sin respuesta»: en Debian leer su estado pide contraseña. Trae la otra
  política (`org.fedoraproject.FirewallD1.desktop.policy.choice`); parece bastar con elegirla, sin comprobar.
- Vídeos avisa de que no puede impedir que se apague la pantalla.

## Medidas

RAM en reposo a los 3 minutos, 4 GB, 1920x1080, virtio con 3D, `free -m`: 447 MB (Fedora, 1.3-28: 441).
Comprobado: arranque, sesión, menú, bloqueo y desbloqueo, modo oscuro y 20 apps abiertas. Sin probar: equipo real,
Wi-Fi, Bluetooth, sonido, impresión, suspensión, Captura, y el uso a fondo de cada app.
