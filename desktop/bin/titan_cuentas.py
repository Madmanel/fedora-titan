"""Cuentas en línea de Titan (Google, Microsoft, correo IMAP/SMTP).

Titan no guarda las cuentas por su cuenta: usa el servicio de cuentas del sistema
(gnome-online-accounts, «GOA»), que las guarda en el depósito de claves, renueva los permisos y
las ofrece a las aplicaciones que las entienden (Evolution, Archivos…). Este módulo es la cara de
Titan para ese servicio: lista, activa/desactiva servicios, quita y da de alta cuentas.

Alta de Google y Microsoft (OAuth2 con PKCE, como hace GNOME): se abre el navegador en la página
del proveedor; al aceptar, el proveedor redirige a un esquema que el sistema entrega a
goa-oauth2-handler, y este llama a org.gnome.OnlineAccounts.OAuth2.Response(client_id, url).
Titan ocupa ese nombre en el bus mientras espera, recoge el código, lo cambia por los tokens y
llama a Manager.AddAccount. Se usa el registro de aplicación del propio GOA (por eso la página de
Google dice «GNOME»): así el servicio puede renovar los tokens él solo.
"""
import base64
import hashlib
import json
import os
import secrets
import signal
import time
import urllib.error
import urllib.parse
import urllib.request

import gi
gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

BUS = "org.gnome.OnlineAccounts"
ROOT = "/org/gnome/OnlineAccounts"
MANAGER = ROOT + "/Manager"
IF_ACCOUNT = "org.gnome.OnlineAccounts.Account"
IF_MANAGER = "org.gnome.OnlineAccounts.Manager"
IF_OAUTH2 = "org.gnome.OnlineAccounts.OAuth2Based"
IF_PASSWORD = "org.gnome.OnlineAccounts.PasswordBased"

# Servicios que puede ofrecer una cuenta: (propiedad «…Disabled» de D-Bus, interfaz que lo indica, nombre)
SERVICIOS = [
    ("MailDisabled", "org.gnome.OnlineAccounts.Mail", "Correo"),
    ("CalendarDisabled", "org.gnome.OnlineAccounts.Calendar", "Calendario"),
    ("ContactsDisabled", "org.gnome.OnlineAccounts.Contacts", "Contactos"),
    ("FilesDisabled", "org.gnome.OnlineAccounts.Files", "Archivos"),
]

# Registro de aplicación de GOA (valores públicos, los mismos que lleva gnome-online-accounts)
GOOGLE_CLIENT_ID = "44438659992-7kgjeitenc16ssihbtdjbgguch7ju55s.apps.googleusercontent.com"
GOOGLE_CLIENT_SECRET = "@GOOGLE_CLIENT_SECRET@"   # lo pone build_payload.py (fuera del repo)
MS_CLIENT_ID = "b155a604-3c31-4079-93b0-6bb6aa9d5464"

PROVEEDORES = {
    "google": {
        "nombre": "Google",
        "icono": "goa-account-google",
        "client_id": GOOGLE_CLIENT_ID,
        "client_secret": GOOGLE_CLIENT_SECRET,
        "auth": "https://accounts.google.com/o/oauth2/v2/auth",
        "token": "https://oauth2.googleapis.com/token",
        "redirect": "com.googleusercontent.apps.44438659992-7kgjeitenc16ssihbtdjbgguch7ju55s:/oauth2redirect",
        "scope": ("https://www.googleapis.com/auth/userinfo.email https://www.googleapis.com/auth/userinfo.profile "
                  "https://www.googleapis.com/auth/calendar https://www.google.com/m8/feeds/ "
                  "https://www.googleapis.com/auth/carddav https://mail.google.com/ https://www.googleapis.com/auth/tasks"),
        "extra": {"access_type": "offline", "prompt": "consent"},
        "detalles": {"MailEnabled": "true", "CalendarEnabled": "true", "ContactsEnabled": "true"},
    },
    "ms_graph": {
        "nombre": "Microsoft",
        "icono": "goa-account-microsoft",
        "client_id": MS_CLIENT_ID,
        "client_secret": None,
        "auth": "https://login.microsoftonline.com/common/oauth2/v2.0/authorize",
        "token": "https://login.microsoftonline.com/common/oauth2/v2.0/token",
        "redirect": "goa-oauth2://localhost/" + MS_CLIENT_ID,
        "scope": ("offline_access calendars.readwrite calendars.readwrite.shared contacts.readwrite "
                  "contacts.readwrite.shared files.readwrite files.readwrite.all mail.readwrite "
                  "mail.readwrite.shared mail.send mail.send.shared mailboxsettings.read people.read "
                  "sites.read.all sites.readwrite.all tasks.readwrite tasks.readwrite.shared user.read "
                  "user.readbasic.all"),
        "extra": {"prompt": "select_account"},
        "detalles": {"MailEnabled": "true", "CalendarEnabled": "true", "ContactsEnabled": "true",
                     "FilesEnabled": "true"},
    },
}

