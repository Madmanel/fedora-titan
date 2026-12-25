"""Corrector ortográfico común de las apps: castellano, catalán e inglés, sin internet.

    import titan_corrector
    titan_corrector.poner(editor)                       # un QTextEdit o un QPlainTextEdit
    titan_corrector.poner(editor, activo=lambda: ...)   # con un ajuste para apagarlo

Subraya las faltas mientras se escribe y las corrige con el botón derecho. El idioma se reconoce solo, párrafo a
párrafo, y solo se carga el diccionario que hace falta: entre 5 y 12 MB, que se devuelven al rato de no escribir.

Con la autocorrección encendida (vale para todas las apps) cambia además las faltas claras al pulsar espacio. Se deshace
con la tecla de borrar o con Ctrl+Z, y esa palabra ya no se vuelve a tocar.

Usa Hunspell a través de su interfaz de C, sin módulo de Python: es igual en Fedora y en Debian.
"""
import ctypes
import json
import os
import re
import sys
import unicodedata
import weakref

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QAction, QActionGroup, QColor, QContextMenuEvent, QKeySequence, QSyntaxHighlighter, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QMenu
from shiboken6 import isValid

IDIOMAS = {"es": "Castellano", "ca": "Catalán", "en": "Inglés"}
# En inglés vale tanto «color» como «colour»: el segundo solo se carga si el primero no conoce una palabra
DICCIONARIOS = {"es": ("es_ES",), "ca": ("ca_ES",), "en": ("en_US", "en_GB")}
CARPETAS = [c for c in (os.environ.get("TITAN_DICCIONARIOS"), "/usr/share/hunspell", "/usr/share/myspell") if c]
PERSONAL = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "titan/palabras.txt")
AJUSTES = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "titan/corrector.json")
SIN_USO = 3 * 60 * 1000     # a los 3 minutos sin escribir se suelta la memoria


# ------------------------------------------------------------------ Hunspell
def _biblioteca():
    for nombre in ("libhunspell-1.7.so.0", "libhunspell-1.8.so.0"):
        try:
            b = ctypes.CDLL(nombre)
        except OSError:
            continue
        texto, lista = ctypes.c_char_p, ctypes.POINTER(ctypes.POINTER(ctypes.c_char_p))
        b.Hunspell_create.restype, b.Hunspell_create.argtypes = ctypes.c_void_p, [texto, texto]
        b.Hunspell_destroy.restype, b.Hunspell_destroy.argtypes = None, [ctypes.c_void_p]
        b.Hunspell_get_dic_encoding.restype, b.Hunspell_get_dic_encoding.argtypes = texto, [ctypes.c_void_p]
        b.Hunspell_spell.argtypes = [ctypes.c_void_p, texto]
        b.Hunspell_suggest.argtypes = [ctypes.c_void_p, lista, texto]
        b.Hunspell_free_list.restype, b.Hunspell_free_list.argtypes = None, [ctypes.c_void_p, lista, ctypes.c_int]
        return b
    return None


class Diccionario:
    """Un diccionario de Hunspell. Se carga al usarlo (unas centésimas de segundo) y se puede soltar."""
    b = None

    def __init__(self, base):
        self.base, self.h, self.vistas, self.nombres = base, None, {}, {}

    def abrir(self):
        if not self.h:
            self.h = self.b.Hunspell_create(os.fsencode(self.base + ".aff"), os.fsencode(self.base + ".dic"))
            self.cod = (self.b.Hunspell_get_dic_encoding(self.h) or b"UTF-8").decode()
        return self.h

    def soltar(self):
        if self.h:
            self.b.Hunspell_destroy(self.h)
        self.h, self.vistas, self.nombres = None, {}, {}

    def conoce(self, w):
        if w not in self.vistas:
            if len(self.vistas) > 5000:
                self.vistas.clear()
            h = self.abrir()
            try:
                self.vistas[w] = bool(self.b.Hunspell_spell(h, w.encode(self.cod)))
            except UnicodeEncodeError:      # letras que ese diccionario no tiene
                self.vistas[w] = False
        return self.vistas[w]

    def sugerir(self, w):
        h, p = self.abrir(), ctypes.POINTER(ctypes.c_char_p)()
        try:
            n = self.b.Hunspell_suggest(h, ctypes.byref(p), w.encode(self.cod))
        except UnicodeEncodeError:
            return []
        try:
            return [p[i].decode(self.cod, "replace") for i in range(n)]
        finally:
            self.b.Hunspell_free_list(h, ctypes.byref(p), n)


