"""Cuenta de Google simulada: un servicio de cuentas falso entrega un permiso OAuth2, sin contraseña."""
import os, sys, threading
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../desktop/bin"))
from gi.repository import Gio, GLib
XML = """<node><interface name='org.freedesktop.DBus.ObjectManager'><method name='GetManagedObjects'><arg type='a{oa{sa{sv}}}' direction='out'/></method></interface>
<interface name='org.gnome.OnlineAccounts.Account'><method name='EnsureCredentials'><arg type='i' direction='out'/></method></interface>
<interface name='org.gnome.OnlineAccounts.OAuth2Based'><method name='GetAccessToken'><arg type='s' direction='out'/><arg type='i' direction='out'/></method></interface></node>"""
S, B = GLib.Variant, lambda x: GLib.Variant("b", x)
permiso = ["permiso-bueno"]
CUENTA = {"org.gnome.OnlineAccounts.Account": {"MailDisabled": B(False), "PresentationIdentity": S("s", "marta@ejemplo.es")}, "org.gnome.OnlineAccounts.OAuth2Based": {},
          "org.gnome.OnlineAccounts.Mail": {"EmailAddress": S("s", "marta@ejemplo.es"), "Name": S("s", "Marta"), "ImapSupported": B(True), "ImapHost": S("s", "127.0.0.1:1143"), "ImapUserName": S("s", "marta@ejemplo.es"), "SmtpHost": S("s", "127.0.0.1:1025"), "SmtpUserName": S("s", "marta@ejemplo.es"), "SmtpUseAuth": B(True)}}
def llamada(con, quien, ruta, iface, metodo, args, inv):
    inv.return_value({"GetManagedObjects": lambda: S("(a{oa{sa{sv}}})", ({"/org/gnome/OnlineAccounts/Accounts/g": CUENTA},)), "EnsureCredentials": lambda: S("(i)", (3600,)), "GetAccessToken": lambda: S("(si)", (permiso[0], 3600))}[metodo]())
listo = threading.Event()
def servir():
    ctx = GLib.MainContext.new(); ctx.push_thread_default()
    con = Gio.DBusConnection.new_for_address_sync(os.environ["DBUS_SESSION_BUS_ADDRESS"], Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION, None, None)
    for i in Gio.DBusNodeInfo.new_for_xml(XML).interfaces:
        con.register_object("/org/gnome/OnlineAccounts" if "ObjectManager" in i.name else "/org/gnome/OnlineAccounts/Accounts/g", i, llamada, None, None)
    Gio.bus_own_name_on_connection(con, "org.gnome.OnlineAccounts", 0, lambda *_: listo.set(), None)
    GLib.MainLoop.new(ctx, False).run()
threading.Thread(target=servir, daemon=True).start(); assert listo.wait(5)
import titan_mail_motor as M
c, = M.cuentas(); assert c.oauth
l, n = c.listar("recibidos"); assert n > 20; print("entra con permiso OAuth2:", n, "mensajes")
c.enviar(c.componer("lucia@correo.example", "Con permiso", "Hola")); assert "Con permiso" in open("/tmp/correo-prueba/enviado.eml").read(); print("envía con permiso OAuth2")
# Etiquetas de Gmail: respuestas con la forma que documenta Google, sin conectarse a él
class Falso:
    def __init__(s): s.dicho = []; s.cajas = [(r"\HasNoChildren", "INBOX"), (r"\All", "[Gmail]/Todos"), (r"\HasNoChildren", "Casa"), (r"\HasNoChildren", "A&APE-o")]
    def noop(s): pass
    def list(s): return "OK", [f'({m}) "/" "{n}"'.encode() for m, n in s.cajas]
    def select(s, x): s.dicho.append(("SELECT", x)); return "OK", [b"1"]
    def response(s, x): return x, [None]
    def subscribe(s, x): pass
    def create(s, x): s.dicho.append(("CREATE", x)); s.cajas.append(("", x.strip('"'))); return "OK", [b""]
    def rename(s, a, b): s.dicho.append(("RENAME", a, b)); s.cajas = [(m, b.strip('"') if n == a.strip('"') else n) for m, n in s.cajas]; return "OK", [b""]
    def delete(s, a): s.dicho.append(("DELETE", a)); s.cajas = [x for x in s.cajas if x[1] != a.strip('"')]; return "OK", [b""]
    def uid(s, *a):
        s.dicho.append(a); cab = b"From: Pau <pau@x.example>\r\nSubject: Hola\r\n\r\nque tal"
        if a[0] == "SEARCH": return "OK", [b"7 9"]
        if a[0] == "FETCH": return "OK", [(b'1 (X-GM-LABELS ("\\\\Inbox" "\\\\Important" Casa "A&APE-o" "Con (todo) UID 5") UID 7 FLAGS (\\Seen) INTERNALDATE "01-Dec-2026 10:00:00 +0000" BODYSTRUCTURE ("TEXT" "PLAIN" NIL NIL NIL "7BIT" 7 1) BODY[]<0> {54}', cab), b")",
            (b"2 (X-GM-LABELS (Casa {6}", b'Di "a"'), (b' "\\\\Starred") UID 9 FLAGS (\\Flagged) INTERNALDATE "01-Dec-2026 10:00:00 +0000" BODYSTRUCTURE ("TEXT" "PLAIN" NIL NIL NIL "7BIT" 7 1) BODY[]<0> {54}', cab), b")"]
        return "OK", [b""]
