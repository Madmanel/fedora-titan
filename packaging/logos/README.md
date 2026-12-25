# Logo de Oliba

- `generar.py`: dibuja los SVG de `svg/` (`python3 generar.py`): la lechuza en la rama, con la luna detrás. No editar
  los SVG a mano; los colores están al principio del guion.
- `fondos.py`: dibuja los cuatro fondos de pantalla, cada uno de día y de noche, en `desktop/backgrounds/`.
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

## Qué sale de cada SVG

| Archivo | Dónde sale |
|---|---|
| `icono-placa.svg` | Icono del sistema de 48 px o más, Centro de control |
| `icono-placa-32.svg`, `icono-placa-16.svg` | Iconos de 32 y 36 px, y de 16 a 24 px: solo la cabeza |
| `logo-horizontal-claro.svg`, `logo-horizontal-oscuro.svg` | Logo con letras, sobre fondo claro y oscuro |
| `logo-vertical-claro.svg`, `logo-vertical-oscuro.svg` | Logo del sistema e instalador de Fedora |
| `logo-vertical-dormida.svg` | Menú de arranque |
| `mono-horizontal-blanco.svg` | Logo de un solo color |
| `simbolo-oscuro.svg` | Lateral del instalador de Fedora |
| `anim/lechuza.svg`, `anim/ojo-0.svg` a `ojo-3.svg`, `anim/letras.svg` | Animación de arranque |

En el menú de arranque la lechuza tiene los ojos cerrados, y así empieza la animación: primero abre uno, luego el
otro, y después parpadea. En la animación, los ojos son imágenes aparte: si cambia el dibujo, ajustar su sitio en
`plymouth/linux-titan.script`.
