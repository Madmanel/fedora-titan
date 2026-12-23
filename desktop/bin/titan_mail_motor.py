"""Motor de Correo: cuentas del sistema (gnome-online-accounts), IMAP y SMTP.

No guarda contraseñas: las pide al servicio de cuentas cada vez que se conecta.
"""
import base64
import datetime
import email
import email.policy
import html
import imaplib
import json
import mimetypes
import os
import re
import smtplib
import ssl
import time
from email.message import EmailMessage
from email.utils import format_datetime, formataddr, getaddresses, make_msgid, parsedate_to_datetime

import gi
gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

BUS = "org.gnome.OnlineAccounts"
RAIZ = "/org/gnome/OnlineAccounts"
IF = BUS + "."
POR_PAGINA = 50

CARPETAS = [("recibidos", "Recibidos"), ("destacados", "Destacados"), ("enviados", "Enviados"),
            ("borradores", "Borradores"), ("archivo", "Archivados"), ("spam", "Spam"), ("papelera", "Papelera")]
TOPE_ADJUNTOS = 25 * 1024 * 1024   # lo que admiten Gmail y la mayoría de proveedores
USO = {"\\sent": "enviados", "\\drafts": "borradores", "\\junk": "spam", "\\trash": "papelera",
       "\\archive": "archivo", "\\all": "todo", "\\flagged": "destacados"}


AJUSTES = os.path.expanduser("~/.config/titan-mail/ajustes.json")
SALIDA = os.path.expanduser("~/.local/share/titan-mail/salida")


class ErrorCorreo(Exception):
    pass


def leer_ajustes():
    """{"firmas": {correo: texto}, "reglas": [{"cuenta", "de", "carpeta"}]}"""
    try:
        with open(AJUSTES, encoding="utf-8") as f:
            a = json.load(f)
    except (OSError, ValueError):
        a = {}
    return {"firmas": a.get("firmas") or {}, "reglas": a.get("reglas") or []}


