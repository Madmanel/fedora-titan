#!/usr/bin/python3
"""Pone en catalán e inglés lo que el código dice en castellano.

  idiomas.py aplicar PAYLOAD   prepara el árbol ya construido (lo llama build_payload.py)
  idiomas.py faltan [todo]     enseña los textos del repositorio que aún no están en la lista; sin «todo», solo
                               los que parecen castellano
  idiomas.py comprobar         mira que las traducciones conserven sus huecos y no sobre ninguna

textos.json: {"castellano": ["catalán", "inglés"]}. Los huecos de un f-string son {0}, {1}…, y una traducción
puede elegir según si el valor está vacío: «{0} archivo{1}» → «{0} {1?file|files}».
no_traducir.json: textos en castellano que no lee nadie o que deben quedarse como están.
Un texto que además se guarda o se compara (una categoría del menú, un ajuste) no puede cambiar en el código: su
línea, o la primera de su instrucción, lleva el comentario «traducir al mostrar», y quien lo enseña llama a
titan_idioma.para(…) o a Idioma.t(…).
Lo que no está en textos.json se queda en castellano, así que una app a medio traducir funciona igual."""
import ast
import json
import os
import re
import subprocess
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(AQUI))
LENGUAS = ("ca", "en")
AL_MOSTRAR = "traducir al mostrar"
HUECO = re.compile(r"\{(\d+)(?:\?[^|{}]*\|[^{}]*)?\}")


def cargar(nombre):
    with open(os.path.join(AQUI, nombre), encoding="utf-8") as fh:
        return json.load(fh)


# ------------------------------------------------------------------ Python
def _docs(arbol):
    """Los textos sueltos (docstrings) y los que no pueden ser una llamada (match, trozos de f-string)."""
    fuera = set()
    for n in ast.walk(arbol):
        if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant):
            fuera.add(id(n.value))
        elif isinstance(n, ast.JoinedStr):
            fuera.update(id(v) for v in n.values if isinstance(v, ast.Constant))
        elif isinstance(n, ast.FormattedValue) and n.format_spec:
            fuera.update(id(v) for v in ast.walk(n.format_spec))
        elif isinstance(n, ast.match_case):
            fuera.update(id(v) for v in ast.walk(n.pattern))
    return fuera


def clave(n):
    """El texto de un nodo, con {0}, {1}… donde el f-string pone valores. None si lleva llaves suyas."""
    if isinstance(n, ast.Constant):
        return n.value
    out, i = "", 0
    for v in n.values:
        if isinstance(v, ast.Constant):
            if "{" in v.value or "}" in v.value:
                return None
            out += v.value
        else:
            out += "{%d}" % i
            i += 1
    return out


def textos_python(arbol):
    """Una palabra suelta en minúsculas casi siempre es una clave («zona», «activo»): solo cuenta como texto si es una
    de las dos salidas de un «esto if … else aquello»."""
    fuera = _docs(arbol)
    elegidos = {id(r) for n in ast.walk(arbol) if isinstance(n, ast.IfExp) for r in (n.body, n.orelse)}
    fuera.update(id(n) for n in ast.walk(arbol) if isinstance(n, ast.Constant) and isinstance(n.value, str)
                 and re.fullmatch(r"[a-z]+", n.value) and id(n) not in elegidos)
    for n in ast.walk(arbol):
        if id(n) not in fuera and (isinstance(n, ast.JoinedStr) or
                                   isinstance(n, ast.Constant) and isinstance(n.value, str)):
            yield n


def al_mostrar(arbol, fuente):
    """Los nodos de las instrucciones que llevan el comentario «traducir al mostrar»."""
    lineas = {i for i, l in enumerate(fuente.split("\n"), 1) if AL_MOSTRAR in l}
    return {id(v) for n in ast.walk(arbol) if isinstance(n, (ast.expr, ast.Assign, ast.Return)) and n.lineno in lineas
            for v in ast.walk(n)}


