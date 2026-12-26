"""Instalar paquetes con permisos de administrador, contando el avance: lo común a los ayudantes de
«Primeros pasos» y de la página «Hardware». Sin Qt.

Escribe un aviso JSON por línea y atiende «cancelar» por la entrada hasta que empieza a cambiar el
sistema. Si la ventana desaparece, termina lo que tenga entre manos."""
import fcntl
import json
import os
import pty
import re
import select
import signal
import struct
import subprocess
import sys
import tempfile
import termios
import urllib.request

import oliba_idioma

ENTORNO = {"PATH": "/usr/sbin:/usr/bin", "HOME": "/root", "LC_ALL": "C.UTF-8", "TERM": "xterm"}
FUSION = "https://mirrors.rpmfusion.org/{0}/fedora/rpmfusion-{0}-release-{1}.noarch.rpm"
CLAVE = "/usr/share/distribution-gpg-keys/rpmfusion/RPM-GPG-KEY-rpmfusion-{0}-fedora-{1}"
SENALES = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP, signal.SIGPIPE)
AYUDANTE_APT = "/usr/libexec/oliba-apt-helper"    # el de la Tienda; solo existe en Debian
SIN_RED = "No se ha podido descargar. Comprueba la conexión y vuelve a intentarlo."


class Fallo(Exception):
    pass


class Cancelado(Exception):
    pass


def decir(**k):
    try:
        sys.stdout.write(json.dumps(k) + "\n")
        sys.stdout.flush()
    except OSError:          # la ventana ya no está
        pass


class Entrada:
    """Órdenes de la ventana. Sin ventana no se puede cancelar: se acaba lo empezado."""

    def __init__(self):
        self.abierta, self.cancelado = True, False

    def leer(self):
        d = os.read(0, 1024)
        self.abierta = bool(d)
        self.cancelado = self.cancelado or b"cancelar" in d

    def mirar(self):
        while self.abierta and select.select([0], [], [], 0)[0]:
            self.leer()
        if self.cancelado:
            raise Cancelado


