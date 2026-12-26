# Oliba

Distribución Linux basada en Fedora, con escritorio propio: shell en Quickshell (panel, lanzador, widget nativo,
notificaciones, bloqueo), aplicaciones propias en PySide6/Qt y sesión Wayfire con
esquinas redondeadas, decoración propia y efectos (wobbly, grid, animaciones).

Este repositorio reúne el código fuente del escritorio, la Tienda (lxstore), el
empaquetado RPM y los scripts para construir la imagen Live/instalable
**Oliba 45** basada en Fedora Linux 45.

Los nombres internos (`titan-*`, carpetas, temas de iconos) no cambian: el sistema los
necesita para actualizarse.

## Estructura

- `desktop/bin/` — aplicaciones Python/Qt: Archivos, Terminal, Calculadora, Bloc de
  notas, Visor de imágenes, Visor de PDF, Compresor, Captura, Monitor de procesos,
  Control de volumen, Centro de control, Tienda (lxstore), Red, Cortafuegos, Software
  y `titan_common.py`.
- `desktop/shell/` — shell QML de Quickshell (panel, lanzador, ajustes rápidos,
  widget de escritorio, pantalla de bloqueo, OSD, notificaciones).
- `desktop/labwc/` — configuración y script de modo claro/oscuro de la sesión labwc
  (respaldo interno).
- `desktop/wayfire/` — fuentes de los plugins de Wayfire: decoración parcheada
  (título proporcional) y esquinas redondeadas para Wayfire 0.10.1.
- `desktop/icons/`, `desktop/desktop-entries/` — iconos SVG y lanzadores `.desktop`.
- `desktop/skel/` — configuración inicial de usuario (`theme.json`, `widget.json`,
  `menu.json`, `pinned.json`, `lxqt.conf`, `wayfire.ini`…).
- `desktop/backgrounds/` — ocho fondos de Oliba, cada uno de día y de noche: cuatro planos (`packaging/logos/fondos.py`) y cuatro en 3D (`packaging/logos/fondos3d`) y Cupertino.
- `lxstore/` — código fuente de la Tienda.
- `packaging/` — `titan-desktop.spec`, `build_payload.py`, `remaster_root.sh` y
  scripts de construcción de la ISO.

## Construcción

### 1. RPM del escritorio

Para compilar la extensión de Nautilus (`desktop/src/nautilus`) hacen falta `gcc`, `nautilus-devel` y `gtk4-devel`.

```sh
python3 packaging/build_payload.py       # genera payload/ con las rutas /usr
rpmbuild --define "_topdir $PWD/rpmbuild" -bb packaging/titan-desktop.spec
```

### 2. ISO Oliba 45

La imagen parte de `Fedora-LXQt-Live-45-1.4.x86_64.iso` (Fedora Linux 45 oficial):

1. Extraer la ISO y su imagen EROFS `LiveOS/squashfs.img`.
2. `remaster_root.sh` (como root) monta la EROFS original con overlayfs, instala las
   dependencias desde los repositorios de Fedora (`wayfire`, `labwc`, `quickshell`,
   `python3-pyside6`, `papirus-icon-theme`…), instala `titan-desktop.rpm`, configura
   SDDM con el tema Brisa y autologin `liveuser → Oliba`, deja solo la sesión de Oliba,
   ajusta identidad (`Oliba 45`) y reetiqueta SELinux.
3. Regenera `LiveOS/squashfs.img` en EROFS (lzma) y reconstruye la ISO con xorriso.

## Actualizaciones

La base es Fedora Linux 45: los paquetes del sistema y las dependencias se
actualizan desde los repositorios oficiales de Fedora (`fedora`, `updates`). Las
modificaciones propias (escritorio, apps, plugins, empaquetado) se versionan en
este repositorio.
