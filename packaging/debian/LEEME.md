# Prueba de Titan sobre Debian 13 (24-12-2026)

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
5. `sudo apt install ./titan-desktop_*.deb` junto con los paquetes del paso 1 y `fonts-adwaita-sans`.

## Diferencias que hubo que salvar

- Los módulos QML van en paquetes sueltos (`qml6-module-*`): sin ellos el escritorio no arranca.
- Qt 6.8 no entiende la descripción de fuente que escribe Qt 6.11 en `lxqt.conf`.
- `QPdfSearchModel.statusChanged` no existe en PySide6 6.8: el visor de PDF se cerraba al abrir.

`construir_deb.sh` corrige las dos últimas al empaquetar. Sin corregir:

- El Cortafuegos sale como «firewalld sin respuesta»: en Debian leer su estado pide contraseña. Trae la otra
  política (`org.fedoraproject.FirewallD1.desktop.policy.choice`); parece bastar con elegirla, sin comprobar.
- La Tienda abre, pero solo enseña las 20 apps instaladas y las llama «Fedora RPM».
- Vídeos avisa de que no puede impedir que se apague la pantalla.

## Medidas

RAM en reposo a los 3 minutos, 4 GB, 1920x1080, virtio con 3D, `free -m`: 447 MB (Fedora, 1.3-28: 441).
Comprobado: arranque, sesión, menú, bloqueo y desbloqueo, modo oscuro y 20 apps abiertas. Sin probar: equipo real,
Wi-Fi, Bluetooth, sonido, impresión, suspensión, Captura, y el uso a fondo de cada app.

## Falta para una versión de verdad

- Tienda (`lxstore`): `dnf_helper.py` y la parte de dnf5/rpm de `store.py` y `catalog.py`, para PackageKit o apt.
- `titan-app-remove` (usa `rpm -qf` y `dnf remove`), las órdenes de códecs de `titan-videos` y los textos «Fedora Linux».
- «Primeros pasos», instalador, construcción de la ISO y los paquetes de las apps que van aparte.
- Repositorio apt firmado y actualizaciones propias de Wayfire y wlroots.
