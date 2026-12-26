"""Adapta el HTML de los correos a lo que sabe dibujar Qt sin un navegador dentro.

Un navegador incrustado gasta unos 280 MB; el texto con formato de Qt, casi nada, pero no entiende cajas con
fondo o relleno, botones, hojas de estilo con clases ni texto oculto, que es justo con lo que se hacen los
correos. Aquí se lee el HTML, se calculan los estilos y se vuelve a escribir con tablas, que Qt sí entiende.
De paso solo sobrevive lo conocido: ni programas, ni formularios, ni marcos.
"""
import html
import ipaddress
import re
import socket
import urllib.parse
import urllib.request
from html.parser import HTMLParser

SUELTAS = {"br", "img", "hr", "meta", "link", "input", "col", "area", "base", "wbr", "source", "embed", "param"}
FUERA = {"script", "style", "head", "title", "meta", "link", "object", "iframe", "svg", "video", "audio", "form_",
         "noscript", "template", "select", "textarea", "input", "col", "colgroup", "map", "area", "base", "embed"}
BLOQUES = {"div", "p", "center", "section", "article", "header", "footer", "main", "nav", "aside", "figure",
           "figcaption", "address", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "body", "fieldset", "form"}
EN_LINEA = {"b", "strong", "i", "em", "u", "s", "strike", "del", "small", "big", "sub", "sup", "code", "tt", "span",
            "font", "cite", "ins", "kbd", "mark", "abbr", "q", "label", "time", "a"}
TITULOS = {"h1": 26, "h2": 21, "h3": 17, "h4": 15, "h5": 13, "h6": 12}
HEREDA = ("font-size", "color", "text-transform", "text-align", "line-height", "white-space", "font-family")
COLOR = re.compile(r"#[0-9a-f]{3,8}\b|rgba?\([^)]*\)|\b(?:white|black|red|green|blue|gray|grey|silver|navy|teal|orange|"
                   r"yellow|purple|maroon|olive|lime|aqua|fuchsia|gold|pink|brown|tomato|crimson|beige|ivory|snow|"
                   r"whitesmoke|lightgr[ae]y|darkgr[ae]y|dimgr[ae]y|gainsboro|transparent)\b", re.I)
RELLENO_OCULTO = re.compile("[\u200b\u200c\u200d\u034f\u00ad\ufeff\u2007\u00a0 ]{8,}")
TOPE_IMAGEN = 8 * 1024 * 1024
MAX_NODOS = 20000   # un correo normal no pasa de unos miles


class Nodo:
    __slots__ = ("tag", "at", "hijos", "padre", "css")

    def __init__(self, tag, at=None, padre=None):
        self.tag, self.at, self.hijos, self.padre, self.css = tag, at or {}, [], padre, {}

    def texto(self):
        return "".join(h if isinstance(h, str) else "" if h.tag in FUERA else h.texto() for h in self.hijos)

    def busca(self, tag):
        for h in self.hijos:
            if not isinstance(h, str):
                if h.tag == tag:
                    yield h
                yield from h.busca(tag)


class Lector(HTMLParser):
    """HTML a árbol, cerrando solo lo que los correos dejan abierto."""
    CIERRA = {"td": {"td", "th"}, "th": {"td", "th"}, "tr": {"tr", "td", "th"}, "li": {"li"}, "option": {"option"}}
    TOPE = {"td": {"table"}, "th": {"table"}, "tr": {"table"}, "li": {"ul", "ol", "td"}, "option": {"select"}}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.raiz = self.n = Nodo("raiz")
        self.hoja, self.cuantos, self.hondo = [], 0, 0

    def _cierra(self, tags, tope):
        x, hasta = self.n, None
        while x.padre and x.tag not in tope:
            if x.tag in tags:
                hasta = x
            x = x.padre
        if hasta:
            self.n = hasta.padre

    def handle_starttag(self, tag, attrs):
        self.cuantos += 1
        if self.cuantos > MAX_NODOS:
            return
        if tag in self.CIERRA:
            self._cierra(self.CIERRA[tag], self.TOPE[tag])
        elif tag in BLOQUES or tag in ("table", "ul", "ol", "hr"):
            self._cierra({"p"}, {"td", "th", "div", "table", "li", "blockquote"})
        if tag in ("html", "tbody", "thead", "tfoot"):
            return
        x = Nodo(tag, {k: v or "" for k, v in attrs}, self.n)
        self.n.hijos.append(x)
        hondo, p = 0, x
        while p.padre:
            hondo, p = hondo + 1, p.padre
        if tag not in SUELTAS and hondo < 120:   # más hondo no es un correo, es un ataque
            self.n = x

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in SUELTAS and self.n.tag == tag:
            self.n = self.n.padre

    def handle_endtag(self, tag):
        x = self.n
        tope = {"table"} if tag in ("td", "th", "tr") else set() if tag in ("table", "body") else {"td", "th"}
        while x.padre and x.tag != tag:
            if x.tag in tope:
                return
            x = x.padre
        if x.padre:
            self.n = x.padre

    def handle_data(self, d):
        if self.n.tag == "style":
            self.hoja.append(d)
        elif self.cuantos <= MAX_NODOS:
            self.n.hijos.append(d)


