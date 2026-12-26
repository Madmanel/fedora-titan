# ISO con kiwi-ng

Imagen en vivo hecha desde cero con paquetes de Fedora 45, `titan-desktop` y las apps propias. Lleva el instalador.

1. Poner en `repo-local/` los RPM que no están en Fedora: `titan-desktop`, `titan-logos`, `plymouth-theme-linux-titan`,
   `kcd`, `scrcpy`, `connorai`, `taskora`, `chat-ligero`, `pdfparade` y las apps de `packaging/suite`. Solo una versión de cada uno.
2. `./construir.sh NOMBRE.iso`. Usa podman, sin sudo, con 8 hilos como mucho (`HILOS=0-3` para gastar menos).
   Tarda unos 20 minutos y deja la ISO y su sha256 en esta carpeta.
3. Probarla: `tests/vm/LEEME.md`.

- `descripcion/config.xml`: paquetes, con el motivo de los menos obvios. `descripcion/config.sh`: ajustes del sistema.
- No cambiar cómo se monta la imagen (`flags="dmsquash"`): el instalador copia el sistema de `/run/rootfsbase`.
- Google Chrome no puede ir dentro, por sus condiciones: va su repositorio y lo instala «Primeros pasos».
- **No publicar una ISO sin mirarlo antes:** `titan-desktop` lleva dentro el secreto de cliente de Google que se le da al
  construirlo. Ni los RPM ni las ISO van en este repositorio.
