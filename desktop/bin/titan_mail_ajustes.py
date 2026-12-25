"""Ajustes de Correo: general, cuentas, plantillas, reglas, etiquetas y atajos.

Se carga solo al abrirlos, para no gastar memoria mientras se lee el correo. Los cambios se guardan al momento.
"""
import subprocess

from PySide6.QtCore import QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                               QPushButton, QScrollArea, QStackedWidget, QTextEdit, QToolButton, QVBoxLayout, QWidget)

import titan_corrector
import titan_cuentas as tc
from titan_mail_motor import CAMPOS, CARPETAS, guardar_ajustes, leer_ajustes

ATAJOS = [("Ctrl+N", "Escribir un mensaje"), ("Ctrl+Intro", "Enviar"), ("Ctrl+R", "Responder"),
          ("Ctrl+Mayús+R", "Responder a todos"), ("Ctrl+Mayús+F", "Reenviar"), ("Ctrl+F", "Buscar"),
          ("Ctrl+L", "Etiquetas"), ("Supr", "Eliminar"), ("F5", "Actualizar"), ("Intro", "Abrir el mensaje elegido"),
          ("Esc", "Volver a la lista"), ("Ctrl+,", "Ajustes")]
ACCIONES = [("mover", "Mover a una carpeta"), ("etiquetar", "Poner una etiqueta"), ("leido", "Marcar como leído"),
            ("destacar", "Destacar")]


def colores_cuentas(k):
    """Los colores con los nombres que usa el diálogo de cuentas del Centro de control."""
    return {**k, "muted": k["dim"]}


def anadir_cuenta(v):
    """El mismo diálogo que en el Centro de control."""
    from titan_cuentas_ui import DialogoAlta
    if not tc.disponible():
        QMessageBox.warning(v, "Correo", "El servicio de cuentas del sistema no está disponible.")
        return
    d = DialogoAlta(colores_cuentas(v.col()), v)
    d.setObjectName("alta")
    d.setStyleSheet("QDialog {}")   # el nombre se pone tarde: así Qt vuelve a mirar los estilos de dentro
    d.exec()
    v.mirar_cuentas()


