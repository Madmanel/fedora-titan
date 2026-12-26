#!/usr/bin/python3
"""Pruebas del historial y el desplazamiento de Terminal, con órdenes de verdad en un pty."""
import os
import random
import sys
import tempfile
import time
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["HOME"] = tempfile.mkdtemp(prefix="prueba-terminal-")
os.environ["XDG_CONFIG_HOME"] = os.environ["HOME"]
sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "desktop", "bin"))
_ruta = os.environ.get("OLIBA_TERMINAL") or os.path.join(AQUI, "..", "desktop", "bin", "oliba-terminal")
_carga = SourceFileLoader("terminal", _ruta)
mod = module_from_spec(spec_from_loader("terminal", _carga))
_carga.exec_module(mod)
Qt = mod.Qt
from PySide6.QtCore import QPoint, QPointF  # noqa: E402
from PySide6.QtGui import QWheelEvent  # noqa: E402

app = mod.QApplication([])
fallos = []
sys.excepthook = lambda t, e, tb: (fallos.append(repr(e)), sys.__excepthook__(t, e, tb))


def esperar(cond, que, seg=20):
    fin = time.time() + seg
    while not cond():
        assert time.time() < fin, que
        app.processEvents()
        time.sleep(0.001)


def pausa(seg):
    fin = time.time() + seg
    while time.time() < fin:
        app.processEvents()
        time.sleep(0.002)


def abrir(orden):
    v = mod.TerminalWindow(command=["bash", "-c", orden])
    v.resize(920, 580)
    v.show()
    return v, v.current_view()


def rueda(t, delta, mods=Qt.NoModifier):
    p = QPointF(50, 50)
    app.sendEvent(t, QWheelEvent(p, t.mapToGlobal(p), QPoint(), QPoint(0, delta), Qt.NoButton, mods,
                                 Qt.NoScrollPhase, False))


def lineas(t):
    return ["".join(c[0] for c in f).rstrip() for f in t.screen.visible_lines(t.scroll_offset)]


def ultimo(t, texto):
    return lambda: any(x.startswith(texto) for x in lineas(t))


def principio():
    """Barra, rueda y teclado llegan a la primera línea de una salida larga."""
    v, t = abrir("seq -f 'linea %g' 8000; echo FIN; sleep 60")
    esperar(ultimo(t, "FIN"), "no acaba")
    assert t.vbar.value() == t.vbar.maximum(), "abajo del todo la barra debe estar abajo"
    t.vbar.setValue(0)
    assert lineas(t)[0] == "linea 1", lineas(t)[0]
    t.vbar.setValue(t.vbar.maximum())
    assert "FIN" in lineas(t)
    antes = t.vbar.value()
    rueda(t, 120)
    assert t.vbar.value() == antes - 3
    rueda(t, 0)
    rueda(t, 60)
    rueda(t, 60)
    assert t.vbar.value() == antes - 6, "medias muescas"
    while t.vbar.value():
        rueda(t, 1200)
    assert lineas(t)[0] == "linea 1"
    v.close()


def leyendo():
    """Mientras llega salida, quien ha subido no se mueve; también con cambios de tamaño."""
    v, t = abrir("for i in $(seq 4000); do echo linea $i; [ $((i%40)) = 0 ] && sleep 0.01; done; echo FIN; sleep 60")
    esperar(lambda: len(t.screen.scrollback) > 300, "no arranca")
    t.vbar.setValue(100)
    vista = lineas(t)[0]
    assert vista == "linea 101", vista
    pausa(0.3)
    assert lineas(t)[0] == vista, (vista, lineas(t)[0])
    for ancho, alto in ((1500, 900), (600, 340), (1300, 500), (920, 580)) * 4:
        v.resize(ancho, alto)
        pausa(0.05)
        t.grab()
        t.vbar.setValue(0)
        t.grab()
        assert lineas(t)[0] == "linea 1", lineas(t)[0]
    esperar(lambda: any(c[0] == "FIN" for c in t.screen.scrollback)
            or any("".join(c[0] for c in f).startswith("FIN") for f in t.screen.grid), "no acaba")
    todo = [t.screen.texto_linea(i) for i in range(t.screen.total())]
    todo = [x for x in todo if x]
    assert todo == [f"linea {i}" for i in range(1, 4001)] + ["FIN"], "se han perdido líneas"
    v.close()