def _escribir(ruta, datos):
    os.makedirs(os.path.dirname(ruta), mode=0o700, exist_ok=True)
    fd = os.open(ruta + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(datos)
    os.replace(ruta + ".tmp", ruta)


def guardar_ajustes(a):
    _escribir(AJUSTES, json.dumps(a, ensure_ascii=False, indent=2).encode())


# --- envío programado: cada mensaje espera en un archivo hasta su hora ---
def programar(cuenta, msg, cuando):
    nombre = f"{int(cuando.timestamp())}-{os.getpid()}-{time.monotonic_ns()}.eml"
    msg["X-Titan-Cuenta"] = cuenta.correo
    _escribir(os.path.join(SALIDA, nombre), msg.as_bytes())


def programados():
    """[(ruta, fecha, correo de la cuenta, mensaje)] por orden de salida."""
    res = []
    for n in sorted(os.listdir(SALIDA)) if os.path.isdir(SALIDA) else []:
        if n.endswith(".eml") and n.split("-")[0].isdigit():
            try:
                with open(os.path.join(SALIDA, n), "rb") as f:
                    e = email.message_from_binary_file(f, policy=email.policy.default)
            except FileNotFoundError:   # acaba de salir
                continue
            res.append((os.path.join(SALIDA, n), datetime.datetime.fromtimestamp(int(n.split("-")[0])).astimezone(),
                        str(e["X-Titan-Cuenta"]), e))
    return res


def tomar_programado(ruta):
    """Lo saca de la cola. Solo uno (la ventana o el servicio) puede quedárselo: así nunca sale dos veces."""
    try:
        os.rename(ruta, ruta + ".enviando")
        os.utime(ruta + ".enviando")
        return True
    except FileNotFoundError:
        return False


def enviar_programados(cs):
    """Envía los que ya tocan. Devuelve los fallos; lo que falla vuelve a la cola."""
    fallos, ahora = [], datetime.datetime.now().astimezone()
    # Si el equipo se apagó a mitad de un envío no se sabe si salió: no se repite, se deja en Borradores
    for n in os.listdir(SALIDA) if os.path.isdir(SALIDA) else []:
        ruta = os.path.join(SALIDA, n)
        if n.endswith(".enviando") and time.time() - os.path.getmtime(ruta) > 900:
            with open(ruta, "rb") as f:
                e = email.message_from_binary_file(f, policy=email.policy.default)
            c = next((c for c in cs if c.correo == str(e["X-Titan-Cuenta"])), None)
            if c:
                del e["X-Titan-Cuenta"]
                c.guardar_borrador(e)
                os.unlink(ruta)
                fallos.append(f"«{e['Subject'] or 'Sin asunto'}» quizá no se envió: está en Borradores")
    for ruta, cuando, correo, e in programados():
        c = next((c for c in cs if c.correo == correo), None)
        if cuando > ahora or c is None or not tomar_programado(ruta):
            continue
        del e["X-Titan-Cuenta"]
        del e["Date"]
        e["Date"] = format_datetime(ahora)
        try:
            c.enviar(e)
        except ErrorCorreo as x:
            if not getattr(x, "enviado", False):
                os.rename(ruta + ".enviando", ruta)
                fallos.append(str(x))
                continue
        os.unlink(ruta + ".enviando")
    return fallos


def _dbus(path, iface, metodo, params=None):
    try:
        r = Gio.bus_get_sync(Gio.BusType.SESSION, None).call_sync(
            BUS, path, iface, metodo, params, None, Gio.DBusCallFlags.NONE, 30000, None)
        return r.unpack()
    except GLib.Error as e:
        raise ErrorCorreo(e.message.split(":", 2)[-1].strip()) from None


def cuentas():
    """Cuentas del sistema con el correo encendido."""
    res = []
    for path, i in _dbus(RAIZ, "org.freedesktop.DBus.ObjectManager", "GetManagedObjects")[0].items():
        c, m = i.get(IF + "Account"), i.get(IF + "Mail")
        if c and m and not c.get("MailDisabled") and m.get("ImapSupported"):
            res.append(Cuenta(path, c, m, IF + "OAuth2Based" in i))
    return sorted(res, key=lambda c: c.correo)


def _hostport(txt, defecto):
    h, _, p = txt.rpartition(":")
    return (h, int(p)) if h and p.isdigit() else (txt, defecto)


def _utf7(nombre):
    """Nombre de carpeta IMAP (UTF-7 modificado) a texto."""
    return re.sub(r"&([^-]*)-", lambda m: ("+" + m[1].replace(",", "/") + "-").encode().decode("utf-7")
                  if m[1] else "&", nombre)


def _a_utf7(nombre):
    """Texto a nombre de carpeta IMAP (UTF-7 modificado)."""
    def trozo(m):
        return "&" + base64.b64encode(m[0].encode("utf-16-be")).decode().rstrip("=").replace("/", ",") + "-"
    return re.sub(r"[^\x20-\x7e]+", trozo, nombre.replace("&", "&-"))


class Mensaje:
    __slots__ = ("cuenta", "carpeta", "uid", "de", "de_correo", "para", "asunto", "fecha", "resumen",
                 "leido", "destacado", "adjuntos", "id", "hilo")


class Cuenta:
    def __init__(self, path, c, m, oauth):
        self.path, self.m, self.oauth = path, m, oauth
        self.correo = m.get("EmailAddress") or c.get("PresentationIdentity", "")
        self.nombre = m.get("Name") or ""
        self.con = None
        self.carpetas = {}
        self.abierta, self.gmail, self.puede, self.propias = None, False, [], []

    # --- conexión ---
    def _clave(self, cual):
        _dbus(self.path, IF + "Account", "EnsureCredentials")
        if self.oauth:
            return _dbus(self.path, IF + "OAuth2Based", "GetAccessToken")[0]
        return _dbus(self.path, IF + "PasswordBased", "GetPassword", GLib.Variant("(s)", (cual,)))[0]

    def _tls(self, prefijo):
        ctx = ssl.create_default_context()
        if self.m.get(prefijo + "AcceptSslErrors"):
            ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
        return ctx

    def _xoauth2(self, usuario, clave):
        return f"user={usuario}\1auth=Bearer {clave}\1\1".encode()

    def conectar(self):
        if self.con:
            try:
                self.con.noop()
                return self.con
            except (OSError, imaplib.IMAP4.error):
                self.con = self.abierta = None
        m = self.m
        ssl_directo = m.get("ImapUseSsl")
        host, puerto = _hostport(m["ImapHost"], 993 if ssl_directo else 143)
        try:
            con = (imaplib.IMAP4_SSL(host, puerto, ssl_context=self._tls("Imap"), timeout=30) if ssl_directo
                   else imaplib.IMAP4(host, puerto, timeout=30))
            if m.get("ImapUseTls"):
                con.starttls(self._tls("Imap"))
            usuario, clave = m["ImapUserName"], self._clave("imap-password")
            if self.oauth:
                con.authenticate("XOAUTH2", lambda _: self._xoauth2(usuario, clave))
            else:
                con.login(usuario, clave)
        except (OSError, imaplib.IMAP4.error) as e:
            raise ErrorCorreo(f"{self.correo}: {e}") from None
        # tras entrar, el servidor suele anunciar más capacidades (MOVE, por ejemplo)
        self.puede = con.capability()[1][0].decode().upper().split()
        self.con = con
        self._listar_carpetas()
        return con

    def _listar_carpetas(self):
        self.carpetas, self.propias = {"recibidos": "INBOX"}, []   # propias: [(clave, nombre visible)]
        for linea in self.con.list()[1]:
            x = re.match(rb'\(([^)]*)\) (?:"[^"]*"|NIL) (.+)', linea or b"")
            if not x:
                continue
            crudo, marcas = x[2].decode().strip('"'), x[1].decode().lower().split()
            if crudo.upper() != "INBOX" and not {"\\noselect", "\\nonexistent", "\\important"} & set(marcas) \
                    and not set(marcas) & set(USO):
                self.propias.append(("=" + crudo, _utf7(crudo).removeprefix("INBOX.").removeprefix("INBOX/")))
            for marca in marcas:
                if marca in USO:
                    self.carpetas[USO[marca]] = crudo
        self.propias.sort(key=lambda x: x[1].lower())
        # Gmail no tiene carpeta de archivo: archivar es quitar «Recibidos» y queda en «Todos»
        self.gmail = "X-GM-EXT-1" in self.puede and "todo" in self.carpetas
        if self.gmail:
            self.carpetas["archivo"] = self.carpetas["todo"]

    def _real(self, clave):
        """Las carpetas del usuario se nombran «=nombre»; las demás, por su uso (enviados, spam…)."""
        return clave[1:] if clave.startswith("=") else self.carpetas.get(clave)

    def crear_carpeta(self, nombre):
        con = self.conectar()
        real = _a_utf7(nombre.replace('"', "'").replace("\\", "-").strip())
        r, d = con.create(f'"{real}"')
        if r != "OK":
            raise ErrorCorreo(f"No se pudo crear la carpeta: {d[0].decode(errors='replace')}")
        con.subscribe(f'"{real}"')
        self._listar_carpetas()
        return "=" + real

    def vaciar(self, carpeta):
        """Borra para siempre lo que hay en la papelera o en spam."""
        if carpeta not in ("papelera", "spam"):
            raise ErrorCorreo("Solo se pueden vaciar la papelera y el spam")
        con = self._abrir(carpeta)
        if con and con.uid("SEARCH", "ALL")[1][0]:
            con.uid("STORE", "1:*", "+FLAGS.SILENT", "(\\Deleted)")
            con.expunge()

    def aplicar_reglas(self):
        """Mueve a su carpeta lo recibido de los remitentes con regla. Devuelve cuántos ha movido."""
        n = 0
        for g in leer_ajustes()["reglas"]:
            if g.get("cuenta") != self.correo or not re.fullmatch(r"[^\s\"\\]+@[^\s\"\\]+", g.get("de", "")):
                continue
            con = self._abrir("recibidos")
            real = self._real(g["carpeta"])
            uids = (con.uid("SEARCH", "UNDELETED", "FROM", f'"{g["de"]}"')[1][0] or b"").split()
            if uids and real and "MOVE" in self.puede:
                r, d = con.uid("MOVE", b",".join(uids).decode(), f'"{real}"')
                if r != "OK":
                    raise ErrorCorreo(f"Regla de {g['de']}: {d[0].decode(errors='replace')}")
                n += len(uids)
        return n

    def _abrir(self, carpeta):
        con = self.conectar()
        real = self._real(carpeta) or ("INBOX" if carpeta == "destacados" else None)
        if not real:
            return None
        if self.abierta != real:
            r, d = con.select(f'"{real}"')
            if r != "OK":
                raise ErrorCorreo(f"No se pudo abrir {_utf7(real)}")
            self.abierta = real
        return con

    # --- lectura ---
    def nuevos(self, desde):
        """Mensajes sin leer con un UID mayor que desde, y el último UID de la bandeja de entrada."""
        con = self._abrir("recibidos")
        self.validez = re.search(rb"UIDVALIDITY (\d+)", con.status('"INBOX"', "(UIDVALIDITY)")[1][0])[1].decode()
        d = con.uid("SEARCH", "UNSEEN", "UNDELETED", "UID", f"{desde + 1}:*")[1]
        uids = [u for u in map(int, (d[0] or b"").split()) if u > desde]   # «n:*» siempre incluye el último
        d = con.uid("SEARCH", "UID", "*")[1]
        ultimo = max([desde] + [int(x) for x in (d[0] or b"").split()])
        if not uids:
            return [], ultimo
        d = con.uid("FETCH", ",".join(map(str, uids[-20:])),
                    "(UID FLAGS INTERNALDATE BODYSTRUCTURE BODY.PEEK[]<0.6000>)")[1]
        return [self._cabecera("recibidos", x) for x in self._juntar(d)], ultimo

    def sin_leer(self):
        con = self.conectar()
        d = con.status('"INBOX"', "(UNSEEN)")[1][0].decode()
        return int(re.search(r"UNSEEN (\d+)", d)[1])

    def buscar(self, texto, limite=POR_PAGINA):
        """Busca en todo el correo (recibido, enviado y archivado), no solo en la carpeta abierta."""
        self.conectar()
        ms, total = [], 0
        for carpeta in (["todo"] if self.gmail else ["recibidos", "enviados", "archivo"]):
            l, n = self.listar(carpeta, texto, limite)
            ms, total = ms + l, total + n
        return ms, total

    def listar(self, carpeta, buscar="", limite=POR_PAGINA, filtro=""):
        con = self._abrir(carpeta)
        if con is None:
            return [], 0
        crit = ["UNDELETED"] + (["FLAGGED"] if carpeta == "destacados" else [])
        if filtro == "sin_leer":
            crit.append("UNSEEN")
        elif filtro == "adjuntos":
            crit += ["HEADER", "Content-Type", "multipart/mixed"]
        if self.gmail and carpeta == "archivo":
            crit += ["X-GM-RAW", '"-in:inbox -in:sent -in:drafts"']
        if buscar:
            con.literal = buscar.encode()
            d = con.uid("SEARCH", "CHARSET", "UTF-8", *crit, "TEXT")[1]
        else:
            d = con.uid("SEARCH", *crit)[1]
        uids = (d[0] or b"").split()
        total, uids = len(uids), uids[-limite:]
        if not uids:
            return [], 0
        d = con.uid("FETCH", b",".join(uids).decode(),
                    "(UID FLAGS INTERNALDATE BODYSTRUCTURE BODY.PEEK[]<0.6000>)")[1]
        return [self._cabecera(carpeta, x) for x in self._juntar(d)][::-1], total

    @staticmethod
    def _juntar(datos):
        """Une las piezas de cada respuesta FETCH: (atributos, contenido)."""
        res = []
        for p in datos:
            if isinstance(p, tuple):
                if res and not re.match(rb"\d+ \(", p[0]):
                    res[-1][0] += b" " + p[0]
                else:
                    res.append([p[0], b""])
                res[-1][1] = p[1]
            elif res and p:
                res[-1][0] += b" " + p
        return res

    def _cabecera(self, carpeta, par):
        attrs, crudo = par
        e = email.message_from_bytes(crudo, policy=email.policy.default)
        m = Mensaje()
        m.cuenta, m.carpeta = self, carpeta
        m.uid = re.search(rb"UID (\d+)", attrs)[1].decode()
        marcas = re.search(rb"FLAGS \(([^)]*)\)", attrs)[1].lower()
        m.leido, m.destacado = b"\\seen" in marcas, b"\\flagged" in marcas
        m.adjuntos = b'"attachment"' in attrs.lower()
        de = getaddresses([str(e.get("From", ""))]) or [("", "")]
        m.de, m.de_correo = de[0][0] or de[0][1], de[0][1].lower()
        m.para = [(n or a, a) for n, a in getaddresses([str(e.get("To", ""))])]
        m.asunto = str(e.get("Subject", "") or "(sin asunto)")
        try:
            m.fecha = parsedate_to_datetime(str(e["Date"])).astimezone()
        except (TypeError, ValueError):
            m.fecha = datetime.datetime.fromtimestamp(time.mktime(imaplib.Internaldate2tuple(attrs))).astimezone()
        m.id = str(e.get("Message-ID", "")).strip()
        refs = str(e.get("References", "") or e.get("In-Reply-To", "")).split()
        m.hilo = refs[0] if refs else m.id or m.uid
        m.resumen = resumen(e)
        return m

    def leer(self, m, original=False):
        con = self._abrir(m.carpeta)
        d = con.uid("FETCH", m.uid, "(BODY.PEEK[])")[1]
        crudo = next((x[1] for x in d if isinstance(x, tuple)), None)
        if crudo is None:
            raise ErrorCorreo("Ese mensaje ya no está en el servidor")
        if original:
            return crudo
        return Contenido(email.message_from_bytes(crudo, policy=email.policy.default))

    # --- cambios ---
    def marcar(self, m, marca, si):
        self._abrir(m.carpeta).uid("STORE", m.uid, "+FLAGS" if si else "-FLAGS", f"({marca})")

    def mover(self, m, destino):
        con = self._abrir(m.carpeta)
        if self.gmail and destino == "archivo" and m.carpeta == "todo":
            con.uid("STORE", m.uid, "-X-GM-LABELS", "(\\Inbox)")
            return
        real = self._real(destino)
        if not real:
            raise ErrorCorreo(f"{self.correo} no tiene carpeta para eso")
        if "MOVE" not in self.puede:
            raise ErrorCorreo("El servidor no permite mover mensajes")
        r, d = con.uid("MOVE", m.uid, f'"{real}"')
        if r != "OK":
            raise ErrorCorreo(str(d))

    # --- envío y borradores ---
    def componer(self, para, asunto, texto, responde=None, cc="", adjuntos=(), con_formato=None):
        """adjuntos: rutas de archivo o parejas (nombre, datos)."""
        msg = EmailMessage()
        msg["From"] = formataddr((self.nombre, self.correo))
        for campo, valor in (("To", para), ("Cc", cc), ("Subject", asunto)):
            if valor.strip():
                msg[campo] = " ".join(valor.split())
        msg["Date"] = format_datetime(datetime.datetime.now().astimezone())
        msg["Message-ID"] = make_msgid(domain=self.correo.rpartition("@")[2])
        if responde:
            msg["In-Reply-To"] = responde.id
            msg["References"] = " ".join(dict.fromkeys([responde.hilo, responde.id]))
        msg.set_content(texto)
        if con_formato:
            msg.add_alternative(con_formato, subtype="html")
        total = 0
        for a in adjuntos:
            try:
                nombre, datos = a if isinstance(a, tuple) else (os.path.basename(a), open(a, "rb").read())
            except OSError as e:
                raise ErrorCorreo(f"No se pudo leer {a}: {e.strerror}") from None
            total += len(datos)
            tipo = (mimetypes.guess_type(nombre)[0] or "application/octet-stream").split("/")
            msg.add_attachment(datos, maintype=tipo[0], subtype=tipo[1], filename=nombre)
        if total > TOPE_ADJUNTOS:
            raise ErrorCorreo("Los adjuntos pasan de 25 MB; el correo no los admite.")
        return msg

    def guardar_borrador(self, msg, anterior=None):
        con = self.conectar()
        if "borradores" not in self.carpetas:
            raise ErrorCorreo(f"{self.correo} no tiene carpeta de borradores")
        r, d = con.append(f'"{self.carpetas["borradores"]}"', "(\\Draft \\Seen)", None, msg.as_bytes())
        if r != "OK":
            raise ErrorCorreo("No se pudo guardar el borrador")
        if anterior:
            self.borrar_borrador(anterior)

    def borrar_borrador(self, m):
        con = self._abrir(m.carpeta)
        con.uid("STORE", m.uid, "+FLAGS", "(\\Deleted)")
        if "UIDPLUS" in self.puede:   # sin UIDPLUS, EXPUNGE borraría también otros mensajes marcados
            con.uid("EXPUNGE", m.uid)

    def enviar(self, msg, borrador=None):
        m = self.m
        directo = m.get("SmtpUseSsl")
        host, puerto = _hostport(m["SmtpHost"], 465 if directo else 587)
        try:
            s = (smtplib.SMTP_SSL(host, puerto, context=self._tls("Smtp"), timeout=30) if directo
                 else smtplib.SMTP(host, puerto, timeout=30))
            with s:
                if m.get("SmtpUseTls"):
                    s.starttls(context=self._tls("Smtp"))
                if m.get("SmtpUseAuth"):
                    usuario, clave = m.get("SmtpUserName") or self.correo, self._clave("smtp-password")
                    s.ehlo()
                    if self.oauth:
                        s.auth("XOAUTH2", lambda _=None: self._xoauth2(usuario, clave).decode())
                    else:
                        s.login(usuario, clave)
                s.send_message(msg)
        except (OSError, smtplib.SMTPException) as e:
            raise ErrorCorreo(f"No se pudo enviar: {e}") from None
        # Desde aquí el mensaje ya ha salido: un fallo al guardar la copia no debe parecer que no se envió
        try:
            self._tras_enviar(msg, borrador)
        except (OSError, imaplib.IMAP4.error, ErrorCorreo) as e:
            x = ErrorCorreo(f"Enviado, pero no se pudo guardar la copia: {e}")
            x.enviado = True
            raise x from None

    def _tras_enviar(self, msg, borrador):
        # Gmail guarda él solo lo enviado; en los demás hay que dejar la copia
        con = self.conectar()
        if "enviados" in self.carpetas and not self.gmail:
            con.append(f'"{self.carpetas["enviados"]}"', "(\\Seen)", None, msg.as_bytes())
        if borrador:
            self.borrar_borrador(borrador)


def _texto(parte):
    try:
        return parte.get_content()
    except (LookupError, KeyError, ValueError):
        return (parte.get_payload(decode=True) or b"").decode("utf-8", "replace")


def quitar_html(h):
    h = re.sub(r"(?is)<(style|script|head|title)\b.*?(</\1>|$)", " ", h)
    return html.unescape(re.sub(r"(?s)<[^>]*(>|$)", " ", h))


def resumen(e):
    p = e.get_body(("plain", "html")) if not e.is_multipart() or e.get_body(("plain", "html")) else None
    if p is None:
        return ""
    t = _texto(p)
    if p.get_content_type() == "text/html":
        t = quitar_html(t)
    t = "\n".join(x for x in t.splitlines() if not x.startswith(">"))
    return " ".join(t.split())[:220]


class Contenido:
    def __init__(self, e):
        h, t = e.get_body(("html",)), e.get_body(("plain",))
        self.html = _texto(h) if h else None
        self.texto = _texto(t) if t else quitar_html(self.html or "")
        self.adjuntos = [(a.get_filename() or "adjunto", a.get_payload(decode=True) or b"")
                         for a in e.iter_attachments()]
        self.cc = getaddresses([str(e.get("Cc", ""))]) if e.get("Cc") else []
        self.remotas = bool(self.html and re.search(r"(?i)<img[^>]+src=[\"']?https?:", self.html))