def traducir_python(fuente, modulo, vale):
    """(fuente con las llamadas puestas, textos que usa). Conserva los números de línea."""
    arbol = ast.parse(fuente)
    luego = al_mostrar(arbol, fuente)
    datos = fuente.encode()
    inicio = [0]
    for linea in datos.splitlines(keepends=True):
        inicio.append(inicio[-1] + len(linea))
    usados = {id(n): clave(n) for n in textos_python(arbol) if vale(clave(n))}
    marcados = {k: v for k, v in usados.items() if k not in luego}
    if not marcados:
        return fuente, set(usados.values())

    def pos(n):
        return inicio[n.lineno - 1] + n.col_offset, inicio[n.end_lineno - 1] + n.end_col_offset

    def dentro(n):
        """Los nodos marcados más cercanos por debajo de n."""
        for h in ast.iter_child_nodes(n):
            if id(h) in marcados:
                yield h
            else:
                yield from dentro(h)

    def trozo(a, b, nodos):
        out = b""
        for h in sorted(nodos, key=pos):
            x, y = pos(h)
            out += datos[a:x] + llamada(h)
            a = y
        return out + datos[a:b]

    def llamada(n):
        a, b = pos(n)
        args = []
        if isinstance(n, ast.JoinedStr):
            for v in n.values:
                if isinstance(v, ast.FormattedValue):
                    x, y = pos(v)
                    args.append(b'f"' + trozo(x, y, dentro(v)) + b'"')
        cuerpo = b"_t_(" + b", ".join([repr(marcados[id(n)]).encode()] + args)
        # Mismos renglones que el original, para que un error señale la línea de siempre
        return cuerpo + b"\n" * (datos[a:b].count(b"\n") - cuerpo.count(b"\n")) + b")"

    nuevo = trozo(0, len(datos), dentro(arbol))
    primero = next(n for i, n in enumerate(arbol.body)
                   if not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant))
                   and not (isinstance(n, ast.ImportFrom) and n.module == "__future__"))
    # Nada traducido va antes de la primera instrucción, así que su posición no ha cambiado
    donde = inicio[(primero.decorator_list[0] if getattr(primero, "decorator_list", None) else primero).lineno - 1]
    nuevo = (nuevo[:donde] + b"from titan_idioma import para as _t_; _t_ = _t_(%r); " % modulo
             + nuevo[donde:]) if not isinstance(primero, (ast.FunctionDef, ast.ClassDef, ast.If, ast.Try, ast.For, ast.With)) \
        else (nuevo[:donde] + b"from titan_idioma import para as _t_; _t_ = _t_(%r)\n" % modulo + nuevo[donde:])
    nuevo = nuevo.decode()
    ast.parse(nuevo)
    return nuevo, set(usados.values())


# ------------------------------------------------------------------ QML
_QML = re.compile(r'//[^\n]*|/\*.*?\*/|(?<=[=(,:!&|?])\s*/(?![/*])(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\n\[])+/[gimsuy]*'
                  r'|"((?:\\.|[^"\\\n])*)"|\'((?:\\.|[^\'\\\n])*)\'', re.S)


def textos_qml(fuente):
    """(principio, fin, texto) de cada cadena, sin las de los import ni las que son clave de un objeto."""
    for m in _QML.finditer(fuente):
        crudo = m[1] if m[1] is not None else m[2]
        if not crudo:
            continue
        linea = fuente[fuente.rfind("\n", 0, m.start()) + 1:m.start()]
        antes, despues = fuente[:m.start()].rstrip()[-1:], fuente[m.end():m.end() + 20].lstrip()[:1]
        if linea.lstrip().startswith(("import ", "pragma ")) or despues == ":" and antes in "{,":
            continue
        try:
            texto = json.loads('"' + crudo.replace("\\'", "'").replace('"', '\\"' if m[2] is not None else '"') + '"')
        except ValueError:
            continue
        yield m.start(), m.end(), texto


def traducir_qml(fuente, vale, funcion):
    out, fin, usados = [], 0, set()
    for a, b, texto in textos_qml(fuente):
        if vale(texto):
            usados.add(texto)
            if AL_MOSTRAR in fuente[b:(fuente + "\n").index("\n", b)]:
                continue
            out += [fuente[fin:a], funcion, "(", json.dumps(texto, ensure_ascii=False), ")"]
            fin = b
    return "".join(out) + fuente[fin:], usados


# ------------------------------------------------------------------ lanzadores, menú y permisos
def traducir_lanzador(fuente, textos):
    out = []
    for linea in fuente.split("\n"):
        out.append(linea)
        m = re.match(r"(Name|GenericName|Comment|Keywords)=(.+)", linea)
        if m and m[2] in textos:
            out += [f"{m[1]}[{k}]={textos[m[2]][i]}" for i, k in enumerate(LENGUAS)]
    return "\n".join(out)