NOMBRES_PROVEEDOR = {"google": "Google", "ms_graph": "Microsoft 365", "imap_smtp": "Correo (IMAP y SMTP)",
                     "exchange": "Microsoft Exchange", "kerberos": "Kerberos", "owncloud": "Nextcloud",
                     "webdav": "WebDAV"}
ICONOS_PROVEEDOR = {"google": "goa-account-google", "ms_graph": "goa-account-microsoft", "imap_smtp": "mail-send",
                    "exchange": "goa-account-exchange", "kerberos": "dialog-password",
                    "owncloud": "goa-account-owncloud", "webdav": "folder-remote"}


# Proveedores de correo con IMAP/SMTP ya configurados: (id, nombre, icono, descripción,
#  imap, seguridad imap, smtp, seguridad smtp, nota, aceptar certificado propio)
CORREO_PRESETS = [
    ("icloud", "iCloud Mail", "mail-send", "Correo de Apple (@icloud.com, @me.com).",
     "imap.mail.me.com:993", "ssl", "smtp.mail.me.com:587", "tls",
     "Apple exige una contraseña de aplicación: créala en appleid.apple.com → Inicio de sesión y seguridad.", False),
    ("yahoo", "Yahoo Mail", "mail-send", "Correo de Yahoo.",
     "imap.mail.yahoo.com:993", "ssl", "smtp.mail.yahoo.com:465", "ssl",
     "Yahoo exige una contraseña de aplicación: créala en la seguridad de tu cuenta de Yahoo.", False),
    ("proton", "Proton Mail", "mail-send", "Con Proton Mail Bridge abierto en este equipo.",
     "127.0.0.1:1143", "tls", "127.0.0.1:1025", "tls",
     "Proton solo permite IMAP a través de Proton Mail Bridge: ábrelo, inicia sesión allí y usa el "
     "usuario y la contraseña que te muestra Bridge (no la de tu cuenta).", True),
    ("gmx", "GMX", "mail-send", "Correo de GMX.",
     "imap.gmx.com:993", "ssl", "mail.gmx.com:587", "tls",
     "Activa el acceso POP3/IMAP en los ajustes de tu buzón de GMX.", False),
    ("fastmail", "Fastmail", "mail-send", "Correo de Fastmail.",
     "imap.fastmail.com:993", "ssl", "smtp.fastmail.com:465", "ssl",
     "Fastmail exige una contraseña de aplicación (Ajustes → Privacidad y seguridad).", False),
    ("zoho", "Zoho Mail", "mail-send", "Correo de Zoho.",
     "imap.zoho.eu:993", "ssl", "smtp.zoho.eu:465", "ssl",
     "Si tu cuenta de Zoho no es europea, cambia «.eu» por «.com» en los servidores.", False),
    ("aol", "AOL Mail", "mail-send", "Correo de AOL.",
     "imap.aol.com:993", "ssl", "smtp.aol.com:465", "ssl",
     "AOL exige una contraseña de aplicación.", False),
    ("yandex", "Yandex Mail", "mail-send", "Correo de Yandex.",
     "imap.yandex.com:993", "ssl", "smtp.yandex.com:465", "ssl",
     "Activa el acceso IMAP y crea una contraseña de aplicación en Yandex.", False),
    ("mailboxorg", "mailbox.org", "mail-send", "Correo de mailbox.org.",
     "imap.mailbox.org:993", "ssl", "smtp.mailbox.org:465", "ssl", "", False),
    ("posteo", "Posteo", "mail-send", "Correo de Posteo.",
     "posteo.de:993", "ssl", "posteo.de:587", "tls", "", False),
]


class ErrorCuentas(Exception):
    pass


def _bus():
    return Gio.bus_get_sync(Gio.BusType.SESSION, None)


def _call(path, iface, method, params=None, reply=None, timeout=15000):
    try:
        r = _bus().call_sync(BUS, path, iface, method, params,
                             GLib.VariantType.new(reply) if reply else None,
                             Gio.DBusCallFlags.NONE, timeout, None)
        return r.unpack() if r is not None else None
    except GLib.Error as e:
        msg = e.message
        if "GDBus.Error:" in msg:
            msg = msg.split(":", 2)[-1].strip()
        raise ErrorCuentas(msg) from None


