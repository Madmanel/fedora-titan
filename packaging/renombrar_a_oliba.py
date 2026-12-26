#!/usr/bin/python3
"""Pasa a «oliba» los nombres internos que aún dicen «titan»: el texto, los archivos y las carpetas de un árbol.

  renombrar_a_oliba.py CARPETA            enseña lo que cambiaría
  renombrar_a_oliba.py CARPETA --hacer    lo cambia

Sirve para este repositorio, para sus otras ramas y para el código de las apps que usan el escritorio (ConnorAi,
Taskora, Chat, Máquinas y la suite). Repetirlo no cambia nada más. No toca el historial de git ni los binarios.
Se quedan como están el nombre del repositorio de GitHub, las carpetas que se llaman así en el PC y en el NAS, y los
archivos que tienen que conocer los nombres antiguos para trasladar los ajustes de un equipo ya instalado."""
import os
import re
import sys

# Nombres que no se tocan: el repositorio, su carpeta de construcción, el NAS, los nombres anteriores de la distro
# y los paquetes a los que sustituyen los nuevos
QUIETOS = re.compile(r"(?:madmanel/)?fedora-titan(?:-build)?(?!\.conf)|(?:Fedora|Linux)(?: |%20)Titan"
                     r"|(?<=^Conflicts: )titan-desktop$|(?<=^Replaces: )titan-desktop$", re.I | re.M)
# «titan» suelto o como parte de un nombre, pero no dentro de otra palabra (titanio, antitanque)
NOMBRE = re.compile(r"linux-titan|(?:(?<![A-ZÁÉÍÓÚ])|(?<=-D))TITAN(?![A-Z])|Titan(?![a-z])|(?:(?<![a-zñáéíóú])|(?<=lib))titan(?![a-z])")
CAMBIO = {"linux-titan": "oliba", "TITAN": "OLIBA", "Titan": "Oliba", "titan": "oliba"}
SALTAR = {".git", "__pycache__", "node_modules"}
# Tienen que conocer los nombres antiguos
CONOCEN = {"renombrar_a_oliba.py", "oliba_traslado.py", "oliba-traslado-sistema", "volver-atras.sh",
           "probar_traslado.py", "probar_traslado_rpm.sh", "build_payload.py", "16_connorai.py", "rpm_a_deb.sh"}


def cambiar(texto):
    trozos, fin = [], 0
    for m in QUIETOS.finditer(texto):
        trozos += [NOMBRE.sub(lambda x: CAMBIO[x.group()], texto[fin:m.start()]), m.group()]
        fin = m.end()
    return "".join(trozos) + NOMBRE.sub(lambda x: CAMBIO[x.group()], texto[fin:])


def main():
    args = [a for a in sys.argv[1:] if a != "--hacer"]
    hacer = "--hacer" in sys.argv
    if len(args) != 1 or not os.path.isdir(args[0]):
        sys.exit(__doc__)
    textos = nombres = 0
    # De abajo arriba: primero lo de dentro y después la carpeta que lo contiene
    for base, carpetas, archivos in os.walk(args[0], topdown=False):
        if SALTAR & set(os.path.relpath(base, args[0]).split(os.sep)):
            continue
        for n in archivos:
            ruta = os.path.join(base, n)
            if n in CONOCEN:
                continue
            if os.path.islink(ruta):
                destino = os.readlink(ruta)
                if cambiar(destino) != destino:
                    textos += 1
                    if hacer:
                        os.unlink(ruta)
                        os.symlink(cambiar(destino), ruta)
                continue
            try:
                with open(ruta, encoding="utf-8", newline="") as fh:
                    antes = fh.read()
            except (UnicodeDecodeError, OSError):
                continue
            if re.search(r"Antes se llamaba \S*titan", antes):      # paquetes ya cambiados, que sustituyen al antiguo
                continue
            despues = cambiar(antes)
            if despues != antes:
                textos += 1
                print("texto  ", ruta)
                if hacer:
                    with open(ruta, "w", encoding="utf-8", newline="") as fh:
                        fh.write(despues)
        for n in archivos + [c for c in carpetas if c not in SALTAR]:
            nuevo = cambiar(n)
            if nuevo != n and n not in CONOCEN:
                nombres += 1
                print("nombre ", os.path.join(base, n), "→", nuevo)
                if hacer:
                    if os.path.lexists(os.path.join(base, nuevo)):
                        sys.exit(f"Ya existe {os.path.join(base, nuevo)}")
                    os.rename(os.path.join(base, n), os.path.join(base, nuevo))
    print(f"{textos} archivos con texto y {nombres} nombres", "cambiados" if hacer else "por cambiar")


if __name__ == "__main__":
    main()
