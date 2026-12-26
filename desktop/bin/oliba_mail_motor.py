"""Motor de Correo: cuentas del sistema (gnome-online-accounts), IMAP y SMTP.

No guarda contraseñas: las pide al servicio de cuentas cada vez que se conecta.
"""
import base64
import collections
import datetime
import email
import email.policy
import hashlib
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

import oliba_idioma  # noqa: E402,F401  (antes de leer los ajustes, los traslada si aún están con el nombre antiguo)
from oliba_cuentas import renovar_servicio  # noqa: E402

BUS = "org.gnome.OnlineAccounts"
RAIZ = "/org/gnome/OnlineAccounts"
IF = BUS + "."
POR_PAGINA = 50
PEDIR = "UID FLAGS INTERNALDATE BODYSTRUCTURE BODY.PEEK[]<0.6000>"

CARPETAS = [("recibidos", "Recibidos"), ("destacados", "Destacados"), ("enviados", "Enviados"),
            ("borradores", "Borradores"), ("archivo", "Archivados"), ("spam", "Spam"), ("papelera", "Papelera")]
TOPE_ADJUNTOS = 25 * 1024 * 1024   # lo que admiten Gmail y la mayoría de proveedores
# Gmail reparte solo la bandeja de entrada; estas dos se enseñan aparte
CATEGORIAS = [("promociones", "Promociones", "promotions"), ("social", "Social", "social")]
USO = {"\\sent": "enviados", "\\drafts": "borradores", "\\junk": "spam", "\\trash": "papelera",
       "\\archive": "archivo", "\\all": "todo", "\\flagged": "destacados"}


AJUSTES = os.path.expanduser("~/.config/oliba-mail/ajustes.json")
SALIDA = os.path.expanduser("~/.local/share/oliba-mail/salida")


CACHE = os.path.expanduser("~/.cache/oliba-mail/listas")
REGLAS_VISTO = os.path.expanduser("~/.local/state/oliba-mail/reglas.json")
GENERAL = {"avisos": True, "cada": 5, "conversaciones": True, "compacta": False, "vista_previa": True,
           "leido_al_abrir": True, "separar": True, "imagenes": False, "imagenes_de": [],
           "lectura": "no", "lectura_tam": {}, "tras_mover": "lista", "defecto": "", "deshacer": 8, "corrector": True}
# Lo que puede mirar una regla: clave -> (texto, criterio de búsqueda IMAP)
CAMPOS = {"de": ("El remitente", "FROM"), "para": ("El destinatario", "TO"), "asunto": ("El asunto", "SUBJECT")}


class ErrorCorreo(Exception):
    pass


class ErrorPermiso(ErrorCorreo):
    """El equipo no tiene un permiso válido: hay que volver a iniciar sesión en la cuenta."""


def leer_ajustes():
    """firmas {correo: texto}, etiquetas {nombre: color}, plantillas [{nombre, texto}], general (GENERAL),
    cuentas {correo: {nombre, avisos, color}} y reglas [{cuenta, campo, valor, accion, destino, nombre}]"""
    try:
        with open(AJUSTES, encoding="utf-8") as f:
            a = json.load(f)
    except (OSError, ValueError):
        a = {}
    # las primeras reglas solo sabían mover por remitente
    reglas = [g if "campo" in g else {"cuenta": g.get("cuenta"), "campo": "de", "valor": g.get("de", ""), "accion": "mover",
                                      "destino": g.get("carpeta", ""), "nombre": g.get("nombre", "")}
              for g in a.get("reglas") or []]
    return {"firmas": a.get("firmas") or {}, "reglas": reglas, "etiquetas": a.get("etiquetas") or {},
            "plantillas": a.get("plantillas") or [], "cuentas": a.get("cuentas") or {},
            "general": {**GENERAL, **(a.get("general") or {})}}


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
    msg["X-Oliba-Cuenta"] = cuenta.correo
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
                        str(e["X-Oliba-Cuenta"]), e))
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
            c = next((c for c in cs if c.correo == str(e["X-Oliba-Cuenta"])), None)
            if c:
                del e["X-Oliba-Cuenta"]
                c.guardar_borrador(e)
                os.unlink(ruta)
                fallos.append(f"«{e['Subject'] or 'Sin asunto'}» quizá no se envió: está en Borradores")
    for ruta, cuando, correo, e in programados():
        c = next((c for c in cs if c.correo == correo), None)
        if cuando > ahora or c is None or not tomar_programado(ruta):
            continue
        del e["X-Oliba-Cuenta"]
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
        if (Gio.DBusError.get_remote_error(e) or "").endswith(".Error.NotAuthorized"):
            raise ErrorPermiso("Hay que volver a iniciar sesión") from None
        raise ErrorCorreo(e.message.split(":", 2)[-1].strip()) from None


