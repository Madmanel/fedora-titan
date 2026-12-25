#!/usr/bin/python3
"""Los idiomas del escritorio: la lista de textos, el paso que los pone y el módulo que los lee. No necesita pantalla."""
import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(REPO, "packaging/idiomas"), os.path.join(REPO, "desktop/bin")]
import idiomas  # noqa: E402
import titan_idioma  # noqa: E402

TEXTOS = idiomas.cargar("textos.json")
FUENTES = subprocess.run(["git", "ls-files", "--", "desktop/bin", "desktop/session", "lxstore/lxstore", "desktop/shell"],
                         cwd=REPO, capture_output=True, text=True, check=True).stdout.split("\n")


def probar_lista():
    """No falta ningún texto y cada traducción conserva sus huecos."""
    assert idiomas.faltan() == 0
    assert idiomas.comprobar() == 0


def probar_codigo():
    """Todo el código, con las llamadas puestas, compila, y cada línea sigue donde estaba."""
    n = 0
    for rel in filter(None, FUENTES):
        ruta = os.path.join(REPO, rel)
        if rel.endswith("titan_idioma.py") or not idiomas.es_python(ruta):
            continue
        antes = idiomas.leer(ruta)
        despues, _ = idiomas.traducir_python(antes, "prueba", TEXTOS.__contains__)
        compile(despues, rel, "exec")
        fun = [{f.name: f.lineno for f in ast.walk(ast.parse(s)) if isinstance(f, ast.FunctionDef)} for s in (antes, despues)]
        assert all(0 <= fun[1][k] - v <= 1 for k, v in fun[0].items()), rel
        n += 1
    assert n > 60, n


def probar_reglas():
    f = 'A = "Oscuro"  # traducir al mostrar\nB = {"Cerrar": 1}\nc = 3\nd = f"{c} archivo{\'s\' if c != 1 else \'\'}"\ne = "Cerrar"\n'
    s, usados = idiomas.traducir_python(f, "x", {"Oscuro", "Cerrar", "{0} archivo{1}"}.__contains__)
    assert 'A = "Oscuro"' in s and "Oscuro" in usados and "_t_('Cerrar')" in s, s
    q, usados = idiomas.traducir_qml('text: "Cerrar"\nx: "Otras"  // traducir al mostrar\n// "Cerrar"\n',
                                     {"Cerrar", "Otras"}.__contains__, "Idioma.t")
    assert q == 'text: Idioma.t("Cerrar")\nx: "Otras"  // traducir al mostrar\n// "Cerrar"\n' and "Otras" in usados, q


def probar_pantalla_de_entrada():
    """El tema de SDDM trae sus textos en un .js al lado y lo importa."""
    with tempfile.TemporaryDirectory() as t:
        tema = os.path.join(t, "usr/share/sddm/themes/titan")
        os.makedirs(tema)
        shutil.copy(os.path.join(REPO, "desktop/labwc/sddm/titan/Main.qml"), tema)
        idiomas.aplicar(t)
        s = idiomas.leer(tema + "/Main.qml")
        assert 'Idioma.t("Contraseña")' in s and s.count('import "Idioma.js" as Idioma') == 1
        assert "Contrasenya" in idiomas.leer(tema + "/Idioma.js")


def probar_lectura():
    with tempfile.TemporaryDirectory() as t:
        os.makedirs(t + "/ca")
        with open(t + "/ca/x.json", "w", encoding="utf-8") as fh:
            json.dump({"{0} archivo{1}": "{0} {1?fitxer|fitxers}", "Cerrar": "Tanca"}, fh)
        titan_idioma.CARPETA = t
        ca, es, en = (titan_idioma.para("x", i) for i in ("ca", "es", "en"))
        assert (ca("Cerrar"), es("Cerrar"), en("Cerrar")) == ("Tanca", "Cerrar", "Cerrar")
        assert (ca("{0} archivo{1}", "1", ""), ca("{0} archivo{1}", "2", "s")) == ("1 fitxer", "2 fitxers")
        assert es("{0} archivo{1}", "{x}", "s") == "{x} archivos"


def probar_textos():
    """Todos los textos con huecos se pueden rellenar, con valores y vacíos."""
    for clave, v in TEXTOS.items():
        n = len(set(idiomas.HUECO.findall(clave)))
        for texto in v if n else ():
            for valor in ("", "7"):
                titan_idioma._elegir(texto, [valor] * n).format(*[valor] * n)


def probar_idioma_del_sistema():
    quedan = {k: os.environ.pop(k, None) for k in ("LC_ALL", "LC_MESSAGES", "LANG", "XDG_CONFIG_HOME", "HOME")}
    try:
        for lang, sale in (("ca_ES.UTF-8", "ca"), ("en_GB.UTF-8", "en"), ("es_MX.UTF-8", "es"), ("de_DE.UTF-8", "es"), ("C", "es")):
            os.environ["LANG"] = lang
            assert titan_idioma.actual() == sale, lang
        os.environ.update(TITAN_IDIOMA="ca_ES.UTF-8", LC_ALL="C")      # como la Tienda con dnf
        assert titan_idioma.actual() == "ca"
        del os.environ["TITAN_IDIOMA"], os.environ["LC_ALL"]
        with tempfile.TemporaryDirectory() as t:
            os.environ["HOME"] = t
            assert titan_idioma.carpeta("DOWNLOAD", "Descargas") == t + "/Descargas"
            os.mkdir(t + "/.config")
            with open(t + "/.config/user-dirs.dirs", "w", encoding="utf-8") as fh:
                fh.write('# x\nXDG_DOWNLOAD_DIR="$HOME/Baixades"\n')
            assert titan_idioma.carpeta("DOWNLOAD", "Descargas") == t + "/Baixades"
    finally:
        os.environ.pop("LANG", None)
        os.environ.update({k: v for k, v in quedan.items() if v is not None})


if __name__ == "__main__":
    for nombre, f in list(globals().items()):
        if nombre.startswith("probar_"):
            f()
            print("bien:", nombre)
