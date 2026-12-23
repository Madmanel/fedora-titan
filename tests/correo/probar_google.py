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
permiso[0] = "caducado"; c.con = None
try: c.listar("recibidos"); sys.exit("no debía entrar")
except M.ErrorCorreo as e: print("permiso malo, error claro:", e)
print("TODO BIEN")
