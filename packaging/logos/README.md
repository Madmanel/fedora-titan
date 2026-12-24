# Logo de Linux Titan

- `generar.py`: dibuja los SVG de `svg/` (`python3 generar.py svg`). No editar los SVG a mano.
- `construir.sh`: saca de los SVG todas las imágenes del paquete.
- `plymouth/`: guion de la animación de arranque.

Construir los dos paquetes, desde la raíz del repositorio:

    rpmbuild -bb --define "titan_logos_dir $PWD/packaging/logos" packaging/titan-logos.spec

En la imagen de la distro:

    dnf swap fedora-logos titan-logos
    dnf install plymouth-theme-linux-titan
    plymouth-set-default-theme linux-titan -R

El logo es de la distro. Las apps siguen sin llevar «Titan» en el nombre visible.
