"""Usa la ventana de verdad (clics y teclas) contra el servidor local y mide la RAM."""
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
def clic(i, zona):
    r = v.lista.visualRect(v.modelo.index(i)); z = v.lista.itemDelegate().zonas(r)
    QTest.mouseClick(v.lista.viewport(), Qt.LeftButton, Qt.NoModifier, z[zona].center() if zona else QPoint(r.center().x(), r.bottom() - 20))
espera(lambda: len({c.ultimo.cuenta.correo for c in v.modelo.filas}) == 2, "las dos cuentas")   # salen según llegan
a = v.cuentas[0]; n = len(v.modelo.filas)
e = v.modelo.filas[0].destacada; clic(0, "estrella"); assert v.modelo.filas[0].destacada != e
clic(5, "archivo"); assert len(v.modelo.filas) == n - 1; clic(5, "papelera"); clic(1, "casilla"); clic(2, "casilla"); assert v.b_arch.isVisible()
QTest.mouseClick(v.b_arch, Qt.LeftButton); assert len(v.modelo.filas) == n - 4
v.b_carpetas["archivo"].click(); espera(lambda: len(v.modelo.filas) == 3, "archivados"); print("archivar bien")
v.b_carpetas["papelera"].click(); espera(lambda: len(v.modelo.filas) == 1, "papelera"); print("papelera bien")
v.b_carpetas["recibidos"].click(); espera(lambda: len(v.modelo.filas) == n - 4, "recibidos")
v.activateWindow(); v.e_buscar.setFocus(); v.e_buscar.setText("taladro"); [app.processEvents() for _ in range(9)]; QTest.keyClick(v.e_buscar, Qt.Key_Return); espera(lambda: v.modelo.filas and all("taladro" in c.ultimo.asunto for c in v.modelo.filas), "buscar"); print("buscar bien", len(v.modelo.filas))
v.e_buscar.clear(); espera(lambda: len(v.modelo.filas) == n - 4, "limpiar")
clic(0, None); espera(lambda: v.pila.currentWidget() is v.area, "abrir"); assert v.conv.leida; ram = pss()