_dic = None         # idioma -> [Diccionario]
_revisores = weakref.WeakSet()
_reloj = None


def _diccionarios():
    global _dic
    if _dic is None:
        _dic = {}
        Diccionario.b = _biblioteca()
        for idioma, nombres in DICCIONARIOS.items() if Diccionario.b else ():
            rutas = [next((r for r in (os.path.join(c, n) for c in CARPETAS)
                           if os.path.exists(r + ".aff") and os.path.exists(r + ".dic")), None) for n in nombres]
            if any(rutas):
                _dic[idioma] = [Diccionario(r) for r in rutas if r]
        if not _dic:
            print("Corrector: falta Hunspell o sus diccionarios", file=sys.stderr)
    return _dic


def disponible():
    return bool(_diccionarios())


def soltar(menos=None):
    """Devuelve al sistema la memoria de los diccionarios. Se vuelven a cargar solos."""
    cargados = [d for i, ds in (_dic or {}).items() if i != menos for d in ds if d.h]
    for d in cargados:
        d.soltar()
    if cargados:
        try:
            ctypes.CDLL(None).malloc_trim(0)
        except (AttributeError, OSError):
            pass


def _en_uso():
    global _reloj
    if _reloj is None:
        _reloj = QTimer(singleShot=True, interval=SIN_USO)
        _reloj.timeout.connect(lambda: soltar())
    _reloj.start()


# ------------------------------------------------------------------ palabras añadidas por el usuario
class Personales:
    """Las comparten todas las apps: si otra añade una, se vuelve a leer el archivo."""

    def __init__(self):
        self.fecha, self.palabras, self.otros = None, set(), set()

    def leer(self):
        fechas = []
        for ruta in (PERSONAL, *sorted(self.otros)):
            try:
                fechas.append(os.stat(ruta).st_mtime_ns)
            except OSError:
                fechas.append(0)
        if fechas != self.fecha:
            self.fecha, self.palabras = fechas, set()
            for ruta in (PERSONAL, *self.otros):
                try:
                    with open(ruta, encoding="utf-8", errors="replace") as f:
                        self.palabras |= {p.strip().lower() for p in f if p.strip()}
                except OSError:
                    pass
        return self.palabras

    def anadir(self, w):
        try:
            os.makedirs(os.path.dirname(PERSONAL), exist_ok=True)
            with open(PERSONAL, "a", encoding="utf-8") as f:
                f.write(w.lower() + "\n")
        except OSError as e:
            print(f"Corrector: {e}", file=sys.stderr)
        self.leer()
        self.palabras.add(w.lower())


personales = Personales()