class Instalador:
    def __init__(self, cosas, entrada, registro):
        self.cosas, self.entrada, self.registro = cosas, entrada, registro
        self.que, self.previo, self.tope = "", None, 0

    # ---- avance: cada cosa ocupa su parte de la barra; dentro, 80 % descargar y 20 % instalar

    def avisar(self, texto, parte, cancelable):
        """parte: de 0 a 1 dentro de lo que se instala ahora; None si no se sabe."""
        total = None if parte is None else round((self.cosas.index(self.que) + parte) / len(self.cosas), 3)
        if total is not None:
            total = self.tope = max(self.tope, total)          # dnf descubre pasos nuevos sobre la marcha
        aviso = dict(que=self.que, estado="ahora", texto=texto, parte=total, cancelable=cancelable)
        if aviso != self.previo:
            self.previo = aviso
            decir(**aviso)

    # ---- órdenes

    def rpm(self, *args):
        r = subprocess.run(args, env=ENTORNO, stdin=subprocess.DEVNULL, stdout=self.registro,
                           stderr=subprocess.STDOUT)
        return r.returncode == 0

    def dnf(self, *args, texto=""):
        """dnf5 en un pseudoterminal: solo así dice cuánto lleva descargado. Devuelve su salida si falla.
        Con «texto» solo se enseña ese texto y no se puede cancelar."""
        if not texto:
            self.entrada.mirar()
        self.avisar(texto or "Preparando…", None, not texto)
        pid, fd = pty.fork()
        if pid == 0:
            for s in SENALES:
                signal.signal(s, signal.SIG_DFL)
            os.execve("/usr/bin/dnf5", ["dnf5", "-y", "--setopt=install_weak_deps=False", *args], ENTORNO)
        fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 50, 200, 0, 0))
        todo, fase, desde, avisado = "", "preparar", 0, False
        while True:
            listos = select.select([fd] + ([0] if self.entrada.abierta else []), [], [])[0]
            if 0 in listos:
                self.entrada.leer()
            if self.entrada.cancelado and fase != "instalar" and not avisado and not texto:
                avisado = True
                os.kill(pid, signal.SIGINT)
            if fd not in listos:
                continue
            try:
                d = os.read(fd, 65536)
            except OSError:          # el pseudoterminal se cierra así al acabar
                break
            if not d:
                break
            self.registro.write(d)
            todo += d.decode("utf-8", "replace")
            for nueva, senal in (("descargar", "Transaction Summary"), ("instalar", "Running transaction")):
                if fase != nueva and senal in todo[desde:]:
                    fase, desde = nueva, todo.index(senal, desde)
            if texto:
                continue
            cola = todo[max(desde, len(todo) - 4000):]
            if fase == "descargar":
                p = re.findall(r"\x1b\]9;4;1;(\d+)", cola)
                if p:
                    self.avisar(f"Descargando, {p[-1]} %", int(p[-1]) / 125, True)
            elif fase == "instalar":
                p = re.findall(r"\[(\d+)/(\d+)\]", cola)
                self.avisar("Instalando…", 0.8 + (int(p[-1][0]) / int(p[-1][1]) / 5 if p else 0), False)
        os.close(fd)
        rc = os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])
        if rc and avisado:
            raise Cancelado
        return "" if rc == 0 else todo

    @staticmethod
    def motivo(salida):
        """Explica en una frase por qué no ha podido dnf."""
        s = salida.lower()
        if re.search(r"needs? .* more space|no space left|not enough (free )?space", s):
            return "No queda sitio en el disco. Libera espacio y vuelve a intentarlo."
        if re.search(r"curl error|librepo error|failed to download|cannot download|could not resolve|timed out", s):
            return SIN_RED
        if re.search(r"signature|openpgp|gpg", s):
            return "La firma de lo descargado no es válida y no se ha instalado. Vuelve a intentarlo más tarde."
        return "Ahora mismo no está disponible para esta versión del sistema. Vuelve a intentarlo más tarde."

    def rpm_fusion(self):
        """Añade RPM Fusion. Su clave viene de un paquete de Fedora: no se fía de lo que descarga."""
        faltan = [r for r in ("free", "nonfree") if not self.rpm("rpm", "-q", f"rpmfusion-{r}-release")]
        if not faltan:
            return
        self.avisar("Preparando…", None, True)
        version = subprocess.run(["rpm", "-E", "%fedora"], env=ENTORNO, capture_output=True, text=True).stdout.strip()
        with tempfile.TemporaryDirectory(prefix="oliba-") as d:
            rutas = []
            for r in faltan:
                self.entrada.mirar()
                rutas.append(os.path.join(d, r + ".rpm"))
                try:
                    with urllib.request.urlopen(FUSION.format(r, version), timeout=30) as web, \
                            open(rutas[-1], "wb") as fh:
                        fh.write(web.read(5_000_000))
                except OSError as e:
                    self.registro.write(f"{r}: {e}\n".encode())
                    raise Fallo(SIN_RED) from e
                if not self.rpm("rpmkeys", "--import", CLAVE.format(r, version)):
                    raise Fallo("Falta la clave de RPM Fusion en el sistema. Actualízalo y vuelve a intentarlo.")
            if not self.rpm("rpm", "-U", "--define", "_pkgverify_level signature", *rutas):
                raise Fallo("No se ha podido añadir RPM Fusion. Vuelve a intentarlo más tarde.")

    def todo(self):
        bien = True
        for self.que in self.cosas:
            self.entrada.mirar()
            try:
                getattr(self, self.que)()
                decir(que=self.que, estado="hecho")
            except Fallo as e:
                bien = False
                decir(que=self.que, estado="mal", error=str(e))
        return bien