g = M.Cuenta("/x", {}, {"EmailAddress": "yo@gmail.example"}, True); g.con = Falso(); g.puede = ["X-GM-EXT-1", "MOVE"]; g._listar_carpetas(); assert g.gmail and g.etiquetas == {"Casa", "Año"}
(b, a), n = g.listar("#Año"); assert g.con.dicho[0] == ("SELECT", '"[Gmail]/Todos"') and g.con.dicho[1][-2:] == ("X-GM-LABELS", '"A&APE-o"'), g.con.dicho
assert (a.uid, a.etiquetas, a.leido, a.asunto) == ("7", ["Año", "Casa", "Con (todo) UID 5"], True, "Hola") and (b.uid, b.etiquetas, b.destacado) == ("9", ["Casa", 'Di "a"'], True), (a.etiquetas, b.etiquetas)
g.con.dicho.clear(); g.etiquetar([a, b], "Viaje ñ", True); assert ("CREATE", '"Viaje &APE-"') in g.con.dicho and g.con.dicho[-1] == ("STORE", "7,9", "+X-GM-LABELS", '("Viaje &APE-")'), g.con.dicho
g.etiquetar([a], "Casa", False); assert g.con.dicho[-1] == ("STORE", "7", "-X-GM-LABELS", '("Casa")'); g.cambiar_etiqueta("Casa", "Hogar"); g.cambiar_etiqueta("Año"); assert g.con.dicho[-2:] == [("RENAME", '"Casa"', '"Hogar"'), ("DELETE", '"A&APE-o"')] and g.etiquetas == {"Hogar", "Viaje ñ"}, g.etiquetas; print("etiquetas de Gmail (simuladas) bien")
# Categorías, buscador y conversaciones de Gmail
def dicho(f): g.con.dicho.clear(); f(); return g.con.dicho
g.vistos = {}; b = [x for x in dicho(lambda: g.listar("recibidos")) if x[0] == "SEARCH"]; assert b[0][-2:] == ("X-GM-RAW", '"-category:promotions -category:social"'), b
b = dicho(lambda: g.listar("promociones")); assert ("SEARCH", "UNDELETED", "X-GM-RAW", '"category:promotions"') in b, b
b = dicho(lambda: g.buscar("from:pau ñ")); assert b[-2][:3] == ("SEARCH", "CHARSET", "UTF-8") and b[-2][-1] == "X-GM-RAW" and g.con.literal == "from:pau ñ".encode(), b
assert g.sin_leer() == 2; a = M.leer_ajustes(); a["general"]["separar"] = False; M.guardar_ajustes(a); b = dicho(lambda: g.listar("recibidos")); assert not any("X-GM-RAW" in x for x in b) and g.listar("promociones") == ([], 0)
m = g._cabecera("recibidos", [b"1 (X-GM-THRID 1278455344230334865 X-GM-MSGID 12 X-GM-LABELS () UID 7 FLAGS () X)", b"From: a@b.example\r\nMessage-ID: <uno@x>\r\nReferences: <cero@x>\r\nDate: Mon, 21 Dec 2026 10:00:00 +0100\r\n\r\nhola"])
assert m.hilo == "gmail:1278455344230334865" and g.componer("a@b.example", "x", "y", m)["References"] == "<cero@x> <uno@x>"; print("categorías, buscador y conversaciones de Gmail (simulados) bien")
permiso[0] = "caducado"; c.con = None
try: c.listar("recibidos"); sys.exit("no debía entrar")
except M.ErrorCorreo as e: print("permiso malo, error claro:", e)
print("TODO BIEN")
