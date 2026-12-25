"""Corrector común: idiomas, subrayado mientras se escribe, menú, palabras añadidas y memoria."""
import os, sys, tempfile
os.environ["XDG_DATA_HOME"] = tempfile.mkdtemp(); os.environ["LANG"] = "es_ES.UTF-8"; os.environ.pop("LC_ALL", None)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../desktop/bin"))
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QColor, QKeyEvent, QPalette, QTextCharFormat
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPlainTextEdit, QTextEdit
import titan_corrector as C


def igual(que, a, b):
    if a != b:
        raise SystemExit(f"MAL {que}: sale {a!r} y se esperaba {b!r}")


# --- idioma y faltas de cada frase ---
for texto, idioma, mal in (
        ("Te mando el presupuesto de ayer. Dime si te parece bien, y aora lo cierro.", "es", ["aora"]),
        ("Bon dia, l'Anna vindrà demà amb el col·legi. Porteu-me'n un parell, si us plau, i perque no?", "ca", ["perque"]),
        ("l'cotxe és de l'Àlex i l’hivern és fred", "ca", ["l'cotxe"]),
        ("Hi, I can't recieve the colour file. Marta's café isn't open, John's color", "en", ["recieve"]),
        ("Mira /etc/fstab y foto_1.png en https://a.es/holaa o `codgo` y pepe@mal.es, el teórico-práctiko LibreOffice y/o "
         "HTML: v1.3", "es", ["práctiko"]),
        ("El martes ceno con Nadia Ferrerons y Garcia en Vilassar. Ferrerons llama el Miercoles", "es",
         ["Garcia", "Ferrerons", "Miercoles"]),
        ("ok", None, []), ("", None, []), ("12 + 3", None, []), ("Quina hora és", "ca", []), ("Fix the bug in the parser", "en", [])):
    igual("idioma de " + texto, C.reconocer(texto), idioma)
    igual("faltas de " + texto, [texto[a:b] for a, b in C.faltas(texto, idioma or "es")], mal)
for idioma, w, primera in (("es", "aora", "ahora"), ("es", "hayer", "ayer"), ("es", "exelente", "excelente"), ("es", "ogar", "hogar"),
                           ("es", "Cancion", "Canción"), ("ca", "aixo", "això"), ("ca", "paraulla", "paraula"), ("en", "recieve", "receive"),
                           ("en", "teh", "the")):
    igual("sugerencia de " + w, C.sugerencias(w, idioma)[0], primera)
C.soltar()

# --- en un editor ---
app = QApplication([])


def escribe(e, t):
    for c in t:
        for k in (QEvent.KeyPress, QEvent.KeyRelease):
            app.sendEvent(e, QKeyEvent(k, 0, Qt.NoModifier, c))


def marcadas(e):
    res, b = [], e.document().begin()
    while b.isValid():
        res += [b.text()[f.start:f.start + f.length] for f in b.layout().formats()
                if f.format.underlineStyle() == QTextCharFormat.SpellCheckUnderline]
        b = b.next()
    return res


def en(e, p):
    c = e.textCursor()
    c.setPosition(p)
    e.setTextCursor(c)
    return e.cursorRect().center()


def cargados():
    return [i for i, ds in C._diccionarios().items() if any(d.h for d in ds)]


def memoria():
    return sum(int(x.split()[1]) for x in open("/proc/self/smaps_rollup") if x.startswith("Private")) / 1024


for K in (QTextEdit, QPlainTextEdit):
    e = K()
    e.show()
    e.activateWindow()
    e.setFocus()
    QTest.qWait(100)
    encendido = [True]
    r, avisos, antes = C.poner(e, lambda: encendido[0]), [], memoria()
    igual("no carga nada hasta escribir", cargados(), [])
    escribe(e, "te mando la cancion")
    igual("no marca la palabra a medias", marcadas(e), [])
    escribe(e, " ")
    igual("la marca al acabarla", marcadas(e), ["cancion"])
    escribe(e, "exelente")
    e.textChanged.connect(lambda: avisos.append(1))
    QTest.qWait(1500)
    igual("marca la última al parar", marcadas(e), ["cancion", "exelente"])
    igual("subrayar no cuenta como cambiar el texto", avisos, [])
    igual("solo el diccionario que hace falta", cargados(), ["es"])
    QTest.keyClick(e, Qt.Key_Return)
    escribe(e, "Bon dia, vindré demà amb la canço ")
    QTest.keyClick(e, Qt.Key_Return)
    escribe(e, "I will recieve it ")
    igual("cada párrafo en su idioma", marcadas(e), ["cancion", "exelente", "canço", "recieve"])
    m = r.menu.crear(en(e, 12))
    m.actions()[0].trigger()
    igual("corregir", e.toPlainText().split("\n")[0], "te mando la canción exelente")
    m = r.menu.crear(en(e, 22))
    next(a for a in m.actions() if a.text().startswith("Añadir")).trigger()
    igual("añadir al diccionario", marcadas(e), ["canço", "recieve"])
    igual("menú sin faltas", r.menu.crear(en(e, 1)).actions()[-1].text(), "Idioma del corrector")
    e.undo()
    igual("deshacer la corrección", e.toPlainText().split("\n")[0], "te mando la cancion exelente")
    encendido[0] = False
    r.rehighlight()
    igual("apagado", marcadas(e), [])
    encendido[0] = True
    p = e.palette()
    p.setColor(QPalette.Text, QColor("#f2f5fb"))
    e.setPalette(p)
    QTest.qWait(50)
    igual("rojo claro en modo oscuro", r.fmt.underlineColor().name(), "#ff6b60")
    con = memoria()
    C.soltar()
    print(f"{K.__name__}: los tres idiomas {con - antes:.0f} MB; al soltarlos quedan {memoria() - antes:.0f}")
    os.remove(C.PERSONAL)
    e.clear()
    escribe(e, "Reunió dilluns ")
    QTest.qWait(900)
    igual("dos palabras en catalán", (marcadas(e), r.general, cargados()), ([], "ca", ["ca"]))
    r.elegir("en")
    igual("idioma a mano", marcadas(e), ["Reunió", "dilluns"])
    e.clear()
    QTest.qWait(900)
    igual("texto nuevo, idioma automático", r.elegido, None)
    e.setPlainText("> citado con faltaz\n```\ncodigo malo\n```\nahora sinn")
    QTest.qWait(900)
    igual("ni citas ni código", marcadas(e), ["sinn"])
    e.setPlainText("Hola, Lucía:\n\nTe mando lo que me has pedido.\n\nEns veiem demà a la tarda amb tots, si us plau.\n\nThanks for all your help.")
    QTest.qWait(900)
    igual("el saludo, en el idioma de lo que sigue", marcadas(e), [])
    e.deleteLater()
    del r
    QTest.qWait(50)
    C.anadir("oliba")       # con un editor ya cerrado
    C.soltar()
print("TODO BIEN")