class InstaladorApt(Instalador):
    """Lo mismo en Debian. Los paquetes los pone y los quita el ayudante de la Tienda, que no deja que
    por el camino se vayan otros programas."""
    entorno = {"DEBIAN_FRONTEND": "noninteractive"}

    def esperar(self, orden, linea=None, cancelable=True):
        """Ejecuta una orden y devuelve su código y lo que escribe. Con «linea», se le pasa cada una
        y se cancela por la entrada de la orden; sin ella, con una señal."""
        if cancelable:
            self.entrada.mirar()
        proc = subprocess.Popen(orden, env={**ENTORNO, **self.entorno}, stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE,
                                stderr=self.registro if linea else subprocess.STDOUT,
                                preexec_fn=lambda: [signal.signal(s, signal.SIG_DFL) for s in SENALES])
        resto, todo, avisado = b"", b"", False
        while True:
            listos = select.select([proc.stdout] + ([0] if self.entrada.abierta else []), [], [])[0]
            if 0 in listos:
                self.entrada.leer()
            if self.entrada.cancelado and cancelable and not avisado:
                avisado = True
                if linea:
                    try:
                        proc.stdin.write(b"cancelar\n")
                        proc.stdin.flush()
                    except OSError:
                        pass
                else:
                    proc.terminate()
            if proc.stdout not in listos:
                continue
            d = os.read(proc.stdout.fileno(), 65536)
            if not d:
                break
            self.registro.write(d)
            todo += d
            if linea:
                *lineas, resto = (resto + d).split(b"\n")
                for ln in lineas:
                    linea(ln)
        return proc.wait(), todo.decode("utf-8", "replace").lower()

    def listas(self):
        """Renueva las listas de paquetes. Devuelve qué ha ido mal, o nada."""
        rc, salida = self.esperar(["apt-get", "-q", "-o", "DPkg::Lock::Timeout=30", "update"])
        if self.entrada.cancelado:
            raise Cancelado
        if "signature" in salida or "not signed" in salida:
            return self.motivo("signature")
        return SIN_RED if rc or "failed to fetch" in salida else ""

    def apt(self, accion, *paquetes, texto=""):
        """accion: install o remove. Devuelve por qué no ha podido, o nada.
        Con «texto» solo se enseña ese texto y no se puede cancelar."""
        final = {}
        if texto:
            self.avisar(texto, None, False)

        def evento(ln):
            try:
                m = json.loads(ln)
            except ValueError:
                return
            pct = m.get("pct", -1)
            if m.get("event") == "done":
                final.update(m)
            elif m.get("event") == "progress" and pct >= 0 and not texto:
                # El ayudante reparte 70 % para descargar y 30 % para instalar
                if pct < 70:
                    self.avisar(f"Descargando, {pct * 100 // 70} %", pct / 100, True)
                else:
                    self.avisar("Instalando…", pct / 100, False)

        idioma = {"ca": "ca_ES.UTF-8", "en": "en_US.UTF-8"}.get(oliba_idioma.actual(), "es_ES.UTF-8")
        self.esperar([AYUDANTE_APT, accion, idioma, *paquetes], evento, cancelable=not texto)
        if final.get("ok"):
            return ""
        if self.entrada.cancelado and not texto and final.get("cancelado", not final):
            raise Cancelado
        return final.get("message") or self.motivo("")


def sin_dormir(quien):
    """Evita que el equipo se suspenda o se apague a medias."""
    try:
        return subprocess.Popen(["systemd-inhibit", "--what=sleep:shutdown:idle:handle-lid-switch", "--mode=block",
                                 "--who=" + quien, "--why=Instalando programas", "cat"],
                                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                env=ENTORNO)
    except OSError:
        return None


def ejecutar(clase, cosas, quien, ruta_registro):
    """Hace las cosas pedidas y devuelve el código de salida. No se deja cortar a medias."""
    for s in SENALES:
        signal.signal(s, signal.SIG_IGN)
    os.umask(0o022)
    os.chdir("/")
    vela = sin_dormir(quien)
    try:
        with open(ruta_registro, "wb", buffering=0) as registro:
            return 0 if clase(cosas, Entrada(), registro).todo() else 1
    except Cancelado:
        return 130
    finally:
        if vela:
            vela.stdin.close()
            vela.wait()
