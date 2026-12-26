#!/bin/bash
# Construye la ISO dentro de un contenedor. No usa sudo ni instala nada en el PC.
# Uso: ./construir.sh NOMBRE.iso   (antes, los RPM propios en repo-local/; ver LEEME.md)
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
IMG=localhost/oliba-kiwi
nice -n 19 podman build -q -t "$IMG" -f Containerfile . >/dev/null
mkdir -p salida/tmp repo-local
# Como mucho 8 hilos y con prioridad mínima, para no saturar el PC (HILOS="0-23" los usa todos)
nice -n 19 ionice -c3 podman run --rm -e HILOS --privileged --security-opt label=disable -v "$PWD:/work" -v "$PWD/salida/tmp:/var/tmp" -v oliba-kiwi-cache:/var/cache/kiwi "$IMG" bash -c '
  set -e
  # El contenedor solo pone los textos en inglés, y los primeros paquetes de la ISO (systemd, polkit) lo heredaban
  echo "%_install_langs es:ca:en" > /etc/rpm/macros.image-language-conf
  createrepo_c -q /work/repo-local
  rm -rf /work/salida/build
  taskset -c ${HILOS:-0-7} kiwi-ng --debug --logfile /work/salida/kiwi.log system build --description /work/descripcion --target-dir /work/salida/build
'
DEST="${1:-Oliba-45.iso}"
mv -f salida/build/*.iso "$DEST"; sha256sum "$DEST" > "$DEST.sha256"; ls -lh "$DEST"