from PySide6.QtWidgets import QPushButton, QMessageBox, QInputDialog
import email, email.policy, glob, oliba_mail_motor as M
ENV = "/tmp/correo-prueba/enviado.eml"
def quieto(): f = v.tareas.ex.submit(lambda: 0); espera(f.done, "cola", 20)
def ultimo(): return email.message_from_bytes(open(ENV, "rb").read(), policy=email.policy.default)
def boton(t): return next(b for b in v.area.findChildren(QPushButton) if b.text().strip() == t)
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
P = v.panel
# responder, direcciones mal escritas y deshacer envío
if os.path.exists(ENV): os.unlink(ENV)
boton("Responder").click(); assert not P.isHidden() and "> " in P.texto.toPlainText()
P.para.setText("esto no vale"); P.b_enviar.click(); assert "direcciones" in P.estado.text() and not P.isHidden()
P.para.setText("a@b.example"); P.cco.setText("mal"); P.enviar(); assert not P.isHidden(); P.cco.clear(); P.para.setText("a@b.example, "); assert P.valido()
P.para.setText("José Pérez <jose@correo.example>"); P.b_enviar.click(); assert P.isHidden() and v.espera
v.deshacer(); quieto(); assert not P.isHidden() and "jose@" in P.para.text() and not os.path.exists(ENV); print("deshacer bien")
assert P.con_formato() is None, "un texto normal no debe volverse HTML al deshacer"
P.b_enviar.click(); v.sale(); quieto(); e = ultimo(); assert e["To"].addresses[0].display_name == "José Pérez" and e["References"] and not e.is_multipart(); print("responder bien")
# formato, adjunto, Cc
adj = "/tmp/correo-prueba/nota ñ.txt"; open(adj, "w").write("hola")
v.redactar(para="a@b.example"); P.cc.setText("c@d.example"); P.asunto.setText("Formato"); P.poner_adjuntos([adj])
P.letra("fontWeight", A.QFont.Bold, A.QFont.Normal); P.texto.insertPlainText("Fuerte <x>"); P.letra("fontWeight", A.QFont.Bold, A.QFont.Normal); P.texto.insertPlainText("\nuno"); P.vinetas()
P.b_enviar.click(); v.sale(); quieto(); e = ultimo(); h = e.get_body(("html",)).get_content()
assert "<b>Fuerte &lt;x&gt;</b>" in h and "<ul><li>uno</li></ul>" in h, h; assert "Fuerte <x>" in e.get_body(("plain",)).get_content(); assert [x.get_filename() for x in e.iter_attachments()] == ["nota ñ.txt"] and e["Cc"]; print("formato y adjuntos bien")
# borradores: guardar al cerrar, abrir, enviar y que desaparezca
v.redactar(para="z@z.example"); P.asunto.setText("A medias"); P.texto.insertPlainText("empiezo\ny sigo"); P.poner_adjuntos([adj]); P.cerrar(); quieto()
v.b_carpetas["borradores"].click(); espera(lambda: len(v.modelo.filas) == 1, "borradores"); clic(0, None); espera(lambda: not P.isHidden(), "abrir borrador")
assert P.para.text() == "z@z.example" and P.texto.toPlainText().strip() == "empiezo\ny sigo" and len(P.adjuntos) == 1, P.contenido()
P.b_enviar.click(); v.sale(); quieto(); quieto(); espera(lambda: not v.modelo.filas, "borrador enviado"); print("borradores bien")
# firma
M.guardar_ajustes({"firmas": {v.cuentas[0].correo: "Marta\nTaller"}, "reglas": []}); v.redactar(cuenta=v.cuentas[0]); assert P.texto.toPlainText().endswith("Marta\nTaller\n"); P.cerrar(); assert not os.path.exists(M.SALIDA) or not os.listdir(M.SALIDA)
quieto(); v.cargar(); espera(lambda: not v.modelo.filas and "Cargando" not in v.l_estado.text(), "sin borrador vacío"); print("firma bien")
# programar, recuperar y enviar a su hora
import datetime as D
def prog(cuando): v.redactar(para="p@p.example", cuenta=v.cuentas[0]); P.asunto.setText("Luego"); P.programar(cuando)
prog(D.datetime.now().astimezone() + D.timedelta(hours=2)); assert v.b_programados.cuantos.text() == "1"; os.unlink(ENV); v.mirar_programados(); quieto(); assert not os.path.exists(ENV)
v.recuperar(*[(r, c, e) for r, _, c, e in M.programados()][0]); assert P.asunto.text() == "Luego" and not M.programados(); P.descartar()
prog(D.datetime.now().astimezone() - D.timedelta(seconds=5)); v.mirar_programados(); quieto(); assert ultimo()["Subject"] == "Luego" and not ultimo()["X-Oliba-Cuenta"] and not os.listdir(M.SALIDA); print("programar bien")
# carpeta nueva, mover y regla
v.b_carpetas["recibidos"].click(); v.elegir_cuenta(v.cuentas[0]); espera(lambda: v.modelo.filas and all(c.cuenta is v.cuentas[0] for c in v.modelo.filas), "recibidos")
pau = [c for c in v.modelo.filas if c.ultimo.de == "Pau Riera"]; QInputDialog.getText = staticmethod(lambda *a, **k: ("Excursión & más", True))
v.modelo.marcadas = {pau[0]}; v.carpeta_nueva([pau[0]], v.cuentas[0]); quieto(); quieto(); assert v.cuentas[0].propias[0][1] == "Excursión & más", v.cuentas[0].propias
clave, nombre = v.cuentas[0].propias[0]; v.crear_regla([pau[1]], v.cuentas[0], "pau@correo.example", clave, nombre); quieto(); quieto()
espera(lambda: v.modelo.filas, "tras regla"); assert not [c for c in v.modelo.filas if c.ultimo.de == "Pau Riera"]
v.b_carpetas[clave].click(); espera(lambda: len(v.modelo.filas) == len(pau), "carpeta propia"); print("carpetas y reglas bien", len(pau))
# etiquetas: crear con color, archivar conservándola, ver, cambiar de nombre, quitar y eliminar
def dialogo(nombre, color):
    def ex(d): d.nombre.setText(nombre); d.b_colores[color].click(); return A.QDialog.Accepted
    A.EditarEtiqueta.exec = ex
