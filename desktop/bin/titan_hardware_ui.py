"""Página «Hardware» del Centro de control: lo que tiene el equipo y los drivers que le faltan.

Mirar no pide permisos. Instalar lo hace titan-hardware-helper, que se abre con pkexec."""
import json
import shutil
import subprocess
import threading

from PySide6.QtCore import QProcess, Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtNetwork import QNetworkInformation
from PySide6.QtWidgets import (QFrame, QGroupBox, QHBoxLayout, QLabel, QMessageBox, QProgressBar, QPushButton,
                               QVBoxLayout, QWidget)

import titan_hardware as th
from titan_common import seguir_modo, theme_icon

ORDEN = ["pkexec", th.AYUDANTE]
ICONOS = {"grafica": "jockey", "wifi": "network-wireless", "red": "network-wired", "bluetooth": "bluetooth",
          "sonido": "multimedia-volume-control", "camara": "camera-web", "disco": "drive-harddisk"}
# Con artículo, para las frases
ELLA = {"grafica": "tu gráfica", "wifi": "tu Wi-Fi", "red": "tu red por cable", "bluetooth": "tu Bluetooth",
        "sonido": "tu tarjeta de sonido", "disco": "tu disco"}
BOTON = {"nvidia": "Instalar", "broadcom": "Instalar", "firmware": "Instalar", "clave": "Aprobar la clave"}
# Sin «pulsa cualquier tecla»: el menú sale ya abierto en «Continue boot», e Intro ahí anula la petición
PASOS_CLAVE = ("Al reiniciar saldrá una pantalla azul en inglés. Muévete con las flechas y elige con Intro "
               "<b>Enroll MOK</b>, <b>Continue</b> y <b>Yes</b>. Escribe este código y elige <b>Reboot</b>. "
               "Apúntalo o hazle una foto: solo sirve una vez.")


def _texto(t="", ajustar=True, nombre=""):
    e = QLabel(t)
    e.setTextFormat(Qt.PlainText)
    e.setWordWrap(ajustar)
    e.setObjectName(nombre)
    return e


def _vaciar(lay):
    while lay.count():
        w = lay.takeAt(0).widget()
        if w:
            w.hide()
            w.deleteLater()


