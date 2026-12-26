"""El panel de lectura: a la derecha, abajo o sin él, con clics y teclas."""
import os, sys, time, importlib.util, importlib.machinery
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../desktop/bin"))
def pss():
    return round(int(next(l for l in open("/proc/self/smaps_rollup") if l.startswith("Pss:")).split()[1]) / 1024)
L = importlib.machinery.SourceFileLoader("a", os.path.join(sys.path[0], "oliba-mail")); s = importlib.util.spec_from_loader("a", L); A = importlib.util.module_from_spec(s); L.exec_module(A)
from PySide6.QtWidgets import QApplication; from PySide6.QtCore import *; from PySide6.QtTest import QTest
os.makedirs(os.path.expanduser("~/.config/qt-shell"), exist_ok=True)   # como en una sesión de verdad
app = QApplication([]); A.init_app(app, "oliba-mail", "oliba-mail"); v = A.Ventana(); v.show(); base = pss()
def espera(c, q, t=10):
    f = time.time() + t
    while time.time() < f and not c(): app.processEvents(); time.sleep(.01)
    assert c(), q
    for _ in range(30): app.processEvents(); time.sleep(.01)
t0 = time.time(); espera(lambda: v.modelo.filas, "lista"); print(f"lista en {time.time()-t0:.1f}s; RAM ventana vacía {base} MB, con lista {pss()} MB")
def abierto(c): return lambda: v.abierto and v.abierto[0] is c and v.lector.currentWidget() is v.area
def clic(i): QTest.mouseClick(v.lista.viewport(), Qt.LeftButton, Qt.NoModifier, v.lista.itemDelegate().cuerpo(v.lista.visualRect(v.modelo.index(i))).center())
def pon(m): v.poner_ajuste("general", "lectura", m); espera(lambda: v.partida == ("" if m == "no" else m), m)
espera(lambda: len({c.ultimo.cuenta.correo for c in v.modelo.filas}) == 2, "las dos cuentas"); v.resize(1180, 760)
f = v.modelo.filas; assert not v.partida and v.lector.isHidden()   # de serie, sin panel

for modo in ("derecha", "abajo"):
    pon(modo); assert v.lector.isVisible() and v.lector.currentWidget() is v.l_lector
    assert (v.lista.itemDelegate().estrecha) == (modo == "derecha")
    clic(1); espera(abierto(v.modelo.filas[1]), "abrir " + modo)
    assert v.pila.currentWidget() is v.lista and v.b_arch.isVisible() and v.b_act.isVisible() and not v.b_volver.isVisible()
    v.lista.setFocus(); v.lista.setCurrentIndex(v.modelo.index(1)); [QTest.keyClick(v.lista, Qt.Key_Down) for _ in range(2)]
    espera(abierto(v.modelo.filas[3]), "flechas " + modo)
    v.volver(); assert not v.conv and v.lector.currentWidget() is v.l_lector and not v.b_arch.isVisible()
print("abrir, flechas y cerrar bien")

pon("derecha"); clic(2); espera(abierto(v.modelo.filas[2]), "abrir"); antes = v.conv
v.cargar(callado=True); espera(lambda: not v.cargando and v.conv is not antes, "actualizar leyendo"); assert v.conv in v.modelo.filas and v.conv.ultimo.uid == antes.ultimo.uid
n, otra = len(v.modelo.filas), v.modelo.filas[4]; v.mover([otra], "archivo"); assert v.conv and v.lector.currentWidget() is v.area and len(v.modelo.filas) == n - 1   # mover otra no cierra
c = v.conv; QTest.mouseClick(v.b_arch, Qt.LeftButton); assert c not in v.modelo.filas and v.lector.currentWidget() is v.l_lector
v.poner_ajuste("general", "tras_mover", "siguiente"); clic(1); espera(abierto(v.modelo.filas[1]), "abrir"); sig = v.modelo.filas[2]; v.mover([v.conv], "papelera"); espera(abierto(sig), "la siguiente")
v.marcar_fila(v.modelo.filas[3]); assert v.elegidas() == [v.modelo.filas[3]]; v.marcar_fila(v.modelo.filas[3]); assert v.elegidas() == [v.conv]
print("actualizar, mover y marcar con uno abierto bien")

pon("no"); espera(lambda: v.pila.currentWidget() is v.area, "pasa a pantalla entera"); assert v.lector.isHidden() and v.b_volver.isVisible(); v.volver(); assert v.pila.currentWidget() is v.lista
clic(0); pon("abajo"); espera(abierto(v.modelo.filas[0]), "cambiar mientras se abre"); assert v.pila.currentWidget() is v.lista
v.b_carpetas["enviados"].click(); espera(lambda: not v.cargando and v.modelo.filas, "enviados"); assert not v.conv and v.lector.currentWidget() is v.l_lector
v.b_carpetas["recibidos"].click(); espera(lambda: len(v.modelo.filas) > 5 and not v.cargando, "recibidos")
print("cambiar de modo y de carpeta bien")

pon("derecha"); v.division.moveSplitter(450, 1); espera(lambda: "derecha" in v.general("lectura_tam"), "recordar"); t = v.division.sizes(); pon("no"); pon("derecha"); assert abs(v.division.sizes()[0] - t[0]) < 4, (t, v.division.sizes())
w = A.Ventana(); w.resize(1180, 760); w.show(); espera(lambda: w.partida == "derecha", "al volver a abrir"); assert abs(w.division.sizes()[0] - t[0]) < 4, w.division.sizes(); w.close()
clic(0); espera(abierto(v.modelo.filas[0]), "abrir"); assert v.minimumSizeHint().width() < 900, v.minimumSizeHint(); v.resize(700, 600); espera(lambda: not v.partida, "ventana pequeña"); assert v.pila.currentWidget() is v.area; v.resize(1180, 760); espera(abierto(v.conv), "vuelve")
for c in v.modelo.filas[:12]: v.abrir(c); espera(abierto(c), "abrir"); assert v.area.horizontalScrollBar().maximum() == 0, c.ultimo.asunto
print("tamaño recordado y sin desbordar;", pss(), "MB; PASS")