# --- estilos ---
def _declaraciones(t):
    res = {}
    for d in re.split(r";(?![^(]*\))", t):
        k, _, v = d.partition(":")
        k, v = k.strip().lower(), v.replace("!important", "").strip()
        if not k or not v:
            continue
        if k in ("padding", "margin"):
            p = v.split()
            p = p * 4 if len(p) == 1 else p * 2 if len(p) == 2 else p + [p[1]] if len(p) == 3 else p[:4]
            res.update({f"{k}-{lado}": x for lado, x in zip(("top", "right", "bottom", "left"), p)})
        elif k == "border":
            res.update({f"border-{lado}": v for lado in ("top", "right", "bottom", "left")})
        elif k in ("background", "background-color"):
            c = COLOR.search(v)
            if c:
                res["background-color"] = c[0]
            elif v.lower() == "none":
                res["background-color"] = "transparent"
        elif k == "font":
            x = re.search(r"([\d.]+(?:px|pt|em|rem|%))(?:/([\d.]+\w*%?))?\s+(.+)", v)
            if x:
                res["font-size"], res["font-family"] = x[1], x[3]
                if x[2]:
                    res["line-height"] = x[2]
            if re.search(r"\b(bold|[6-9]00)\b", v):
                res["font-weight"] = "bold"
        else:
            res[k] = v
    return res


def _reglas(hojas):
    """[(peso, orden, [(etiqueta, clases, id)…], declaraciones)] de las hojas de estilo. Sin @media: son para móvil."""
    t, res = re.sub(r"(?s)/\*.*?\*/|<!--|-->", "", "\n".join(hojas)), []
    fuera, hondo, dentro = [], 0, False
    for trozo in re.split(r"([{}])", t):   # quita los bloques @… enteros, con lo que lleven dentro
        if trozo == "{":
            hondo += 1
        elif trozo == "}":
            hondo -= 1
            if hondo <= 0:
                hondo = 0
                if dentro:
                    dentro = False
                    continue
        elif hondo == 0 and trozo.rpartition(";")[2].strip().startswith("@"):
            dentro = True
        if not dentro:
            fuera.append(trozo)
    for sel, dec in re.findall(r"([^{}]+)\{([^{}]*)\}", "".join(fuera))[:1500]:
        dec = _declaraciones(dec)
        for s in sel.split(",") if dec else ():
            piezas = []
            for p in s.replace(">", " ").split():
                x = re.fullmatch(r"(\*|[a-z][a-z0-9]*)?((?:[.#][\w-]+)*)", p, re.I)
                if not x:
                    break
                piezas.append(((x[1] or "*").lower(), set(re.findall(r"\.([\w-]+)", x[2])), "".join(re.findall(r"#([\w-]+)", x[2])[:1])))
            else:
                if piezas:
                    peso = sum(100 * bool(i) + 10 * len(c) + (e != "*") for e, c, i in piezas)
                    res.append((peso, len(res), piezas, dec))
    return sorted(res, key=lambda r: r[:2])


def _casa(n, pieza):
    e, clases, i = pieza
    return e in ("*", n.tag) and (not i or n.at.get("id") == i) and clases <= set(n.at.get("class", "").split())


def _cumple(n, piezas):
    if not _casa(n, piezas[-1]):
        return False
    resto, x = piezas[:-1], n.padre
    while resto and x:
        if _casa(x, resto[-1]):
            resto = resto[:-1]
        x = x.padre
    return not resto