def servidor(c, carpeta, uid): c._abrir(carpeta); return c.con.uid("FETCH", uid, "(FLAGS)")[1][0].decode()
c0 = v.cuentas[0]; v.b_carpetas["recibidos"].click(); assert not v.b_carpetas[clave].isChecked(), "dos carpetas marcadas"; espera(lambda: len(v.modelo.filas) > 5, "recibidos")
f = v.modelo.filas[3]; v.modelo.marcadas = {f}; v.botones(); assert v.b_etiq.isVisible(); dialogo("Año & Viaje", "#d93025"); v.etiqueta_nueva([f]); quieto(); quieto()
assert "#Año & Viaje" in v.b_carpetas and f.etiquetas == ["Año & Viaje"] and v.color_etiqueta("Año & Viaje") == "#d93025"; assert "et_=41=c3=b1o" in servidor(c0, "recibidos", f.ultimo.uid).lower()
f2 = v.modelo.filas[4]; v.etiquetar([f, f2], "Casa", True); quieto(); quieto(); 
def en_menu():
    m = app.activePopupWidget(); a = next(a for a in m.actions() if a.text() == "Casa"); assert a.isChecked()
    for si in (False, True): QTest.mouseClick(m, Qt.LeftButton, Qt.NoModifier, m.actionGeometry(a).center()); visto.append(m.isVisible() and a.isChecked() == si and ("Casa" in f.etiquetas) == si)
    m.close()
