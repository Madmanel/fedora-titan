"""Página «Cuentas» del Centro de control de Titan y diálogo para añadir cuentas.
La lógica (servicio de cuentas del sistema, OAuth2) está en titan_cuentas.py."""
import imaplib
import smtplib
import ssl
import threading

from PySide6.QtCore import QProcess, QSize, Qt, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFormLayout, QFrame, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QPushButton, QScrollArea, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget,
)

import titan_cuentas as tc
import titan_drive as td
from titan_common import seguir_modo

ICONO_SERVICIO = {"MailDisabled": "mail-unread-symbolic", "CalendarDisabled": "x-office-calendar-symbolic",
                  "ContactsDisabled": "x-office-address-book-symbolic", "FilesDisabled": "folder-remote-symbolic"}


def _icono(nombre, fallback="avatar-default"):
    ic = QIcon.fromTheme(nombre)
    return ic if not ic.isNull() else QIcon.fromTheme(fallback)


def _muted(texto, wrap=True):
    l = QLabel(texto)
    l.setObjectName("muted")
    l.setWordWrap(wrap)
    return l


class _Bomba:
    """Hace girar el bucle de GLib (respuestas de D-Bus) mientras viva el objeto Qt dueño."""
    def __init__(self, dueno):
        self.t = QTimer(dueno)
        self.t.setInterval(50)
        self.t.timeout.connect(tc.bombear_glib)

    def start(self):
        self.t.start()

    def stop(self):
        self.t.stop()


