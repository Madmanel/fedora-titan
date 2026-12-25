"""Textos del escritorio y de las apps en catalán e inglés. El castellano es el del código.

El código se escribe en castellano y sin marcas. Al construir el paquete, packaging/idiomas/idiomas.py cambia
cada texto que está en su lista por una llamada a lo que devuelve para(). En castellano no se carga nada; en
los demás idiomas, cada módulo carga solo sus textos."""
import json
import os
import re

IDIOMAS = {"es": "Castellano", "ca": "Català", "en": "English"}
CARPETA = os.environ.get("TITAN_IDIOMAS") or "/usr/share/titan/idiomas"
_HUECO = re.compile(r"\{(\d+)(?:\?([^|{}]*)\|([^{}]*))?\}")


def actual():
    """«es», «ca» o «en», según el idioma del sistema. Con cualquier otro, castellano."""
    for v in ("LC_ALL", "LC_MESSAGES", "LANG"):
        if os.environ.get(v):
            return os.environ[v][:2] if os.environ[v][:2] in IDIOMAS else "es"
    return "es"


def _rellenar(texto, valores):
    """Pone los valores en sus huecos: {0}, o {0?uno|varios} para elegir según si el valor está vacío."""
    def hueco(m):
        v = valores[int(m[1])]
        return v if m[2] is None else (m[3] if v else m[2])
    return _HUECO.sub(hueco, texto)


def para(modulo, idioma=None):
    """La función que traduce los textos de un módulo: t("Abrir"), o t("Abrir {0}", nombre)."""
    idioma, textos = idioma or actual(), {}
    if idioma != "es":
        try:
            with open(os.path.join(CARPETA, idioma, modulo + ".json"), encoding="utf-8") as fh:
                textos = json.load(fh)
        except (OSError, ValueError):
            pass

    def t(texto, *valores):
        texto = textos.get(texto, texto)
        return _rellenar(texto, valores) if valores else texto
    return t


def qlocale():
    """Para escribir números y fechas como en el idioma del sistema."""
    from PySide6.QtCore import QLocale
    codigo = next((os.environ[v] for v in ("LC_ALL", "LANG") if os.environ.get(v)), "")
    return QLocale(codigo.split(".")[0]) if codigo[:2] in IDIOMAS else QLocale(QLocale.Spanish)


def carpeta(clave, reserva):
    """Una carpeta personal (DOWNLOAD, PICTURES…): su nombre depende del idioma con que se creó la cuenta."""
    casa = os.path.expanduser("~")
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(casa, ".config")
    try:
        with open(os.path.join(base, "user-dirs.dirs"), encoding="utf-8") as fh:
            m = re.search(rf'^\s*XDG_{clave}_DIR="(.+)"', fh.read(), re.M)
        if m:
            return m[1].replace("$HOME", casa).rstrip("/")
    except OSError:
        pass
    return os.path.join(casa, reserva)