# ------------------------------------------------------------------ reconocer el idioma
# Palabras muy corrientes. Las que valen para dos idiomas están en los dos y así no deciden.
_COMUNES = {k: set(v.split()) for k, v in {
    "es": """el la los las un una unos unas de del al a en con por para sin sobre entre hasta desde y e o u ni que qué como
        cómo cuando cuándo donde dónde quien quién cual cuál porque pero si sí no es son está están estoy estás estamos ser era
        fue fueron sido soy eres somos hay había ha han he has hemos haber hace hacer hago hecho tengo tiene tienen tenemos tener
        puede puedo puedes pueden poder quiero quiere quieres voy vas va vamos van ir ver dice decir dime me te se nos os le les
        lo mi mis tu tus su sus nuestro nuestra este esta estos estas ese esa eso esto aquel más menos muy mucho mucha muchos
        poco todo toda todos todas otro otra otros nada nadie algo alguien también tampoco ya ahora hoy ayer mañana luego después
        antes siempre nunca aquí ahí allí bien mal mejor hola gracias saludos buenos buenas días tardes noches adiós favor
        señor señora usted ustedes yo tú él ella ellos ellas nosotros cosa día año vez hombre mujer casa trabajo correo
        así entonces mientras aunque según cada solo sólo abrazo querido querida estimado estimada cordial necesito haz crea
        explica archivo""",
    "ca": """el la els les un una uns unes de del dels al als a en amb per sense sobre entre fins des i o ni que què com quan on
        qui qual perquè però si sí no és són està estan estic estàs estem ser era va van vaig vas vam fou sigut estat sóc soc ets
        som hi ha hem han he has haver fa fer faig fet tinc té tenen tenim tenir pot puc pots poden poder vull vol vols anar
        veure diu dir digues em et es ens us li ho mi meu meva meus teu teva seu seva seus nostre nostra aquest aquesta aquests
        aquestes aquell aquella això allò més menys molt molta molts poc tot tota tots totes altre altra altres res ningú
        algú alguna alguns també tampoc ja ara avui ahir demà després abans sempre mai aquí allà bé mal millor hola gràcies salutacions
        bon bona bones dia tarda nit adéu plau senyor senyora vostè vostès jo tu ell ella ells elles nosaltres cosa any vegada
        home dona casa feina correu així llavors mentre encara segons cada només abraçada benvolgut benvolguda estimat
        cordialment necessito fes crea explica arxiu fitxer dels pels pel nou nova""",
    "en": """the a an of to in on at by for with without about from into over and or but not no nor so if then than that this these
        those is are was were be been being am do does did done have has had having can could will would shall should may might must
        i you he she it we they me him her us them my your his its our their mine yours what which who whom whose when where why
        how all any both each few more most other some such only own same too very just here there now today tomorrow yesterday
        please thanks thank hello hi hey dear regards best kind sincerely good morning afternoon evening night yes get got go
        going make made need want know like see look time day week year work mail email file message send sent let up down out
        off again also because as while after before until much many one two new write create explain fix show add use""",
}.items()}
_SENAS = (("es", re.compile(r"[ñ¿¡]|\w(?:ción|ciones|mente)\b", re.I)),
          ("ca", re.compile(r"ç|[lŀ]·l|[àèò]|\b[ldmnst]['’](?=[aeiouhàèéíòóú])|\w['’](?:n|ls|hi|ho)\b|\w(?:ció|cions|ment)\b", re.I)),
          ("en", re.compile(r"\w['’](?:s|t|re|ve|ll|d|m)\b|\w(?:ing|tion|ght|ould)\b", re.I)))
_LETRAS = re.compile(r"[^\W\d_]+")


def reconocer(texto):
    """El idioma de un texto, o None si no está claro (muy corto, o de otro idioma)."""
    palabras = [p.lower() for p in _LETRAS.findall(texto[:4000])]
    puntos = {i: sum(p in _COMUNES[i] for p in palabras) for i in _COMUNES}
    for i, sena in _SENAS:
        puntos[i] += 1.5 * len(sena.findall(texto[:4000]))
    (mejor, a), (_, b) = sorted(puntos.items(), key=lambda x: -x[1])[:2]
    return mejor if a > b else None


def del_sistema():
    for v in ("LC_ALL", "LC_MESSAGES", "LANG"):
        if os.environ.get(v):
            return os.environ[v][:2] if os.environ[v][:2] in IDIOMAS else "es"
    return "es"


# ------------------------------------------------------------------ revisar un texto
_PALABRA = re.compile(r"[^\W\d_]+(?:(?:['’\-‑]|·(?=[lL]))[^\W\d_]+)*")
# Lo que no son palabras: código entre comillas invertidas, direcciones, correos, rutas, archivos, etiquetas y números con letras
_NO_REVISAR = re.compile(r"""`[^`]*`|\S*(?:://|@|\\)\S*|\bwww\.\S+|(?<!\S)["'(]*(?:~|\.{1,2})?/\S+|\S+/\S+/\S*"""
                         r"""|(?<!\w)[#$]\w+|--?\w[\w-]*(?==)|[\w-]+(?:\.[\w-]+)*\.[a-z][a-z0-9]{1,5}\b|\w*(?:_|\d)[\w\-]*""")
_APOSTROFO_CA = re.compile(r"[ldmnst]'(?=[aeiouhàèéíòóú])", re.I)


# De uso diario en los tres idiomas y que no están en todos los diccionarios
_DE_TODOS = set("ok email emails web webs wifi app apps pdf online link links chat chats whatsapp oliba connorai".split())


def _llano(w):
    return w.replace("’", "'").replace("‑", "-")