def cuentas():
    """Cuentas del sistema con el correo encendido."""
    renovar_servicio()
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


# --- etiquetas ---
# En Gmail son las suyas de verdad. En los demás servidores van como palabras clave IMAP, que se guardan con
# el mensaje y lo siguen al archivarlo. El servidor no distingue mayúsculas y solo admite signos sencillos:
# por eso el nombre va codificado («Año» es et_=41=C3=B1o).
def _a_marca(nombre):
    return "et_" + re.sub(r"[^a-z0-9_-]", lambda x: "".join(f"={b:02X}" for b in x[0].encode()), nombre)


def _de_marca(marca):
    if not marca.lower().startswith("et_"):
        return None
    try:
        return re.sub(r"(?:=[0-9a-f]{2})+", lambda x: bytes.fromhex(x[0].replace("=", "")).decode(), marca[3:].lower())
    except UnicodeDecodeError:
        return None


def nombre_etiqueta(texto):
    """El nombre tal como se puede guardar en el servidor."""
    return " ".join(texto.replace('"', "'").replace("\\", "-").split())


def cabe_etiqueta(nombre):
    return len(_a_marca(nombre)) <= 50   # el máximo de Dovecot, el servidor más extendido


def _etiquetas_gmail(attrs):
    """Separa las etiquetas de X-GM-LABELS del resto de la respuesta. Las que empiezan por \\ son de Gmail."""
    x = re.search(rb'X-GM-LABELS \(((?:"(?:\\.|[^"\\])*"|[^()"])*)\)', attrs)
    if not x:
        return [], attrs
    crudas = [re.sub(rb"\\(.)", rb"\1", a) if a else b for a, b in re.findall(rb'"((?:\\.|[^"\\])*)"|([^\s"]+)', x[1])]
    return ([_utf7(c.decode("utf-8", "replace")) for c in crudas if c and not c.startswith(b"\\")],
            attrs[:x.start()] + attrs[x.end():])


class Mensaje:
    __slots__ = ("cuenta", "carpeta", "uid", "de", "de_correo", "para", "asunto", "fecha", "resumen",
                 "leido", "destacado", "adjuntos", "id", "hilo", "raiz", "etiquetas")


