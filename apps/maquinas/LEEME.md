# Máquinas (24-12-2026)
Máquinas virtuales con pocos pasos, como Cajas, en Qt y con el estilo del escritorio.
- `maquinas`: ventana. `maquinas_motor.py`: libvirt (qemu:///session, sin sudo) y reconocer ISO. `maquinas_pantalla.py`: SPICE sin GTK.
- Usa las mismas máquinas que Cajas (misma sesión de libvirt). Las nuevas guardan su disco en ~/.local/share/maquinas.
- Exige el `titan_common` con pestañas (titan-desktop 1.3-27 o posterior).
- `rpm/`: receta. Disco: +215 MB instalados y unos 50 MB de descarga sobre la imagen de la ISO (simulado con dnf).
- En la ISO, `systemctl disable virtqemud.service` en config.sh: si no, arranca con el equipo y se cierra a los 2 minutos. La app no lo necesita.

## Pruebas (nunca con las máquinas reales)
- `pruebas/probar_motor.py CARPETA`: motor sin encender nada, con un libvirt aislado.
- `TITAN_DESKTOP=…/fedora-titan/desktop pruebas/escritorio.sh CARPETA`: Wayfire invisible con la decoración de Titan.
- `pruebas/mando.py CARPETA …`: ratón, teclado y capturas en él. `pruebas/muestra.py`: capturas sin encender máquinas.

## Estado (24-12-2026)
- Probado con máquinas de verdad: Fedora LXQt, Linux Titan (UEFI + 3D) y LineageOS PC (3D). Puntero derecho y en su sitio con y sin 3D,
  teclado y tecla Super, portapapeles en los dos sentidos, pantalla completa, pausar, guardar y seguir, instantáneas en marcha, apagar, eliminar.
- RAM: 67 MB abierta, 93 con una máquina a la vista (134 con 3D), aparte de la propia máquina. Cerrada: nada en marcha a los 2 minutos.
- Sin probar: oír el sonido, pasar un USB, arrastrar un archivo, la descarga desde la app y Windows (no hay ISO).
- SPICE: cerrar siempre con `Session.disconnect`; `destroy()` canal a canal tumba la aplicación.
- Android no enseña imagen sin 3D ni puntero propio: la app activa el 3D y pone la flecha ella.
- `rpm/construir.sh` deja el paquete en `rpm/salida`.
