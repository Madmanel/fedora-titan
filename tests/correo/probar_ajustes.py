"""Ajustes, plantillas, reglas, adjuntos arrastrados, Cco y menús, con la ventana de verdad."""
import email, email.policy, importlib.machinery, importlib.util, os, subprocess, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../desktop/bin"))
L = importlib.machinery.SourceFileLoader("a", os.path.join(sys.path[0], "oliba-mail")); s = importlib.util.spec_from_loader("a", L); A = importlib.util.module_from_spec(s); L.exec_module(A)
from PySide6.QtWidgets import *; from PySide6.QtCore import *; from PySide6.QtGui import *; from PySide6.QtTest import QTest
import oliba_mail_motor as M, oliba_mail_ajustes as J, oliba_cuentas as tc
if os.path.exists(M.AJUSTES): os.unlink(M.AJUSTES)
app = QApplication([]); A.init_app(app, "oliba-mail", "oliba-mail"); v = A.Ventana(); v.show()
def espera(c, q, t=10):
    f = time.time() + t
    while time.time() < f and not c(): app.processEvents(); time.sleep(.01)
    assert c(), q
    for _ in range(20): app.processEvents(); time.sleep(.01)
def quieto(): f = v.tareas.ex.submit(lambda: 0); espera(f.done, "cola", 20)
def recibidos(): v.ir("recibidos"); espera(lambda: v.pila.currentWidget() is v.lista and len(v.modelo.filas) > 3, "recibidos")
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes); P = v.panel; ENV = "/tmp/correo-prueba/enviado.eml"
espera(lambda: v.modelo.filas, "lista"); a, b = v.cuentas
# páginas
d = J.Ajustes(v); d.show()
for k, *_ in d.PAGINAS: d.b[k].click(); espera(lambda: True, ""); assert d.pila.currentWidget() is d.zonas[k]
from oliba_cuentas_ui import DialogoAlta; x = DialogoAlta(J.colores_cuentas(v.col()), v); assert all(q.findData("ninguna") < 0 and q.count() == 2 for q in (x.i_imap_seg, x.i_smtp_seg)); x.deleteLater()
def pulsa(texto, n=0): [x for x in d.pila.currentWidget().findChildren(QPushButton) if x.text() == texto][n].click()
d.ir("general"); si = [w for w in d.pila.currentWidget().findChildren(J.Interruptor)]; assert len(si) == 8
alto = v.lista.visualRect(v.modelo.index(2)).height(); si[2].click(); espera(lambda: v.lista.visualRect(v.modelo.index(2)).height() < alto, "compacta"); assert M.leer_ajustes()["general"]["compacta"]
n = len(v.modelo.filas); si[1].click(); espera(lambda: all(len(c.mensajes) == 1 for c in v.modelo.filas) and len(v.modelo.filas) > n, "sin conversaciones"); si[1].click(); espera(lambda: len(v.modelo.filas) == n, "conversaciones")
# cuenta: nombre, firma y color
d.ir("cuentas"); z = d.pila.currentWidget(); nombre, firma = z.findChildren(QLineEdit)[0], z.findChildren(QTextEdit)[0]
nombre.setFocus(); nombre.selectAll(); QTest.keyClicks(nombre, "Marta la del taller"); firma.setPlainText("Saludos"); [x for x in z.findChildren(QToolButton) if x.toolTip() == "Morado"][0].click(); d.ir("general")
aj = M.leer_ajustes(); assert aj["cuentas"][a.correo] == {"nombre": "Marta la del taller", "color": "#a142f4"} and aj["firmas"][a.correo] == "Saludos", aj; assert v.color_de(a) == "#a142f4"
assert str(a.componer("x@y.example", "", "hola")["From"]).startswith("Marta la del taller"); print("páginas, cuentas y firma bien")
# plantilla
def rellena(cls, fn): cls.exec = lambda s: (fn(s), QDialog.Accepted if s.b_guardar.isEnabled() else QDialog.Rejected)[1]
d.ir("plantillas"); rellena(J.EditarPlantilla, lambda s: (s.nombre.setText("Gracias"), s.texto.setPlainText("Muchas gracias, ñ."))); pulsa("Plantilla nueva…"); assert M.leer_ajustes()["plantillas"] == [{"nombre": "Gracias", "texto": "Muchas gracias, ñ."}]
# reglas: etiquetar por asunto (con ñ y sin repetir) y marcar como leído
v.guardar_colores({"Año": "#188038"}); d.ir("reglas")
def nueva(campo, valor, accion, destino=None):
    def f(s):
        s.que.setCurrentIndex(s.que.findData(campo)); s.valor.setText(valor); s.accion.setCurrentIndex(s.accion.findData(accion))
        if destino: s.destino.setCurrentIndex(s.destino.findData(destino)); assert s.destino.currentIndex() >= 0, destino
    rellena(J.EditarRegla, f); d.ir("reglas"); pulsa("Regla nueva…"); quieto(); quieto()
