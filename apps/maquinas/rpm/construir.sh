#!/bin/bash
# Comprueba el código y construye el RPM en rpm/salida. No instala nada.
# Las pruebas con máquinas de verdad van aparte: ver LEEME.md.
set -e
cd "$(dirname "$(realpath "$0")")"; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
export PYTHONDONTWRITEBYTECODE=1
for f in ../maquinas ../maquinas_*.py; do python3 -c 'import sys; compile(open(sys.argv[1]).read(), sys.argv[1], "exec")' "$f"; done
mkdir -p "$T/SOURCES" salida; cp ../maquinas ../maquinas_*.py maquinas.desktop maquinas.svg "$T/SOURCES"
nice ionice -c3 rpmbuild -bb --define "_topdir $T" maquinas.spec >"$T/log" 2>&1 || { tail -30 "$T/log"; exit 1; }
cp "$T"/RPMS/noarch/*.rpm salida/; ls salida