# ======================================================================= página
class PaginaCuentas(QWidget):
    def __init__(self, colores, parent=None):
        super().__init__(parent)
        # colores: función que devuelve el dict (card, line, hover, accent, muted) del modo actual
        self._colores = colores if callable(colores) else (lambda: colores)
        self.c = self._colores()
        self._proc = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(12)

        box = QGroupBox("Cuentas en línea")
        self.v = QVBoxLayout(box)
        self.v.setSpacing(8)
        self.v.addWidget(_muted("Añade tus cuentas de Google, Microsoft o de correo para que las aplicaciones "
                                "que las entienden puedan usar tu correo, calendario, contactos y archivos. "
                                "Los cambios se guardan al momento."))
        self.lista = QVBoxLayout()
        self.lista.setSpacing(8)
        self.v.addLayout(self.lista)
        fila = QHBoxLayout()
        self.btn_add = QPushButton(_icono("list-add"), "  Añadir cuenta…")
        self.btn_add.setIconSize(QSize(16, 16))
        self.btn_add.clicked.connect(self.anadir)
        fila.addWidget(self.btn_add)
        fila.addStretch(1)
        self.v.addLayout(fila)
        lay.addWidget(box)
        lay.addStretch(1)
        self.recargar()
        seguir_modo(lambda oscuro: self.recargar())

    def showEvent(self, e):
        super().showEvent(e)
        self.recargar()

    def _limpiar(self):
        while self.lista.count():
            it = self.lista.takeAt(0)
            if it.widget():
                it.widget().deleteLater()

    def recargar(self):
        self.c = self._colores()
        self._limpiar()
        if not tc.disponible():
            self.lista.addWidget(_muted("El servicio de cuentas del sistema (gnome-online-accounts) no está "
                                        "disponible."))
            self.btn_add.setEnabled(False)
            return
        self.btn_add.setEnabled(True)
        try:
            cuentas = tc.listar()
        except tc.ErrorCuentas as e:
            self.lista.addWidget(_muted(f"No se pudieron leer las cuentas: {e}"))
            return
        if not cuentas:
            self.lista.addWidget(_muted("Todavía no hay ninguna cuenta."))
        for c in cuentas:
            self.lista.addWidget(self._fila(c))

    def _linea_servicio(self, icono, nombre, detalle, activo, al_cambiar):
        fila = QWidget()
        h = QHBoxLayout(fila)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(10)
        ic = QLabel()
        ic.setPixmap(_icono(icono, "emblem-system-symbolic").pixmap(18, 18))
        ic.setFixedWidth(22)
        h.addWidget(ic)
        col = QVBoxLayout()
        col.setSpacing(0)
        col.addWidget(QLabel(nombre))
        if detalle:
            d = _muted(detalle, wrap=False)
            d.setStyleSheet("font-size: 9pt;")
            col.addWidget(d)
        h.addLayout(col, 1)
        sw = QCheckBox()
        sw.setChecked(activo)
        sw.setCursor(Qt.PointingHandCursor)
        sw.toggled.connect(lambda on, w=sw: al_cambiar(on, w))
        h.addWidget(sw, 0, Qt.AlignVCenter)
        return fila

    def _fila(self, c):
        f = QFrame()
        f.setObjectName("cuenta")
        f.setStyleSheet(f"QFrame#cuenta {{ background: {self.c['card']}; border: 1px solid {self.c['line']}; "
                        "border-radius: 14px; } QFrame#cuenta QLabel, QFrame#cuenta QCheckBox, QFrame#cuenta QWidget "
                        "{ background: transparent; }")
        v = QVBoxLayout(f)
        v.setContentsMargins(16, 14, 16, 12)
        v.setSpacing(10)
        # cabecera
        h = QHBoxLayout()
        h.setSpacing(12)
        ic = QLabel()
        ic.setPixmap(_icono(c["icono"]).pixmap(34, 34))
        h.addWidget(ic)
        col = QVBoxLayout()
        col.setSpacing(1)
        t = QLabel(c["identidad"])
        t.setStyleSheet("font-weight: 600; font-size: 11pt;")
        col.addWidget(t)
        col.addWidget(_muted(c["proveedor"], wrap=False))
        h.addLayout(col, 1)
        q = QPushButton("Quitar")
        q.clicked.connect(lambda _=False, cc=c: self.quitar(cc))
        h.addWidget(q, 0, Qt.AlignVCenter)
        v.addLayout(h)
        if c["atencion"]:
            av = QLabel("Hay que volver a iniciar sesión: quita la cuenta y añádela de nuevo.")
            av.setStyleSheet("color: #e5a50a;")
            av.setWordWrap(True)
            v.addWidget(av)
        # servicios
        lineas = []
        for sv in c["servicios"]:
            if sv["prop"] == "FilesDisabled" and c["tipo"] == "google":
                continue                     # los archivos de Google van por Google Drive (abajo)
            nombre = sv["nombre"]
            if sv["prop"] == "FilesDisabled" and c["tipo"] == "ms_graph":
                nombre = "OneDrive"
            lineas.append(self._linea_servicio(
                ICONO_SERVICIO.get(sv["prop"], "emblem-system-symbolic"), nombre, "", sv["activo"],
                lambda on, w, p=c["path"], prop=sv["prop"]: self._servicio(p, prop, on, w)))
        if c["tipo"] == "google":
            correo = c["identidad"]
            if td.disponible():
                on = td.configurado(correo) and td.activo(correo)
                det = "En Archivos: Google Drive" if on else "Tus archivos de Drive como una carpeta más"
                lineas.append(self._linea_servicio("folder-symbolic", "Google Drive", det, on,
                                                   lambda on, w, e=correo: self._drive(e, on, w)))
            else:
                lineas.append(self._linea_servicio("folder-symbolic", "Google Drive",
                                                   "Necesita el paquete rclone", False,
                                                   lambda on, w: (w.setChecked(False))))
        if lineas:
            sep = QFrame()
            sep.setFixedHeight(1)
            sep.setStyleSheet(f"background: {self.c['line']}; border: none;")
            v.addWidget(sep)
            for l in lineas:
                v.addWidget(l)
        return f

    # ------------------------------------------------------------ Google Drive
    def _drive(self, correo, on, sw):
        if not on:
            r = QMessageBox.question(
                self, "Google Drive",
                f"¿Desconectar el Drive de {correo}?\n\nDejará de aparecer en Archivos. Tus archivos siguen "
                "en Google Drive; no se borra nada.", QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if r != QMessageBox.Yes:
                sw.blockSignals(True); sw.setChecked(True); sw.blockSignals(False)
                return
            td.desconectar(correo)
            self.recargar()
            return
        if td.configurado(correo):         # ya había iniciado sesión: solo montar
            self._drive_montar(correo)
            return
        dlg = QMessageBox(self)
        dlg.setWindowTitle("Google Drive")
        dlg.setText("Inicia sesión en Google en tu navegador")
        dlg.setInformativeText(f"Elige la cuenta {correo} y acepta el acceso a Drive (lo pide rclone, el "
                               "programa que monta Drive en ComiOS). Después vuelve aquí.")
        dlg.setStandardButtons(QMessageBox.Cancel)
        self._proc = QProcess(self)
        self._proc.setProgram(td.orden_inicio_sesion(correo)[0])
        self._proc.setArguments(td.orden_inicio_sesion(correo)[1:])

        def fin(code, _status):
            ok = code == 0 and td.configurado(correo)
            dlg.done(0)
            if ok:
                self._drive_montar(correo)
            else:
                err = bytes(self._proc.readAllStandardError()).decode(errors="replace").strip().splitlines()
                if not getattr(self, "_drive_cancelado", False):
                    QMessageBox.warning(self, "Google Drive", "No se pudo conectar Google Drive."
                                        + (f"\n\n{err[-1]}" if err else ""))
                td.desconectar(correo)
                self.recargar()
        self._drive_cancelado = False
        self._proc.finished.connect(fin)
        self._proc.start()
        if dlg.exec() == QMessageBox.Cancel and self._proc.state() != QProcess.NotRunning:
            self._drive_cancelado = True
            self._proc.kill()

    def _drive_montar(self, correo):
        try:
            td.montar(correo)
        except Exception as e:
            QMessageBox.warning(self, "Google Drive", f"No se pudo montar Google Drive: {e}")
        QTimer.singleShot(1500, self.recargar)

    def _servicio(self, path, prop, on, chk):
        try:
            tc.activar_servicio(path, prop, on)
        except tc.ErrorCuentas as e:
            chk.blockSignals(True)
            chk.setChecked(not on)
            chk.blockSignals(False)
            QMessageBox.warning(self, "Cuentas", f"No se pudo cambiar: {e}")

    def quitar(self, c):
        r = QMessageBox.question(
            self, "Quitar cuenta",
            f"¿Quitar la cuenta {c['identidad']} ({c['proveedor']})?\n\n"
            "Las aplicaciones dejarán de usarla. No se borra nada de tu cuenta en el proveedor.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if r != QMessageBox.Yes:
            return
        try:
            tc.quitar(c["path"])
        except tc.ErrorCuentas as e:
            QMessageBox.warning(self, "Cuentas", f"No se pudo quitar: {e}")
        self.recargar()

    def anadir(self):
        d = DialogoAlta(self.c, self)
        d.exec()
        self.recargar()


# ======================================================================= diálogo
class DialogoAlta(QDialog):
    def __init__(self, colores, parent=None):
        super().__init__(parent)
        self.c = colores
        self.alta = None
        self.bomba = _Bomba(self)
        self.setWindowTitle("Añadir cuenta")
        self.setMinimumWidth(520)
        self.pila = QStackedWidget()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 18, 18, 18)
        lay.addWidget(self.pila)
        self.pila.addWidget(self._pagina_elegir())     # 0
        self.pila.addWidget(self._pagina_espera())     # 1
        self.pila.addWidget(self._pagina_imap())       # 2

    # ----------------------------------------------------------- elegir proveedor
    def _tarjeta(self, icono, titulo, texto, accion):
        b = QPushButton()
        b.setObjectName("prov")
        b.setCursor(Qt.PointingHandCursor)
        b.setMinimumHeight(64)
        b.setStyleSheet(f"QPushButton#prov {{ background: {self.c['card']}; border: 1px solid {self.c['line']}; "
                        f"border-radius: 12px; text-align: left; padding: 0; }}"
                        f"QPushButton#prov:hover {{ border: 1px solid {self.c['accent']}; background: {self.c['hover']}; }}")
        h = QHBoxLayout(b)
        h.setContentsMargins(14, 10, 14, 10)
        h.setSpacing(12)
        ic = QLabel()
        ic.setPixmap(_icono(icono).pixmap(32, 32))
        ic.setAttribute(Qt.WA_TransparentForMouseEvents)
        h.addWidget(ic)
        col = QVBoxLayout()
        col.setSpacing(2)
        t = QLabel(titulo)
        t.setStyleSheet("font-weight: 600; background: transparent;")
        t.setAttribute(Qt.WA_TransparentForMouseEvents)
        d = _muted(texto)
        d.setAttribute(Qt.WA_TransparentForMouseEvents)
        d.setStyleSheet(d.styleSheet() + "background: transparent;")
        col.addWidget(t)
        col.addWidget(d)
        h.addLayout(col, 1)
        b.clicked.connect(accion)
        return b

    def _pagina_elegir(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        t = QLabel("¿Qué cuenta quieres añadir?")
        t.setStyleSheet("font-size: 16px; font-weight: 600;")
        v.addWidget(t)
        self.buscar = QLineEdit()
        self.buscar.setPlaceholderText("Buscar proveedor…")
        self.buscar.setClearButtonEnabled(True)
        self.buscar.textChanged.connect(self._filtrar)
        v.addWidget(self.buscar)
        cont = QWidget()
        self.lista_prov = QVBoxLayout(cont)
        self.lista_prov.setContentsMargins(0, 0, 4, 0)
        self.lista_prov.setSpacing(8)
        self._tarjetas = []      # (widget, texto para buscar)

        def seccion(texto):
            l = QLabel(texto)
            l.setStyleSheet("font-weight: 600; margin-top: 6px;")
            self.lista_prov.addWidget(l)
            self._tarjetas.append((l, None))

        def tarjeta(icono, titulo, texto, accion, claves=""):
            b = self._tarjeta(icono, titulo, texto, accion)
            self.lista_prov.addWidget(b)
            self._tarjetas.append((b, f"{titulo} {texto} {claves}".lower()))

        seccion("Correo, calendario, contactos y archivos")
        tarjeta("goa-account-google", "Google", "Gmail, Google Calendar y contactos.",
                lambda: self.oauth("google"), "gmail")
        tarjeta("goa-account-microsoft", "Microsoft",
                "Outlook, Hotmail y Microsoft 365, con OneDrive.",
                lambda: self.oauth("ms_graph"), "outlook hotmail live office onedrive")
        seccion("Correo")
        for pr in tc.CORREO_PRESETS:
            tarjeta(pr[2], pr[1], pr[3], lambda _=False, pr=pr: self._abrir_imap(pr), pr[0])
        tarjeta("mail-send", "Otra cuenta de correo", "Cualquier proveedor con IMAP y SMTP.",
                lambda: self._abrir_imap(None), "imap smtp")
        self.lista_prov.addStretch(1)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.NoFrame)
        sc.setWidget(cont)
        sc.setMinimumHeight(380)
        v.addWidget(sc, 1)
        fila = QHBoxLayout()
        fila.addWidget(_muted("Netflix, HBO, Amazon y similares no ofrecen cuentas para el escritorio: "
                              "se usan desde el navegador."), 1)
        b = QPushButton("Cancelar")
        b.clicked.connect(self.reject)
        fila.addWidget(b, 0, Qt.AlignBottom)
        v.addLayout(fila)
        return w

    def _filtrar(self, texto):
        q = texto.strip().lower()
        for wdg, clave in self._tarjetas:
            wdg.setVisible(not q if clave is None else (not q or q in clave))

    # ----------------------------------------------------------- Google / Microsoft
    def _pagina_espera(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(12)
        self.esp_icono = QLabel()
        self.esp_icono.setAlignment(Qt.AlignCenter)
        v.addWidget(self.esp_icono)
        self.esp_titulo = QLabel()
        self.esp_titulo.setAlignment(Qt.AlignCenter)
        self.esp_titulo.setStyleSheet("font-size: 16px; font-weight: 600;")
        v.addWidget(self.esp_titulo)
        self.esp_texto = _muted("")
        self.esp_texto.setAlignment(Qt.AlignCenter)
        v.addWidget(self.esp_texto)
        v.addStretch(1)
        fila = QHBoxLayout()
        self.btn_reabrir = QPushButton("Volver a abrir el navegador")
        self.btn_reabrir.clicked.connect(self._reabrir)
        fila.addWidget(self.btn_reabrir)
        fila.addStretch(1)
        self.btn_esp_otra = QPushButton("Elegir otra")
        self.btn_esp_otra.clicked.connect(self._volver)
        fila.addWidget(self.btn_esp_otra)
        self.btn_esp_cerrar = QPushButton("Cancelar")
        self.btn_esp_cerrar.clicked.connect(self.reject)
        fila.addWidget(self.btn_esp_cerrar)
        v.addLayout(fila)
        return w

    def oauth(self, tipo):
        p = tc.PROVEEDORES[tipo]
        self.esp_icono.setPixmap(_icono(p["icono"]).pixmap(56, 56))
        self.esp_titulo.setText(f"Inicia sesión en {p['nombre']}")
        self.esp_texto.setText("Se ha abierto tu navegador con la página de inicio de sesión de "
                               f"{p['nombre']}. Entra con tu cuenta y acepta los permisos; "
                               "después vuelve aquí.\n\n(En la página de Google puede aparecer «GNOME»: "
                               "ComiOS usa el servicio de cuentas del sistema.)")
        self.btn_reabrir.setVisible(True)
        self.btn_esp_otra.setVisible(False)
        self.btn_esp_cerrar.setText("Cancelar")
        self.pila.setCurrentIndex(1)
        self._cancelar_alta()
        self.alta = tc.AltaOAuth(tipo, self._oauth_fin)
        self.bomba.start()
        try:
            self.alta.empezar()
        except tc.ErrorCuentas as e:
            self.alta = None
            self.pila.setCurrentIndex(0)
            QMessageBox.warning(self, "Cuentas", str(e))

    def _reabrir(self):
        if self.alta and not self.alta.terminado:
            from gi.repository import Gio
            Gio.AppInfo.launch_default_for_uri(self.alta.url_autorizacion(), None)

    def _oauth_fin(self, error, identidad):
        self.bomba.stop()
        self.alta = None
        self.btn_reabrir.setVisible(False)
        if error:
            self.esp_titulo.setText("No se ha podido añadir la cuenta")
            self.esp_texto.setText(error)
            self.btn_esp_otra.setVisible(True)
            self.btn_esp_cerrar.setText("Cerrar")
        else:
            self.esp_titulo.setText("Cuenta añadida")
            self.esp_texto.setText(f"{identidad} ya está disponible en ComiOS.")
            self.btn_esp_cerrar.setText("Hecho")
            self.btn_esp_cerrar.clicked.disconnect()
            self.btn_esp_cerrar.clicked.connect(self.accept)
        self.raise_()
        self.activateWindow()

    def _volver(self):
        self._cancelar_alta()
        self.pila.setCurrentIndex(0)

    def _cancelar_alta(self):
        if self.alta:
            self.alta.cancelar()
            self.alta = None
        self.bomba.stop()

    def done(self, r):
        self._cancelar_alta()
        super().done(r)

    # ----------------------------------------------------------- IMAP / SMTP
    def _pagina_imap(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        self.i_titulo = QLabel("Otra cuenta de correo")
        self.i_titulo.setStyleSheet("font-size: 16px; font-weight: 600;")
        v.addWidget(self.i_titulo)
        self.i_nota = QLabel("")
        self.i_nota.setWordWrap(True)
        self.i_nota.setStyleSheet(f"background: {self.c['hover']}; border-radius: 8px; padding: 8px 10px;")
        v.addWidget(self.i_nota)
        self._aceptar_ssl = False
        f = QFormLayout()
        f.setSpacing(8)
        self.i_nombre = QLineEdit()
        self.i_nombre.setPlaceholderText("Tu nombre, como lo verán al recibir tus correos")
        self.i_correo = QLineEdit()
        self.i_correo.setPlaceholderText("nombre@ejemplo.com")
        self.i_correo.textEdited.connect(self._sugerir)
        self.i_pass = QLineEdit()
        self.i_pass.setEchoMode(QLineEdit.Password)
        f.addRow("Nombre:", self.i_nombre)
        f.addRow("Correo:", self.i_correo)
        f.addRow("Contraseña:", self.i_pass)
        v.addLayout(f)

        def seg():   # sin cifrar no se ofrece: el servicio de cuentas (GOA 3.58) ya no lo admite
            c = QComboBox()
            c.addItem("SSL/TLS", "ssl")
            c.addItem("STARTTLS", "tls")
            return c
        g1 = QGroupBox("Correo entrante (IMAP)")
        f1 = QFormLayout(g1)
        self.i_imap = QLineEdit()
        self.i_imap_user = QLineEdit()
        self.i_imap_seg = seg()
        f1.addRow("Servidor:", self.i_imap)
        f1.addRow("Usuario:", self.i_imap_user)
        f1.addRow("Seguridad:", self.i_imap_seg)
        g2 = QGroupBox("Correo saliente (SMTP)")
        f2 = QFormLayout(g2)
        self.i_smtp = QLineEdit()
        self.i_smtp_user = QLineEdit()
        self.i_smtp_seg = seg()
        self.i_smtp_seg.setCurrentIndex(1)
        f2.addRow("Servidor:", self.i_smtp)
        f2.addRow("Usuario:", self.i_smtp_user)
        f2.addRow("Seguridad:", self.i_smtp_seg)
        v.addWidget(g1)
        v.addWidget(g2)
        v.addWidget(_muted("Para SMTP se usa la misma contraseña. Antes de añadirla se comprueba que se "
                           "puede entrar en el servidor."))
        self.i_estado = QLabel("")
        self.i_estado.setWordWrap(True)
        v.addWidget(self.i_estado)
        v.addStretch(1)
        fila = QHBoxLayout()
        b = QPushButton("Atrás")
        b.clicked.connect(lambda: self.pila.setCurrentIndex(0))
        fila.addWidget(b)
        fila.addStretch(1)
        self.btn_imap = QPushButton("Añadir")
        self.btn_imap.setDefault(True)
        self.btn_imap.clicked.connect(self._imap_anadir)
        fila.addWidget(self.btn_imap)
        v.addLayout(fila)
        return w

    def _abrir_imap(self, pr):
        """Prepara el formulario: con los servidores del proveedor elegido, o vacío."""
        for campo in (self.i_imap, self.i_smtp, self.i_imap_user, self.i_smtp_user):
            campo.clear()
            campo.setModified(False)
        self.i_estado.clear()
        if pr is None:
            self.i_titulo.setText("Otra cuenta de correo")
            self.i_nota.hide()
            self._aceptar_ssl = False
        else:
            _id, nombre, _ic, _d, imap, iseg, smtp, sseg, nota, ssl_propio = pr
            self.i_titulo.setText(nombre)
            self.i_imap.setText(imap)
            self.i_smtp.setText(smtp)
            for campo in (self.i_imap, self.i_smtp):
                campo.setModified(True)          # que no los cambie la sugerencia por dominio
            self.i_imap_seg.setCurrentIndex(self.i_imap_seg.findData(iseg))
            self.i_smtp_seg.setCurrentIndex(self.i_smtp_seg.findData(sseg))
            self.i_nota.setText(nota)
            self.i_nota.setVisible(bool(nota))
            self._aceptar_ssl = ssl_propio
        self.pila.setCurrentIndex(2)
        self.i_correo.setFocus()

    def _sugerir(self, correo):
        dom = correo.split("@", 1)[1] if "@" in correo else ""
        for campo, val in ((self.i_imap, f"imap.{dom}" if dom else ""), (self.i_smtp, f"smtp.{dom}" if dom else ""),
                           (self.i_imap_user, correo), (self.i_smtp_user, correo)):
            if not campo.isModified():
                campo.setText(val)

    def _imap_anadir(self):
        d = {"nombre": self.i_nombre.text().strip(), "correo": self.i_correo.text().strip(),
             "pass": self.i_pass.text(), "imap": self.i_imap.text().strip(),
             "imap_user": self.i_imap_user.text().strip(), "imap_seg": self.i_imap_seg.currentData(),
             "smtp": self.i_smtp.text().strip(), "smtp_user": self.i_smtp_user.text().strip(),
             "smtp_seg": self.i_smtp_seg.currentData(), "ssl_propio": self._aceptar_ssl}
        if "@" not in d["correo"] or not d["imap"] or not d["smtp"] or not d["pass"]:
            self._estado("Rellena el correo, la contraseña y los dos servidores.", True)
            return
        self.btn_imap.setEnabled(False)
        self._estado("Comprobando el servidor…", False)
        self._res = None
        threading.Thread(target=self._imap_probar, args=(d,), daemon=True).start()
        self._esperar = QTimer(self)
        self._esperar.timeout.connect(lambda: self._imap_resultado(d))
        self._esperar.start(150)

    @staticmethod
    def _host_port(h, porDef):
        if ":" in h:
            a, b = h.rsplit(":", 1)
            if b.isdigit():
                return a, int(b)
        return h, porDef

    def _imap_probar(self, d):
        try:
            # Proton Mail Bridge usa un certificado propio en 127.0.0.1
            ctx = ssl._create_unverified_context() if d["ssl_propio"] else ssl.create_default_context()
            h, p = self._host_port(d["imap"], 993 if d["imap_seg"] == "ssl" else 143)
            m = imaplib.IMAP4_SSL(h, p, ssl_context=ctx, timeout=15) if d["imap_seg"] == "ssl" \
                else imaplib.IMAP4(h, p, timeout=15)
            if d["imap_seg"] == "tls":
                m.starttls(ssl_context=ctx)
            m.login(d["imap_user"], d["pass"])
            m.logout()
            h, p = self._host_port(d["smtp"], 465 if d["smtp_seg"] == "ssl" else 587)
            s = smtplib.SMTP_SSL(h, p, context=ctx, timeout=15) if d["smtp_seg"] == "ssl" \
                else smtplib.SMTP(h, p, timeout=15)
            if d["smtp_seg"] == "tls":
                s.starttls(context=ctx)
            if d["smtp_user"]:
                s.login(d["smtp_user"], d["pass"])
            s.quit()
            self._res = ""
        except imaplib.IMAP4.error:
            self._res = "El servidor IMAP no acepta el usuario o la contraseña."
        except smtplib.SMTPAuthenticationError:
            self._res = "El servidor SMTP no acepta el usuario o la contraseña."
        except Exception as e:
            self._res = f"No se pudo conectar: {e}"

    def _imap_resultado(self, d):
        if self._res is None:
            return
        self._esperar.stop()
        self.btn_imap.setEnabled(True)
        if self._res:
            self._estado(self._res, True)
            return
        try:
            tc.alta_imap(d["nombre"] or d["correo"], d["correo"], d["imap"], d["imap_user"], d["pass"],
                         d["smtp"], d["smtp_user"], d["pass"], d["imap_seg"], d["smtp_seg"], d["ssl_propio"])
        except tc.ErrorCuentas as e:
            self._estado(str(e), True)
            return
        self.accept()

    def _estado(self, texto, error):
        self.i_estado.setText(texto)
        self.i_estado.setStyleSheet("color: #e01b24;" if error else f"color: {self.c['muted']};")