def traducir_permiso(fuente, textos):
    def poner(m):
        t = textos.get(m[3])
        return m[0] + "".join(f'\n{m[1]}<{m[2]} xml:lang="{k}">{t[i]}</{m[2]}>' for i, k in enumerate(LENGUAS)) if t else m[0]
    return re.sub(r"([ \t]*)<(description|message)>([^<]+)</\2>", poner, fuente)


# ------------------------------------------------------------------ órdenes
def es_python(ruta):
    if ruta.endswith(".py"):
        return True
    if "." in os.path.basename(ruta):
        return False
    with open(ruta, "rb") as fh:
        return b"python" in fh.readline() if fh.read(2) == b"#!" else False


def leer(ruta):
    with open(ruta, encoding="utf-8") as fh:
        return fh.read()


def aplicar(raiz):
    textos = cargar("textos.json")
    destino = os.path.join(raiz, "usr/share/titan/idiomas")
    usados = {}

    def guardar(ruta, s):
        with open(ruta, "w", encoding="utf-8") as fh:
            fh.write(s)

    def vale(s):
        return s in textos

    for carpeta, _, nombres in os.walk(raiz):
        for n in sorted(nombres):
            ruta = os.path.join(carpeta, n)
            if os.path.islink(ruta) or n == "titan_idioma.py":
                continue
            modulo = re.sub(r"\.(py|qml)$", "", n)
            if n.endswith(".qml") and "/sddm/" not in ruta and n != "Idioma.qml":
                s, u = traducir_qml(leer(ruta), vale, "Idioma.t")
                usados.setdefault("shell", set()).update(u)
            elif n.endswith(".qml") and "/sddm/" in ruta:
                s, u = traducir_qml(leer(ruta), vale, "Idioma.t")
                usados.setdefault("@" + carpeta, set()).update(u)
                s = re.sub(r"(?m)^import ", 'import "Idioma.js" as Idioma\nimport ', s, count=1) if u else s
            elif n.endswith(".desktop"):
                s, u = traducir_lanzador(leer(ruta), textos), ()
            elif n.endswith(".policy"):
                s, u = traducir_permiso(leer(ruta), textos), ()
            elif es_python(ruta):
                if "/lxstore/" in ruta:
                    modulo = "lxstore-" + modulo
                s, u = traducir_python(leer(ruta), modulo, vale)
                usados.setdefault(modulo, set()).update(u)
            else:
                continue
            guardar(ruta, s)
    for i, k in enumerate(LENGUAS):
        os.makedirs(os.path.join(destino, k), exist_ok=True)
        for modulo, claves in usados.items():
            if claves and modulo[0] != "@":
                guardar(os.path.join(destino, k, modulo + ".json"),
                        json.dumps({c: textos[c][i] for c in sorted(claves)}, ensure_ascii=False, indent=0))
    # La pantalla de entrada no puede leer archivos: sus pocos textos van en su propio .js
    for modulo, claves in usados.items():
        if modulo[0] == "@" and claves:
            tabla = {k: {c: textos[c][i] for c in sorted(claves)} for i, k in enumerate(LENGUAS)}
            guardar(os.path.join(modulo[1:], "Idioma.js"),
                    ".pragma library\nvar textos = (" + json.dumps(tabla, ensure_ascii=False, indent=1) +
                    ")[Qt.locale().name.substring(0, 2)] || {}\n"
                    "// En el Reino Unido, el día va antes que el mes\n"
                    "function t(s) { var r = textos[s] || s; return Qt.locale().name === \"en_GB\" ? "
                    "r.replace(\"MMMM d\", \"d MMMM\") : r }\n")
    print("idiomas:", sum(map(len, usados.values())), "textos puestos en", ", ".join(LENGUAS))


CARPETAS = ("desktop/bin", "desktop/shell", "desktop/session", "desktop/labwc", "desktop/desktop-entries",
            "desktop/polkit", "desktop/skel/menu.json", "lxstore/lxstore", "packaging/debian/tienda")


CASTELLANO = re.compile(r"[áéíóúñ¿¡«]|\b(el|la|los|las|de|un|una|se|que|con|sin|para|por|en|del|al|hay|ya|todo|nuevo|"
                        r"nueva|cerrar|abrir)\b", re.I)


