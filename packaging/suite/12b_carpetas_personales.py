#!/usr/bin/python3
"""Carpetas del usuario en vez de «Mis carpetas» del disco SuiteKey.

Instaladas por RPM, el «disco» de las apps sería /usr/share/titan/suite, donde no se puede escribir:
Torrent y Git no podrían guardar nada con sus ajustes de fábrica."""
import os
from rutas import SISTEMA

COMUN = os.path.join(SISTEMA, "Python/comun")
APPS = os.path.join(SISTEMA, "Apps")

open(os.path.join(COMUN, "carpetas.py"), "w", encoding="utf-8").write('''"""Carpetas personales (Descargas, Documentos…) según ~/.config/user-dirs.dirs."""
import os
import re


def carpeta(clave, defecto):
    """carpeta("DOWNLOAD", "Descargas") -> /home/usuario/Descargas"""
    casa = os.path.expanduser("~")
    config = os.environ.get("XDG_CONFIG_HOME") or os.path.join(casa, ".config")
    try:
        with open(os.path.join(config, "user-dirs.dirs"), encoding="utf-8") as f:
            m = re.search(r'^XDG_%s_DIR="(.*)"' % clave, f.read(), re.M)
        if m:
            return os.path.normpath(m.group(1).replace("$HOME", casa))
    except OSError:
        pass
    return os.path.join(casa, defecto)
''')


def cambiar(rel, pares):
    p = os.path.join(APPS, rel)
    s = open(p, encoding="utf-8").read()
    for a, b in pares:
        if a not in s:
            raise SystemExit(f"{rel}: ya no aparece {a[:70]!r}; revisar este paso")
        s = s.replace(a, b)
    open(p, "w", encoding="utf-8").write(s)


cambiar("Torrent/app/almacen.py", [
    ('CARPETA_DEFECTO = DISCO / "Mis carpetas" / "Descargas" / "Torrents"',
     'from carpetas import carpeta\nCARPETA_DEFECTO = Path(carpeta("DOWNLOAD", "Descargas")) / "Torrents"')])
cambiar("Torrent/app/main.py", [
    ('os.path.join(str(DISCO), "Mis carpetas", "Descargas")', 'str(CARPETA_DEFECTO.parent)'),
    ('os.path.join(str(DISCO), "Mis carpetas")', 'str(CARPETA_DEFECTO.parent)')])
cambiar("Git/app/main.py", [
    ('DEFECTO_PROYECTOS = ("Mis carpetas", "Proyectos")',
     'from carpetas import carpeta\nDEFECTO_PROYECTOS = (carpeta("DOCUMENTS", "Documentos"), "Proyectos")'),
    ('DEFECTO_DESCARGAS = ("Mis carpetas", "Descargas", "Git")', 'DEFECTO_DESCARGAS = (carpeta("DOWNLOAD", "Descargas"), "Git")'),
    ("Clonar en SuitKey", "Clonar en este equipo"),
    ("Por defecto están dentro de tu disco SuitKey, así que se llevan solas a cualquier PC.",
     "Por defecto están en tus carpetas de Documentos y Descargas."),
    ("GitHub en tu SuitKey", "Tus proyectos de GitHub")])
cambiar("Agenda/app/main.py", [
    ('os.path.join(DISCO, "Mis carpetas", "Documentos")', '__import__("carpetas").carpeta("DOCUMENTS", "Documentos")')])
cambiar("VisorSTL/app/main.py", [
    ('os.path.join(DISCO, "Mis carpetas")', '__import__("carpetas").carpeta("DOCUMENTS", "Documentos")'),
    ("Arrastra desde Mis carpetas, con", "Arrástralo aquí, con")])
print("carpetas personales ok")
