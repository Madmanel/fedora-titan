#!/usr/bin/python3
"""PdfParade abre sin descomprimirse: gasta menos memoria y tarda menos.

Viene en un solo archivo de PyInstaller, que en cada apertura se descomprime entero en /tmp, y /tmp es memoria: unos 385 MB
además de los que usa el programa. Aquí sus bibliotecas pasan a una carpeta al lado (_internal), que es la otra forma en
que PyInstaller reparte los programas («onedir»). El programa es el mismo, byte a byte.

  12k_pdfparade_memoria.py [PROGRAMA]     sin PROGRAMA, el del árbol de la suite. Repetirlo no cambia nada."""
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib

MAGIA = b"MEI\014\013\012\013\016"
PIE = "!8sIIII64s"             # magia, tamaño del archivo, posición y tamaño del índice, versión de Python, libpython
FICHA = "!IIIIBc"              # tamaño de la ficha, posición, tamaño comprimido, tamaño, ¿comprimido?, tipo
FUERA = {b"b", b"x", b"n"}     # bibliotecas, datos y enlaces: lo que se descomprimía en /tmp
AL_LADO = "_internal"          # donde lo busca el programa (opción pyi-contents-directory)


def leer(ruta):
    """El trozo del programa que guarda PyInstaller, sus fichas y los datos del pie."""
    with open(ruta, "rb") as fh:
        todo = fh.read()
    pie = todo.rfind(MAGIA)
    if pie < 0:
        raise SystemExit(f"{ruta} no es un programa de PyInstaller")
    fin = pie + struct.calcsize(PIE)
    _, largo, indice, tam_indice, python, libpython = struct.unpack(PIE, todo[pie:fin])
    trozo = todo[fin - largo:fin]
    fichas, p = [], indice
    while p < indice + tam_indice:
        n, pos, tam, real, comprimido, tipo = struct.unpack_from(FICHA, trozo, p)
        nombre = trozo[p + struct.calcsize(FICHA):p + n].rstrip(b"\0")
        fichas.append((nombre, trozo[pos:pos + tam], real, comprimido, tipo))
        p += n
    return fichas, python, libpython


def escribir(fichas, python, libpython):
    """Lo mismo, con las fichas dadas."""
    datos, indice = b"", b""
    for nombre, contenido, real, comprimido, tipo in fichas:
        n = struct.calcsize(FICHA) + len(nombre) + 1
        n += -n % 16
        indice += struct.pack(FICHA, n, len(datos), len(contenido), real, comprimido, tipo)
        indice += nombre.ljust(n - struct.calcsize(FICHA), b"\0")
        datos += contenido
    largo = len(datos) + len(indice) + struct.calcsize(PIE)
    return datos + indice + struct.pack(PIE, MAGIA, largo, len(datos), len(indice), python, libpython)


def separar(programa):
    destino = os.path.join(os.path.dirname(os.path.abspath(programa)), AL_LADO)
    fichas, python, libpython = leer(programa)
    fuera = [f for f in fichas if f[4] in FUERA]
    if not fuera:
        return False
    if not any(f[4] == b"o" and f[0] == b"pyi-contents-directory " + AL_LADO.encode() for f in fichas):
        raise SystemExit(f"{programa} busca sus archivos en otra carpeta")
    shutil.rmtree(destino, ignore_errors=True)
    for nombre, contenido, real, comprimido, tipo in fuera:
        ruta = os.path.join(destino, nombre.decode())
        if not os.path.abspath(ruta).startswith(destino + os.sep):
            raise SystemExit(f"Ruta fuera de su carpeta: {nombre.decode()}")
        contenido = zlib.decompress(contenido) if comprimido else contenido
        if len(contenido) != real:
            raise SystemExit(f"{nombre.decode()} está dañado")
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        if tipo == b"n":
            os.symlink(contenido.rstrip(b"\0").decode(), ruta)
            continue
        with open(ruta, "wb") as fh:
            fh.write(contenido)
        os.chmod(ruta, 0o755 if tipo == b"b" else 0o644)
    with tempfile.TemporaryDirectory(dir=os.path.dirname(destino)) as t:
        resto = os.path.join(t, "resto")
        with open(resto, "wb") as fh:
            fh.write(escribir([f for f in fichas if f[4] not in FUERA], python, libpython))
        nuevo = os.path.join(t, "nuevo")
        subprocess.run(["objcopy", "--update-section", f"pydata={resto}", programa, nuevo], check=True)
        shutil.copymode(programa, nuevo)
        os.replace(nuevo, programa)
    return True


if __name__ == "__main__":
    if len(sys.argv) > 1:
        ruta = sys.argv[1]
    else:
        from rutas import ELEGIDAS, SISTEMA
        if "pdfparade" not in ELEGIDAS:
            sys.exit()
        ruta = os.path.join(SISTEMA, "Apps/PdfParade/PdfParade")
    print("PdfParade:", "bibliotecas al lado del programa" if separar(ruta) else "ya estaba separado")
