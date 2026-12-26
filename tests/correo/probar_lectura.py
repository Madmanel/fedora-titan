"""Correos con diseño, imágenes, citas, bajas, deshacer y rapidez, contra el servidor local."""
import datetime as D, http.server, imaplib, os, socket, sys, threading, time, importlib.util, importlib.machinery
AQUI = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.join(AQUI, "../../desktop/bin"), AQUI]
from email.message import EmailMessage; from email.utils import format_datetime
import correos as C, oliba_mail_html as H, oliba_mail_motor as M
SAL = os.environ.get("CAPTURAS")
pedidas = []
class Imagenes(http.server.BaseHTTPRequestHandler):
    def do_GET(s):
        pedidas.append((s.path, dict(s.headers))); d = C.IMGS.get(s.path); s.send_response(200 if d else 404); s.end_headers(); s.wfile.write(d or b"")
    def log_message(s, *a): pass
threading.Thread(target=http.server.ThreadingHTTPServer(("127.0.0.1", 8098), Imagenes).serve_forever, daemon=True).start()

# --- nada de este equipo ni de la red local ---
for u in ("http://127.0.0.1:8098/logo.png", "http://localhost:8098/logo.png", "http://192.168.1.1/", "http://[::1]/", "file:///etc/passwd", "http://169.254.169.254/"):
    assert H.bajar(u) is None, u
assert not pedidas; H._de_fuera = lambda u: True
malo = H.Adaptado("<script>x()</script><iframe src='http://a'></iframe><a href='javascript:x()'>uno</a><div onclick='x()'>dos<form action='http://a'><input value=q></form><img src='file:///etc/passwd'>", 600)
assert not any(x in malo.html.lower() for x in ("script", "iframe", "onclick", "form", "input", "file:")), malo.html
H.Adaptado("<div>" * 5000 + "x" + "<table><tr><td>" * 3000, 600); H.Adaptado("<<<>&<!-<a href=\"", 600)
t = time.time(); H.Adaptado(C.tienda * 12, 700); print(f"correo de {len(C.tienda) * 12 // 1024} KB adaptado en {time.time() - t:.2f} s")

con = imaplib.IMAP4("127.0.0.1", 1143); con.login("marta@ejemplo.es", "prueba1"); ahora = D.datetime.now().astimezone()
def pon(de, asunto, cuerpo, min, html=None, ref=None, cid=None, baja=None, adj=None):
    e = EmailMessage(); e["From"], e["To"], e["Subject"] = de, "Marta Soler <marta@ejemplo.es>", asunto; f = ahora - D.timedelta(minutes=min); e["Date"] = format_datetime(f); e["Message-ID"] = f"<l{min}@x>"
    if baja: e["List-Unsubscribe"] = baja
    e.set_content(cuerpo)
    if html: e.add_alternative(html, subtype="html")
    if cid: e.get_payload()[1].add_related(cid, "image", "png", cid="<ii_abc123>", filename="mesa.png")
    if adj: e.add_attachment(adj)
    assert con.append("INBOX", None, imaplib.Time2Internaldate(f), e.as_bytes())[0] == "OK"
for i in range(120): pon(f"Persona {i % 9} <p{i % 9}@x.example>", f"Mensaje {i}", "Texto\n" * 20, 5000 + i, C.tienda)
pon("Muebles Olmo <pedidos@olmo.example>", "Tu pedido va de camino", "Tu pedido va de camino", 1, C.tienda, baja="<mailto:baja@olmo.example>, <https://olmo.example/baja>")
pon("Nadia Vidal <nadia@clientes.example>", "Foto de la mesa", "Mira", 2, C.foto, cid=C.CID)
otro = EmailMessage(); otro["Subject"] = "Dentro"; otro.set_content("hola")
pon("Teo Blanco <teo@correo.example>", "Con cita", "Vale, nos vemos allí.\n\nEl lun, 21 dic 2026 a las 10:12, Marta Soler\n<marta@ejemplo.es> escribió:\n\n> ¿A qué hora?\n> Marta", 3, adj=otro)
pon("Boletín <hola@boletin.example>", "Tres ideas para el invierno", "Tres ideas", 4, C.columnas)
pon("Cuentas <no-responder@cuenta.example>", "Nuevo inicio de sesión", "Nuevo inicio", 5, C.aviso)

L = importlib.machinery.SourceFileLoader("a", os.path.join(sys.path[0], "oliba-mail")); s = importlib.util.spec_from_loader("a", L); A = importlib.util.module_from_spec(s); L.exec_module(A)
from PySide6.QtWidgets import QApplication, QPushButton, QMessageBox; from PySide6.QtCore import QUrl
os.makedirs(os.path.expanduser("~/.config/qt-shell"), exist_ok=True)
app = QApplication([]); A.init_app(app, "oliba-mail", "oliba-mail"); v = A.Ventana(); v.show()
def espera(c, q, t=15):
    f = time.time() + t
    while time.time() < f and not c(): app.processEvents(); time.sleep(.005)
    assert c(), q
def quieto():
    f = v.tareas.ex.submit(lambda: 0); espera(f.done, "cola"); [app.processEvents() or time.sleep(.005) for _ in range(30)]
def fila(t): return next(c for c in v.modelo.filas if t in c.ultimo.asunto)
def abre(t): v.abrir(fila(t)); espera(lambda: v.pila.currentWidget() is v.area, "abrir " + t); quieto(); return v.area.findChildren(A.Visor)[-1]
def boton(t): return next((b for b in v.area.findChildren(QPushButton) if b.text().strip() == t and not b.isHidden()), None)
def foto(n):
    if SAL: v.grab().save(f"{SAL}/{n}.png")
