#!/usr/bin/python3
"""«Abrir en el terminal» de Archivos: la shell empieza en la carpeta, con Terminal cerrada o ya abierta."""
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import types
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "desktop", "bin")
BIN = os.environ.get("OLIBA_BIN") or os.path.abspath(BIN)
casa = tempfile.mkdtemp(prefix="prueba-carpeta-")
os.environ.update(HOME=casa, XDG_CONFIG_HOME=casa, XDG_RUNTIME_DIR=casa, TMPDIR=casa, SHELL="/bin/bash",
                  QT_QPA_PLATFORM="offscreen", WAYLAND_DISPLAY=f"prueba-{os.getpid()}",
                  PYTHONDONTWRITEBYTECODE="1")
sys.dont_write_bytecode = True
sys.path.insert(0, BIN)
carga = SourceFileLoader("archivos", os.path.join(BIN, "oliba-files"))
archivos = module_from_spec(spec_from_loader("archivos", carga))
carga.exec_module(archivos)

lanzados = []
popen = subprocess.Popen


def lanzar(orden, **kw):
    # Lo mismo que lanza Archivos, con el Terminal de esta copia del código
    p = popen([sys.executable, os.path.join(BIN, "oliba-terminal")] + orden[1:], **kw)
    lanzados.append(p)
    return p


def shells():
    """Carpeta de cada shell abierta por la primera copia de Terminal, por orden de apertura."""
    hijos = subprocess.run(["pgrep", "-P", str(lanzados[0].pid), "-x", "bash"],
                           capture_output=True, text=True).stdout.split()
    return [os.readlink(f"/proc/{h}/cwd") for h in sorted(hijos, key=int)]


def abrir(carpeta=None, **estado):
    datos = dict(location_kind="path", current_path=casa, search_root=casa,
                 status=types.SimpleNamespace(setText=print))
    datos.update(estado)
    archivos.subprocess.Popen = lanzar
    try:
        archivos.FilesWindow.open_terminal(types.SimpleNamespace(**datos), carpeta)
    finally:
        archivos.subprocess.Popen = popen


def comprobar(que, esperadas):
    fin = time.time() + 20
    while time.time() < fin and len(shells()) < len(esperadas):
        time.sleep(0.1)
    time.sleep(0.3)
    assert shells() == esperadas, f"{que}: {shells()} en vez de {esperadas}"
    print("bien:", que)


try:
    una, dos, tres = (os.path.join(casa, n) for n in ("Fotos de año", "-e raro", "Música"))
    for c in (una, dos, tres):
        os.mkdir(c)
    abrir(current_path=una)
    comprobar("Terminal cerrada", [una])
    abrir(current_path=dos)
    comprobar("Terminal ya abierta: pestaña nueva en la carpeta", [una, dos])
    abrir(tres)
    comprobar("menú sobre una carpeta", [una, dos, tres])
    abrir(location_kind="search", search_root=una)
    comprobar("desde una búsqueda", [una, dos, tres, una])
    assert lanzados[0].poll() is None and all(p.wait(10) == 0 for p in lanzados[1:]), "más de una copia"
    assert os.readlink(f"/proc/{lanzados[0].pid}/cwd") == casa, "la app retiene la carpeta"
    print("bien: una sola copia, y no retiene la carpeta")
finally:
    for p in lanzados:
        if p.poll() is None:
            p.send_signal(signal.SIGTERM)
            p.wait(10)
    shutil.rmtree(casa, ignore_errors=True)