def _proceso(nombre):
    """(pid, momento de arranque) del proceso que atiende ese nombre del bus, o None si no hay nadie."""
    try:
        pid = _bus().call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                               "GetConnectionUnixProcessID", GLib.Variant("(s)", (nombre,)), None,
                               Gio.DBusCallFlags.NONE, 3000, None).unpack()[0]
        with open(f"/proc/{pid}/stat", encoding="utf-8", errors="replace") as f:
            return pid, int(f.read().rpartition(")")[2].split()[19])
    except (GLib.Error, OSError):
        return None


def renovar_servicio():
    """Reinicia el servicio de cuentas si es más viejo que el depósito de claves. Devuelve si lo ha hecho.

    goa-daemon puede sobrevivir a un cierre de sesión, pero el depósito de claves no. Entonces se queda
    hablando con el depósito que ya no existe: no lee los permisos y pierde sin avisar los de las cuentas
    nuevas. Al terminar, el bus lo vuelve a arrancar en cuanto alguien lo necesita.
    """
    goa = _proceso(BUS)
    if not goa:
        return False
    # Al volver a entrar, el depósito no atiende en el bus hasta que alguien lo pide
    try:
        _bus().call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "StartServiceByName",
                         GLib.Variant("(su)", ("org.freedesktop.secrets", 0)), None, Gio.DBusCallFlags.NONE, 5000, None)
    except GLib.Error:
        pass
    claves = _proceso("org.freedesktop.secrets")
    if not claves or goa[1] >= claves[1]:
        return False
    try:
        with open(f"/proc/{goa[0]}/comm", encoding="utf-8") as f:
            if f.read().strip() != "goa-daemon":
                return False
        os.kill(goa[0], signal.SIGTERM)
    except OSError:
        return False
    for _ in range(40):
        p = _proceso(BUS)
        if not p or p[0] != goa[0]:
            return True
        time.sleep(0.05)
    return False


def _nueva(tipo, identidad, presentacion, cred, detalles):
    """Añade la cuenta y comprueba que su permiso ha quedado guardado: el servicio no avisa si no lo consigue."""
    path = _call(MANAGER, IF_MANAGER, "AddAccount",
                 GLib.Variant("(sssa{sv}a{ss})", (tipo, identidad, presentacion, cred, detalles)), "(o)")[0]
    iface, metodo, args = ((IF_PASSWORD, "GetPassword", GLib.Variant("(s)", ("imap-password",)))
                           if tipo == "imap_smtp" else (IF_OAUTH2, "GetAccessToken", None))
    for _ in range(20):
        try:
            _bus().call_sync(BUS, path, iface, metodo, args, None, Gio.DBusCallFlags.NONE, 15000, None)
            return
        except GLib.Error as e:
            error = Gio.DBusError.get_remote_error(e) or ""
            if error.startswith(("org.gnome.OnlineAccounts.Error.", "org.freedesktop.Goa.Error.")):
                try:
                    quitar(path)
                except ErrorCuentas:
                    pass   # la quita igual; protesta porque no encuentra su permiso en el depósito
                raise ErrorCuentas("El equipo no ha podido guardar el permiso de la cuenta en el llavero. "
                                   "Reinicia el equipo y vuelve a añadirla.") from None
            if not error.startswith("org.freedesktop.DBus.Error.Unknown"):
                return
        time.sleep(0.1)   # la cuenta tarda un momento en aparecer en el bus


def disponible():
    """¿Está el servicio de cuentas del sistema?"""
    try:
        _bus().call_sync(BUS, ROOT, "org.freedesktop.DBus.Peer", "Ping", None, None,
                         Gio.DBusCallFlags.NONE, 3000, None)
        return True
    except GLib.Error:
        return False


def listar():
    """Cuentas del sistema: lista de dicts con id, path, proveedor, nombre, identidad, atención y servicios."""
    renovar_servicio()
    objs = _call(ROOT, "org.freedesktop.DBus.ObjectManager", "GetManagedObjects", None, "(a{oa{sa{sv}}})")[0]
    cuentas = []
    for path, ifaces in objs.items():
        acc = ifaces.get(IF_ACCOUNT)
        if not acc:
            continue
        servicios = []
        for prop, iface, nombre in SERVICIOS:
            if prop in acc and (iface in ifaces or acc.get(prop) is True):
                servicios.append({"prop": prop, "nombre": nombre, "activo": not acc.get(prop, False)})
        tipo = acc.get("ProviderType", "")
        cuentas.append({
            "path": path,
            "id": acc.get("Id", ""),
            "tipo": tipo,
            "proveedor": NOMBRES_PROVEEDOR.get(tipo, acc.get("ProviderName", tipo)),
            "icono": ICONOS_PROVEEDOR.get(tipo, "avatar-default"),
            "identidad": acc.get("PresentationIdentity") or acc.get("Identity", ""),
            "atencion": bool(acc.get("AttentionNeeded", False)),
            "servicios": servicios,
        })
    cuentas.sort(key=lambda c: (c["proveedor"], c["identidad"].lower()))
    return cuentas


