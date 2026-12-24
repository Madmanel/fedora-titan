# Probar el instalador de principio a fin

Nunca en un disco real. Hace falta una ISO con este `titan-desktop` dentro y una máquina virtual con un disco vacío
de 30 GB o más.

1. **Disco vacío, UEFI**: instalar con «Usar todo el disco», reiniciar sin la ISO, entrar con la cuenta creada.
2. **Lo mismo con BIOS** (sin OVMF).
3. **Junto a otro sistema**: disco GPT con una EFI, una partición reservada de Microsoft (tipo `E3C9E316-…`) y una NTFS
   grande con archivos. Elegir «Junto a Windows», y comprobar después que los archivos y la EFI de antes siguen iguales.
4. **Entrar sin contraseña**: con el interruptor puesto, el equipo llega solo al escritorio y `sudo` pide la contraseña.
5. **Elegir la partición**: disco GPT con Windows, otro Linux, una partición con archivos, otra con copias y una última de
   recuperación. Instalar sobre el otro Linux conservando los archivos. Comparar con `sha256sum` cada partición antes y
   después: solo pueden cambiar la elegida y, en la de los archivos, los datos internos, nunca los archivos.
6. **Secure Boot**: arrancar la ISO y el sistema instalado con `OVMF_CODE_4M.secboot.fd` y `OVMF_VARS_4M.ms.fd`.

En el sistema instalado, mirar:

    systemctl --failed; getenforce                    # nada fallido, Enforcing
    findmnt --real; cat /etc/fstab                    # / y /home en Btrfs, /boot ext4, /boot/efi
    find / -xdev -context '*unlabeled_t*' | head      # nada sin etiqueta de SELinux
    id; ls /home; getent passwd liveuser              # wheel, y ni rastro de liveuser
    efibootmgr; localectl; timedatectl; hostname

Para manejar la máquina sin ventana: `systemd.debug_shell=ttyS0` en la línea del núcleo abre una consola de
administrador en el puerto serie. No usar `console=ttyS0`: systemd-firstboot se queda esperando respuestas ahí.

El motor del disco se prueba aparte, sin máquina virtual: `sudo python3 tests/probar_instalador.py`. La ventana, con
`python3 tests/probar_instalador_ventana.py [carpeta para capturas]`.

En Debian, la imagen sale de `packaging/debian/iso/construir_iso.sh`. Cambia lo que hay que mirar: no hay SELinux, el grupo
es `sudo`, la carpeta de la EFI es `debian` y el menú está en `/boot/grub/grub.cfg`.
