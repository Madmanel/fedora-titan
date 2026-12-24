"""Muestra en ConnorAi lo que queda en cada proveedor."""
import queue
import threading
import time

import limites as L
from PySide6.QtCore import QObject, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget


class Limites(QObject):
    """Pregunta en segundo plano, de uno en uno, y recuerda la respuesta un rato."""
    cambiado = Signal(str)

    def __init__(self, padre=None) -> None:
        super().__init__(padre)
        self._datos: dict[tuple, tuple[float, dict]] = {}
        self._cola: queue.Queue = queue.Queue()
        self._pedidos: set[tuple] = set()
        self._vez = 0
        self._cerrojo = threading.Lock()
        self._hilo: threading.Thread | None = None

    @staticmethod
    def _clave(p: dict) -> tuple:
        return p.get("nombre", ""), p.get("url", ""), p.get("clave", "")

    def de(self, p: dict | None) -> dict | None:
        hit = self._datos.get(self._clave(p)) if p else None
        return hit[1] if hit else None

    def pedir(self, proveedores: list[dict], edad: float = 120) -> None:
        with self._cerrojo:
            for p in proveedores:
                k = self._clave(p)
                hit = self._datos.get(k)
                if k in self._pedidos or (hit and time.monotonic() - hit[0] < edad):
                    continue
                self._pedidos.add(k)
                self._cola.put((k, dict(p)))
            if self._pedidos and self._hilo is None:
                self._hilo = threading.Thread(target=self._trabajar, daemon=True)
                self._hilo.start()

    def pendiente(self, p: dict) -> bool:
        return self._clave(p) in self._pedidos

    def olvidar(self) -> None:
        """Al cambiar de cuenta, lo que se sabía (o se estaba preguntando) ya no vale."""
        with self._cerrojo:
            self._vez += 1
            self._datos.clear()

    def _trabajar(self) -> None:
        while True:
            with self._cerrojo:
                try:
                    k, p = self._cola.get_nowait()
                except queue.Empty:
                    self._hilo = None
                    return
                vez = self._vez
            try:
                d = L.consultar(p)
            except Exception as e:
                d = {"lineas": [], "aviso": f"No se ha podido consultar: {e}", "enlace": ""}
            with self._cerrojo:
                if vez != self._vez:            # ha cambiado la cuenta mientras tanto: se vuelve a preguntar
                    self._cola.put((k, p))
                    continue
                self._pedidos.discard(k)
                self._datos[k] = (time.monotonic(), d)
            try:
                self.cambiado.emit(p.get("nombre", ""))
            except RuntimeError:
                return                          # se ha cerrado la ventana


class VistaLimites(QWidget):
    """Barras con lo que queda, en la ficha del proveedor."""
    actualizar = Signal()

    def __init__(self) -> None:
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 8, 0, 2)
        v.setSpacing(4)
        cab = QHBoxLayout()
        self.titulo = QLabel("Te queda")
        cab.addWidget(self.titulo)
        self.aviso = QLabel()
        self.aviso.setObjectName("estado")
        self.aviso.setWordWrap(True)
        cab.addWidget(self.aviso, 1)
        self.b_abrir = QPushButton("Verlo en Google…")
        self.b_abrir.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(self._enlace)))
        self.b = QPushButton("Actualizar")
        self.b.clicked.connect(self.actualizar)
        for b in (self.b_abrir, self.b):
            b.setObjectName("secundario")
            cab.addWidget(b, 0, Qt.AlignmentFlag.AlignVCenter)
        v.addLayout(cab)
        self.caja = QWidget()
        v.addWidget(self.caja)
        self._enlace = ""

    def poner(self, d: dict | None, pendiente: bool) -> None:
        self.b.setEnabled(not pendiente)
        lineas = (d or {}).get("lineas") or []
        self.aviso.setText("Consultando…" if pendiente and not lineas else (d or {}).get("aviso", ""))
        self._enlace = (d or {}).get("enlace", "")
        self.b_abrir.setVisible(bool(self._enlace))
        nueva = QWidget()
        g = QGridLayout(nueva)
        g.setContentsMargins(0, 0, 0, 0)
        g.setHorizontalSpacing(12)
        g.setVerticalSpacing(4)
        g.setColumnStretch(1, 1)
        for i, x in enumerate(lineas):
            g.addWidget(QLabel(x["nombre"]), i, 0)
            if x["queda"] is not None:
                b = QProgressBar()
                b.setObjectName("limBarra")
                b.setProperty("poco", x["queda"] <= 10)
                b.setTextVisible(False)
                b.setFixedHeight(6)
                b.setRange(0, 100)
                b.setValue(x["queda"])
                g.addWidget(b, i, 1, Qt.AlignmentFlag.AlignVCenter)
            g.addWidget(QLabel(x["valor"] or f"{x['queda']} %"), i, 2, Qt.AlignmentFlag.AlignRight)
            r = QLabel(f"Se renueva {x['renueva']}" if x["renueva"] else "")
            r.setObjectName("estado")
            g.addWidget(r, i, 3)
        self.layout().replaceWidget(self.caja, nueva)
        self.caja.hide()
        self.caja.deleteLater()
        self.caja = nueva
        nueva.setVisible(bool(lineas))