def _empieza_frase(texto, a):
    return bool(re.search(r"(?:^|[.!?…])\W*$", texto[max(0, a - 40):a]))


def _es_nombre(texto, a, w, idioma):
    """Una mayúscula en medio de la frase es casi siempre un nombre (Ferrer, Oliba), que no está en el diccionario.
    Se marca solo si hay una palabra que suena igual: Garcia, Miercoles."""
    if not w[:1].isupper() or w.isupper() or _empieza_frase(texto, a):
        return False
    d = next(iter(_diccionarios().get(idioma, ())), None)
    if d is None:
        return False
    if w not in d.nombres:
        d.nombres[w] = not any(_sonido(s) == _sonido(w) for s in d.sugerir(w))
    return d.nombres[w]


def correcta(w, idioma):
    w = _llano(w)
    if len(w) < 2 or w.isupper() and len(w) <= 5 or w.lower() in _DE_TODOS or w.lower() in personales.palabras:
        return True
    dics = _diccionarios().get(idioma)
    return not dics or any(d.conoce(w) for d in dics)


def faltas(texto, idioma):
    """(inicio, fin) de cada palabra mal escrita."""
    fuera = [m.span() for m in _NO_REVISAR.finditer(texto)]
    n = 0
    for m in _PALABRA.finditer(texto):
        a, b, w = m.start(), m.end(), m.group()
        while n < len(fuera) and fuera[n][1] <= a:
            n += 1
        if n < len(fuera) and fuera[n][0] < b or correcta(w, idioma):
            continue
        # teórico-práctico, l'Àlex, Marta's: se mira cada parte y se subraya solo la que está mal
        ini = a
        for parte in re.split(r"[-‑]", w):
            x, y, limpia = ini, ini + len(parte), _llano(parte)
            ini = y + 1
            if idioma == "ca" and _APOSTROFO_CA.match(limpia):
                x, limpia = x + 2, limpia[2:]
            elif idioma == "en" and limpia.lower().endswith("'s"):
                y, limpia = y - 2, limpia[:-2]
            if any(c.isupper() for c in limpia[1:]) and not limpia.isupper():
                continue            # nombres como LibreOffice
            if not correcta(limpia, idioma) and not _es_nombre(texto, x, limpia, idioma):
                yield x, y


def con_menos_faltas(texto, si_empatan):
    """Para textos tan cortos que no se reconocen: el idioma que menos faltas da. Suelta los demás diccionarios."""
    total = {i: sum(1 for _ in faltas(texto, i)) for i in _diccionarios()}
    mejor = min(total, key=lambda i: (total[i], i != si_empatan))
    soltar(mejor)
    return mejor


def _sin_tildes(w):
    return "".join(c for c in unicodedata.normalize("NFD", w) if c not in "\u0300\u0301\u0308")


def _sonido(w):
    """Cómo suena, más o menos: lo que se confunde al escribir (b y v, la h, las tildes…) da lo mismo."""
    w = w.lower().replace("ñ", "\1").replace("ç", "s").replace("l·l", "l")
    w = "".join(c for c in unicodedata.normalize("NFD", w) if not unicodedata.combining(c))
    for a, b in ((r"(?<!c)h", ""), ("v", "b"), ("ll", "y"), ("qu", "k"), ("c(?=[ei])|z", "s"), ("c(?!h)", "k"),
                 ("g(?=[ei])", "j"), (r"(.)\1", r"\1")):
        w = re.sub(a, b, w)
    return w


def sugerencias(w, idioma, cuantas=5):
    w, res = _llano(w), []
    for d in _diccionarios().get(idioma, ()):
        res += [s for s in d.sugerir(w) if s not in res]
        if len(res) >= cuantas:
            break
    # partir la palabra en dos solo si no hay nada mejor; y antes que nada, lo que suena igual (aora: ahora)
    enteras = [s for s in res if not re.search("[ -]", s) or re.search("[ -]", w)]
    if idioma != "en":
        enteras.sort(key=lambda s: _sonido(s) != _sonido(w))
    return (enteras + [s for s in res if " " in s and s not in enteras])[:cuantas]


# ------------------------------------------------------------------ autocorrección
def autocorrige():
    try:
        with open(AJUSTES, encoding="utf-8") as f:
            return json.load(f).get("autocorregir") is True
    except (OSError, ValueError, AttributeError):
        return False


