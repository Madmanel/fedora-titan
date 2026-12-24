# Probar el instalador de principio a fin

Nunca en un disco real. Hace falta una ISO con este `titan-desktop` dentro y una máquina virtual con un disco vacío
de 30 GB o más.

1. **Disco vacío, UEFI**: instalar con «Usar todo el disco», reiniciar sin la ISO, entrar con la cuenta creada.
2. **Lo mismo con BIOS** (sin OVMF).
3. **Junto a otro sistema**: disco GPT con una EFI, una partición reservada de Microsoft (tipo `E3C9E316-…`) y una NTFS
   grande con archivos. Elegir «Junto a Windows», y comprobar después que los archivos y la EFI de antes siguen iguales.
4. **Entrar sin contraseña**: con el interruptor puesto, el equipo llega solo al escritorio y `sudo` pide la contraseña.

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
