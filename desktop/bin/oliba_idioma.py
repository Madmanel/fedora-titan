"""Textos del escritorio y de las apps en catalán e inglés. El castellano es el del código.

El código se escribe en castellano y sin marcas. Al construir el paquete, packaging/idiomas/idiomas.py cambia
cada texto que está en su lista por una llamada a lo que devuelve para(). En castellano no se carga nada; en
los demás idiomas, cada módulo carga solo sus textos."""
import os

IDIOMAS = {"es": "Castellano", "ca": "Català", "en": "English"}
CARPETA = os.environ.get("OLIBA_IDIOMAS") or "/usr/share/oliba/idiomas"


def actual():
    """«es», «ca» o «en», según el idioma del sistema. Con cualquier otro, castellano."""
    for v in ("OLIBA_IDIOMA", "LC_ALL", "LC_MESSAGES", "LANG"):   # la primera, de quien pone LC_ALL=C para leer órdenes
        if os.environ.get(v):
            return os.environ[v][:2] if os.environ[v][:2] in IDIOMAS else "es"
    return "es"


def _trasladar():
    """Quien acaba de actualizar desde las versiones con los nombres antiguos y abre una app sin haber vuelto a entrar."""
    try:
        with open(os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"),
                               "oliba/traslado"), encoding="utf-8") as fh:
            if not fh.read(7).startswith("vuelto "):
                return
    except OSError:
        pass
    try:
        import oliba_traslado
    except ImportError:              # al construir el paquete o en las pruebas
        return
    oliba_traslado.desde_app()


_trasladar()


def _elegir(texto, valores):
    """Resuelve los {1?uno|varios}: lo primero si el valor está vacío, lo segundo si no."""
    import re
    return re.sub(r"\{(\d+)\?([^|{}]*)\|([^{}]*)\}", lambda m: m[3] if valores[int(m[1])] else m[2], texto)


def para(modulo, idioma=None):
    """La función que traduce los textos de un módulo: t("Abrir"), o t("Abrir {0}", nombre)."""
    idioma, textos = idioma or actual(), {}
    if idioma != "es":
        import json
        try:
            with open(os.path.join(CARPETA, idioma, modulo + ".json"), encoding="utf-8") as fh:
                textos = json.load(fh)
        except (OSError, ValueError):
            pass

    def t(texto, *valores):
        texto = textos.get(texto, texto)
        if not valores:
            return texto
        return (_elegir(texto, valores) if "?" in texto else texto).format(*valores)
    return t


def disponibles():
    """[(nombre, código)] de los idiomas del escritorio que están instalados, primero el de España."""
    import re
    import subprocess
    from PySide6.QtCore import QLocale
    try:
        hay = subprocess.run(["locale", "-a"], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        hay = ""
    codigos = set(re.findall(r"(?mi)^(es_[A-Z]{2}|ca_ES|en_US|en_GB)\.utf-?8$", hay)) | {"es_ES"}
    nombres = {c: "Català" if c == "ca_ES" else f"{IDIOMAS[c[:2]] if c[:2] != 'es' else 'Español'} "
               f"({QLocale(c).nativeTerritoryName()})" for c in codigos}
    orden = ["es_ES", "ca_ES", "en_GB", "en_US"]
    return sorted(((n, c) for c, n in nombres.items()),
                  key=lambda x: (orden.index(x[1]) if x[1] in orden else len(orden), x[0]))


def qlocale():
    """Para escribir números y fechas como en el idioma del sistema."""
    from PySide6.QtCore import QLocale
    codigo = next((os.environ[v] for v in ("OLIBA_IDIOMA", "LC_ALL", "LANG") if os.environ.get(v)), "")
    return QLocale(codigo.split(".")[0]) if codigo[:2] in IDIOMAS else QLocale(QLocale.Spanish)


def coma(numero):
    """«3.5» con coma decimal, salvo en inglés."""
    return numero if actual() == "en" else numero.replace(".", ",")


def carpeta(clave, reserva):
    """Una carpeta personal (DOWNLOAD, PICTURES…): su nombre depende del idioma con que se creó la cuenta."""
    casa = os.path.expanduser("~")
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(casa, ".config")
    try:
        with open(os.path.join(base, "user-dirs.dirs"), encoding="utf-8") as fh:
            for linea in fh:
                nombre, _, valor = linea.strip().partition("=")
                if nombre == f"XDG_{clave}_DIR" and valor.strip('"'):
                    return valor.strip('"').replace("$HOME", casa).rstrip("/")
    except OSError:
        pass
    return os.path.join(casa, reserva)


def permiso(mensaje, accion):
    """El motivo por el que se pide la contraseña, en el idioma del sistema. Polkit lo manda en inglés, pero el paquete
    que lo pide suele traer su traducción. Si no la hay, lo devuelve igual."""
    import gettext
    import glob
    from xml.etree import ElementTree
    for ruta in glob.glob("/usr/share/polkit-1/actions/*.policy"):
        try:
            with open(ruta, "rb") as fh:
                texto = fh.read()
            if accion.encode() not in texto:
                continue
            for a in ElementTree.fromstring(texto).iter("action"):
                m = a.find("message")
                if a.get("id") == accion and m is not None and m.get("gettext-domain") and (m.text or "").strip() == mensaje:
                    return gettext.translation(m.get("gettext-domain"), "/usr/share/locale", [actual()]).gettext(mensaje)
        except (OSError, ValueError, SyntaxError):
            continue
    return mensaje


if __name__ == "__main__":      # oliba_idioma.py permiso MENSAJE ACCIÓN: lo usa el escritorio al pedir la contraseña
    import sys
    if sys.argv[1:2] == ["permiso"] and len(sys.argv) == 4:
        print(permiso(sys.argv[2].strip(), sys.argv[3]))