def autocorregir(si):
    """Enciende o apaga la autocorrección en todas las apps."""
    try:
        os.makedirs(os.path.dirname(AJUSTES), exist_ok=True)
        with open(AJUSTES + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"autocorregir": bool(si)}, f)
        os.replace(AJUSTES + ".tmp", AJUSTES)
    except OSError as e:
        print(f"Corrector: {e}", file=sys.stderr)


# Faltas muy corrientes que no se deducen del sonido ni de dos letras cambiadas de sitio
_TIPICAS = {"es": {"manana": "mañana", "espanol": "español", "espana": "España", "senor": "señor", "senora": "señora",
                   "ninos": "niños", "pequeno": "pequeño", "companero": "compañero", "ke": "que", "hayer": "ayer", "exelente": "excelente",
                   "telefono": "teléfono", "aber": None, "garcia": None},
            "ca": {},
            "en": {"dont": "don't", "doesnt": "doesn't", "didnt": "didn't", "isnt": "isn't", "arent": "aren't",
                   "wasnt": "wasn't", "couldnt": "couldn't", "wouldnt": "wouldn't", "shouldnt": "shouldn't",
                   "havent": "haven't", "hasnt": "hasn't", "youre": "you're", "theyre": "they're", "ive": "I've",
                   "im": "I'm", "thats": "that's", "definately": "definitely", "seperate": "separate", "untill": "until",
                   "tommorow": "tomorrow", "tomorow": "tomorrow", "wich": "which", "becuase": "because",
                   "adress": "address", "occured": "occurred", "alot": "a lot"}}
for _i, _t in _TIPICAS.items():     # también sirven para reconocer el idioma
    _COMUNES[_i] |= _t.keys()


def _cambiadas(w):
    """La palabra con dos letras seguidas al revés: qeu, recieve."""
    return {w[:i] + w[i + 1] + w[i] + w[i + 2:] for i in range(len(w) - 1) if w[i] != w[i + 1]}


def _de_otro_idioma(w, idioma):
    """Si la palabra existe en otro de los idiomas. Los diccionarios que carga para mirarlo los suelta después."""
    for otro, ds in _diccionarios().items():
        if otro == idioma:
            continue
        for d in ds:
            estaba = bool(d.h)
            si = d.conoce(w)
            if not estaba:
                d.soltar()
            if si:
                return True
    return False


def correccion_segura(w, idioma):
    """Por qué palabra cambiar w sin preguntar, o None si hay la menor duda."""
    llana, dics = _llano(w), _diccionarios().get(idioma)
    if not dics or len(llana) < 2 or not llana.isalpha() or llana[1:] != llana[1:].lower() or correcta(llana, idioma):
        return None
    baja = llana.lower()
    if baja in _TIPICAS[idioma]:
        nueva = _TIPICAS[idioma][baja]
    else:
        # una sola palabra que suene igual o que tenga dos letras cambiadas de sitio. En minúsculas: si solo existe
        # con mayúscula es un nombre propio, y esos no se tocan
        igual = {s for d in dics for s in d.sugerir(baja) if s.isalpha() or "·" in s} if idioma != "en" else set()
        igual = {s for s in igual if _sonido(s) == _sonido(baja) and s == s.lower()}
        vueltas = {s for s in _cambiadas(baja) if len(baja) > 2 and any(d.conoce(s) for d in dics)}
        if len(vueltas) > 1:
            vueltas &= _COMUNES[idioma]
        # entre había y abia, la corriente
        posibles = igual if len(igual) < 2 else igual & _COMUNES[idioma]
        posibles = posibles or (set() if igual else vueltas)
        if len(posibles) != 1:
            return None
        nueva = posibles.pop()
        # dia y estan existen en catalán, y version en inglés, pero en castellano son una tilde olvidada
        olvidada = _sin_tildes(nueva) == baja and (nueva in _COMUNES[idioma] or idioma == "es" and nueva.endswith("ión"))
        if not olvidada and _de_otro_idioma(baja, idioma):
            return None
    if nueva and llana[0].isupper():
        nueva = nueva[0].upper() + nueva[1:]
    return nueva


# ------------------------------------------------------------------ en un editor
_no_tocar = set()       # lo que el usuario ha deshecho: no se vuelve a corregir solo