def programa_de_correo():
    try:
        return subprocess.run(["xdg-mime", "query", "default", "x-scheme-handler/mailto"], capture_output=True,
                              text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return None


class Interruptor(QCheckBox):
    """El interruptor del Centro de control."""

    def __init__(self, v, si, al_cambiar, nombre=""):
        super().__init__(accessibleName=nombre)
        self.v = v
        self.setChecked(si)
        self.setCursor(Qt.PointingHandCursor)
        self.toggled.connect(al_cambiar)

    def sizeHint(self):
        return QSize(38, 24)

    minimumSizeHint = sizeHint

    def hitButton(self, p):
        return self.rect().contains(p)

    def paintEvent(self, _):
        k, p, y = self.v.col(), QPainter(self), (self.height() - 20) / 2
        p.setRenderHint(QPainter.Antialiasing)
        fondo = QColor(k["accent"] if self.isChecked() else k["dim"])
        if not self.isChecked():
            fondo.setAlpha(110)
        p.setPen(QColor(k["text"]) if self.hasFocus() else Qt.NoPen)
        p.setBrush(fondo)
        p.drawRoundedRect(QRectF(.5, y, 36, 20), 10, 10)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(QRectF(18.5 if self.isChecked() else 2.5, y + 2, 16, 16))


def boton(texto, fn, nombre="normal"):
    b = QPushButton(texto, objectName=nombre, autoDefault=False)
    b.clicked.connect(lambda: fn())
    return b


def desplegable(opciones, actual, fn):
    """opciones: [(valor, texto)]"""
    c = QComboBox()
    for valor, texto in opciones:
        c.addItem(texto, valor)
    c.setCurrentIndex(max(0, c.findData(actual)))
    c.currentIndexChanged.connect(lambda _: fn(c.currentData()))
    c.wheelEvent = lambda e: e.ignore()   # la rueda desplaza la página, no cambia el ajuste
    return c


class Formulario(QDialog):
    """Base de los diálogos pequeños: campos y Cancelar/Guardar."""

    def __init__(self, padre, titulo):
        super().__init__(padre)
        self.setWindowTitle(titulo)
        self.setObjectName("raiz")
        self.setMinimumWidth(420)
        todo = QVBoxLayout(self)
        todo.setContentsMargins(22, 18, 22, 18)
        todo.setSpacing(14)
        self.l = QVBoxLayout()
        self.l.setSpacing(8)
        todo.addLayout(self.l)
        h = QHBoxLayout()
        h.addStretch(1)
        h.addWidget(boton("Cancelar", self.reject))
        self.b_guardar = boton("Guardar", self.accept, "principal")
        self.b_guardar.setDefault(True)
        h.addWidget(self.b_guardar)
        todo.addLayout(h)

    def campo(self, texto, w):
        lb = QLabel(texto, objectName="tenue")
        self.l.addWidget(lb)
        self.l.addWidget(w)
        w.rotulo = lb
        return w


class EditarPlantilla(Formulario):
    def __init__(self, padre, nombre="", texto=""):
        super().__init__(padre, "Editar plantilla" if nombre else "Plantilla nueva")
        self.nombre = self.campo("Nombre", QLineEdit(nombre, objectName="firma", maxLength=60))
        self.texto = self.campo("Texto", QTextEdit(objectName="firma", acceptRichText=False, tabChangesFocus=True))
        self.texto.setPlainText(texto)
        titan_corrector.poner(self.texto, lambda: leer_ajustes()["general"]["corrector"])
        self.texto.setMinimumHeight(150)
        self.nombre.textChanged.connect(self.mirar)
        self.texto.textChanged.connect(self.mirar)
        self.mirar()

    def mirar(self):
        self.b_guardar.setEnabled(bool(self.nombre.text().strip() and self.texto.toPlainText().strip()))


class EditarRegla(Formulario):
    def __init__(self, padre, v):
        super().__init__(padre, "Regla nueva")
        self.v = v
        self.cuenta = self.campo("En la cuenta", desplegable([(c, c.correo) for c in v.cuentas], v.sel, self.cambiar))
        self.que = self.campo("Cuando", desplegable([(k, t + " contiene") for k, (t, _) in CAMPOS.items()], "de",
                                                    lambda _: None))
        self.valor = QLineEdit(objectName="firma", placeholderText="Por ejemplo: facturas@", maxLength=120)
        self.l.addWidget(self.valor)
        self.accion = self.campo("Hacer esto", desplegable(ACCIONES, "mover", self.cambiar))
        self.destino = QComboBox()
        self.l.addWidget(self.destino)
        self.valor.textChanged.connect(self.mirar)
        self.cambiar()

    def cambiar(self, _=None):
        c, accion = self.cuenta.currentData(), self.accion.currentData()
        self.destino.clear()
        if accion == "mover":
            for k, n in c.propias + [("archivo", "Archivados"), ("papelera", "Papelera"), ("spam", "Spam")]:
                self.destino.addItem(n, k)
        elif accion == "etiquetar":
            for n in self.v.etiquetas():
                self.destino.addItem(n, n)
        self.destino.setVisible(accion in ("mover", "etiquetar"))
        self.mirar()

    def mirar(self):
        sin_destino = self.destino.isVisibleTo(self) and self.destino.currentIndex() < 0
        self.b_guardar.setEnabled(bool(self.valor.text().strip()) and not sin_destino)

    def regla(self):
        return {"cuenta": self.cuenta.currentData().correo, "campo": self.que.currentData(),
                "valor": " ".join(self.valor.text().split()), "accion": self.accion.currentData(),
                "destino": self.destino.currentData() or "", "nombre": self.destino.currentText()}


def texto_regla(g):
    hace = {"mover": f"mover a {g['nombre'] or dict(CARPETAS).get(g['destino'], g['destino'])}",
            "etiquetar": f"etiqueta «{g['destino']}»", "leido": "marcar como leído", "destacar": "destacar"}
    return f"{CAMPOS[g['campo']][0]} contiene «{g['valor']}»", hace.get(g["accion"], "")


class Ajustes(QDialog):
    PAGINAS = [("general", "General", "firma"), ("cuentas", "Cuentas", "persona"),
               ("plantillas", "Plantillas", "plantilla"), ("reglas", "Reglas", "regla"),
               ("etiquetas", "Etiquetas", "etiqueta"), ("atajos", "Atajos", "teclado")]

    def __init__(self, v, pagina="general"):
        super().__init__(v)
        self.v, self.pendiente = v, {}
        self.setWindowTitle("Ajustes de Correo")
        self.setObjectName("raiz")
        self.resize(760, 560)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        lado = QFrame(objectName="sidebar")
        lado.setFixedWidth(180)
        ll = QVBoxLayout(lado)
        ll.setContentsMargins(12, 14, 12, 12)
        ll.setSpacing(2)
        h.addWidget(lado)
        self.pila = QStackedWidget()
        h.addWidget(self.pila, 1)
        self.b, self.zonas = {}, {}
        for clave, nombre, ic in self.PAGINAS:
            b = QPushButton(nombre, objectName="carpeta", checkable=True, autoExclusive=True, autoDefault=False)
            b.setIcon(v.icono(ic))
            b.setIconSize(QSize(18, 18))
            b.clicked.connect(lambda _, k=clave: self.ir(k))
            ll.addWidget(b)
            z = QScrollArea(widgetResizable=True, objectName="lado")
            z.setFrameShape(QFrame.NoFrame)
            self.pila.addWidget(z)
            self.b[clave], self.zonas[clave] = b, z
        ll.addStretch(1)
        self.t_guardar = QTimer(self, singleShot=True, interval=600)
        self.t_guardar.timeout.connect(self.guardar_pendiente)
        v.etiquetas_cambiadas.connect(self.al_cambiar_etiquetas)
        self.ir(pagina)
        self.b[pagina].setFocus()

    def ir(self, clave):
        self.guardar_pendiente()
        self.clave = clave
        self.b[clave].setChecked(True)
        w = QWidget(objectName="lado_dentro")
        l = QVBoxLayout(w)
        l.setContentsMargins(22, 18, 22, 18)
        l.setSpacing(12)
        getattr(self, "p_" + clave)(l)
        l.addStretch(1)
        z = self.zonas[clave]
        donde = z.verticalScrollBar().value()
        z.setWidget(w)
        self.pila.setCurrentWidget(z)
        QTimer.singleShot(0, lambda: z.verticalScrollBar().setValue(donde))

    def al_cambiar_etiquetas(self):
        if self.isVisible() and self.clave == "etiquetas":
            self.ir("etiquetas")

    def done(self, r):
        self.guardar_pendiente()
        self.v.etiquetas_cambiadas.disconnect(self.al_cambiar_etiquetas)
        super().done(r)

    # --- piezas ---
    def tarjeta(self, l, titulo=""):
        if titulo:
            l.addWidget(QLabel(titulo, objectName="tenue"))
        f = QFrame(objectName="tarjeta")
        lt = QVBoxLayout(f)
        lt.setContentsMargins(16, 6, 16, 6)
        lt.setSpacing(0)
        l.addWidget(f)
        return lt

    def fila(self, l, titulo, detalle, *controles):
        if l.count():
            raya = QFrame(objectName="raya")
            raya.setFixedHeight(1)
            l.addWidget(raya)
        h = QHBoxLayout()
        h.setContentsMargins(0, 8, 0, 8)
        h.setSpacing(6)
        t = QVBoxLayout()
        t.setSpacing(1)
        t.addStretch(1)
        for texto, nombre in ((titulo, ""), (detalle, "tenue")):
            if texto:
                lb = QLabel(texto, objectName=nombre, wordWrap=True, textFormat=Qt.PlainText)
                t.addWidget(lb)
        t.addStretch(1)
        h.addLayout(t, 1)
        for c in controles:
            h.addWidget(c, 0, Qt.AlignVCenter)
        l.addLayout(h)

    def nota(self, l, texto):
        l.addWidget(QLabel(texto, objectName="tenue", wordWrap=True))

    def poner(self, seccion, clave, valor):
        self.v.poner_ajuste(seccion, clave, valor)

    def luego(self, seccion, clave, leer):
        """Guarda un texto cuando se deja de escribir."""
        self.pendiente[(seccion, clave)] = leer
        self.t_guardar.start()

    def guardar_pendiente(self):
        self.t_guardar.stop()
        for (seccion, clave), leer in self.pendiente.items():
            if seccion == "cuentas":
                self.dato_cuenta(clave, "nombre", leer())
            else:
                self.poner(seccion, clave, leer())
        self.pendiente = {}

    def dato_cuenta(self, correo, clave, valor):
        self.poner("cuentas", correo, {**leer_ajustes()["cuentas"].get(correo, {}), clave: valor})

    # --- páginas ---
    def p_general(self, l):
        g = leer_ajustes()["general"]

        def si(clave):
            return Interruptor(self.v, g[clave], lambda x: self.poner("general", clave, x))

        def lista(clave, opciones):
            return desplegable(opciones, g[clave], lambda x: self.poner("general", clave, x))
        t = self.tarjeta(l, "Avisos")
        self.fila(t, "Avisar del correo nuevo", "También con Correo cerrado", si("avisos"))
        self.fila(t, "Mirar si hay correo", "", lista("cada", [(5, "Cada 5 minutos"), (15, "Cada 15 minutos"),
                                                              (30, "Cada media hora"), (60, "Cada hora")]))
        t = self.tarjeta(l, "Lista y lectura")
        self.fila(t, "Agrupar por conversaciones", "Un mensaje y sus respuestas, en una sola línea", si("conversaciones"))
        self.fila(t, "Lista compacta", "Caben más mensajes", si("compacta"))
        self.fila(t, "Enseñar el principio del texto", "", si("vista_previa"))
        self.fila(t, "Panel de lectura", "La lista y el mensaje abierto, a la vez", lista("lectura", self.v.LECTURA))
        self.fila(t, "Marcar como leído al abrir", "", si("leido_al_abrir"))
        self.fila(t, "Mostrar las imágenes de internet", "Quien te escribe puede saber que has abierto el mensaje", si("imagenes"))
        if any(c.gmail for c in self.v.cuentas):
            self.fila(t, "Separar promociones y redes sociales", "Como las reparte Gmail", si("separar"))
        self.fila(t, "Después de archivar o eliminar", "", lista("tras_mover", [("lista", "Volver a la lista"),
                                                                             ("siguiente", "Abrir el siguiente")]))
        t = self.tarjeta(l, "Escribir")
        if len(self.v.cuentas) > 1:
            self.fila(t, "Escribir desde", "", lista("defecto", [("", "La primera cuenta")] + [
                (c.correo, c.correo) for c in self.v.cuentas]))
        self.fila(t, "Corrector ortográfico", "Subraya las faltas en castellano, catalán e inglés. Botón derecho para corregirlas",
                  si("corrector"))
        self.fila(t, "Autocorregir al escribir", "Corrige las faltas claras sin preguntar. La tecla de borrar o Ctrl+Z lo deshacen. "
                  "También vale para ConnorAi", Interruptor(self.v, titan_corrector.autocorrige(), titan_corrector.autocorregir))
        self.fila(t, "Tiempo para deshacer un envío", "", lista("deshacer", [(0, "No esperar"), (8, "8 segundos"),
                                                                      (15, "15 segundos"), (30, "30 segundos")]))
        actual = programa_de_correo()
        if actual is not None:
            if actual == "titan-mail.desktop":
                b = QLabel("Correo", objectName="tenue")
            else:
                b = boton("Usar Correo", self.por_defecto)
            self.fila(t, "Enlaces de correo", "Con qué se abren las direcciones al pulsarlas en una web", b)

    def por_defecto(self):
        subprocess.run(["xdg-mime", "default", "titan-mail.desktop", "x-scheme-handler/mailto"], check=False)
        self.ir("general")

    def p_cuentas(self, l):
        try:
            cuentas = tc.listar()
        except tc.ErrorCuentas as e:
            self.nota(l, f"No se pudieron leer las cuentas: {e}")
            return
        a = leer_ajustes()
        for c in cuentas:
            correo = c["identidad"]
            t = self.tarjeta(l)
            self.fila(t, correo, c["proveedor"], boton("Quitar", lambda c=c: self.quitar(c)))
            if c["atencion"]:
                self.fila(t, "Hay que volver a iniciar sesión", "Quita la cuenta y añádela de nuevo.")
            mail = next((s for s in c["servicios"] if s["prop"] == "MailDisabled"), None)
            if c["tipo"] in ("ms_graph", "exchange"):
                self.fila(t, "Su correo todavía no se puede leer aquí",
                          "Microsoft usa otro sistema que Correo aún no entiende.")
                continue
            if not mail:
                self.fila(t, "Esta cuenta no tiene correo", "")
                continue
            self.fila(t, "Usar en Correo", "", Interruptor(self.v, mail["activo"], lambda x, c=c: self.encender(c, x),
                                                           "Usar en Correo"))
            if not mail["activo"]:
                continue
            suyo = a["cuentas"].get(correo, {})
            self.fila(t, "Avisar de su correo", "", Interruptor(self.v, suyo.get("avisos", True),
                                                                lambda x, e=correo: self.dato_cuenta(e, "avisos", x)))
            cta = next((x for x in self.v.cuentas if x.correo == correo), None)
            if cta and len(self.v.cuentas) > 1:
                colores = []
                for n, color in self.v.COLORES:
                    b = QToolButton(objectName="color", checkable=True, autoExclusive=True, toolTip=n, accessibleName=n)
                    b.setIcon(self.v.punto(color, 26))
                    b.setIconSize(QSize(14, 14))
                    b.setChecked(color == self.v.color_de(cta))
                    b.clicked.connect(lambda _, x=color, e=correo: self.dato_cuenta(e, "color", x))
                    colores.append(b)
                grupo = QWidget()
                h = QHBoxLayout(grupo)
                h.setContentsMargins(0, 0, 0, 0)
                h.setSpacing(0)
                for b in colores:
                    h.addWidget(b)
                self.fila(t, "Color", "", grupo)
            n = QLineEdit(suyo.get("nombre") or (cta.nombre if cta else ""), objectName="firma",
                          placeholderText="Como lo verán los demás")
            n.setFixedWidth(260)
            n.textEdited.connect(lambda _, n=n, e=correo: self.luego("cuentas", e, lambda: n.text().strip()))
            self.fila(t, "Tu nombre", "", n)
            f = QTextEdit(objectName="firma", acceptRichText=False, tabChangesFocus=True)
            f.setPlainText(a["firmas"].get(correo, ""))
            f.setPlaceholderText("Sin firma")
            f.setFixedSize(260, 70)
            titan_corrector.poner(f, lambda: leer_ajustes()["general"]["corrector"])
            f.textChanged.connect(lambda f=f, e=correo: self.luego("firmas", e, lambda: f.toPlainText().strip()))
            self.fila(t, "Firma", "Al final de cada mensaje", f)
        if not cuentas:
            self.nota(l, "Todavía no hay ninguna cuenta.")
        h = QHBoxLayout()
        h.addWidget(boton("Añadir cuenta…", self.anadir, "principal"))
        h.addStretch(1)
        l.addLayout(h)
        self.nota(l, "Son las mismas cuentas que en el Centro de control.")

    def anadir(self):
        anadir_cuenta(self.v)
        self.ir("cuentas")

    def encender(self, c, si):
        try:
            tc.activar_servicio(c["path"], "MailDisabled", si)
        except tc.ErrorCuentas as e:
            QMessageBox.warning(self, "Correo", f"No se pudo cambiar: {e}")
        self.v.mirar_cuentas()
        QTimer.singleShot(200, lambda: self.isVisible() and self.clave == "cuentas" and self.ir("cuentas"))

    def quitar(self, c):
        if QMessageBox.question(self, "Correo", f"¿Quitar la cuenta {c['identidad']}?\n\nDejarán de usarla todas las "
                                "aplicaciones, también el calendario y los contactos. En el servidor no se borra nada."
                                ) != QMessageBox.Yes:
            return
        self.pendiente = {}
        try:
            tc.quitar(c["path"])
        except tc.ErrorCuentas as e:
            QMessageBox.warning(self, "Correo", f"No se pudo quitar: {e}")
        self.v.mirar_cuentas()
        self.ir("cuentas")

    def cambiar_lista(self, seccion, fn):
        """Cambia una de las listas guardadas y vuelve a dibujar la página."""
        a = leer_ajustes()
        fn(a[seccion])
        guardar_ajustes(a)
        self.v.recargar_ajustes()
        self.ir(self.clave)

    def p_plantillas(self, l):
        self.nota(l, "Textos que repites a menudo. Se insertan con el botón de plantillas al escribir.")
        ps = leer_ajustes()["plantillas"]
        if ps:
            t = self.tarjeta(l)
        for n, p in enumerate(ps):
            self.fila(t, p["nombre"], " ".join(p["texto"].split())[:90],
                      self.v.boton("borradores", "Editar", lambda n=n: self.plantilla(n), 16),
                      self.v.boton("papelera", "Eliminar", lambda n=n: self.cambiar_lista("plantillas", lambda x: x.pop(n)), 16))
        self.nuevo(l, "Plantilla nueva…", self.plantilla)

    def nuevo(self, l, texto, fn):
        h = QHBoxLayout()
        b = boton(texto, fn)
        h.addWidget(b)
        h.addStretch(1)
        l.addLayout(h)
        return b

    def plantilla(self, n=None):
        p = leer_ajustes()["plantillas"][n] if n is not None else {"nombre": "", "texto": ""}
        d = EditarPlantilla(self, p["nombre"], p["texto"])
        if d.exec() != QDialog.Accepted:
            return
        nueva = {"nombre": d.nombre.text().strip(), "texto": d.texto.toPlainText().strip()}
        self.cambiar_lista("plantillas", lambda x: x.append(nueva) if n is None else x.__setitem__(n, nueva))

    def p_reglas(self, l):
        self.nota(l, "Lo que se hace solo con el correo que llega a Recibidos, también con Correo cerrado.")
        rs = leer_ajustes()["reglas"]
        if rs:
            t = self.tarjeta(l)
        for n, g in enumerate(rs):
            cuando, hace = texto_regla(g)
            self.fila(t, cuando, hace[:1].upper() + hace[1:] + (f"  ·  {g['cuenta']}" if len(self.v.cuentas) > 1 else ""),
                      self.v.boton("papelera", "Eliminar", lambda n=n: self.cambiar_lista("reglas", lambda x: x.pop(n)), 16))
        self.nuevo(l, "Regla nueva…", self.regla).setEnabled(bool(self.v.cuentas))

    def regla(self):
        d = EditarRegla(self, self.v)
        if d.exec() == QDialog.Accepted:
            self.v.guardar_regla(d.regla())
            self.ir("reglas")

    def p_etiquetas(self, l):
        es = self.v.etiquetas()
        if es:
            t = self.tarjeta(l)
        else:
            self.nota(l, "Todavía no hay ninguna. Un mensaje puede llevar varias, y al archivarlo las conserva.")
        for n in es:
            muestra = QLabel()
            muestra.setPixmap(self.v.trazo("etiqueta", 18, self.v.color_etiqueta(n)))
            self.fila(t, n, "", muestra, self.v.boton("borradores", "Nombre y color", lambda n=n: self.v.editar_etiqueta(n), 16),
                      self.v.boton("papelera", "Eliminar", lambda n=n: self.v.borrar_etiqueta(n), 16))
        self.nuevo(l, "Etiqueta nueva…", self.v.etiqueta_nueva).setEnabled(bool(self.v.cuentas))

    def p_atajos(self, l):
        t = self.tarjeta(l)
        for tecla, que in ATAJOS:
            self.fila(t, que, "", QLabel(tecla, objectName="tenue"))