import imaplib
def llega(asunto):
    c = imaplib.IMAP4("127.0.0.1", 1143); c.login("marta@ejemplo.es", "prueba1"); c.append("INBOX", "", None, f"From: Ana <ana@ñu.example>\r\nTo: marta@ejemplo.es\r\nSubject: {asunto}\r\n\r\nhola".encode()); c.logout()
llega("Reseña uno"); nueva("asunto", "reseña", "etiquetar", "Año"); nueva("asunto", "Reseña", "leido"); d.close(); v.cargar(); quieto(); recibidos()
def fila(t): return next(c for c in v.modelo.filas if c.ultimo.asunto == t)
f = fila("Reseña uno"); assert f.etiquetas == ["Año"] and f.leida, (f.etiquetas, f.leida); v.etiquetar([f], "Año", False); v.poner_leidas([f], False); quieto(); llega("Reseña dos"); v.cargar(); quieto(); recibidos()
f = fila("Reseña uno"); g = fila("Reseña dos"); assert (f.etiquetas, f.leida, g.etiquetas, g.leida) == ([], False, ["Año"], True), "una regla no debe deshacer lo cambiado a mano"; print("reglas bien")
v.bloquear([f]); quieto(); quieto(); llega("Reseña tres"); recibidos(); assert not [c for c in v.modelo.filas if "Reseña" in c.ultimo.asunto]; v.ir("spam"); espera(lambda: len(v.modelo.filas) == 3, "bloquear"); print("bloquear bien")
v.cambiar_etiqueta("Año", "Curso", "#188038"); quieto(); espera(lambda: any(r["destino"] == "Curso" for r in M.leer_ajustes()["reglas"]), "regla con la etiqueta renombrada")
# Cco, adjuntos arrastrados y pegados, plantilla, Ctrl+Intro
recibidos(); os.path.exists(ENV) and os.unlink(ENV); v.redactar(cuenta=a, para="uno@x.example"); assert P.cco.isHidden(); P.b_copias.click(); assert not P.cco.isHidden(); P.cco.setText("oculto@x.example"); P.asunto.setText("Con todo")
arch = "/tmp/correo-prueba/foto uno.txt"; open(arch, "w").write("x"); md = QMimeData(); md.setUrls([QUrl.fromLocalFile(arch), QUrl.fromLocalFile("/tmp")]); P.texto.insertFromMimeData(md); assert P.adjuntos == [arch] and "carpetas" in P.estado.text()
ev = QDropEvent(QPointF(5, 5), Qt.CopyAction, md, Qt.LeftButton, Qt.NoModifier); P.dropEvent(ev); assert len(P.adjuntos) == 2
im = QMimeData(); q = QImage(8, 8, QImage.Format_RGB32); q.fill(Qt.red); im.setImageData(q); P.texto.insertFromMimeData(im); assert P.adjuntos[2][1][:4] == b"\x89PNG"
P.poner_adjuntos([("grande.bin", b"x" * (26 << 20))]); assert "máximo" in P.estado.text(); P.poner_adjuntos([arch]); assert P.estado.isHidden()
def menu(accion):
    def f(): m = app.activePopupWidget(); x = next(x for x in m.actions() if x.text() == accion); x.trigger(); m.close()
    QTimer.singleShot(150, f)
