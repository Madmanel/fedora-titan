# Logo de ComiOS

- `generar.py`: dibuja los SVG de `svg/` (`python3 generar.py svg`). No editar los SVG a mano.
- `construir.sh`: saca de los SVG todas las imágenes del paquete.
- `plymouth/`: guion de la animación de arranque.

Construir los dos paquetes, desde la raíz del repositorio:

    rpmbuild -bb --define "titan_logos_dir $PWD/packaging/logos" packaging/titan-logos.spec

En la imagen de la distro:

    dnf swap fedora-logos titan-logos
    dnf install plymouth-theme-linux-titan
    plymouth-set-default-theme linux-titan -R

El logo es de la distro. Las apps no llevan su nombre.
`linux-titan` es solo el nombre interno del tema y de los iconos: no se cambia.

## Cambiar el logo

Las letras de los SVG todavía dicen «Linux Titan», a la espera del logo nuevo. Para ponerlo, sustituir
estos archivos de `svg/` sin cambiarles el nombre y volver a construir. Todo lo demás sale de ellos.
`generar.py` dibuja el logo de Saturno: con otro logo ya no se usa, porque los sobrescribiría.

| Archivo | Proporción | Dónde sale |
|---|---|---|
| `icono-placa.svg` | cuadrado | Icono del sistema de 32 px o más, Centro de control |
| `icono-placa-16.svg` | cuadrado, dibujo más simple | Iconos de 16 a 24 px |
| `logo-horizontal-claro.svg`, `logo-horizontal-oscuro.svg` | apaisado | Logo con letras, sobre fondo claro y oscuro |
| `logo-vertical-claro.svg`, `logo-vertical-oscuro.svg` | dibujo arriba, letras debajo | Logo del sistema y menú de arranque |
| `mono-horizontal-blanco.svg` | apaisado, en blanco | Logo de un solo color |
| `simbolo-oscuro.svg` | solo el dibujo | Lateral del instalador de Fedora |
| `anim/letras.svg` | apaisado | Letras de la animación de arranque |
| `anim/anillo.svg`, `anim/saturno.svg`, `anim/titan.svg` | ver `plymouth/linux-titan.script` | Dibujo de la animación |

El menú de arranque y la animación llevan el mismo logo: `construir.sh` saca el del menú de
`logo-vertical-oscuro.svg`, y el de la animación, de `anim/`. Al cambiarlo hay que sustituir los dos y volver a
ejecutar `construir.sh`, para que no se note el paso de uno a otra.

La animación hace girar `titan` alrededor de `saturno`. Si el logo nuevo no es un planeta con su luna,
hay que cambiar también el guion.