def _px(v, fuente=14.0, todo=None):
    x = re.match(r"\s*(-?[\d.]+)\s*(px|pt|em|rem|%|vw)?", str(v or ""))
    if not x or x[1].strip("-.") == "":
        return None
    try:
        n = float(x[1])
    except ValueError:
        return None
    u = x[2] or "px"
    if u == "px":
        return n
    if u == "pt":
        return n * 4 / 3
    if u in ("em", "rem"):
        return n * (fuente if u == "em" else 16)
    return None if todo is None else n * todo / 100


def _color(v):
    """El color en #rrggbb; lo translúcido, mezclado con blanco. None si no pinta nada."""
    v = (v or "").strip().lower()
    x = re.match(r"rgba?\(([^)]*)\)", v)
    if x:
        p = re.findall(r"[\d.]+%?", x[1])
        try:
            r = [float(c.rstrip("%")) * (2.55 if c.endswith("%") else 1) for c in p[:3]]
            a = min(1, float(p[3].rstrip("%")) / (100 if p[3].endswith("%") else 1)) if len(p) > 3 else 1
        except ValueError:
            return None
        if len(r) < 3 or a < .02:
            return None
        return "#" + "".join(f"{min(255, int(c * a + 255 * (1 - a))):02x}" for c in r)
    x = re.fullmatch(r"#([0-9a-f]{3,8})", v)
    if x:
        h = x[1]
        if len(h) in (3, 4):
            h = "".join(c * 2 for c in h)
        return None if len(h) == 8 and h[6:] == "00" else "#" + h[:6].ljust(6, "0")
    if re.fullmatch(r"[0-9a-f]{6}", v):   # bgcolor sin almohadilla
        return "#" + v
    return v if v != "transparent" and COLOR.fullmatch(v) else None


def _borde(v, fuente):
    if not v or re.search(r"\bnone\b|\bhidden\b", v):
        return None
    x = re.search(r"(?:^|\s)([\d.]+(?:px|pt|em)?|thin|medium|thick)(?=\s|$)", v)
    g = {"thin": 1, "medium": 2, "thick": 3}.get(x[1]) or _px(x[1], fuente) if x else 1
    if not g:
        return None
    c = COLOR.search(v)
    return max(1, round(g)), (_color(c[0]) if c else None) or "#808080"