class Revisor(QSyntaxHighlighter):
    """Subraya las faltas de un editor. El subrayado no forma parte del texto: no se copia ni se envía."""

    def __init__(self, editor, activo=None):
        super().__init__(editor.document())
        self.editor, self.activo = editor, activo or (lambda: True)
        self.elegido = None             # idioma puesto a mano; si no, se reconoce
        self.general = del_sistema()    # el de todo el texto, para los párrafos que no lo dejan claro
        self.vistos = [self.general]    # el general y los de los párrafos, para saber si ha cambiado alguno
        self.a_medias = None            # (párrafo, fin) de la palabra que se está escribiendo: aún no se marca
        self.pausa = False
        self.corrigiendo = False
        self.puesta = None              # (inicio, palabra, corrección) de lo último que se ha corregido solo
        self.fmt = QTextCharFormat()
        self.fmt.setUnderlineStyle(QTextCharFormat.SpellCheckUnderline)
        self.reloj = QTimer(self, singleShot=True, interval=700)
        self.reloj.timeout.connect(self._parado)
        editor.document().contentsChange.connect(self._cambio)
        editor.cursorPositionChanged.connect(self._cursor)
        self.menu = _Menu(self)
        _revisores.add(self)

    # --- idioma ---
    def _texto(self, citado=False):
        return "\n".join(x for x in self.document().toPlainText()[:12000].split("\n") if x.startswith(">") == citado)

    def idioma(self, bloque):
        """El del párrafo; si no se ve claro («Hola, Lucía:»), el del anterior o el siguiente que sí."""
        if self.elegido:
            return self.elegido
        i = reconocer(bloque.text())
        for sigue in ("previous", "next"):
            b, n = bloque, 0
            while not i and n < 8:
                b, n = getattr(b, sigue)(), n + 1
                if not b.isValid():
                    break
                i = None if b.text().startswith(">") else reconocer(b.text())
        return i or self.general

    def _idiomas(self):
        b, res = self.document().begin(), []
        while b.isValid() and len(res) < 200:
            res.append(reconocer(b.text()))
            b = b.next()
        return [i for i in res if i]

    def elegir(self, idioma):
        self.elegido = idioma
        self.rehighlight()

    # --- mientras se escribe ---
    def _cambio(self, pos, quitadas, puestas):
        if quitadas or puestas:
            self.pausa = False
            self.reloj.start()
        if not self.corrigiendo:
            self._mirar_deshecha()
        # un espacio o un salto de línea recién escritos (no pegados con más texto ni puestos por la app)
        if puestas - quitadas == 1 and not self.corrigiendo and self.editor.hasFocus() and self.activo() \
                and self.document().characterAt(pos + puestas - 1) in (" ", "\u2029", "\u2028") and autocorrige():
            c = QTextCursor(self.document())
            c.setPosition(pos + puestas - 1)
            QTimer.singleShot(0, self, lambda: self._autocorregir(c))

    # --- autocorrección ---
    def _autocorregir(self, c):
        """Cambia la palabra que acaba en el cursor si es una falta clara."""
        bloque, fin = c.block(), c.positionInBlock()
        texto = bloque.text()
        if texto.startswith(">") or texto.lstrip().startswith("```") or bloque.userState() == 1 or not disponible():
            return
        fin = len(re.sub(r"[.,;:!?…)\]»”\"']+$", "", texto[:fin]))
        personales.leer()
        _en_uso()
        idioma = self.idioma(bloque)
        # se mira el párrafo entero para saltarse direcciones, archivos, código y nombres
        a, b = next(((a, b) for a, b in faltas(texto, idioma) if b == fin), (0, 0))
        w = texto[a:b]
        if not w or a and not (texto[a - 1].isspace() or texto[a - 1] in "¿¡(«“\"'[") or w.lower() in _no_tocar \
                or w[0].isupper() and not _empieza_frase(texto, a):
            return
        nueva = correccion_segura(w, idioma)
        if not nueva or nueva == w:
            return
        ini = bloque.position() + a
        c.setPosition(ini)
        c.setPosition(ini + len(w), QTextCursor.KeepAnchor)
        self.corrigiendo = True
        c.insertText(nueva, c.charFormat())
        self.corrigiendo = False
        self.puesta = (ini, w, nueva, self.editor.textCursor().position())

    def _mirar_deshecha(self):
        """Si lo escrito vuelve a ser lo de antes de corregir, es que el usuario lo quería así."""
        if self.puesta:
            ini, w, _nueva, _pos = self.puesta
            self.puesta = None
            c = QTextCursor(self.document())
            if ini + len(w) < self.document().characterCount():
                c.setPosition(ini)
                c.setPosition(ini + len(w), QTextCursor.KeepAnchor)
                if c.selectedText() == w:
                    _no_tocar.add(w.lower())

    def deshacer_puesta(self):
        """Con la tecla de borrar o Ctrl+Z justo después de corregir: vuelve lo que se había escrito."""
        if not self.puesta or self.editor.textCursor().position() != self.puesta[3] or self.editor.textCursor().hasSelection():
            return False
        _ini, w, nueva, pos = self.puesta
        self.editor.undo()
        c = self.editor.textCursor()        # al deshacer, Qt lo deja detrás de la palabra: donde estaba
        c.setPosition(min(pos - len(nueva) + len(w), self.document().characterCount() - 1))
        self.editor.setTextCursor(c)
        return True

    def _cursor(self):
        if self.a_medias:
            c = self.editor.textCursor()
            n, fin = self.a_medias
            if (c.blockNumber(), c.positionInBlock()) != (n, fin):
                self.a_medias = None
                self.rehighlightBlock(self.document().findBlockByNumber(n))

    def _parado(self):
        """Se ha dejado de escribir un momento: también se marca la última palabra."""
        if self.document().isEmpty():
            self.elegido, self.general = None, del_sistema()    # texto nuevo: vuelve a reconocerse el idioma
            return
        general = self.general
        if self.activo() and disponible():
            texto = self._texto()
            general = reconocer(texto) or reconocer(self._texto(citado=True))   # se contesta en el idioma del otro
            if not general:
                corto = len(texto) < 200 and " " in texto.strip() and not self.elegido
                general = con_menos_faltas(texto, self.general) if corto and any(
                    True for _ in faltas(texto, self.general)) else self.general
        ahora = [general, *self._idiomas()]
        cambia, self.vistos, self.general, self.pausa = ahora != self.vistos, ahora, general, True
        if cambia:
            self.rehighlight()
        elif self.a_medias:
            self.rehighlightBlock(self.document().findBlockByNumber(self.a_medias[0]))
        self.a_medias = None

    def color(self):
        """Rojo que se vea bien sobre el fondo, claro u oscuro."""
        return QColor("#ff6b60" if self.editor.palette().text().color().lightness() > 127 else "#d92d20")

    def _repintar(self, fn, *a):
        """Al subrayar, Qt avisa como si el texto hubiera cambiado: que la app no lo guarde por eso."""
        reloj, antes = self.reloj.isActive(), self.editor.blockSignals(True)
        fn(*a)
        self.editor.blockSignals(antes)
        if not reloj:
            self.reloj.stop()

    def rehighlight(self):
        self._repintar(super().rehighlight)

    def rehighlightBlock(self, bloque):
        self._repintar(super().rehighlightBlock, bloque)

    def highlightBlock(self, texto):
        # entre dos líneas ``` va código
        valla, dentro = texto.lstrip().startswith("```"), self.previousBlockState() == 1
        self.setCurrentBlockState(1 if valla != dentro else 0)
        if valla or dentro or not texto.strip() or texto.startswith(">") or not self.activo() or not disponible():
            return
        personales.leer()
        _en_uso()
        self.fmt.setUnderlineColor(self.color())
        n, cursor = self.currentBlock().blockNumber(), self.editor.textCursor()
        aqui = cursor.positionInBlock() if cursor.blockNumber() == n and self.editor.hasFocus() else -1
        for a, b in faltas(texto, self.idioma(self.currentBlock())):
            if b == aqui and not self.pausa:
                self.a_medias = (n, b)
            else:
                self.setFormat(a, b - a, self.fmt)

    # --- para quien lo use palabra a palabra (la corrección automática de ConnorAi) ---
    def ok(self, w):
        return not any(True for _ in faltas(w, self.idioma(self.editor.textCursor().block())))

    def sugerir(self, w):
        return sugerencias(w, self.idioma(self.editor.textCursor().block()))

    def falta_en(self, pos):
        """(cursor con la palabra seleccionada, idioma) si en ese punto hay una falta."""
        c = self.editor.cursorForPosition(pos)
        bloque, p = c.block(), c.positionInBlock()
        idioma = self.idioma(bloque)
        if self.activo() and disponible() and not bloque.text().startswith(">") and bloque.userState() != 1:
            personales.leer()
            for a, b in faltas(bloque.text(), idioma):
                if a <= p <= b:
                    c.setPosition(bloque.position() + a)
                    c.setPosition(bloque.position() + b, QTextCursor.KeepAnchor)
                    return c, idioma
        return None, idioma