visto = []; v.modelo.marcadas = {f}; v.botones(); QTimer.singleShot(200, en_menu); v.menu_etiquetas(); assert visto == [True, True], visto; quieto()
v.modelo.marcadas = set(); n = len(v.modelo.filas); v.mover([f], "archivo"); quieto(); v.cargar(); espera(lambda: len(v.modelo.filas) == n - 1, "archivada")
v.b_carpetas["#Casa"].click(); espera(lambda: len(v.modelo.filas) == 2, "ver etiqueta"); assert {m.carpeta for c in v.modelo.filas for m in c.visibles} == {"archivo", "recibidos"} and v.b_editar.isVisible() and v.b_carpetas["#Casa"].isChecked()
x = next(c for c in v.modelo.filas if c.ultimo.carpeta == "recibidos"); v.mover([x], "archivo"); quieto(); quieto(); espera(lambda: len(v.modelo.filas) == 2 and all(c.ultimo.carpeta == "archivo" for c in v.modelo.filas), "archivar desde la etiqueta")
clic(0, None); espera(lambda: v.pila.currentWidget() is v.area, "abrir"); assert "Casa" in [b.text() for b in v.zona_chips.findChildren(QPushButton)]; v.volver()
dialogo("Hogar", "#188038"); v.editar_etiqueta("Casa"); quieto(); espera(lambda: v.carpeta == "#Hogar" and len(v.modelo.filas) == 2 and "#Casa" not in v.b_carpetas and "#Hogar" in v.b_carpetas, "cambiar nombre"); assert all("Hogar" in c.etiquetas and "Casa" not in c.etiquetas for c in v.modelo.filas)
v.etiquetar([v.modelo.filas[0]], "Hogar", False); quieto(); assert len(v.modelo.filas) == 1; v.borrar_etiqueta("Hogar"); quieto(); espera(lambda: v.carpeta == "recibidos" and len(v.modelo.filas) > 5 and "#Hogar" not in v.b_carpetas, "eliminar"); assert v.b_carpetas["recibidos"].isChecked()
v.b_carpetas["archivo"].click(); espera(lambda: v.modelo.filas, "archivados"); assert len([c for c in v.modelo.filas if c.ultimo.asunto in (f.ultimo.asunto, f2.ultimo.asunto)]) == 2, "eliminar una etiqueta no borra mensajes"
v.colores = {}; M.guardar_ajustes({"firmas": {}, "reglas": M.leer_ajustes()["reglas"]}); v.cargar(); espera(lambda: "#Año & Viaje" in v.b_carpetas, "etiqueta de otro equipo"); dialogo("ñ" * 20, "#188038"); assert v.pedir_etiqueta() is None; print("etiquetas bien")
# filtros
v.b_carpetas["recibidos"].click(); espera(lambda: len(v.modelo.filas) > 5, "recibidos")
v.b_filtros["sin_leer"].click(); espera(lambda: v.modelo.filas and all(not c.leida for c in v.modelo.filas), "sin leer")
v.elegir_cuenta(v.cuentas[1]); v.b_filtros["adjuntos"].click(); espera(lambda: v.modelo.filas and all(any(m.adjuntos for m in c.visibles) for c in v.modelo.filas), "adjuntos"); print("filtros bien")
# PDF y original
c = v.modelo.filas[0]; m = c.ultimo; v.imprimir(m, m.cuenta.leer(m), pdf=True, ruta="/tmp/correo-prueba/x.pdf"); assert open("/tmp/correo-prueba/x.pdf", "rb").read(4) == b"%PDF"; assert b"Subject" in m.cuenta.leer(m, original=True); print("pdf bien")
# spam y vaciar
v.elegir_cuenta(v.cuentas[0]); v.b_filtros[""].click(); espera(lambda: len(v.modelo.filas) > 5, "todo"); v.modelo.marcadas = {v.modelo.filas[3]}; v.spam(); v.b_carpetas["spam"].click(); espera(lambda: len(v.modelo.filas) == 1, "spam"); v.vaciar(); quieto(); quieto(); assert v.cuentas[0].listar("spam")[1] == 0; print("spam bien")
# atajos de formato: solo con el cursor en el texto
v.redactar(cuenta=v.cuentas[0], para="", asunto=""); v.activateWindow(); P = v.panel; P.texto.setFocus(); espera(lambda: P.texto.hasFocus(), "foco en el texto")
QTest.keyClick(P.texto, Qt.Key_B, Qt.ControlModifier); QTest.keyClicks(P.texto, "gordo"); espera(lambda: "<b>gordo</b>" in (P.con_formato() or ""), f"Ctrl+B {P.con_formato()}")
P.asunto.setFocus(); espera(lambda: P.asunto.hasFocus(), "foco en el asunto"); QTest.keyClick(P.asunto, Qt.Key_I, Qt.ControlModifier); espera(lambda: True, "")
assert not P.texto.fontItalic(), "Ctrl+I en el asunto no debe tocar el texto"; P.descartar(); print("atajos de formato bien")
# claro/oscuro en vivo, con un mensaje abierto
import json, oliba_common as T
v.b_carpetas["recibidos"].click(); espera(lambda: len(v.modelo.filas) > 5, "recibidos"); clic(1, None); espera(lambda: v.pila.currentWidget() is v.area, "abrir")
def fondo(): return v.grab().toImage().pixelColor(5, 300).name()
os.makedirs(os.path.dirname(T.THEME_JSON), exist_ok=True)
for modo, color in (("dark", "#222633"), ("light", "#f0f3f8"), ("dark", "#222633")):
    json.dump({"mode": modo, "accent": "#e8710a"}, open(T.THEME_JSON, "w")); espera(lambda: fondo() == color, f"modo {modo} {fondo()}")
assert "#e8710a" in v.styleSheet(); v.volver(); print("claro, oscuro y acento en vivo bien")
# mailto
v.mailto("mailto:x@y.example?subject=Hola%20t%C3%BA&body=Uno%0ADos"); assert (P.para.text(), P.asunto.text()) == ("x@y.example", "Hola tú") and "Uno\nDos" in P.texto.toPlainText(); P.descartar(); print("mailto bien")
v.volver(); quieto(); print(f"RAM al abrir un mensaje {ram} MB, al final {pss()} MB")
v.close(); print("TODO BIEN")