class Adaptado:
    """Resultado: .html para Qt, .imagenes {n: (origen, ancho, alto)}, .botones {n: datos}, .remotas y .cita."""

    def __init__(self, fuente, ancho, medida=lambda src: None, con_cita=True):
        """medida(origen) dice (ancho, alto) de una imagen, o None si no se tiene y no debe salir."""
        lector = Lector()
        try:
            lector.feed(fuente)
            lector.close()
        except (AssertionError, ValueError):   # basura: se enseña lo leído hasta ahí
            pass
        self.medida, self.imagenes, self.botones = medida, {}, {}
        self.remotas, self.cita, self.con_cita, self.algo = set(), False, con_cita, False
        self.reglas = _reglas(lector.hoja)
        base = {"font-size": 14.0}
        self.html = self._hijos(lector.raiz, base, max(200, ancho))

    # --- estilo de cada elemento ---
    def _estilo(self, n, hereda):
        css = {}
        for _, _, piezas, dec in self.reglas:
            if _cumple(n, piezas):
                css.update(dec)
        a = n.at
        for de, k in (("bgcolor", "background-color"), ("color", "color"), ("align", "text-align"),
                      ("valign", "vertical-align")):
            if a.get(de):
                css.setdefault(k, "-webkit-" + a[de].lower() if de == "align" else a[de])
        if n.tag == "font" and a.get("face"):
            css.setdefault("font-family", a["face"])
        css.update(_declaraciones(a.get("style", "")))
        f = hereda.get("font-size", 14.0)
        propia = _px(css.get("font-size"), f, f)
        if propia is None:
            propia = TITULOS.get(n.tag, f) if not css.get("font-size") else f
        css["font-size"] = propia
        for k in HEREDA:
            if k not in css and k in hereda:
                css[k] = hereda[k]
        if css.get("color") and not _color(css["color"]):
            css.pop("color")
        n.css = css
        return css

    @staticmethod
    def _oculto(n, css):
        return ("hidden" in n.at or css.get("display") == "none" or css.get("visibility") == "hidden"
                or css["font-size"] <= 1.5 and n.tag not in ("td", "th", "tr", "table")
                or _px(css.get("max-height")) == 0 or css.get("opacity") == "0"
                or css.get("height") in ("0", "0px") and css.get("overflow") == "hidden")

    def _es_cita(self, n):
        clases = n.at.get("class", "")
        if not ("gmail_quote" in clases or n.tag == "blockquote" and (n.at.get("type") == "cite" or "cite" in clases)
                or "moz-cite-prefix" in clases or "yahoo_quoted" in clases or n.at.get("id", "") in ("divRplyFwdMsg", "appendonsend")):
            return False
        return not re.search(r"(?i)-{4,}\s*(forwarded message|mensaje reenviado)", n.texto()[:400])

    @staticmethod
    def _letra(css, antes=None):
        """Las propiedades de texto que cambian respecto a lo heredado."""
        r, antes = [], antes or {}
        if css["font-size"] != antes.get("font-size"):
            r.append(f"font-size:{max(9, round(css['font-size']))}px")
        c = _color(css.get("color"))
        if c and c != _color(antes.get("color")):
            r.append(f"color:{c}")
        for k in ("font-weight", "font-style", "letter-spacing"):
            if css.get(k):
                r.append(f"{k}:{css[k]}")
        if css.get("text-decoration") or css.get("text-decoration-line"):
            r.append("text-decoration:" + (css.get("text-decoration") or css["text-decoration-line"]).split()[0])
        fam = css.get("font-family")
        if fam and fam != antes.get("font-family"):
            if re.search(r"(?i)mono|courier|consol", fam):
                r.append("font-family:monospace")
            elif re.search(r"(?i)(?<!sans-)(?<!sans )\bserif|georgia|times|garamond|merriweather", fam):
                r.append("font-family:serif")
        return r

    @staticmethod
    def _renglon(css):
        v, f = css.get("line-height"), css["font-size"] or 14
        if not v or v == "normal":
            return []
        n = _px(v, f, f) if re.search(r"[a-z%]", v) else (_px(v) or 0) * f
        # en CSS se mide sobre la letra; en Qt, sobre el renglón natural, que ya es 1,2 veces la letra
        return [f"line-height:{min(200, max(100, round(n / f / 1.2 * 100)))}%"] if n else []

    def _alinea(self, css):
        a = str(css.get("text-align", "")).replace("-webkit-", "").lower()
        return {"start": "left", "end": "right"}.get(a, a) if a in ("left", "right", "center", "justify", "start", "end") else ""

    # --- escritura ---
    def _hijos(self, n, css, ancho):
        res = []
        for h in n.hijos:
            if isinstance(h, str):
                t = h if css.get("white-space", "").startswith("pre") else re.sub(r"[ \t\r\n\f]+", " ", h)
                t = RELLENO_OCULTO.sub(" ", t)
                modo = css.get("text-transform")
                t = t.upper() if modo == "uppercase" else t.lower() if modo == "lowercase" else t
                if t.strip():
                    self.algo = True
                t = html.escape(t, quote=False).replace("\u00a0", "&nbsp;")
                res.append(t.replace("\n", "<br>") if css.get("white-space", "").startswith("pre") else t)
            elif h.tag not in FUERA:
                res.append(self._nodo(h, css, ancho))
        return "".join(res)

    def _nodo(self, n, antes, ancho):
        css, t = self._estilo(n, antes), n.tag
        if t == "br":
            return "<br>"
        if self._oculto(n, css):
            return ""
        if self.algo and self._es_cita(n):
            self.cita = True
            if not self.con_cita:
                return ""
        if t == "img":
            return self._imagen(n, css, ancho)
        if t == "hr":
            b = _borde(css.get("border-top"), 14) or (1, "#dddddd")
            return self._caja("<span style='font-size:1px'>&nbsp;</span>", ancho, f"border-top:{b[0]}px solid {b[1]};padding-top:4px")
        if t == "table":
            return self._tabla(n, css, antes, ancho)
        if t in ("tr", "td", "th"):   # sueltas, sin tabla
            return self._hijos(n, css, ancho) + "<br>"
        if t in ("ul", "ol"):
            tipo = " style='list-style-type:none'" if "none" in css.get("list-style-type", css.get("list-style", "")) else ""
            return f"<{t}{tipo}>{self._hijos(n, css, ancho - 40)}</{t}>"
        if t == "li":
            return f"<li style=\"{';'.join(self._letra(css, antes) + self._renglon(css))}\">{self._hijos(n, css, ancho)}</li>"
        if t == "a":
            return self._enlace(n, css, antes, ancho)
        if t in BLOQUES or t == "pre" or css.get("display") in ("block", "table") and t in EN_LINEA:
            return self._bloque(n, css, antes, ancho)
        dentro = self._hijos(n, css, ancho)
        letra = self._letra(css, antes)
        fondo = _color(css.get("background-color"))
        if fondo:
            letra.append(f"background-color:{fondo}")
        if t in EN_LINEA and t not in ("font", "span", "label", "time", "abbr", "q"):
            dentro = f"<{t}>{dentro}</{t}>"
        return f"<span style=\"{';'.join(letra)}\">{dentro}</span>" if letra else dentro

    def _lados(self, css, que, ancho):
        f = css["font-size"]
        return [max(0, round(_px(css.get(f"{que}-{x}"), f, ancho) or 0)) for x in ("top", "right", "bottom", "left")]

    def _bordes(self, css):
        r, mas = [], 0
        for lado in ("top", "right", "bottom", "left"):
            b = _borde(css.get(f"border-{lado}"), css["font-size"])
            if b:
                r.append(f"border-{lado}:{b[0]}px solid {b[1]}")
                mas += b[0] if lado in ("left", "right") else 0
        return r, mas

    @staticmethod
    def _caja(dentro, ancho, estilo, fondo=None):
        return (f"<table border='0' cellspacing='0' cellpadding='0' width='{round(ancho)}'"
                + (f" bgcolor='{fondo}'" if fondo else "") + f"><tr><td style=\"{estilo}\">{dentro}</td></tr></table>")

    @staticmethod
    def _encaja(tabla, suyo, ancho, alinea):
        """Coloca una tabla más estrecha que su sitio. Qt estira las que van dentro de otra: hay que calzarla con huecos."""
        sobra = round(ancho) - round(suyo)
        if sobra < 2:
            return tabla
        izq = {"center": sobra // 2, "right": sobra}.get(alinea, 0)
        hueco = "<td width='{}'><span style='font-size:1px'>&nbsp;</span></td>"
        return (f"<table border='0' cellspacing='0' cellpadding='0' width='{round(ancho)}'><tr>"
                + (hueco.format(izq) if izq else "") + f"<td width='{round(suyo)}'>{tabla}</td>"
                + (hueco.format(sobra - izq) if sobra > izq else "") + "</tr></table>")

    def _bloque(self, n, css, antes, ancho):
        t = n.tag
        if t == "center":
            css["text-align"] = "-webkit-center"
        if t == "blockquote" and not css.get("border-left"):
            css.setdefault("padding-left", "14px")
            css["border-left"] = "2px solid #cccccc"
        relleno = self._lados(css, "padding", ancho)
        bordes, grueso = self._bordes(css)
        fondo = _color(css.get("background-color"))
        if t == "body" and fondo in ("#ffffff", "white"):
            fondo = None
        pide = _px(css.get("max-width"), css["font-size"], ancho) or _px(css.get("width") or n.at.get("width"), css["font-size"], ancho)
        estrecho = bool(pide) and pide < ancho - 1
        suyo = pide if estrecho else ancho
        dentro_de = suyo - relleno[1] - relleno[3] - grueso
        cajas = fondo or bordes or estrecho or any(relleno)
        dentro = self._hijos(n, css, max(40, dentro_de))
        vacio = not re.sub(r"&nbsp;|<br>|</?(span|p|div)[^>]*>|\s", "", dentro)
        alinea = self._alinea(css)
        # Qt no junta los márgenes del primer y último párrafo con los de la caja: basta con los del propio bloque
        m = self._lados(css, "margin", ancho)
        if t in ("p", "blockquote") and "margin-top" not in css:
            m[0] = m[2] = 10
        elif t in TITULOS and "margin-top" not in css:
            m[0], m[2] = 14, 8
        letra = self._letra(css, antes) + self._renglon(css)
        if t in TITULOS and "font-weight" not in css:
            letra.append("font-weight:bold")
        if vacio and not fondo and not bordes:
            alto = _px(css.get("height")) or 0
            if "<br>" in dentro or "&nbsp;" in dentro:   # renglón en blanco puesto a propósito
                return f"<p style=\"margin:0;{';'.join(letra)}\">&nbsp;</p>"
            return self._caja("<span style='font-size:1px'>&nbsp;</span>", ancho, f"padding-top:{round(alto)}px") if alto > 4 else ""
        al = f" align='{alinea}'" if alinea else ""
        if not cajas:
            # Un bloque que contiene otros no puede ser un párrafo
            if re.search(r"<(table|p|ul|ol|div)\b", dentro):
                return f"<div{al} style=\"{';'.join(letra)}\">{dentro}</div>"
            return f"<p{al} style=\"margin:{m[0]}px 0 {m[2]}px 0;{';'.join(letra)}\">{dentro}</p>"
        estilo = ";".join([f"padding:{relleno[0]}px {relleno[1]}px {relleno[2]}px {relleno[3]}px"] + bordes)
        auto = css.get("margin-left") == "auto" or css.get("margin-right") == "auto" or self._alinea(antes) == "center"
        caja = self._encaja(self._caja(f"<div{al} style=\"{';'.join(letra)}\">{dentro}</div>", suyo, estilo, fondo),
                            suyo, ancho, "center" if auto else "")
        for y, sitio in ((m[0], 0), (m[2], 1)):   # el margen de una caja va fuera de su fondo
            if y > 3:
                hueco = f"<p style='margin:0;font-size:1px;line-height:{y}px'>&nbsp;</p>"
                caja = caja + hueco if sitio else hueco + caja
        return caja

    def _tabla(self, n, css, antes, ancho):
        pide = _px(css.get("width") or n.at.get("width"), css["font-size"], ancho)
        tope = _px(css.get("max-width"), css["font-size"], ancho)
        fijo = pide is not None or tope is not None
        suyo = min(x for x in (pide, tope, ancho) if x is not None)
        relleno = self._lados(css, "padding", ancho)
        bordes, grueso = self._bordes(css)
        fondo = _color(css.get("background-color"))
        interior = suyo - relleno[1] - relleno[3] - grueso
        junta = css.get("border-collapse") == "collapse"
        sep = 0 if junta else _px(n.at.get("cellspacing", "2")) or 0
        pad = _px(n.at.get("cellpadding", "1")) or 0
        borde = _px(n.at.get("border")) or 0
        alinea = n.at.get("align", "").lower()
        if alinea not in ("left", "right", "center"):
            alinea = "center" if css.get("margin-left") == "auto" or self._alinea(antes) == "center" else ""
        # como en los navegadores: lo que centra «align» o <center> coloca la tabla, no el texto de dentro
        if str(css.get("text-align", "")).startswith("-webkit-") or n.at.get("align"):
            css.pop("text-align", None)
        filas, columnas = [x for x in n.hijos if not isinstance(x, str) and x.tag == "tr"], 0
        titulo = "".join(self._nodo(x, css, interior) for x in n.hijos if not isinstance(x, str) and x.tag not in ("tr", *FUERA))
        res = []
        for tr in filas:
            ct = self._estilo(tr, css)
            if self._oculto(tr, ct):
                continue
            celdas = [x for x in tr.hijos if not isinstance(x, str) and x.tag in ("td", "th")]
            for c in celdas:
                self._estilo(c, ct)
            celdas = [c for c in celdas if not self._oculto(c, c.css)]
            if not fijo and alinea and len(celdas) == 1:   # sin ancho propio Qt la estira: que lo de dentro no se descoloque
                celdas[0].css.setdefault("text-align", alinea)
            anchos = [_px(c.css.get("width") or c.at.get("width"), c.css["font-size"], interior) for c in celdas]
            libres = sum(a is None for a in anchos)
            queda = max(0, interior - sep * (len(celdas) + 1) - sum(a or 0 for a in anchos))
            columnas = max(columnas, len(celdas))
            fila = []
            for c, a in zip(celdas, anchos):
                fila.append(self._celda(c, ct, a, queda / libres if a is None and libres else min(a or interior, interior / len(celdas) if a and sum(x or 0 for x in anchos) >= interior and len(celdas) > 1 and len(set(anchos)) == 1 else interior) - (sep * (len(celdas) + 1) / len(celdas) if len(celdas) > 1 else 0), pad, len(celdas), fijo))
            if fila:
                res.append(f"<tr>{''.join(fila)}</tr>")
        if not res:
            return titulo
        abre = f"<table border='{round(borde)}' cellspacing='{round(sep)}' cellpadding='{round(pad)}'"
        if fijo:
            abre += f" width='{round(interior)}'"
        if fondo:
            abre += f" bgcolor='{fondo}'"
        caja = bordes or any(relleno)
        t = titulo + abre + ">" + "".join(res) + "</table>"
        if caja:
            t = self._caja(t, suyo, ";".join([f"padding:{relleno[0]}px {relleno[1]}px {relleno[2]}px {relleno[3]}px"] + bordes), fondo)
        return self._encaja(t, suyo, ancho, alinea) if fijo or caja else t

    def _celda(self, c, fila, pide, ancho, pad, cuantas, fijo):
        css = c.css
        relleno = self._lados(css, "padding", ancho) if any(f"padding-{x}" in css for x in ("top", "left", "right", "bottom")) else [round(pad)] * 4
        fondo = _color(css.get("background-color")) or _color(fila.get("background-color"))
        solo = [h for h in c.hijos if not isinstance(h, str) or h.strip()]
        if fondo and len(solo) == 1 and not isinstance(solo[0], str) and solo[0].tag == "a" and not list(solo[0].busca("img")):
            # botón hecho con una celda de color: el fondo lo pone la celda y el relleno, el enlace
            a = solo[0]
            st = _declaraciones(a.at.get("style", ""))
            if not _color(st.get("background-color")) and ("border-radius" in css or any(k.startswith("padding") for k in st)):
                a.at["style"] = f"{a.at.get('style', '')};background-color:{fondo};border-radius:{css.get('border-radius', '0')}" + (
                    "" if any(k.startswith("padding") for k in st) else ";padding:" + " ".join(f"{x}px" for x in relleno))
                fondo, relleno = None, [0] * 4
        bordes, grueso = self._bordes(css)
        dentro = self._hijos(c, css, max(24, ancho - relleno[1] - relleno[3] - grueso))
        if not re.sub(r"&nbsp;|<br>|</?(span|p|div)[^>]*>|\s", "", dentro):   # celda de separación
            alto = _px(css.get("height") or c.at.get("height")) or (css["font-size"] if "&nbsp;" in dentro else 0)
            alto = min(alto, _px(css.get("line-height")) or alto) if "line-height" in css else alto
            dentro, relleno[0] = "<span style='font-size:1px'>&nbsp;</span>", relleno[0] + max(0, round(alto) - 2)
        letra = self._letra(css, {}) + self._renglon(css)
        alinea = self._alinea(css) or ("center" if c.tag == "th" else "")
        at = [f"valign='{ {'top': 'top', 'bottom': 'bottom'}.get(css.get('vertical-align', '').lower(), 'middle')}'"]
        if alinea:
            at.append(f"align='{alinea}'")
        if fondo:
            at.append(f"bgcolor='{fondo}'")
        if pide and cuantas > 1:
            w = css.get("width") or c.at.get("width")
            at.append(f"width='{w.strip()}'" if w.strip().endswith("%") else f"width='{round(min(pide, ancho))}'")
        for k in ("colspan", "rowspan"):
            if c.at.get(k, "").isdigit():
                at.append(f"{k}='{min(50, int(c.at[k]))}'")
        if c.tag == "th" and "font-weight" not in css:
            letra.append("font-weight:bold")
        estilo = [f"padding:{relleno[0]}px {relleno[1]}px {relleno[2]}px {relleno[3]}px"] + bordes
        al = f" align='{alinea}'" if alinea else ""
        return f"<td {' '.join(at)} style=\"{';'.join(estilo)}\"><div{al} style=\"{';'.join(letra)}\">{dentro}</div></td>"

    def _enlace(self, n, css, antes, ancho):
        destino = n.at.get("href", "").strip()
        vale = re.match(r"(?i)(https?|mailto|tel):", destino)
        relleno = self._lados(css, "padding", ancho)
        fondo, borde = _color(css.get("background-color")), _borde(css.get("border-top"), css["font-size"])
        texto = " ".join(n.texto().split())
        href = html.escape(destino) if vale else ""
        if (fondo or borde and relleno[3] >= 6) and texto and len(texto) < 60 and not any(True for _ in n.busca("img")):
            letra = css   # el color y el tamaño pueden ir en un elemento de dentro
            x = n
            while len([h for h in x.hijos if not isinstance(h, str) or h.strip()]) == 1:
                x = next(h for h in x.hijos if not isinstance(h, str) or h.strip())
                if isinstance(x, str):
                    break
                letra = self._estilo(x, letra)
            if not any(relleno):
                relleno = self._lados(letra, "padding", ancho)
            k = len(self.botones)
            self.algo = True
            self.botones[k] = {
                "texto": texto.upper() if letra.get("text-transform") == "uppercase" else texto, "fondo": fondo,
                "borde": borde, "color": _color(letra.get("color")) or ("#ffffff" if fondo else "#1a73e8"),
                "letra": max(10, round(letra["font-size"])), "radio": _px(css.get("border-radius"), css["font-size"], 40) or 0,
                "negrita": bool(re.match(r"bold|[6-9]00", str(letra.get("font-weight", "")))),
                "relleno": [min(r, 60) for r in (relleno if any(relleno) else [4, 8, 4, 8])],
                "minimo": min(_px(css.get("min-width") or css.get("width"), css["font-size"], ancho) or 0, ancho), "maximo": ancho}
            img = f"<img src='boton:{k}'>"
            return f"<a href=\"{href}\">{img}</a>" if href else img
        letra = self._letra(css, {} if _color(css.get("color")) else antes)
        if not re.search(r"(^|;)\s*color\s*:", n.at.get("style", "")) and _color(css.get("color")) == _color(antes.get("color")):
            letra = [x for x in letra if not x.startswith("color:")]   # sin color propio, el de los enlaces
        dentro = self._hijos(n, css, ancho)
        e = f" style=\"{';'.join(letra)}\"" if letra else ""
        r = f"<a href=\"{href}\"{e}>{dentro}</a>" if href else f"<span{e}>{dentro}</span>"
        # Qt no admite un enlace que envuelva tablas o párrafos: el texto se queda y el enlace va en cada trozo
        return re.sub(r"</?a\b[^>]*>", "", r) if href and re.search(r"<(table|div|p)\b", dentro) else r

    def _imagen(self, n, css, ancho):
        src = re.sub(r"\s", "", n.at.get("src", ""))
        w = _px(css.get("width"), 14, ancho) or _px(n.at.get("width"), 14, ancho)
        h = _px(css.get("height") if css.get("height") != "auto" else None) or (_px(n.at.get("height")) if css.get("height") != "auto" else None)
        if re.match(r"(?i)https?:", src):
            if w is not None and w < 3 or h is not None and h < 3:
                return ""   # imágenes invisibles: solo sirven para saber si has abierto el correo
            self.remotas.add(src)
        tam = self.medida(src)
        if not tam or tam[0] < 3 and tam[1] < 3:
            alt = " ".join(n.at.get("alt", "").split())
            if not alt:
                return ""
            return f"<span style='color:{_color(css.get('color')) or '#777777'};font-size:12px'>{html.escape(alt[:80])}</span>"
        if w and not h:
            h = w * tam[1] / tam[0]
        elif h and not w:
            w = h * tam[0] / tam[1]
        elif not w:
            w, h = tam
        tope = min(ancho, _px(css.get("max-width"), 14, ancho) or ancho)
        if w > tope:
            w, h = tope, h * tope / w
        self.algo = True
        k = len(self.imagenes)
        self.imagenes[k] = (src, max(1, round(w)), max(1, round(h)))
        img = f"<img src='imagen:{k}' width='{max(1, round(w))}' height='{max(1, round(h))}'>"
        if css.get("display") == "block":
            al = self._alinea(css)
            return f"<p{f' align={al!r}' if al else ''} style='margin:0'>{img}</p>"
        return img


# --- imágenes de internet: solo cuando se piden ---
def _de_fuera(url):
    """Que la dirección sea de internet: un correo no debe poder tocar el router ni los servicios de este equipo."""
    u = urllib.parse.urlsplit(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        return False
    try:
        return all(ipaddress.ip_address(x[4][0].partition("%")[0]).is_global
                   for x in socket.getaddrinfo(u.hostname, u.port or 443, type=socket.SOCK_STREAM))
    except (OSError, ValueError):
        return False


class _Saltos(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, nueva):
        return super().redirect_request(req, fp, code, msg, headers, nueva) if _de_fuera(nueva) else None


def bajar(url):
    """Los datos de una imagen, o None. No manda ni cookies ni desde qué correo se pide."""
    try:
        partes = urllib.parse.urlsplit(url)
        url = urllib.parse.urlunsplit(partes._replace(path=urllib.parse.quote(partes.path, safe="/%:@!$&'()*+,;=~"),
                                                      query=urllib.parse.quote(partes.query, safe="/%:@!$&'()*+,;=~?"), fragment=""))
        if not _de_fuera(url):
            return None
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "image/*"})
        with urllib.request.build_opener(_Saltos).open(req, timeout=15) as r:
            d = r.read(TOPE_IMAGEN + 1)
        return d if len(d) <= TOPE_IMAGEN else None
    except (OSError, ValueError):   # HTTPError y los fallos de conexión son OSError
        return None