def activar_servicio(path, prop, activo):
    _call(path, "org.freedesktop.DBus.Properties", "Set",
          GLib.Variant("(ssv)", (IF_ACCOUNT, prop, GLib.Variant("b", not activo))))


def quitar(path):
    _call(path, IF_ACCOUNT, "Remove", None)


def comprobar(path):
    """Renueva/comprueba los permisos de la cuenta; lanza ErrorCuentas si hay que volver a entrar."""
    _call(path, IF_ACCOUNT, "EnsureCredentials", None, "(i)")


# ---------------------------------------------------------------- alta con OAuth2

def _http_json(url, data=None, token=None):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode() if data else None)
    req.add_header("Accept", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try:
            d = json.loads(e.read().decode())
            msg = d.get("error_description") or d.get("error") or str(e)
            if isinstance(msg, dict):
                msg = msg.get("message", str(e))
        except Exception:
            msg = str(e)
        raise ErrorCuentas(msg) from None
    except OSError as e:
        raise ErrorCuentas(f"Sin conexión con el proveedor: {e}") from None


class AltaOAuth:
    """Alta de una cuenta de Google o Microsoft. Uso:
        alta = AltaOAuth("google", al_terminar)   # al_terminar(error_o_None, identidad)
        alta.empezar()   # abre el navegador; la respuesta llega por D-Bus (bucle de GLib)
        alta.cancelar()
    Necesita que el bucle de GLib se ejecute (titan-control lo bombea con un QTimer)."""

    NODO = Gio.DBusNodeInfo.new_for_xml(
        "<node><interface name='org.gnome.OnlineAccounts.OAuth2'><method name='Response'>"
        "<arg type='s' name='client_id' direction='in'/><arg type='s' name='response' direction='in'/>"
        "</method></interface></node>")

    def __init__(self, tipo, al_terminar):
        self.tipo = tipo
        self.p = PROVEEDORES[tipo]
        self.al_terminar = al_terminar
        self.owner_id = 0
        self.reg_id = 0
        self.conn = None
        self.state = secrets.token_urlsafe(16)
        self.verifier = secrets.token_urlsafe(64)
        self.terminado = False

    def url_autorizacion(self):
        reto = base64.urlsafe_b64encode(hashlib.sha256(self.verifier.encode()).digest()).decode().rstrip("=")
        q = {"response_type": "code", "client_id": self.p["client_id"], "redirect_uri": self.p["redirect"],
             "scope": self.p["scope"], "state": self.state, "code_challenge": reto,
             "code_challenge_method": "S256"}
        q.update(self.p.get("extra", {}))
        return self.p["auth"] + "?" + urllib.parse.urlencode(q, quote_via=urllib.parse.quote)

    def empezar(self):
        if (self.p.get("client_secret") or "").startswith("@"):
            raise ErrorCuentas("Esta compilación de ComiOS no incluye el acceso a Google.")
        self.owner_id = Gio.bus_own_name(Gio.BusType.SESSION, "org.gnome.OnlineAccounts.OAuth2",
                                         Gio.BusNameOwnerFlags.REPLACE | Gio.BusNameOwnerFlags.ALLOW_REPLACEMENT,
                                         None, self._adquirido, self._perdido)

    def _adquirido(self, conn, name):
        self.conn = conn
        self.reg_id = conn.register_object("/org/gnome/OnlineAccounts/OAuth2", self.NODO.interfaces[0],
                                           self._llamada, None, None)
        Gio.AppInfo.launch_default_for_uri(self.url_autorizacion(), None)

    def _perdido(self, conn, name):
        if not self.terminado and self.conn is None:
            self._fin("No se pudo preparar el inicio de sesión (otra ventana de cuentas está abierta).", None)

    def _llamada(self, conn, sender, path, iface, method, params, inv):
        inv.return_value(None)
        client_id, url = params.unpack()
        if client_id != self.p["client_id"] or self.terminado:
            return
        GLib.idle_add(self._respuesta, url)

    def _respuesta(self, url):
        try:
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
            if "error" in q:
                err = q.get("error_description", q["error"])[0]
                raise ErrorCuentas("Inicio de sesión cancelado" if q["error"][0] == "access_denied" else err)
            if q.get("state", [""])[0] != self.state or "code" not in q:
                raise ErrorCuentas("Respuesta del proveedor no válida")
            identidad = self._completar(q["code"][0])
            self._fin(None, identidad)
        except ErrorCuentas as e:
            self._fin(str(e), None)
        return False

    def _completar(self, code):
        datos = {"grant_type": "authorization_code", "code": code, "client_id": self.p["client_id"],
                 "redirect_uri": self.p["redirect"], "code_verifier": self.verifier}
        if self.p["client_secret"]:
            datos["client_secret"] = self.p["client_secret"]
        tok = _http_json(self.p["token"], datos)
        access = tok.get("access_token")
        if not access:
            raise ErrorCuentas("El proveedor no ha dado permiso de acceso")
        # La identidad, igual que la calcula GOA (si no coincide, el servicio no renovaría la cuenta)
        if self.tipo == "google":
            u = _http_json("https://www.googleapis.com/oauth2/v2/userinfo", token=access)
            identidad = presentacion = u.get("email")
        else:
            u = _http_json("https://graph.microsoft.com/v1.0/me", token=access)
            identidad = u.get("userPrincipalName")
            presentacion = u.get("mail") or identidad
        if not identidad:
            raise ErrorCuentas("No se pudo saber qué cuenta es")
        for c in listar():
            if c["tipo"] == self.tipo and c["identidad"].lower() == (presentacion or "").lower():
                raise ErrorCuentas(f"La cuenta {presentacion} ya está añadida")
        cred = {"authorization_code": GLib.Variant("s", code),
                "access_token": GLib.Variant("s", access),
                "access_token_expires_at": GLib.Variant("x", int(time.time()) + int(tok.get("expires_in", 3600)))}
        if tok.get("refresh_token"):
            cred["refresh_token"] = GLib.Variant("s", tok["refresh_token"])
        _nueva(self.tipo, identidad, presentacion, cred, self.p["detalles"])
        return presentacion

    def _fin(self, error, identidad):
        if self.terminado:
            return
        self.terminado = True
        self._liberar()
        self.al_terminar(error, identidad)

    def _liberar(self):
        if self.conn is not None and self.reg_id:
            self.conn.unregister_object(self.reg_id)
            self.reg_id = 0
        if self.owner_id:
            Gio.bus_unown_name(self.owner_id)
            self.owner_id = 0

    def cancelar(self):
        self.terminado = True
        self._liberar()


# ---------------------------------------------------------------- alta de correo IMAP/SMTP

def alta_imap(nombre, correo, imap_host, imap_user, imap_pass, smtp_host, smtp_user, smtp_pass,
              imap_seguridad="ssl", smtp_seguridad="tls", aceptar_ssl=False):
    """Da de alta una cuenta de correo IMAP/SMTP. seguridad: "ssl" o "tls" (STARTTLS).

    «ninguna» solo la usan las pruebas: desde GOA 3.58 el servicio daría la cuenta por averiada."""
    for c in listar():
        if c["tipo"] == "imap_smtp" and c["identidad"].lower() == correo.lower():
            raise ErrorCuentas(f"La cuenta {correo} ya está añadida")
    b = lambda v: "true" if v else "false"  # noqa: E731
    det = {
        "Enabled": "true", "EmailAddress": correo, "Name": nombre,
        "ImapHost": imap_host, "ImapUserName": imap_user,
        "ImapUseSsl": b(imap_seguridad == "ssl"), "ImapUseTls": b(imap_seguridad == "tls"),
        "ImapAcceptSslErrors": b(aceptar_ssl),
        "SmtpHost": smtp_host, "SmtpUserName": smtp_user, "SmtpUseAuth": b(bool(smtp_user)),
        "SmtpAuthLogin": "false", "SmtpAuthPlain": "true",
        "SmtpUseSsl": b(smtp_seguridad == "ssl"), "SmtpUseTls": b(smtp_seguridad == "tls"),
        "SmtpAcceptSslErrors": b(aceptar_ssl),
    }
    cred = {"imap-password": GLib.Variant("s", imap_pass), "smtp-password": GLib.Variant("s", smtp_pass)}
    _nueva("imap_smtp", correo, correo, cred, det)


def bombear_glib():
    """Atiende lo pendiente del bucle de GLib (para llamar desde un QTimer)."""
    ctx = GLib.MainContext.default()
    while ctx.pending():
        ctx.iteration(False)