class Cuenta:
    def __init__(self, path, c, m, oauth):
        self.path, self.m, self.oauth = path, m, oauth
        self.correo = m.get("EmailAddress") or c.get("PresentationIdentity", "")
        self.nombre = m.get("Name") or ""
        self.con = None
        self.carpetas = {}
        self.abierta, self.gmail, self.puede, self.propias = None, False, [], []
        self.etiquetas = frozenset()   # las que se sabe que existen en esta cuenta
        self.vistos = {}   # carpeta -> (validez, {uid: Mensaje}): lo ya bajado no se vuelve a pedir
        self.leidos = collections.OrderedDict()   # últimos mensajes abiertos
        self.leer_cache()

    # --- conexión ---
    def _clave(self, cual):
        if self.oauth:
            _dbus(self.path, IF + "Account", "EnsureCredentials")   # renueva el permiso si ha caducado
            return _dbus(self.path, IF + "OAuth2Based", "GetAccessToken")[0]
        # Con contraseña no hay nada que renovar: EnsureCredentials entraría en los dos servidores solo para probar
        try:
            return _dbus(self.path, IF + "PasswordBased", "GetPassword", GLib.Variant("(s)", (cual,)))[0]
        except ErrorCorreo:   # solo falla si no está en el depósito de claves
            raise ErrorPermiso("Hay que volver a iniciar sesión") from None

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
            try:
                usuario, clave = m["ImapUserName"], self._clave("imap-password")
            except ErrorPermiso:
                raise ErrorPermiso(f"Hay que volver a iniciar sesión en {self.correo}") from None
            if self.oauth:
                con.authenticate("XOAUTH2", lambda _: self._xoauth2(usuario, clave))
            else:
                con.login(usuario, clave)
        except (OSError, imaplib.IMAP4.error) as e:
            if "AUTHENTICATIONFAILED" in str(e):   # contraseña cambiada o permiso retirado
                raise ErrorPermiso(f"Hay que volver a iniciar sesión en {self.correo}") from None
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
            self.carpetas.update({k: "INBOX" for k, *_ in CATEGORIAS})
            self.etiquetas = frozenset(n for _, n in self.propias)   # en Gmail, cada carpeta es una etiqueta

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

    def etiquetar(self, ms, nombre, si):
        """Pone o quita una etiqueta a varios mensajes de esta cuenta."""
        for carpeta in dict.fromkeys(m.carpeta for m in ms):
            self._poner_etiqueta(carpeta, ",".join(m.uid for m in ms if m.carpeta == carpeta), nombre, si)

    def _poner_etiqueta(self, carpeta, uids, nombre, si):
        self.conectar()
        if self.gmail:
            if si and nombre not in self.etiquetas:
                self.crear_carpeta(nombre)
            orden, valor = "X-GM-LABELS", f'("{_a_utf7(nombre)}")'
        else:
            orden, valor = "FLAGS", f"({_a_marca(nombre)})"
        con = self._abrir(carpeta)
        if si and not self.gmail and not self.admite:
            raise ErrorCorreo(f"El servidor de {self.correo} no admite etiquetas")
        r, d = con.uid("STORE", uids, ("+" if si else "-") + orden, valor)
        if r != "OK":
            raise ErrorCorreo(f"No se pudo etiquetar: {d[0].decode(errors='replace')}")
        if si:
            self.etiquetas |= {nombre}

    def cambiar_etiqueta(self, viejo, nuevo=None):
        """Le cambia el nombre en todo el correo; sin nombre nuevo, la elimina. Los mensajes no se borran."""
        con = self.conectar()
        if self.gmail:
            if viejo not in self.etiquetas:
                return
            real = _a_utf7(viejo)
            if self.abierta == real:
                self._abrir("recibidos")
            r, d = con.rename(f'"{real}"', f'"{_a_utf7(nuevo)}"') if nuevo else con.delete(f'"{real}"')
            if r != "OK":
                raise ErrorCorreo(f"No se pudo cambiar la etiqueta: {d[0].decode(errors='replace')}")
            self._listar_carpetas()
            return
        for carpeta in self._con_etiquetas() + ["spam", "papelera"]:
            con = self._abrir(carpeta)
            uids = (con.uid("SEARCH", "KEYWORD", _a_marca(viejo))[1][0] or b"").split() if con else []
            if uids:
                uids = b",".join(uids).decode()
                for orden, n in (("+FLAGS", nuevo), ("-FLAGS", viejo)):
                    if n and con.uid("STORE", uids, orden, f"({_a_marca(n)})")[0] != "OK":
                        raise ErrorCorreo("No se pudo cambiar la etiqueta")
        self.etiquetas = self.etiquetas - {viejo} | ({nuevo} if nuevo else set())

    def _con_etiquetas(self):
        """Carpetas donde se buscan los mensajes con una etiqueta: todas menos spam y papelera."""
        return ["recibidos", "enviados", "borradores", "archivo"] + [k for k, _ in self.propias]

    def vaciar(self, carpeta):
        """Borra para siempre lo que hay en la papelera o en spam."""
        if carpeta not in ("papelera", "spam"):
            raise ErrorCorreo("Solo se pueden vaciar la papelera y el spam")
        con = self._abrir(carpeta)
        if con and con.uid("SEARCH", "ALL")[1][0]:
            con.uid("STORE", "1:*", "+FLAGS.SILENT", "(\\Deleted)")
            con.expunge()

    def aplicar_reglas(self):
        """Aplica las reglas de esta cuenta a la bandeja de entrada. Devuelve a cuántos mensajes ha afectado."""
        reglas = [g for g in leer_ajustes()["reglas"] if g.get("cuenta") == self.correo and g.get("campo") in CAMPOS
                  and g.get("valor", "").strip()]
        if not reglas:
            return 0
        n, con = 0, self._abrir("recibidos")
        try:
            with open(REGLAS_VISTO, encoding="utf-8") as f:
                visto = json.load(f)
        except (OSError, ValueError):
            visto = {}
        # Las que marcan solo miran cada mensaje una vez: si luego se cambia a mano, se respeta. Y van antes de mover
        ultimo = max([0] + [int(x) for x in (con.uid("SEARCH", "UID", "*")[1][0] or b"").split()])
        antes = json.dumps(visto)
        for g in sorted(reglas, key=lambda g: g["accion"] == "mover"):
            clave = "|".join((self.correo, g["campo"], g["valor"], g["accion"], g["destino"]))
            validez, desde = visto.get(clave) or (self.validez_abierta, 0)
            if g["accion"] == "mover" or validez != self.validez_abierta:
                desde = 0
            con = self._abrir("recibidos")
            con.literal = g["valor"].encode()
            r, d = con.uid("SEARCH", "CHARSET", "UTF-8", "UNDELETED", "UID", f"{desde + 1}:*", CAMPOS[g["campo"]][1])
            uids = [u for u in (d[0] or b"").decode().split() if int(u) > desde] if r == "OK" else []
            if uids:
                self._aplicar(g, uids)
                n += len(uids)
            if g["accion"] != "mover" and r == "OK":
                visto[clave] = [self.validez_abierta, max(ultimo, desde)]
        if json.dumps(visto) != antes:
            _escribir(REGLAS_VISTO, json.dumps(visto).encode())
        return n

    def _aplicar(self, g, uids):
        con, juntos = self.con, ",".join(uids)
        if g["accion"] == "etiquetar":
            self._poner_etiqueta("recibidos", juntos, g["destino"], True)
            return
        if g["accion"] == "mover":
            real = self._real(g["destino"])
            if not real or "MOVE" not in self.puede:
                return
            r, d = con.uid("MOVE", juntos, f'"{real}"')
        else:
            r, d = con.uid("STORE", juntos, "+FLAGS", "(\\Seen)" if g["accion"] == "leido" else "(\\Flagged)")
        if r != "OK":
            raise ErrorCorreo(f"Regla de «{g['valor']}»: {d[0].decode(errors='replace')}")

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
            self.validez_abierta = (con.response("UIDVALIDITY")[1][0] or b"").decode()
            self.admite = b"\\*" in b" ".join(x or b"" for x in con.response("PERMANENTFLAGS")[1])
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
        d = con.uid("FETCH", ",".join(map(str, uids[-20:])), f"({PEDIR})")[1]
        return [self._cabecera("recibidos", x) for x in self._juntar(d)], ultimo

    def sin_leer(self):
        con = self.conectar()
        if self._separa():
            con = self._abrir("recibidos")
            d = con.uid("SEARCH", "UNSEEN", "UNDELETED", "X-GM-RAW", self._sin_categorias())[1]
            return len((d[0] or b"").split())
        d = con.status('"INBOX"', "(UNSEEN)")[1][0].decode()
        return int(re.search(r"UNSEEN (\d+)", d)[1])

    def _separa(self):
        return self.gmail and leer_ajustes()["general"]["separar"]

    @staticmethod
    def _sin_categorias():
        return '"' + " ".join("-category:" + g for _, _, g in CATEGORIAS) + '"'

    def buscar(self, texto, limite=POR_PAGINA):
        """Busca en todo el correo (recibido, enviado y archivado), no solo en la carpeta abierta."""
        self.conectar()
        ms, total = [], 0
        for carpeta in (["todo"] if self.gmail else ["recibidos", "enviados", "archivo"]):
            l, n = self.listar(carpeta, texto, limite)
            ms, total = ms + l, total + n
        return ms, total

    def listar(self, carpeta, buscar="", limite=POR_PAGINA, filtro=""):
        """La clave de una etiqueta es «#nombre»: reúne sus mensajes, estén en la carpeta que estén."""
        etiqueta = carpeta[1:] if carpeta.startswith("#") else ""
        if etiqueta:
            self.conectar()
            if not self.gmail:
                ms, total = [], 0
                for k in self._con_etiquetas():
                    l, n = self._listar(k, buscar, limite, filtro, ["KEYWORD", _a_marca(etiqueta)])
                    ms, total = ms + l, total + n
                return sorted(ms, key=lambda m: m.fecha, reverse=True)[:limite], total
            return self._listar("todo", buscar, limite, filtro, ["X-GM-LABELS", f'"{_a_utf7(etiqueta)}"'])
        return self._listar(carpeta, buscar, limite, filtro, [])

    def _listar(self, carpeta, buscar, limite, filtro, ademas):
        categoria = next((g for k, _, g in CATEGORIAS if k == carpeta), None)
        if categoria:
            self.conectar()
            if not self._separa():
                return [], 0
        con = self._abrir("recibidos" if categoria else carpeta)
        if con is None:
            return [], 0
        crit = ["UNDELETED"] + ademas + (["FLAGGED"] if carpeta == "destacados" else [])
        if filtro == "sin_leer":
            crit.append("UNSEEN")
        elif filtro == "adjuntos":
            crit += ["HEADER", "Content-Type", "multipart/mixed"]
        if categoria:
            crit += ["X-GM-RAW", f'"category:{categoria}"']
        elif carpeta == "recibidos" and self._separa():
            crit += ["X-GM-RAW", self._sin_categorias()]
        if self.gmail and carpeta == "archivo":
            crit += ["X-GM-RAW", '"-in:inbox -in:sent -in:drafts"']
        if buscar:
            con.literal = buscar.encode()
            # en Gmail, su propio buscador: es inmediato y entiende «from:», «has:attachment»…
            d = con.uid("SEARCH", "CHARSET", "UTF-8", *crit, "X-GM-RAW" if self.gmail else "TEXT")[1]
        else:
            d = con.uid("SEARCH", *crit)[1]
        uids = (d[0] or b"").split()
        total, uids = len(uids), uids[-limite:]
        if not uids:
            return [], 0
        uids = [u.decode() for u in uids]
        validez, antes = self.vistos.get(carpeta) or (None, {})
        if validez != self.validez_abierta:
            antes = {}
        extra = "X-GM-THRID X-GM-LABELS " if self.gmail else ""
        # De lo ya bajado solo puede haber cambiado si está leído, destacado o etiquetado
        ya, faltan = [u for u in uids if u in antes], [u for u in uids if u not in antes]
        ahora = {}
        if ya:
            for attrs in self._juntar_marcas(con.uid("FETCH", ",".join(ya), f"(UID FLAGS {extra.strip()})".replace(" )", ")"))[1]):
                uid = re.search(rb"\bUID (\d+)", attrs)
                if uid and uid[1].decode() in antes:
                    m = ahora[uid[1].decode()] = antes[uid[1].decode()]
                    self._marcas(m, attrs)
        if faltan:
            for x in self._juntar(con.uid("FETCH", ",".join(faltan), f"({extra}{PEDIR})")[1]):
                m = self._cabecera(carpeta, x)
                ahora[m.uid] = m
        guarda = dict(list({**antes, **ahora}.items())[-500:]) if buscar or filtro else ahora
        self.vistos[carpeta] = (self.validez_abierta, guarda)
        if carpeta == "recibidos" and not buscar and not filtro and faltan:
            self.guardar_cache()
        return [ahora[u] for u in reversed(uids) if u in ahora], total

    @staticmethod
    def _juntar_marcas(datos):
        """Una entrada por mensaje de una respuesta FETCH sin contenido; las etiquetas raras llegan como texto suelto."""
        res, sigue = [], False
        for p in datos:
            if isinstance(p, tuple):
                trozo = re.sub(rb"\{\d+\}$", b"", p[0]) + b'"' + p[1].replace(b"\\", b"\\\\").replace(b'"', b'\\"') + b'"'
            else:
                trozo = p or b""
            if sigue:
                res[-1] += trozo
            elif trozo:
                res.append(trozo)
            sigue = isinstance(p, tuple)
        return res

    # --- lo último visto, para enseñarlo nada más abrir ---
    def _ruta_cache(self):
        return os.path.join(CACHE, hashlib.sha256(self.correo.lower().encode()).hexdigest()[:24] + ".json")

    def guardar_cache(self):
        validez, ms = self.vistos["recibidos"]
        datos = [{k: getattr(m, k) for k in Mensaje.__slots__ if k not in ("cuenta", "fecha")} | {"fecha": m.fecha.isoformat()}
                 for m in list(ms.values())[:POR_PAGINA]]
        try:
            _escribir(self._ruta_cache(), json.dumps({"validez": validez, "mensajes": datos}, ensure_ascii=False).encode())
        except OSError:
            pass

    def leer_cache(self):
        try:
            with open(self._ruta_cache(), encoding="utf-8") as f:
                d = json.load(f)
            ms = {}
            for x in d["mensajes"]:
                m = Mensaje()
                for k in Mensaje.__slots__:
                    setattr(m, k, self if k == "cuenta" else x[k])
                m.fecha = datetime.datetime.fromisoformat(m.fecha)
                m.para = [tuple(p) for p in m.para]
                ms[m.uid] = m
            self.vistos["recibidos"] = (d["validez"], ms)
        except (OSError, ValueError, KeyError, TypeError):
            pass

    @staticmethod
    def _juntar(datos):
        """Une las piezas de cada respuesta FETCH: (atributos, contenido)."""
        res = []
        for p in datos:
            if isinstance(p, tuple):
                if res and not re.match(rb"\d+ \(", p[0]):
                    # lo anterior no era el mensaje, sino un nombre suelto (una etiqueta o un adjunto)
                    suelto = res[-1][1].replace(b"\\", b"\\\\").replace(b'"', b'\\"')
                    res[-1][0] = re.sub(rb"\{\d+\}$", b"", res[-1][0]) + b'"' + suelto + b'"' + p[0]
                else:
                    res.append([p[0], b""])
                res[-1][1] = p[1]
            elif res and p:
                res[-1][0] += b" " + p
        return res

    def _marcas(self, m, attrs):
        """Leído, destacado y etiquetas. Devuelve los atributos sin las etiquetas, que podrían confundir."""
        m.etiquetas, attrs = _etiquetas_gmail(attrs)
        marcas = re.search(rb"FLAGS \(([^)]*)\)", attrs)[1]
        if not self.gmail:
            m.etiquetas = [n for n in map(_de_marca, marcas.decode("ascii", "replace").split()) if n]
            self.etiquetas |= set(m.etiquetas)
        m.etiquetas.sort(key=str.lower)
        marcas = marcas.lower()
        m.leido, m.destacado = b"\\seen" in marcas, b"\\flagged" in marcas
        return attrs

    def _cabecera(self, carpeta, par):
        attrs, crudo = par
        e = email.message_from_bytes(crudo, policy=email.policy.default)
        m = Mensaje()
        m.cuenta, m.carpeta = self, carpeta
        attrs = self._marcas(m, attrs)
        m.uid = re.search(rb"\bUID (\d+)", attrs)[1].decode()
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
        m.raiz = refs[0] if refs else m.id or m.uid
        hilo = re.search(rb"X-GM-THRID (\d+)", attrs)   # en Gmail, las conversaciones son las suyas
        m.hilo = "gmail:" + hilo[1].decode() if hilo else m.raiz
        m.resumen = resumen(e)
        return m

    def leer(self, m, original=False):
        clave = (self._real(m.carpeta) or "INBOX", m.uid)
        if not original and clave in self.leidos:
            self.leidos.move_to_end(clave)
            return self.leidos[clave]
        con = self._abrir(m.carpeta)
        d = con.uid("FETCH", m.uid, "(BODY.PEEK[])")[1]
        crudo = next((x[1] for x in d if isinstance(x, tuple)), None)
        if crudo is None:
            raise ErrorCorreo("Ese mensaje ya no está en el servidor")
        if original:
            return crudo
        k = Contenido(email.message_from_bytes(crudo, policy=email.policy.default))
        if len(crudo) < 1000000:   # los pesados no se guardan: la memoria es lo primero
            self.leidos[clave] = k
            if len(self.leidos) > 12:
                self.leidos.popitem(last=False)
        return k

    # --- cambios ---
    def marcar(self, m, marca, si):
        self._abrir(m.carpeta).uid("STORE", m.uid, "+FLAGS" if si else "-FLAGS", f"({marca})")

    def mover(self, m, destino):
        """Devuelve lo que necesita devolver_a_su_sitio, o None si el servidor no lo dice."""
        con = self._abrir(m.carpeta)
        origen = self.abierta
        if self.gmail and destino == "archivo" and m.carpeta == "todo":
            con.uid("STORE", m.uid, "-X-GM-LABELS", "(\\Inbox)")
            return None, m.uid, None
        real = self._real(destino)
        if not real:
            raise ErrorCorreo(f"{self.correo} no tiene carpeta para eso")
        if "MOVE" not in self.puede:
            raise ErrorCorreo("El servidor no permite mover mensajes")
        con.response("COPYUID")   # olvida el del movimiento anterior
        r, d = con.uid("MOVE", m.uid, f'"{real}"')
        if r != "OK":
            raise ErrorCorreo(str(d))
        nuevo = re.fullmatch(rb"\d+ \d+ (\d+)", con.response("COPYUID")[1][0] or b"")
        return (real, nuevo[1].decode(), origen) if nuevo else None

    def devolver_a_su_sitio(self, movido):
        donde, uid, origen = movido
        con = self._abrir("todo" if donde is None else "=" + donde)
        if donde is None:
            r, d = con.uid("STORE", uid, "+X-GM-LABELS", "(\\Inbox)")
        else:
            r, d = con.uid("MOVE", uid, f'"{origen}"')
        if r != "OK":
            raise ErrorCorreo(f"No se pudo deshacer: {d[0].decode(errors='replace')}")

    # --- envío y borradores ---
    def componer(self, para, asunto, texto, responde=None, cc="", adjuntos=(), con_formato=None, cco=""):
        """adjuntos: rutas de archivo o parejas (nombre, datos)."""
        msg = EmailMessage()
        msg["From"] = formataddr((leer_ajustes()["cuentas"].get(self.correo, {}).get("nombre") or self.nombre,
                                  self.correo))
        for campo, valor in (("To", para), ("Cc", cc), ("Bcc", cco), ("Subject", asunto)):
            if valor.strip():
                msg[campo] = " ".join(valor.split())
        msg["Date"] = format_datetime(datetime.datetime.now().astimezone())
        msg["Message-ID"] = make_msgid(domain=self.correo.rpartition("@")[2])
        if responde:
            msg["In-Reply-To"] = responde.id
            msg["References"] = " ".join(dict.fromkeys([responde.raiz, responde.id]))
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
    @classmethod
    def _partes(cls, e, alternativa=False):
        """(parte, si es otra versión del mismo texto) de cada trozo del mensaje, sin entrar en los mensajes adjuntos."""
        if e.is_multipart() and e.get_content_type() != "message/rfc822":
            for p in e.get_payload():
                yield from cls._partes(p, e.get_content_type() == "multipart/alternative")
        else:
            yield e, alternativa

    def __init__(self, e):
        h, t = e.get_body(("html",)), e.get_body(("plain",))
        self.html = _texto(h) if h else None
        self.texto = _texto(t) if t else quitar_html(self.html or "")
        self.adjuntos, self.incrustadas = [], {}   # incrustadas: las imágenes que van dentro del texto
        for a, alternativa in self._partes(e):
            cid, tipo = str(a.get("Content-ID", "")).strip(" <>"), a.get_content_type()
            if a is h or a is t or alternativa and a.get_content_maintype() == "text" and tipo != "text/calendar":
                continue
            if tipo == "message/rfc822":
                dentro = a.get_payload(0) if a.is_multipart() else None
                self.adjuntos.append((a.get_filename() or "mensaje.eml", dentro.as_bytes() if dentro else b""))
                continue
            datos = a.get_payload(decode=True) or b""
            nombre = a.get_filename() or ("invitación.ics" if tipo == "text/calendar" else
                                          "adjunto" + (mimetypes.guess_extension(tipo) or ""))
            if cid and self.html and a.get_content_maintype() == "image" and "cid:" + cid in html.unescape(self.html):
                self.incrustadas[cid] = (nombre, datos)
            else:
                self.adjuntos.append((nombre, datos))
        self.imagenes = {}   # las de internet ya bajadas
        baja = re.findall(r"<\s*((?:https?|mailto):[^>\s]+)\s*>", str(e.get("List-Unsubscribe", "")))
        self.baja = next((x for x in baja if x.startswith("https:")), baja[0] if baja else "")
        self.cc = getaddresses([str(e.get("Cc", ""))]) if e.get("Cc") else []
        self.cco = getaddresses([str(e.get("Bcc", ""))]) if e.get("Bcc") else []
        self.remotas = bool(self.html and re.search(r"(?i)<img[^>]+src=[\"']?https?:", self.html))
