"""El corrector en la ventana de redactar, en claro y en oscuro; con una carpeta, guarda capturas."""
import json, os, sys, time, importlib.util, importlib.machinery
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../desktop/bin"))
d = os.path.expanduser("~/.config/qt-shell"); os.makedirs(d, exist_ok=True)
def modo(m): json.dump({"mode": m, "accent": "#007aff"}, open(d + "/theme.json", "w"))
modo("light")
L = importlib.machinery.SourceFileLoader("a", os.path.join(sys.path[0], "oliba-mail")); s = importlib.util.spec_from_loader("a", L); A = importlib.util.module_from_spec(s); L.exec_module(A)
from PySide6.QtWidgets import QApplication; from PySide6.QtGui import *; from PySide6.QtCore import *
app = QApplication([]); A.init_app(app, "oliba-mail", "oliba-mail"); v = A.Ventana(); v.show()
def pasa(t):
    f = time.time() + t
    while time.time() < f: app.processEvents(); time.sleep(.01)
def espera(c, q, t=15):
    f = time.time() + t
    while time.time() < f and not c(): pasa(.05)
    assert c(), q
def marcadas(e):
    b, r = e.document().begin(), []
    while b.isValid(): r += [b.text()[f.start:f.start + f.length] for f in b.layout().formats() if f.format.underlineStyle() == QTextCharFormat.SpellCheckUnderline]; b = b.next()
    return r
espera(lambda: v.modelo.filas and len(v.cuentas) == 2, "cuentas"); T = v.panel.texto
TEXTO = "Hola, Lucía:\n\nTe confirmo la reunion del miércoles. Llevaré el presupuesto y las fotos.\n\nEns veiem demà a la tarda, perque al matí no puc.\n\nI will recieve the samples on Friday."
v.redactar(cuenta=v.cuentas[0], para="Lucía Ferrer <lucia@correo.example>", asunto="Reunión"); T.setPlainText(TEXTO); pasa(1.2)
assert marcadas(T) == ["reunion", "perque", "recieve"], marcadas(T)
assert v.panel.con_formato() is None   # el subrayado no se envía
v.poner_ajuste("general", "corrector", False); assert marcadas(T) == []
v.poner_ajuste("general", "corrector", True); assert len(marcadas(T)) == 3
for m in ("light", "dark"):
    modo(m); espera(lambda: T.corrector.fmt.underlineColor().name() == ("#ff6b60" if m == "dark" else "#d92d20"), "color " + m); pasa(.5)
    if len(sys.argv) > 1:
        c = T.textCursor(); c.setPosition(T.toPlainText().index("reunion") + 3); T.setTextCursor(c); p = T.cursorRect().center()
        menu = T.corrector.menu.crear(p); menu.popup(T.viewport().mapToGlobal(p)); pasa(.4)
        pm = v.grab(); q = QPainter(pm); q.drawPixmap(T.viewport().mapTo(v, p) + QPoint(4, 8), menu.grab()); q.end(); menu.close()
        W, H, b, k, g = v.width(), v.height(), 28, 24, 5; e = pm.devicePixelRatio()   # el marco que pone el escritorio
        im = QImage(int((W + 2 * (k + g)) * e), int((H + b + g + 2 * k) * e), QImage.Format_ARGB32); im.setDevicePixelRatio(e); im.fill(QColor("#1b2230" if m == "dark" else "#b9cbe2"))
        q = QPainter(im); q.setRenderHint(QPainter.Antialiasing); r = QPainterPath(); r.addRoundedRect(QRectF(k, k, W + 2 * g, H + b + g), 12, 12); q.setClipPath(r)
        q.fillRect(QRect(k, k, W + 2 * g, H + b + g), QColor(0x22, 0x22, 0x22, 0xaa)); q.drawPixmap(k + g, k + b, pm); q.setPen(QColor("#ffffff")); q.drawText(QRect(k + 12, k, W, b), Qt.AlignVCenter, v.windowTitle())
        for i, t in enumerate("✕ ▢ –".split()):
            x = k + W - 10 - 25 * i; q.setPen(Qt.NoPen); q.setBrush(QColor("#8b8f96")); q.drawEllipse(QPointF(x, k + 14), 9, 9); q.setPen(QColor("#ffffff")); q.drawText(QRectF(x - 9, k + 4, 18, 19), Qt.AlignCenter, t)
        q.end(); im.save(f"{sys.argv[1]}/correo-corrector-{'oscuro' if m == 'dark' else 'claro'}.png")
v.panel.hide(); v.redactar(cuenta=v.cuentas[0], para="a@b.es", asunto="Re: x", texto="\n\n> I will see you tomorow at the office, thanks for the help\n"); pasa(1)
assert T.corrector.general == "en" and marcadas(T) == []   # se contesta en el idioma del otro, y lo citado no se corrige
print("TODO BIEN")