def agrandar():
    """80 columnas con historial, pasar a 140 y subir: antes daba IndexError al pintar."""
    v, t = abrir("seq 500; echo FIN; sleep 60")
    esperar(ultimo(t, "FIN"), "no acaba")
    v.resize(1800, 700)
    pausa(0.1)
    t.vbar.setValue(0)
    t.select_all()
    t.set_search("499")
    t.grab()
    assert t.selected_text().split()[:2] == ["1", "2"] and len(t.search_matches) == 1
    t.search_step(1)
    assert "499" in lineas(t)
    v.close()


def limite():
    """Lleno el historial, la selección y la vista siguen sobre el mismo texto."""
    s = mod.Screen(5, 20)
    s.max_scroll = 50
    s.feed("".join(f"{i}\r\n" for i in range(200)))
    assert len(s.scrollback) == 50 and s.descartadas == s.entradas - 50
    v, t = abrir("seq 300; read x; seq 301 600; echo FIN; sleep 60")
    esperar(ultimo(t, "300"), "no arranca")
    t.screen.max_scroll = 400
    t.sel_start, t.sel_end = (249, 0), (249, 5)
    assert t.selected_text() == "250"
    t.write_input(b"\n")
    esperar(ultimo(t, "FIN"), "no acaba")
    assert t.screen.descartadas and t.selected_text() == "250"
    v.close()


def programas():
    """En less la rueda mueve less; con ratón activado se le avisa; Mayús la reserva."""
    ruta = os.path.join(os.environ["HOME"], "largo.txt")
    with open(ruta, "w") as f:
        f.writelines(f"texto {i}\n" for i in range(1, 501))
    v, t = abrir(f"seq 200; LESS= less {ruta}")
    esperar(lambda: t.screen.alt_screen and lineas(t)[0] == "texto 1", "less no abre")
    assert not t.vbar.isVisible()
    rueda(t, -240)
    esperar(lambda: lineas(t)[0] == "texto 7", "la rueda no mueve less")
    rueda(t, 240)
    esperar(lambda: lineas(t)[0] == "texto 1", "less no vuelve al principio")
    v.close()
    v, t = abrir("sleep 60")
    enviado = []
    t.write_input = enviado.append
    t.screen.feed("\x1b[?1049h\x1b[?1000;1006h")
    rueda(t, 120)
    assert enviado and enviado[0].startswith(b"\x1b[<64;"), enviado
    t.screen.feed("\x1b[?1000l\x1b[?1049l")
    enviado.clear()
    rueda(t, 120)
    assert not enviado
    v.close()


def redibujado():
    """Un programa que borra y reescribe todo (Claude Code) no echa abajo a quien está leyendo."""
    v, t = abrir("seq 2000; while sleep 0.4; do printf '\\033[2J\\033[3J\\033[H'; seq 2000; done")
    esperar(ultimo(t, "2000"), "no arranca")
    t.scroll_to(1000)
    vista = lineas(t)[0]
    esperar(lambda: t.screen.borrados >= 2, "no redibuja")
    pausa(0.2)
    assert lineas(t)[0] == vista, (vista, lineas(t)[0])
    v.close()


def secuencias():
    """El mismo resultado aunque la salida llegue letra a letra, y colores intactos en el historial."""
    texto = ("\x1b]0;título\x1b\\\x1b[31mrojo\x1b[0m \x1b[1;44mazul\x1b[0m\r\n\x1bPbasura\x1b\\\x1b[>1u\x1b(Bfin\r\n") * 20
    a, b = mod.Screen(4, 30), mod.Screen(4, 30)
    a.feed(texto)
    for ch in texto:
        b.feed(ch)
    assert [a.linea(i) for i in range(a.total())] == [b.linea(i) for i in range(b.total())]
    fila = a.linea(0)
    assert a.texto_linea(0) == "rojo azul" and a.texto_linea(1) == "fin"
    assert fila[0][1] == mod.QColor(mod.BASE16[1]) and fila[4][1] is None
    assert fila[5][2] == mod.QColor(mod.BASE16[4]) and fila[5][3] and fila[9][2] is None