menu("Gracias"); P.menu_plantillas(); assert "Muchas gracias, ñ." in P.texto.toPlainText()
P.b_enviar.setFocus(); v.activateWindow(); P.texto.setFocus(); espera(lambda: P.texto.hasFocus(), "foco"); QTest.keyClick(P.texto, Qt.Key_Return, Qt.ControlModifier); espera(lambda: P.isHidden() and v.espera, "Ctrl+Intro"); v.sale(); quieto()
crudo = open(ENV, "rb").read(); e = email.message_from_bytes(crudo, policy=email.policy.default); assert "oculto@" not in str(e["Bcc"]) and b"oculto" not in crudo, "la copia oculta se ve"; assert "oculto@x.example" in open("/tmp/correo-prueba/destinos").read(); print("Cco, adjuntos y plantillas bien")
# sin espera para deshacer
v.poner_ajuste("general", "deshacer", 0); os.unlink(ENV); v.redactar(cuenta=a, para="u@x.example"); P.asunto.setText("Ya"); P.enviar(); assert not v.espera; quieto(); assert os.path.exists(ENV)
# abrir el siguiente al eliminar, y menú de la lista
v.poner_ajuste("general", "tras_mover", "siguiente"); recibidos(); c0, c1 = v.modelo.filas[:2]; v.abrir(c0); espera(lambda: v.pila.currentWidget() is v.area, "abrir"); v.mover([c0], "papelera"); espera(lambda: v.conv is c1 and v.pila.currentWidget() is v.area, "siguiente"); v.volver(); quieto()
r = v.lista.visualRect(v.modelo.index(1)).center(); c = v.modelo.filas[1]; menu("Eliminar"); v.menu_fila(r); assert c not in v.modelo.filas and not v.modelo.marcadas; quieto(); menu("Etiquetas…")
QTimer.singleShot(400, lambda: app.activePopupWidget().close()); v.menu_fila(r); assert not v.modelo.marcadas; print("siguiente y menú de la lista bien")
# adjuntos recibidos: abrir una copia, guardar sin pisar, y los programas no se abren
abiertos = []; A.QDesktopServices.openUrl = staticmethod(lambda u: abiertos.append(u.toLocalFile())); v.abrir_adjunto("../../nota.pdf", b"hola"); assert abiertos[0].startswith(A.ABIERTOS) and open(abiertos[0]).read() == "hola" and not os.stat(abiertos[0]).st_mode & 0o222
sal = "/tmp/correo-prueba/sal"; os.makedirs(sal); v.guardar_todos([("a.txt", b"1"), ("a.txt", b"2"), ("/etc/x", b"3")], sal); assert sorted(os.listdir(sal)) == ["-etc-x", "a (2).txt", "a.txt"], os.listdir(sal)
guardado = []; v.guardar = lambda n, x: guardado.append(n); v.menu_adjunto(P.b_enviar, "malo.desktop", b""); assert guardado == ["malo.desktop"]; print("adjuntos recibidos bien")
# apagar y quitar cuentas: bienvenida
J.Ajustes.quitar(d2 := J.Ajustes(v, "cuentas"), tc.listar()[1]); quieto(); espera(lambda: len(v.cuentas) == 1, "una cuenta"); d2.encender(tc.listar()[0], False); quieto(); espera(lambda: v.pila.currentWidget() is v.bienvenida and not v.b_redactar.isEnabled(), "bienvenida")
d2.encender(tc.listar()[0], True); espera(lambda: v.modelo.filas and v.pila.currentWidget() is v.lista, "vuelve la cuenta"); print("bienvenida bien")
print("TODO BIEN")
