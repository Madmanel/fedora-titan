"""Capturas de la app real contra el servidor local, con el marco de ventana dibujado alrededor."""
import json, os, subprocess, sys, time, importlib.util, importlib.machinery
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../desktop/bin"))
modo, sal = sys.argv[1], sys.argv[2]
d = os.path.expanduser("~/.config/qt-shell"); os.makedirs(d, exist_ok=True); json.dump({"mode": modo}, open(d + "/theme.json", "w"))
L = importlib.machinery.SourceFileLoader("correo_app", os.path.join(sys.path[0], "titan-mail")); s = importlib.util.spec_from_loader("correo_app", L); A = importlib.util.module_from_spec(s); L.exec_module(A)
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import *; from PySide6.QtCore import *
app = QApplication([]); A.init_app(app, "titan-mail", "titan-mail"); f = QFont("Inter", 10); app.setFont(f)
v = A.Ventana(); v.show()
def espera(c, t=15):
    f = time.time() + t
    while time.time() < f and not c(): app.processEvents(); time.sleep(.01)
    assert c(), "no llegó"; [app.processEvents() or time.sleep(.01) for _ in range(40)]
def foto(n):
    """La barra de título es la que dibuja el escritorio: gris oscura en los dos modos, título a la izquierda."""
    pm = v.grab(); e = pm.devicePixelRatio(); W, H, b, m, g = v.width(), v.height(), 28, 32, 5
    im = QImage(int((W + 2 * (m + g)) * e), int((H + b + g + 2 * m) * e), QImage.Format_ARGB32); im.setDevicePixelRatio(e)
    osc = modo == "dark"; im.fill(QColor("#1b2230" if osc else "#b9cbe2")); p = QPainter(im); p.setRenderHint(QPainter.Antialiasing)
    r = QPainterPath(); r.addRoundedRect(QRectF(m, m, W + 2 * g, H + b + g), 12, 12); p.setClipPath(r)
    p.fillRect(QRect(m, m, W + 2 * g, H + b + g), QColor(0x22, 0x22, 0x22, 0xaa)); p.drawPixmap(m + g, m + b, pm)
    p.setPen(QColor("#ffffff")); p.setFont(QFont("Inter", 9)); p.drawText(QRect(m + 12, m, W, b), Qt.AlignVCenter, v.windowTitle())
    for i, t in enumerate("✕ ▢ –".split()):
        x = m + W - 10 - 25 * i; p.setPen(Qt.NoPen); p.setBrush(QColor("#8b8f96")); p.drawEllipse(QPointF(x, m + 14), 9, 9)
        p.setPen(QColor("#ffffff")); p.drawText(QRectF(x - 9, m + 4, 18, 19), Qt.AlignCenter, t)
    p.end(); im.save(f"{sal}/{n}-{'oscuro' if osc else 'claro'}.png")
espera(lambda: v.modelo.filas)
import titan_mail_motor as M
ETIQ = {"Casa": "#188038", "Facturas": "#d93025", "Familia": "#a142f4", "Trabajo": "#e8710a"}; v.guardar_colores(ETIQ)
for quien, nombres in (("Lucía Ferrer", ["Familia"]), ("Andrés Pol", ["Trabajo"]), ("Nadia Vidal", ["Trabajo"]), ("Compañía del Agua", ["Casa", "Facturas"]), ("Comunidad de vecinos", ["Casa"]), ("Clínica Dental Sol", ["Familia"])):
    f = [c for c in v.modelo.filas if c.ultimo.de == quien][:1]; [v.etiquetar(f, n, True) for n in nombres]
v.tareas.ex.submit(lambda: 0).result(); espera(lambda: "#Casa" in v.b_carpetas)
espera(lambda: v.modelo.filas and v.b_carpetas["recibidos"].cuantos.text())
foto("1-recibidos")
v.panel.hide()
c = next(c for c in v.modelo.filas if len(c.mensajes) == 3); v.abrir(c); espera(lambda: v.pila.currentWidget() is v.area); foto("2-conversacion")
h = next(c for c in v.modelo.filas if "huerto" in c.ultimo.asunto); v.abrir(h); espera(lambda: v.pila.currentWidget() is v.area and v.conv is h); foto("4-boletin")
v.volver(); P = v.panel; v.redactar(cuenta=v.cuentas[0], para="Lucía Ferrer <lucia@correo.example>", asunto="Postre del día 30", formato="<div>Hola, Lucía:</div><div><br></div><div>Al final llevamos <b>tarta de manzana</b>. Falta comprar:</div><ul><li>Velas</li><li>Helado</li></ul><div>¡Nos vemos el miércoles!</div>", adjuntos=[("receta.pdf", b"x" * 91000)]); espera(lambda: True); foto("3-redactar")
P.hide(); v.ir("#Trabajo"); espera(lambda: len(v.modelo.filas) == 2); foto("6-etiqueta"); v.ir("recibidos"); espera(lambda: len(v.modelo.filas) > 9)
def suelta(n, w): w.grab().save(f"{sal}/{n}-{'oscuro' if modo == 'dark' else 'claro'}.png")
v.modelo.marcadas = {v.modelo.filas[3]}; v.botones(); QTimer.singleShot(400, lambda: (suelta("7-menu", app.activePopupWidget()), app.activePopupWidget().close())); v.menu_etiquetas(); v.modelo.marcadas = set()
d = A.EditarEtiqueta(v, "Facturas", "#d93025"); d.show(); espera(lambda: True); suelta("8-editar", d); d.close(); import titan_mail_ajustes as J
from titan_cuentas_ui import DialogoAlta
v.poner_ajuste("firmas", v.cuentas[0].correo, "Marta Soler\nTaller de muebles")
a = M.leer_ajustes(); a["plantillas"] = [{"nombre": "Presupuesto enviado", "texto": "Te mando el presupuesto que hablamos. Si te encaja, empezamos."}, {"nombre": "Gracias", "texto": "Muchas gracias por el pedido. Te aviso cuando salga."}]
a["reglas"] = [dict(cuenta=v.cuentas[0].correo, campo="asunto", valor="factura", accion="etiquetar", destino="Facturas", nombre="Facturas"), dict(cuenta=v.cuentas[1].correo, campo="de", valor="ofertas@tienda.example", accion="mover", destino="spam", nombre="Spam")]
M.guardar_ajustes(a); v.recargar_ajustes(); d = J.Ajustes(v); d.show()
for k, *_ in d.PAGINAS: d.ir(k); espera(lambda: True); suelta(f"5-ajustes-{k}", d)
e = J.EditarRegla(d, v); e.valor.setText("factura"); e.show(); espera(lambda: True); suelta("5-regla", e); e.close(); d.close()
d = DialogoAlta(J.colores_cuentas(v.col()), v); d.setObjectName("alta"); d.setStyleSheet("QDialog {}"); d.show(); espera(lambda: True); suelta("9-cuenta", d); d._abrir_imap(None); espera(lambda: True); suelta("9-cuenta-imap", d); d.close()
[m.cuenta.marcar(m, "\\Seen", False) for x in (c, h) for m in x.visibles[-1:]]
v.pedir_permiso(v.cuentas[0]); espera(lambda: True); foto("0-permiso")
v.con_cuentas([], None); espera(lambda: True); foto("0-bienvenida")
