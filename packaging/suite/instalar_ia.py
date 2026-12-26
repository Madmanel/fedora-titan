"""Descarga los programas oficiales de Claude y ChatGPT desde ConnorAi, para no tener que instalarlos aparte.

Usa el instalador que publica cada empresa, sin modificar nada: ellos comprueban la firma de lo que bajan. Todo va
a la carpeta del usuario, sin contraseña. ConnorAi no los lleva dentro: la licencia de Claude Code no lo permite."""
import os
import signal
import subprocess
import tempfile
import threading
import urllib.request
from pathlib import Path

import cuentas
import termia as T
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout

INSTALADOR = {"claude": "https://claude.ai/install.sh", "codex": "https://chatgpt.com/codex/install.sh"}
EMPRESA = {"claude": "Anthropic", "codex": "OpenAI"}


class Instalacion:
    """Una descarga en marcha. ejecutar() devuelve "" si ha ido bien, o el motivo del fallo."""

    def __init__(self, cmd: str) -> None:
        self.cmd, self.proc, self.cancelada = cmd, None, False

    def _bajar(self) -> bytes:
        pet = urllib.request.Request(INSTALADOR[self.cmd], headers={"User-Agent": "curl/8"})
        with urllib.request.urlopen(pet, timeout=30, context=T.ssl_context()) as r:
            if not r.geturl().startswith("https://"):
                raise OSError("la dirección no es segura")
            return r.read(2_000_000)

    def ejecutar(self) -> str:
        try:
            guion = self._bajar()
        except OSError as e:
            return f"No se ha podido conectar con {EMPRESA[self.cmd]}: {getattr(e, 'reason', e)}"
        if not guion.startswith(b"#!"):
            return f"{EMPRESA[self.cmd]} no ha devuelto el instalador. Prueba más tarde."
        env = cuentas.entorno(self.cmd, en=None)
        env.pop(cuentas.VARIABLES[self.cmd], None)      # el programa va en su sitio, no en la cuenta de ConnorAi
        env["PATH"] = f"{Path.home() / '.local/bin'}:{env.get('PATH', '/usr/bin')}"     # así no toca ~/.bashrc
        env["CODEX_NON_INTERACTIVE"] = "1"
        with tempfile.TemporaryDirectory(prefix="connorai_ia_") as d:
            f = Path(d) / "instalar.sh"
            f.write_bytes(guion)
            if self.cancelada:
                return "cancelada"
            try:
                self.proc = subprocess.Popen(["bash", str(f)], cwd=d, env=env, stdin=subprocess.DEVNULL,
                                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                             encoding="utf-8", errors="replace", start_new_session=True)
            except OSError as e:
                return str(e)
            if self.cancelada:
                self.cancelar()
            salida = self.proc.communicate()[0]
        if self.cancelada:
            return "cancelada"
        if self.proc.returncode or not cuentas.programa(self.cmd):
            ultima = next((x.strip() for x in reversed(salida.splitlines()) if x.strip()), "sin detalles")
            return f"La descarga no ha terminado bien: {ultima[:200]}"
        return ""

    def cancelar(self) -> None:
        self.cancelada = True
        if self.proc is not None and self.proc.poll() is None:
            try:
                os.killpg(self.proc.pid, signal.SIGTERM)
            except OSError:
                pass


class DialogoInstalar(QDialog):
    """Pregunta antes de descargar y enseña que está en marcha."""
    lista = Signal(str)

    def __init__(self, parent, cmd: str) -> None:
        super().__init__(parent)
        self.cmd, self.inst = cmd, None
        nombre, prog = cuentas.NOMBRES[cmd], cuentas.PROGRAMAS[cmd]
        self.setWindowTitle(f"Preparar {nombre}")
        self.setFixedWidth(500)
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 16, 20, 16)
        v.setSpacing(12)
        self.txt = QLabel(f"Para usar tu cuenta de {nombre}, ConnorAi necesita un componente oficial de {EMPRESA[cmd]} "
                          f"({prog}). Se descarga una sola vez, ocupa unos 400 MB y no tendrás que abrirlo nunca.")
        self.txt.setWordWrap(True)
        v.addWidget(self.txt)
        self.barra = QProgressBar()
        self.barra.setObjectName("limBarra")
        self.barra.setRange(0, 0)
        self.barra.setTextVisible(False)
        self.barra.setFixedHeight(6)
        self.barra.hide()
        v.addWidget(self.barra)
        self.msg = QLabel()
        self.msg.setObjectName("mensaje")
        self.msg.setProperty("tipo", "err")
        self.msg.setWordWrap(True)
        self.msg.hide()
        v.addWidget(self.msg)
        fila = QHBoxLayout()
        fila.addStretch(1)
        b = QPushButton("Cancelar")
        b.setObjectName("secundario")
        b.setAutoDefault(False)
        b.clicked.connect(self.reject)
        fila.addWidget(b)
        self.b_bajar = QPushButton("Descargar")
        self.b_bajar.setObjectName("primario")
        self.b_bajar.setDefault(True)
        self.b_bajar.clicked.connect(self.descargar)
        fila.addWidget(self.b_bajar)
        v.addLayout(fila)
        self.lista.connect(self._terminada)

    def showEvent(self, e) -> None:  # noqa: N802
        super().showEvent(e)
        self._ajustar()

    def _ajustar(self) -> None:
        for x in (self.txt, self.msg):
            x.setMinimumHeight(x.heightForWidth(460) if x.text() else 0)     # si no, el texto sale cortado
        self.adjustSize()

    def descargar(self) -> None:
        self.b_bajar.setEnabled(False)
        self.b_bajar.setText("Descargando…")
        self.msg.hide()
        self.barra.show()
        self._ajustar()
        self.inst = inst = Instalacion(self.cmd)

        def work():
            r = inst.ejecutar()
            try:
                self.lista.emit(r)
            except RuntimeError:
                pass    # la ventana ya se ha cerrado
        threading.Thread(target=work, daemon=True).start()

    def _terminada(self, error: str) -> None:
        if self.inst is None or self.inst.cancelada:
            return
        self.inst = None
        if not error:
            self.accept()
            return
        self.barra.hide()
        self.msg.setText(f"× {error}")
        self.msg.show()
        self.b_bajar.setEnabled(True)
        self.b_bajar.setText("Reintentar")
        self._ajustar()

    def done(self, r: int) -> None:
        if self.inst is not None:
            self.inst.cancelar()
        super().done(r)


def asegurar(parent, cmd: str) -> bool:
    """True si el programa ya está, o si se acaba de descargar."""
    return bool(cuentas.programa(cmd)) or DialogoInstalar(parent, cmd).exec() == QDialog.DialogCode.Accepted