espera(lambda: v.modelo.filas and any("pedido" in c.ultimo.asunto for c in v.modelo.filas), "lista"); quieto(); v.elegir_cuenta(v.cuentas[0]); quieto()

w = abre("Tu pedido va"); assert boton("Mostrar imágenes") and boton("Darse de baja") and not pedidas; assert "Tu pedido sale hoy" not in w.toPlainText() and len(w.dibujos.a.botones) == 1; foto("tienda-sin")
boton("Mostrar imágenes").click(); espera(lambda: len(w.dibujos.a.imagenes) == 3, "imágenes"); assert {p for p, _ in pedidas} == {"/logo.png", "/portada.png", "/silla.png"}, "no debe pedir el píxel espía"
assert not any(k.lower() in ("cookie", "referer") for _, h in pedidas for k in h) and w.document().size().width() <= w.width() + 2; quieto(); foto("tienda"); v.volver()
w = abre("Foto de la mesa"); assert len(w.dibujos.a.imagenes) == 1 and "Mándame una foto" not in w.toPlainText() and not v.abierto[1][-1].adjuntos; boton("···").click(); assert "Mándame una foto" in w.toPlainText(); quieto(); foto("foto"); v.volver()
w = abre("Con cita"); assert w.toPlainText().strip() == "Vale, nos vemos allí." and v.abierto[1][-1].adjuntos[0][1].startswith(b"Subject: Dentro"); boton("···").click(); assert "¿A qué hora?" in w.toPlainText(); v.volver()
w = abre("Tres ideas"); boton("Mostrar siempre").click(); espera(lambda: len(w.dibujos.a.imagenes) == 2, "siempre"); v.volver(); w = abre("Tres ideas"); espera(lambda: len(w.dibujos.a.imagenes) == 2 and not boton("Mostrar imágenes"), "recordado"); quieto(); foto("columnas")
v.imprimir(*[v.conv.ultimo, v.abierto[1][-1]], pdf=True, ruta="/tmp/correo-prueba/x.pdf"); assert os.path.getsize("/tmp/correo-prueba/x.pdf") > 3000; v.resize(760, 700); quieto(); espera(lambda: v.justo, "cabecera compacta"); quieto(); w = v.area.findChildren(A.Visor)[-1]; assert w.document().size().width() <= w.width() + 2; v.resize(1180, 760); v.volver(); w = abre("Nuevo inicio"); foto("aviso"); v.volver(); print("correos con diseño, imágenes, citas y PDF bien")

# deshacer
n = len(v.modelo.filas); c = fila("Con cita"); v.mover([c], "archivo"); quieto(); assert "Deshacer" in v.l_aviso.text() and len(v.modelo.filas) == n - 1; v.deshacer_mover(); quieto(); quieto(); assert fila("Con cita") and len(v.modelo.filas) == n
v.modelo.marcadas = {fila("Con cita"), fila("Tres ideas")}; v.mover(v.elegidas(), "papelera"); quieto(); v.deshacer_mover(); quieto(); quieto(); assert fila("Tres ideas") and fila("Con cita"); print("deshacer bien")

# rapidez, con 40 ms de ida y vuelta entre el programa y el servidor
subidas = [0, 0]
def puente(a, b, k):
    while d := a.recv(65536): subidas[k] += len(d); time.sleep(.02); b.sendall(d)
    b.close()
def atiende(srv):
    while True:
        a, _ = srv.accept(); b = socket.create_connection(("127.0.0.1", 1143)); [threading.Thread(target=puente, args=x, daemon=True).start() for x in ((a, b, 0), (b, a, 1))]
srv = socket.create_server(("127.0.0.1", 1199)); threading.Thread(target=atiende, args=(srv,), daemon=True).start()
q = next(c for c in M.cuentas() if c.correo == "marta@ejemplo.es"); q.m["ImapHost"] = "127.0.0.1:1199"; q.vistos = {}; q.conectar()
def mide(f): subidas[1] = 0; t = time.time(); r = f(); return time.time() - t, subidas[1] // 1024, r
s1, k1, (ms, _) = mide(lambda: q.listar("recibidos")); s2, k2, (ms2, _) = mide(lambda: q.listar("recibidos")); assert [m.uid for m in ms] == [m.uid for m in ms2] and k2 * 10 < k1
q.leer(ms[0]); s3 = mide(lambda: q.leer(ms[0]))[0]; assert s3 < .01
print(f"bandeja: la primera vez {s1:.2f} s y {k1} KB; después {s2:.2f} s y {k2} KB")
q2 = M.Cuenta(q.path, {}, q.m, False); assert len(q2.vistos["recibidos"][1]) == 50 and os.stat(q2._ruta_cache()).st_mode & 0o077 == 0
v.close(); v = A.Ventana(); v.show(); v.tareas.ex.submit(time.sleep, .0); t = time.time(); espera(lambda: v.modelo.filas, "caché"); print(f"al abrir, lista en {time.time() - t:.2f} s"); quieto()
v.b_carpetas["enviados"].click(); quieto(); v.b_carpetas["recibidos"].click(); assert v.modelo.filas, "al volver, la lista sale al momento"; quieto()
v.b_carpetas["enviados"].click(); v.b_carpetas["recibidos"].click(); v.abrir(v.modelo.filas[0]); quieto(); assert v.pila.currentWidget() is v.area, "la lista que llega tarde no debe cerrar el mensaje"; v.volver(); print("lista al momento bien"); v.close(); print("TODO BIEN")