class _Menu(QObject):
    """El menú del botón derecho del editor, con las correcciones delante."""

    def __init__(self, revisor):
        super().__init__(revisor.editor)
        self.r = revisor
        revisor.editor.installEventFilter(self)
        revisor.editor.viewport().installEventFilter(self)

    def eventFilter(self, objeto, e):
        if e.type() in (QEvent.PaletteChange, QEvent.StyleChange) and objeto is self.r.editor:
            if self.r.fmt.underlineColor() != self.r.color():       # se ha cambiado de claro a oscuro
                QTimer.singleShot(0, self.r, self.r.rehighlight)
            return False
        if e.type() == QEvent.KeyPress:
            borrar = e.key() == Qt.Key_Backspace and e.modifiers() == Qt.NoModifier
            return objeto is self.r.editor and (borrar or e.matches(QKeySequence.Undo)) and self.r.deshacer_puesta()
        if e.type() != QEvent.ContextMenu or self.r.editor.isReadOnly() or not self.r.activo() or not disponible():
            return False
        ed = self.r.editor
        teclado = e.reason() == QContextMenuEvent.Keyboard
        pos = ed.cursorRect().center() if teclado else ed.viewport().mapFromGlobal(e.globalPos())
        menu = self.crear(pos)
        menu.exec(ed.viewport().mapToGlobal(pos))
        menu.deleteLater()
        return True

    def crear(self, pos):
        r = self.r
        _en_uso()
        menu = r.editor.createStandardContextMenu(pos)
        primero = menu.actions()[0] if menu.actions() else None
        c, idioma = r.falta_en(pos)

        def accion(texto, fn=None):
            a = QAction(texto.replace("&", "&&"), menu)
            a.setEnabled(fn is not None)
            if fn:
                a.triggered.connect(lambda _=False: fn())
            menu.insertAction(primero, a)
        if c:
            w = c.selectedText()
            lista = sugerencias(w, idioma)
            for s in lista:
                accion(s, lambda s=s: c.insertText(s, c.charFormat()))
            if not lista:
                accion("Sin sugerencias")
            menu.insertSeparator(primero)
            accion(f"Añadir «{w}» al diccionario", lambda: anadir(w))
            menu.insertSeparator(primero)
        menu.addSeparator()
        sub = QMenu("Idioma del corrector", menu)
        grupo = QActionGroup(sub)
        for clave, nombre in ((None, f"Automático ({IDIOMAS[r.elegido or idioma].lower()})" if not r.elegido else "Automático"),
                              *((k, n) for k, n in IDIOMAS.items() if k in _diccionarios())):
            a = sub.addAction(nombre)
            a.setCheckable(True)
            a.setChecked(clave == r.elegido)
            a.triggered.connect(lambda _=False, clave=clave: r.elegir(clave))
            grupo.addAction(a)
        a = menu.addAction("Autocorregir al escribir", lambda: autocorregir(not autocorrige()))
        a.setCheckable(True)
        a.setChecked(autocorrige())
        menu.addMenu(sub)
        return menu


def anadir(w):
    personales.anadir(_llano(w))
    for r in list(_revisores):
        if isValid(r) and isValid(r.reloj):     # los de ventanas ya cerradas, no
            r.rehighlight()


def poner(editor, activo=None, palabras=None):
    """Pone el corrector en un editor. activo: función que dice si está encendido. palabras: otro archivo de
    palabras añadidas que la app ya tuviera."""
    if palabras:
        personales.otros.add(str(palabras))
    editor.corrector = Revisor(editor, activo)
    return editor.corrector
