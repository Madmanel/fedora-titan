# Arranque sin saltos de pantalla

Todo lo que se ve entre el logo del fabricante y el escritorio tiene el mismo fondo, `#0f0f13`, y nadie apaga la
pantalla antes de que dibuje el siguiente.

| Momento | Quién dibuja | Qué se hace |
|---|---|---|
| Menú | GRUB | Tema `linux-titan` (`packaging/logos/grub`), en gráficos. Lo usan las ISO; en un sistema instalado, el menú va oculto |
| Núcleo | consola | `loglevel=3`, cursor apagado y color 0 de la consola cambiado a `#0f0f13` (`vt.default_red/grn/blu`) |
| Animación | Plymouth | No se cierra: `plymouth deactivate` la deja quieta y suelta la gráfica (`desktop/arranque/titan-animacion soltar`) |
| Entrada | SDDM | Aparece suavemente desde ese color y, al entrar, vuelve a él |
| Fondo de la entrada | Xorg o Weston | El mismo color hasta que dibuja SDDM: `titan-fondo-entrada` (Debian) y `weston-entrada.ini` (Fedora) |
| Escritorio | Wayfire y Quickshell | `background_color` de Wayfire; el fondo, el reloj y la línea superior salen a la vez, cuando el fondo está cargado |

`titan-animacion.service` cierra Plymouth cuando la gráfica ya enseña la imagen de otro programa, y ahí termina: no
queda nada en memoria. Al soltar la gráfica hay que dejar libre también la consola: Plymouth la deja en modo gráfico, y
Xorg, que pide cambiar a otra, se quedaba esperando para siempre. Las ventanas que se abren solas (Instalador, Primeros pasos) esperan al archivo
`$XDG_RUNTIME_DIR/titan-escritorio`, que crea el escritorio al verse.

## Ver los mensajes si algo falla

- Esc durante la animación.
- En el menú, tecla `e`, quitar `quiet` y `rhgb` (Fedora) o `splash` (Debian), y F10. En un sistema instalado el menú
  sale pulsando Esc al encender.
- Si la pantalla de entrada no arranca, la animación se cierra y se ve la consola. En el modo de rescate, también.
- Los errores de GRUB se siguen viendo: el texto solo va en negro para «Booting…».

## ISO de Fedora (receta de kiwi)

1. `grub-x86.cfg.iso-template`, de esta carpeta, en lugar de la que hay en `kiwi/`. La anterior definía una función dentro
   de un `if`, que GRUB no admite: en BIOS salían unas veinte líneas de error antes del menú.
2. En `config.xml`: `<bootloader-theme>linux-titan</bootloader-theme>` dentro de `<preferences>`, y en `<type>`
   `kernelcmdline="rhgb quiet loglevel=3 vt.global_cursor_default=0 vt.default_red=15 vt.default_grn=15 vt.default_blu=19"`.
3. En `config.sh`, porque el menú necesita un tipo de letra y kiwi copia la carpeta del tema entera:
   `cp /usr/share/grub/unicode.pf2 /usr/share/grub/themes/linux-titan/`
4. El tema va en `plymouth-theme-linux-titan` 46.1.0-3.

El Instalador pone esas opciones del núcleo en el sistema instalado (`OPCIONES_ARRANQUE`). En un equipo ya instalado
se añaden con `sudo grubby --update-kernel=ALL --args="…"`.

## Lo que no depende de nosotros

- El logo o el texto del fabricante, y «Welcome to GRUB!» en BIOS.
- En Fedora con BIOS, el núcleo vuelve un momento al modo de texto (720x400), sin texto. En UEFI no.
- El cambio de resolución al cargar el controlador gráfico, si el firmware no usa la de la pantalla. Es lo normal en una
  máquina virtual y raro en un equipo.