def parece_texto(s):
    """Descarta lo que no lee una persona: claves, rutas, órdenes, colores, hojas de estilo."""
    if not s or len(re.findall(r"[^\W\d_]", re.sub(r"\{\d+\}", "", s))) < 2 or len(s) > 1500:
        return False
    if re.fullmatch(r"[\w.:/@%+*=#?&{}\\-]+", s) and not re.search(r"[áéíóúñü]", s, re.I) \
            and not re.fullmatch(r"[A-Z][a-z]+[.:]?", s):
        return False
    return not re.search(r"\{\s|;\s*\n|(^|[;\s])[a-z-]+: ?[#\w{][^ ]*;|^<\?|Q[A-Z]\w+[:{ ].*\{", s)


def encontrados(parece=parece_texto):
    """{archivo: {texto: pista}} de todo el repositorio."""
    out = {}
    nombres = subprocess.run(["git", "ls-files", "--", *CARPETAS], cwd=REPO, capture_output=True, text=True).stdout.split("\n")
    for rel in filter(None, nombres):
        ruta, base = os.path.join(REPO, rel), os.path.basename(rel)
        modulo = ("lxstore-" if rel.startswith("lxstore") else "") + re.sub(r"\.(py|qml)$", "", base)
        t = out.setdefault(modulo, {})
        if base == "menu.json":
            t.update((c["name"], "") for c in json.loads(leer(ruta))["categories"])
        elif base.endswith(".qml"):
            t.update((x, "") for _, _, x in textos_qml(leer(ruta)) if parece(x))
        elif base.endswith(".desktop"):
            t.update((x, "") for _, x in re.findall(r"(?m)^(Name|GenericName|Comment|Keywords)=(.+)", leer(ruta)))
        elif base.endswith(".policy"):
            t.update((x, "") for _, x in re.findall(r"<(description|message)>([^<]+)<", leer(ruta)))
        elif es_python(ruta) and base != "titan_idioma.py":
            f = leer(ruta)
            for n in textos_python(ast.parse(f)):
                k = clave(n)
                if k is None or not parece(k):
                    continue
                t[k] = "  ".join(ast.unparse(v.value) for v in n.values if isinstance(v, ast.FormattedValue)) \
                    if isinstance(n, ast.JoinedStr) else ""
    return out


def faltan(todo=False):
    textos, no = cargar("textos.json"), cargar("no_traducir.json")
    total = 0
    for modulo, t in encontrados().items():
        nuevos = [(k, p) for k, p in t.items() if k not in textos and (todo or k not in no and CASTELLANO.search(k))]
        if nuevos:
            print("==", modulo)
        for k, p in nuevos:
            print("  ", json.dumps(k, ensure_ascii=False), "   ← " + p if p else "")
        total += len(nuevos)
    print(total, "sin traducir")
    return total


def comprobar():
    textos, malos = cargar("textos.json"), 0
    hay = set().union(*encontrados(lambda s: True).values())
    for k, v in textos.items():
        for i, t in enumerate(v):
            falla = (not t or set(HUECO.findall(k)) != set(HUECO.findall(t)) or
                     sorted(re.findall(r"%[sd]|\{\w*\}|</?(?:a|b|i|p|br|li|ul|h\d|span|small)\b", k)) != sorted(re.findall(r"%[sd]|\{\w*\}|</?(?:a|b|i|p|br|li|ul|h\d|span|small)\b", re.sub(r"\{(\d+)\?[^}]*\}", r"{\1}", t)))
                     or (k[:1].isspace(), k[-1:].isspace()) != (t[:1].isspace(), t[-1:].isspace()))
            if falla:
                malos += 1
                print(LENGUAS[i], json.dumps(k, ensure_ascii=False), "→", json.dumps(t, ensure_ascii=False))
        if k not in hay:
            malos += 1
            print("no está en el código:", json.dumps(k, ensure_ascii=False))
    print(len(textos), "textos,", malos, "por revisar")
    return malos


if __name__ == "__main__":
    orden = sys.argv[1] if len(sys.argv) > 1 else ""
    if orden == "aplicar" and len(sys.argv) == 3:
        aplicar(sys.argv[2])
    elif orden == "faltan":
        sys.exit(1 if faltan(sys.argv[2:] == ["todo"]) else 0)
    elif orden == "comprobar":
        sys.exit(1 if comprobar() else 0)
    else:
        sys.exit(__doc__)
