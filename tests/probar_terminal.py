#!/usr/bin/python3
"""Pruebas del historial y el desplazamiento de Terminal, con órdenes de verdad en un pty."""
import os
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
_ruta = os.environ.get("TITAN_TERMINAL") or os.path.join(AQUI, "..", "desktop", "bin", "titan-terminal")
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


if __name__ == "__main__":
    for prueba in (principio, leyendo, agrandar, limite, programas, redibujado, secuencias):
        prueba()
        assert not fallos, fallos
        print("bien:", prueba.__name__)