class PaginaHardware(QWidget):
    visto = Signal(object)          # llega del hilo que mira el equipo
    firmware_visto = Signal(object)
    resumen = Signal(str)           # lo que hay que atender, para la portada; vacío si nada
    acabado = Signal(str)           # terminó un trabajo: el texto de la notificación

    def __init__(self, colores, parent=None):
        super().__init__(parent)
        self._colores = colores
        self.lista, self.novedades, self.buscando, self.mirando = None, None, False, False
        self.proceso, self.haciendo, self.resto = None, "", b""
        self.avance = dict(texto="", parte=None, cancelable=False)
        self.error, self.codigo, self.busqueda_mal = "", "", False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(12)
        self.arriba = QVBoxLayout()
        self.arriba.setSpacing(8)
        lay.addLayout(self.arriba)
        caja = QGroupBox("Tu equipo")
        self.filas = QVBoxLayout(caja)
        self.filas.setSpacing(0)
        self.filas.setContentsMargins(9, 2, 9, 0)
        lay.addWidget(caja)
        self.caja_fw = QGroupBox("Firmware del fabricante")
        self.fw = QVBoxLayout(self.caja_fw)
        self.fw.setSpacing(8)
        lay.addWidget(self.caja_fw)
        self.caja_fw.setVisible(bool(shutil.which("fwupdmgr")))
        lay.addStretch(1)

        self.visto.connect(self._ver)
        self.firmware_visto.connect(self._ver_firmware)
        QNetworkInformation.loadBackendByFeatures(QNetworkInformation.Feature.Reachability)
        self.red = QNetworkInformation.instance()
        if self.red:
            self.red.reachabilityChanged.connect(lambda _: self.pintar())
        seguir_modo(lambda _: self.pintar())
        self.pintar()
        self.mirar()

    def showEvent(self, e):
        super().showEvent(e)
        self.mirar()                # por si se ha conectado algo desde la última vez

    # ---- mirar el equipo, en un hilo aparte

    def mirar(self):
        if self.mirando or self.proceso:
            return
        self.mirando = True
        threading.Thread(target=lambda: self.visto.emit(self._listar()), daemon=True).start()

    @staticmethod
    def _listar():
        try:
            return th.listar()
        except Exception as e:      # un /sys raro no puede dejar la página cargando para siempre
            print("titan-hardware:", e)
            return []

    def _ver(self, lista):
        self.mirando = False
        if lista == self.lista:
            return
        self.lista = lista
        x = next((x for x in lista if x["estado"] in ("falta", "clave", "reiniciar") and
                  (x["accion"] or x["estado"] == "reiniciar")), None)
        self.resumen.emit("" if not x else "Reinicia para terminar de instalar un driver."
                          if x["estado"] == "reiniciar" else f"Falta el driver de {ELLA[x['tipo']]}.")
        self.pintar()

    def buscar(self):
        self.buscando, self.busqueda_mal = True, False
        self.pintar()
        threading.Thread(target=lambda: self.firmware_visto.emit(th.buscar_firmware()), daemon=True).start()

    def _ver_firmware(self, novedades):
        self.buscando = False
        self.novedades, self.busqueda_mal = novedades, novedades is None
        self.pintar()

    def conectado(self):
        """Solo dice que no si es seguro."""
        r = QNetworkInformation.Reachability
        return not self.red or self.red.reachability() not in (r.Disconnected, r.Local, r.Site)

    # ---- instalar

    def empezar(self, que):
        if self.proceso:
            return
        self.haciendo, self.error, self.codigo, self.resto = que, "", "", b""
        self.avance = dict(texto="Esperando la contraseña…", parte=None, cancelable=False)
        self.bien = False
        p = self.proceso = QProcess(self)
        p.setProcessChannelMode(QProcess.ForwardedErrorChannel)
        p.readyReadStandardOutput.connect(self._leer)
        p.finished.connect(lambda codigo, _e: self._acabar(codigo))
        p.errorOccurred.connect(lambda e: self._acabar(1) if e == QProcess.FailedToStart else None)
        p.start(ORDEN[0], [*ORDEN[1:], que])
        self.pintar()

    def _leer(self):
        *lineas, self.resto = (self.resto + bytes(self.proceso.readAllStandardOutput())).split(b"\n")
        for ln in lineas:
            try:
                m = json.loads(ln)
            except ValueError:
                continue
            self.codigo = m.get("codigo", self.codigo)
            self.error = m.get("error", self.error)
            self.bien = self.bien or m.get("estado") == "hecho"
            if m.get("estado") == "ahora":
                self.avance = m
                self._pintar_avance()

    def _acabar(self, codigo):
        if not self.proceso:
            return
        self._leer()
        self.proceso.deleteLater()
        self.proceso = None
        # 126 y 127: no se dio la contraseña; 130: cancelado. Todo sigue como estaba
        if not self.bien and not self.error and codigo not in (126, 127, 130):
            self.error = "La instalación se ha cortado. Vuelve a intentarlo."
        if self.bien and self.haciendo.startswith("placa:"):
            self.novedades = [n for n in self.novedades or [] if n["id"] != self.haciendo[6:]]
        fin = "" if codigo in (126, 127, 130) and not self.bien else self.error or (
            "Falta un paso. Abre Hardware para ver el código que tendrás que escribir al reiniciar."
            if self.codigo else "Ya está instalado.")
        self.haciendo = ""
        self.lista = None if self.bien else self.lista
        self.pintar()
        self.mirar()
        self.acabado.emit(fin)

    def cancelar(self):
        if self.proceso:
            self.proceso.write(b"cancelar\n")
            self.avance = dict(self.avance, texto="Cancelando…", cancelable=False)
            self._pintar_avance()

    def volver_al_libre(self):
        if QMessageBox.question(self, "Driver de NVIDIA", "¿Quitar el driver oficial de NVIDIA?\n\nLa gráfica pasará "
                                "a usar el driver libre cuando reinicies.",
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            self.empezar("libre")

    def reiniciar(self):
        if QMessageBox.question(self, "Reiniciar", "¿Reiniciar el equipo?\n\nGuarda antes lo que tengas abierto.",
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            subprocess.Popen(["systemctl", "reboot", "--no-wall"], start_new_session=True)

    # ---- pintar

    def pintar(self):
        self.c = self._colores()
        self.barra = None
        _vaciar(self.arriba)
        _vaciar(self.filas)
        _vaciar(self.fw)
        self._pintar_arriba()
        self._pintar_filas()
        self._pintar_firmware()

    def _tarjeta(self, icono, titulo, detalle, *botones):
        c = self.c
        f = QFrame()
        f.setObjectName("aviso")
        f.setStyleSheet(f"QFrame#aviso {{ background: {c['card']}; border: 1px solid {c['line']}; "
                        "border-radius: 12px; } QFrame#aviso QLabel { background: transparent; }")
        v = QVBoxLayout(f)
        v.setContentsMargins(16, 12, 16, 12)
        v.setSpacing(10)
        h = QHBoxLayout()
        h.setSpacing(12)
        ic = QLabel()
        ic.setPixmap(theme_icon(icono).pixmap(32, 32))
        h.addWidget(ic)
        col = QVBoxLayout()
        col.setSpacing(2)
        t = _texto(titulo)
        letra = QFont(self.font())
        letra.setWeight(QFont.DemiBold)
        t.setFont(letra)
        col.addWidget(t)
        if detalle:
            col.addWidget(_texto(detalle, nombre="muted"))
        h.addLayout(col, 1)
        for b in botones:
            h.addWidget(b, 0, Qt.AlignVCenter)
        v.addLayout(h)
        self.arriba.addWidget(f)
        return v

    def _boton(self, texto, accion, principal=False, activo=True):
        b = QPushButton(texto)
        if principal:
            b.setObjectName("primary")
        b.setEnabled(activo and not self.proceso)
        b.clicked.connect(lambda _=False: accion())
        return b

    def _pintar_arriba(self):
        if self.codigo:
            v = self._tarjeta("dialog-password", "Falta un paso: aprobar el driver", "",
                              self._boton("Reiniciar", self.reiniciar, True))
            pasos = QLabel(PASOS_CLAVE)
            pasos.setWordWrap(True)
            v.addWidget(pasos)
            cod = _texto(f"{self.codigo[:4]} {self.codigo[4:]}", False)
            cod.setTextInteractionFlags(Qt.TextSelectableByMouse)
            cod.setAccessibleName("Código")
            cod.setAlignment(Qt.AlignCenter)
            letra = QFont("Adwaita Mono", 22)
            letra.setLetterSpacing(QFont.AbsoluteSpacing, 3)
            cod.setFont(letra)
            v.addWidget(cod)
        if self.error:
            self._tarjeta("dialog-warning", "No se ha podido terminar", self.error)
        if self.haciendo in ("libre", "clave") or self.haciendo.startswith("placa:"):
            self._pon_avance(self._tarjeta("system-software-update", {
                "libre": "Volviendo al driver libre", "clave": "Preparando la clave"}.get(
                    self.haciendo, "Actualizando el firmware"), ""))
        if self.lista is None:
            if not (self.codigo or self.error or self.haciendo):
                self._tarjeta("driver-manager", "Mirando tu equipo…", "")
            return
        # Primero lo que no funciona; lo opcional, al final
        atender = sorted((x for x in self.lista if x["estado"] != "bien"), key=lambda x: x["estado"] == "mejor")
        # El mismo arreglo vale para varios aparatos (el firmware): una tarjeta por arreglo
        hechas, vivo, red = set(), th.en_vivo(), self.conectado()
        for x in atender:
            if x["estado"] == "reiniciar":
                if not self.codigo and "reiniciar" not in hechas:
                    self._tarjeta(ICONOS[x["tipo"]], "Reinicia para terminar", x["detalle"],
                                  self._boton("Reiniciar", self.reiniciar, True))
                hechas.add("reiniciar")
                continue
            if x["estado"] == "clave" and self.codigo or x["accion"] and x["accion"] in hechas:
                continue
            hechas.add(x["accion"])
            ella, mejor = ELLA[x["tipo"]], x["estado"] == "mejor"
            titulo = {"mejor": f"Hay un driver mejor para {ella}", "clave": f"Falta aprobar el driver de {ella}",
                      "sin": f"No hay driver para {ella}"}.get(
                          x["estado"], f"Falta el driver de {ella}" if x["accion"] else f"No funciona {ella}")
            if x["accion"] and self.haciendo == x["accion"]:
                titulo = f"Instalando el driver de {ella}"
            detalle, baja = f"{x['nombre']}. {x['detalle']}", x["accion"] not in ("", "clave")
            botones = []
            if x["accion"] and vivo:
                detalle += " Podrás instalarlo cuando el sistema esté en el disco."
            elif baja and not red and not self.proceso:
                detalle += " Para descargarlo hace falta Internet: conecta un cable de red, o el móvil por USB " \
                           "compartiendo su conexión."
                botones = [self._boton("Conectar…", lambda: subprocess.Popen(
                    ["qt-net-tray", "--window"], start_new_session=True))]
            elif x["accion"] and self.haciendo != x["accion"]:
                botones = [self._boton(BOTON[x["accion"]], lambda q=x["accion"]: self.empezar(q), not mejor)]
            v = self._tarjeta(ICONOS[x["tipo"]], titulo, detalle, *botones)
            if x["accion"] and self.haciendo == x["accion"]:
                self._pon_avance(v)
        if not atender and not (self.codigo or self.error or self.haciendo):
            self._tarjeta("driver-manager", "Todo en orden", "No falta ningún driver.")

    def _pon_avance(self, v):
        if self.barra:
            return
        self.barra = QProgressBar()
        self.barra.setTextVisible(False)
        self.barra.setFixedHeight(4)
        self.barra.setStyleSheet(
            f"QProgressBar {{ background: {self.c['line']}; border: none; border-radius: 2px; }}"
            f"QProgressBar::chunk {{ background: {self.c['accent']}; border-radius: 2px; }}")
        v.addWidget(self.barra)
        h = QHBoxLayout()
        self.t_avance = _texto(nombre="muted")
        h.addWidget(self.t_avance, 1)
        self.b_cancelar = QPushButton("Cancelar")
        self.b_cancelar.clicked.connect(self.cancelar)
        h.addWidget(self.b_cancelar)
        v.addLayout(h)
        self._pintar_avance()

    def _pintar_avance(self):
        if not self.barra:
            return
        parte = self.avance.get("parte")
        self.barra.setRange(0, 0 if parte is None else 1000)
        self.barra.setValue(int((parte or 0) * 1000))
        self.t_avance.setText(self.avance.get("texto", ""))
        self.b_cancelar.setVisible(bool(self.avance.get("cancelable")))

    def _pintar_filas(self):
        if not self.lista:
            self.filas.addWidget(_texto("Un momento…" if self.lista is None else
                                        "No se ha encontrado ningún dispositivo.", nombre="muted"))
            return
        for n, x in enumerate(self.lista):
            if n:
                raya = QFrame()
                raya.setFixedHeight(1)
                raya.setStyleSheet(f"background: {self.c['line']}; border: none;")
                self.filas.addWidget(raya)
            w = QWidget()
            h = QHBoxLayout(w)
            h.setContentsMargins(0, 7, 0, 7)
            h.setSpacing(12)
            ic = QLabel()
            ic.setPixmap(theme_icon(ICONOS[x["tipo"]]).pixmap(32, 32))
            h.addWidget(ic)
            col = QVBoxLayout()
            col.setSpacing(0)
            col.addWidget(_texto(x["nombre"]))
            driver = "driver oficial" if x["driver"] == "nvidia" else f"driver {x['driver']}"
            col.addWidget(_texto(f"{x['titulo']}, {driver}" if x["driver"] else x["titulo"], nombre="muted"))
            h.addLayout(col, 1)
            if x["driver"] == "nvidia" and not th.en_vivo():
                h.addWidget(self._boton("Volver al libre", self.volver_al_libre))
            malo = x["estado"] in ("falta", "clave", "sin")
            e = _texto({"bien": "Funciona", "mejor": "Funciona", "reiniciar": "Falta reiniciar",
                        "clave": "Falta aprobarlo", "sin": "Sin driver"}.get(x["estado"], "Falta el driver"
                                                                             if x["accion"] else "No funciona"),
                       False, "" if malo else "muted")
            if malo:
                e.setStyleSheet(f"color: {self.c['danger']};")
            h.addWidget(e)
            self.filas.addWidget(w)

    def _pintar_firmware(self):
        if not self.novedades:
            f = QWidget()
            h = QHBoxLayout(f)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(12)
            h.addWidget(_texto(
                "Buscando…" if self.buscando else
                "No se ha podido buscar. Comprueba la conexión y vuelve a intentarlo." if self.busqueda_mal else
                "No hay nada que actualizar." if self.novedades is not None else
                "Mejoras y arreglos para la placa base, los discos y algunos accesorios.", nombre="muted"), 1)
            h.addWidget(self._boton("Buscar", self.buscar, activo=not self.buscando))
            self.fw.addWidget(f)
            return
        for n in self.novedades:
            f = QWidget()
            h = QHBoxLayout(f)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(12)
            col = QVBoxLayout()
            col.setSpacing(0)
            col.addWidget(_texto(n["nombre"]))
            col.addWidget(_texto(n["problema"] or f"De la versión {n['de']} a la {n['a']}."
                                 + (" Se termina al reiniciar." if n["reiniciar"] else ""), nombre="muted"))
            h.addLayout(col, 1)
            h.addWidget(self._boton("Actualizar", lambda i=n["id"]: self.empezar("placa:" + i),
                                    activo=not n["problema"] and not th.en_vivo()))
            self.fw.addWidget(f)
