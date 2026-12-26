# Probar la ISO y el sistema instalado en una máquina virtual

Nunca toca un disco real: todo pasa en archivos de `~/.cache/oliba-vm` (o de `$OLIBA_VM`). Hacen falta QEMU con KVM,
edk2-ovmf y Pillow. Las posiciones de los clics valen para 1280x800.

    truncate -s 40G ~/.cache/oliba-vm/uefi.img      # disco vacío
    ./maq.sh uefi uefi.img cd /ruta/a/la.iso &      # también bios, y sb (UEFI con Secure Boot); usb en lugar de cd
    ./instala.sh && ./espera.sh                     # usa todo el disco; cuenta inventada: prueba / clave1234
    python3 q.py foto=a.png fin                     # captura y apaga
    ./maq.sh uefi uefi.img & sleep 45; ./entra.sh   # arranca lo instalado, entra y abre una consola de administrador
    ./sh.py -t 60 'curl -s 10.0.2.2:8791/m.sh | bash'   # informe: fallos, discos, cuenta, arranque, servicios y memoria

- `win.sh`: prepara un disco con un Windows de mentira, para instalar al lado. En esa pantalla los pasos cambian: se
  hacen a mano con `q.py`. Antes y después, comparar `foto-3.bin` y `foto-4.bin` con `sumas.txt`.
- `medir.py`: memoria en reposo por partes; se ejecuta como root dentro de la máquina, 3 minutos después de arrancar.
  Para comparar con otras medidas hay que usar siempre `-device virtio-vga-gl`, 1920x1080 y 4 GB: sin aceleración
  gráfica salen unos 40 MB más.
- `usb.py`: disco USB simulado, para las pruebas de Particiones. Quitarlo con escrituras en curso cierra QEMU; para
  imitar un disco que se cuelga: `echo offline > /sys/block/sda/device/state` dentro de la máquina.