def estrechar():
    """Las líneas largas se reparten al estrechar y se unen al ensanchar, sin perder nada."""
    def contenido(s):
        out, trozo = [], ""
        for i in range(s.total()):
            fila = s.linea(i)
            trozo += "".join(c[0] for c in fila)
            if not fila.sigue:
                out.append(trozo.rstrip())
                trozo = ""
        return [x for x in out if x]

    largas = [f"{i}:" + " ".join(f"p{i}-{j}" for j in range(i % 60)) for i in range(300)]
    s = mod.Screen(24, 100)
    s.feed("".join(f"\x1b[31m{x[:9]}\x1b[0m{x[9:]}\r\n" for x in largas) + "$ ")
    azar = random.Random(1)
    for _ in range(200):
        s.resize(azar.randint(2, 60), azar.randint(10, 200))
        assert len(s.grid) == s.rows and all(len(f) == s.cols for f in s.grid)
        assert "".join(c[0] for c in s.grid[s.r]).startswith("$") and s.c == 2
    assert contenido(s) == [x.rstrip() for x in largas] + ["$"]
    rojas = sum(c[1] is not None for i in range(s.total()) for c in s.linea(i))
    assert rojas == sum(len(x[:9]) for x in largas), "los colores no siguen al texto"
    # Pantalla alternativa: al salir, lo de antes está repartido
    s = mod.Screen(10, 40)
    s.feed("x" * 40 + "y" * 20 + "\r\n$ \x1b[?1049hnano")
    s.resize(10, 20)
    s.feed("\x1b[?1049l")
    assert [s.texto_linea(i) for i in range(4)] == ["x" * 20, "x" * 20, "y" * 20, "$"], s.text()
    # Justo en el borde: el cursor sigue detrás de la última letra
    for ancho in (10, 20, 30, 40):
        s = mod.Screen(5, 60)
        s.feed("z" * 40)
        s.resize(5, ancho)
        s.feed("Z")
        s.resize(5, 60)
        assert s.texto_linea(0) == "z" * 40 + "Z", (ancho, s.text())


def estrechar_ventana():
    """Con bash de verdad: la vista y la selección siguen sobre el mismo texto y se copia entero."""
    v, t = abrir("for i in $(seq 400); do echo \"$i $(printf 'palabra%s ' {1..12})fin$i\"; done; exec bash --norc -i")
    esperar(ultimo(t, "bash"), "no arranca")
    t.scroll_to(200)
    primera = lineas(t)[0].split()[0]
    entera = lambda n: f"{n} " + " ".join(f"palabra{i}" for i in range(1, 13)) + f" fin{n}"  # noqa: E731
    fila = next(i for i in range(t.screen.total()) if t.screen.texto_linea(i).startswith("300 "))
    while t.screen.linea(fila).sigue:
        fila += 1
    ini = next(i for i in range(t.screen.total()) if t.screen.texto_linea(i).startswith("300 "))
    t.sel_start, t.sel_end = (ini, 0), (fila, len(t.screen.texto_linea(fila)) - 1)
    for ancho in (540, 1500, 700, 560, 1200, 920):
        v.resize(ancho, 580)
        pausa(0.15)
        t.grab()
        assert t.selected_text() == entera(300), (ancho, t.selected_text())
        assert primera in "".join(lineas(t)[:4]), (ancho, primera, lineas(t)[:3])
        i = next(i for i in range(t.screen.total()) if t.screen.texto_linea(i).startswith("7 "))
        t.scroll_to(len(t.screen.scrollback) - i)
        junto = "".join("".join(c[0] for c in f) for f in t.screen.visible_lines(t.scroll_offset)[:4])
        assert entera(7) in junto, (ancho, junto)
        primera = "7"
    t.write_input(b"echo hola-$((40+2))\n")
    esperar(ultimo(t, "hola-42"), "bash no responde")
    v.close()


if __name__ == "__main__":
    for prueba in (principio, leyendo, agrandar, limite, programas, redibujado, secuencias,
                   estrechar, estrechar_ventana):
        prueba()
        assert not fallos, fallos
        print("bien:", prueba.__name__)
