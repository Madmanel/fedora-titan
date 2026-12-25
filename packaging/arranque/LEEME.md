# Arranque sin saltos de pantalla

Todo lo que se ve entre el logo del fabricante y el escritorio tiene el mismo fondo, `#0f0f13`, y nadie apaga la
pantalla antes de que dibuje el siguiente.

| Momento | Quién dibuja | Qué se hace |
|---|---|---|
| Menú | GRUB | Tema `linux-titan` (`packaging/logos/grub`), en gráficos. Lo usan las ISO; en un sistema instalado, el menú va oculto |
| Núcleo | consola | `loglevel=3`, cursor apagado y color 0 de la consola cambiado a `#0f0f13` (`vt.default_red/grn/blu`) |
| Animación | Plymouth | No se cierra: `plymouth deactivate` la deja quieta y suelta la gráfica (`desktop/arranque/titan-animacion soltar`) |
| Entrada | SDDM | Aparece suavemente desde ese color y, al entrar, vuelve a él |
| Fondo de la entrada | Xorg o Weston | El mismo color hasta que dibuja SDDM: `titan-fondo-entrada` (Debian) y `titan-entrada` con `weston-entrada.ini` (Fedora) |
| Escritorio | Wayfire y Quickshell | `background_color` de Wayfire; el fondo, el reloj y la línea superior salen a la vez, cuando el fondo está cargado |

`titan-animacion.service` cierra Plymouth cuando la gráfica ya enseña la imagen de otro programa, y ahí termina: no
queda nada en memoria. Al soltar la gráfica hay que dejar libre también la consola: Plymouth la deja en modo gráfico, y
Xorg, que pide cambiar a otra, se quedaba esperando para siempre. Las ventanas que se abren solas (Instalador, Primeros pasos) esperan al archivo
`$XDG_RUNTIME_DIR/titan-escritorio`, que crea el escritorio cuando el fondo ya está pintado.

Al apagar o reiniciar, `logind.conf.d/10-titan.conf` quita el aviso de texto («Broadcast message…»), que se veía un momento
al cerrarse el escritorio. Vale para el menú de sesión, SDDM y cualquier app.

## Ver los mensajes si algo falla

- Esc durante la animación.
- En el menú, tecla `e`, quitar `quiet` y `rhgb` (Fedora) o `splash` (Debian), y F10. En un sistema instalado el menú
  sale pulsando Esc al encender.
- Si la pantalla de entrada no arranca, la animación se cierra y se ve la consola. En el modo de rescate, también.
- Los errores de GRUB se siguen viendo: el texto solo va en negro para «Booting…».

## ISO de Fedora (receta de kiwi)

Ya está en `packaging/kiwi/descripcion`:

- `grub-x86.cfg.iso-template`: el menú. No se pueden definir funciones dentro de un `if`: GRUB no lo admite y en BIOS
  salían unas veinte líneas de error.
- `config.xml`: `bootloader-theme` y las opciones del núcleo (`kernelcmdline`).
- `config.sh`: copia `unicode.pf2` a la carpeta del tema, porque el menú necesita un tipo de letra.
- El tema va en `plymouth-theme-linux-titan`, desde la 46.1.0-3.

Fedora instalada junto a otro sistema: el menú se ve, y sale con el tema de la ISO y en español
(`desktop/arranque/grub-menu.sh`, que `/etc/default/grub` lee; el Instalador copia el tema a `/boot/grub2/themes`). Si no
hay otro sistema, el menú va oculto y sin tema, para no borrar el logo del equipo. En UEFI, entre el menú y la animación la
pantalla se queda en negro lo que tarda GRUB en leer el núcleo y el initramfs: el GRUB firmado no lleva
`gfxterm_background`, así que ahí no se puede poner ni color ni logo.

El Instalador pone esas opciones del núcleo en el sistema instalado (`OPCIONES_ARRANQUE`). En un equipo ya instalado
se añaden con `sudo grubby --update-kernel=ALL --args="…"`.

## Lo que no depende de nosotros

- El logo o el texto del fabricante, y «Welcome to GRUB!» en BIOS.
- En Fedora con BIOS, el núcleo vuelve un momento al modo de texto (720x400), sin texto. En UEFI no.
- El cambio de resolución al cargar el controlador gráfico, si el firmware no usa la de la pantalla. Es lo normal en una
  máquina virtual y raro en un equipo.
