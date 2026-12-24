"""Cuentas de Claude y ChatGPT desde Proveedores: estado, entrar, cambiar de cuenta y cerrar sesión.

Copia cuentas.py a nucleo/ y pone los botones en la ficha del proveedor. Lo aplica 16_connorai.py."""
import os
import shutil

AQUI = os.path.dirname(os.path.abspath(__file__))

DIALOGO = '''class DialogoCuenta(QDialog):
    """Entrar con una cuenta de Claude o ChatGPT. Se entra en la página oficial, en el navegador."""
    comprobada = Signal(object)

    def __init__(self, parent, cmd: str) -> None:
        super().__init__(parent)
        self.cmd, self.nombre = cmd, cuentas.NOMBRES[cmd]
        self.enlace, self._salida, self._fin = "", "", False
        self.setWindowTitle(f"Entrar en {self.nombre}")
        self.setFixedWidth(520)
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(0)
        raiz.addWidget(BarraTitulo(self, self.windowTitle()))
        cuerpo = QWidget()
        v = QVBoxLayout(cuerpo)
        v.setContentsMargins(20, 16, 20, 16)
        v.setSpacing(12)
        raiz.addWidget(cuerpo, 1)
        txt = QLabel(f"Se ha abierto la página de {self.nombre} en tu navegador. Entra allí con la cuenta que "
                     "quieras usar en ConnorAi.\\n\\nSi la página ya tiene abierta otra cuenta, cámbiala allí o copia "
                     "el enlace y ábrelo en una ventana privada.")
        txt.setWordWrap(True)
        self.txt = txt
        v.addWidget(txt)
        self.e_codigo = QLineEdit()
        self.e_codigo.setPlaceholderText("Si la página te da un código, pégalo aquí")
        self.e_codigo.returnPressed.connect(self._enviar_codigo)
        self.b_codigo = QPushButton("Enviar")
        self.b_codigo.setObjectName("secundario")
        self.b_codigo.setAutoDefault(False)
        self.b_codigo.clicked.connect(self._enviar_codigo)
        fc = QHBoxLayout()
        fc.addWidget(self.e_codigo, 1)
        fc.addWidget(self.b_codigo)
        v.addLayout(fc)
        self.e_codigo.setVisible(cmd == "claude")
        self.b_codigo.setVisible(cmd == "claude")
        self.msg = QLabel("Esperando a que entres…")
        self.msg.setObjectName("estado")
        self.msg.setWordWrap(True)
        v.addWidget(self.msg)
        fila = QHBoxLayout()
        self.b_enlace = QPushButton("Copiar enlace")
        self.b_enlace.setObjectName("secundario")
        self.b_enlace.setAutoDefault(False)
        self.b_enlace.setEnabled(False)
        self.b_enlace.clicked.connect(self._copiar_enlace)
        fila.addWidget(self.b_enlace)
        fila.addStretch(1)
        b = QPushButton("Cancelar")
        b.setObjectName("secundario")
        b.setAutoDefault(False)
        b.clicked.connect(self.reject)
        fila.addWidget(b)
        v.addLayout(fila)
        self.comprobada.connect(self._comprobada)
        self.proc = QProcess(self)
        self.proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.proc.readyReadStandardOutput.connect(self._leer)
        self.proc.finished.connect(self._terminado)
        self.proc.errorOccurred.connect(self._sin_arrancar)
        try:
            carpeta = cuentas.preparar_entrada(cmd)
        except OSError as e:
            self.msg.setText(f"No se ha podido preparar la entrada: {e}")
            return
        env = QProcessEnvironment()
        for k, val in cuentas.entorno(cmd, en=carpeta).items():
            env.insert(k, val)
        self.proc.setProcessEnvironment(env)
        self.proc.setWorkingDirectory(str(carpeta))
        self.proc.start(cuentas.programa(cmd) or cmd, cuentas.ENTRAR[cmd])

    def showEvent(self, e) -> None:  # noqa: N802
        super().showEvent(e)
        self.txt.setMinimumHeight(self.txt.heightForWidth(480))     # si no, el texto sale cortado
        self.adjustSize()

    def _leer(self) -> None:
        self._salida += bytes(self.proc.readAllStandardOutput()).decode("utf-8", "replace")
        limpio = re.sub(r"\\x1b\\[[0-9;?]*[A-Za-z]", "", self._salida)
        enlaces = [u for u in re.findall(r"https://\\S+(?=\\s)", limpio) if "auth" in u]
        if enlaces:
            self.enlace = enlaces[-1]
            self.b_enlace.setEnabled(True)

    def _copiar_enlace(self) -> None:
        QApplication.clipboard().setText(self.enlace)
        self.msg.setText("Enlace copiado. Esperando a que entres…")

    def _enviar_codigo(self) -> None:
        codigo = self.e_codigo.text().strip()
        if codigo and self.proc.state() == QProcess.ProcessState.Running:
            self.proc.write((codigo + "\\n").encode())
            self.e_codigo.clear()
            self.msg.setText("Comprobando el código…")

    def _sin_arrancar(self, err) -> None:
        if err == QProcess.ProcessError.FailedToStart:
            self.msg.setText(f"No se ha podido abrir el programa «{self.cmd}».")

    def _terminado(self, *_a) -> None:
        if self._fin:
            return
        self.msg.setText("Comprobando la cuenta…")
        carpeta = cuentas.raiz() / f"{self.cmd}.nueva"

        def comprobar():
            d = cuentas.estado(self.cmd, en=carpeta)
            try:
                self.comprobada.emit(d)
            except RuntimeError:
                pass    # la ventana ya se ha cerrado
        threading.Thread(target=comprobar, daemon=True).start()

    def _comprobada(self, d: dict) -> None:
        if self._fin:
            return
        if not d["dentro"]:
            self.msg.setText("No se ha completado la entrada. Cierra esta ventana y vuelve a intentarlo.")
            return
        try:
            cuentas.confirmar_entrada(self.cmd)
        except OSError as e:
            self.msg.setText(f"No se ha podido guardar la cuenta: {e}")
            return
        self.accept()

    def done(self, r: int) -> None:
        self._fin = True
        if self.proc.state() != QProcess.ProcessState.NotRunning:
            self.proc.terminate()       # «codex» es un lanzador: así cierra también al que espera al navegador
            if not self.proc.waitForFinished(2000):
                self.proc.kill()
                self.proc.waitForFinished(1000)
        cuentas.descartar_entrada(self.cmd)
        super().done(r)


'''

METODOS = '''    # ---------- cuentas de Claude y ChatGPT ----------
    def _cli_actual(self) -> str | None:
        return T.Provider(self.items[self.idx]).cli if self.idx is not None else None

    def _mostrar_cuenta(self, cmd: str | None) -> None:
        self.fila_cuenta.setVisible(cmd is not None)
        if cmd is None:
            return
        self.lbl_sesion.setText("Comprobando la cuenta…")
        for b in (self.b_entrar, self.b_salir, self.b_pc):
            b.hide()

        def work():
            d = cuentas.estado(cmd)
            try:
                self.cuenta_lista.emit(cmd, d)
            except RuntimeError:
                pass    # el panel ya se ha cerrado
        threading.Thread(target=work, daemon=True).start()

    def _pintar_cuenta(self, cmd: str, d: dict) -> None:
        if cmd != self._cli_actual():
            return
        nombre, prog = cuentas.NOMBRES[cmd], cuentas.PROGRAMAS[cmd]
        quien = " · ".join(x for x in (d["cuenta"], d["plan"]) if x)
        if not d["instalado"]:
            self.lbl_sesion.setText(f"Falta el programa «{cmd}» ({prog}). Instálalo para usar tu cuenta.")
            return
        if d["propia"]:
            txt = (f"Cuenta de ConnorAi: {quien or 'sesión iniciada'}" if d["dentro"] else
                   f"No has entrado en {nombre}.")
        else:
            txt = (f"Usa la sesión de {prog} de este PC" + (f": {quien}" if quien else ".") if d["dentro"] else
                   f"No has entrado en {nombre}.")
        self.lbl_sesion.setText(txt)
        self.b_entrar.setText("Entrar…" if not d["dentro"] else "Cambiar de cuenta…" if d["propia"] else
                              "Usar otra cuenta…")
        self.b_entrar.show()
        self.b_salir.setVisible(d["propia"] and d["dentro"])
        self.b_pc.setText(f"Usar la de {prog}")
        self.b_pc.setToolTip(f"Volver a usar la sesión de {prog} de este PC")
        self.b_pc.setVisible(d["propia"])

    def _entrar_cuenta(self) -> None:
        cmd = self._cli_actual()
        if cmd is None:
            return
        if DialogoCuenta(self, cmd).exec() == QDialog.DialogCode.Accepted:
            self.decir(f"√ ConnorAi ya usa tu cuenta de {cuentas.NOMBRES[cmd]}.", "ok")
        self._mostrar_cuenta(self._cli_actual())

    def _dejar_cuenta(self, volver_al_pc: bool) -> None:
        cmd = self._cli_actual()
        if cmd is None:
            return
        nombre, prog = cuentas.NOMBRES[cmd], cuentas.PROGRAMAS[cmd]
        r = QMessageBox.question(
            self, "Usar la sesión del PC" if volver_al_pc else "Cerrar sesión",
            f"Se cerrará la sesión de {nombre} en ConnorAi" + (f" y se usará la de {prog}." if volver_al_pc else ".")
            + f" La de {prog} no cambia.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
        if r != QMessageBox.StandardButton.Yes:
            return
        self.lbl_sesion.setText("Cerrando la sesión…")
        for b in (self.b_entrar, self.b_salir, self.b_pc):
            b.hide()

        def work():
            (cuentas.usar_la_del_pc if volver_al_pc else cuentas.cerrar_sesion)(cmd)
            d = cuentas.estado(cmd)
            try:
                self.cuenta_lista.emit(cmd, d)
            except RuntimeError:
                pass
        threading.Thread(target=work, daemon=True).start()

'''

CAMBIOS = {
    "connorai.py": [
        ("import servidor_remoto as SR  # noqa: E402\n",
         "import servidor_remoto as SR  # noqa: E402\nimport cuentas  # noqa: E402\n"),
        ("class DetalleModelo(QDialog):\n", DIALOGO + "class DetalleModelo(QDialog):\n"),
        ('    Mismo proveedores.json que TermIA. Se usa dentro de Ajustes y en la ventana Proveedores."""\n',
         '    Mismo proveedores.json que TermIA. Se usa dentro de Ajustes y en la ventana Proveedores."""\n'
         '    cuenta_lista = Signal(str, object)\n'),
        ("        inf.addWidget(self.lbl_prov_cuenta)\n", '''        inf.addWidget(self.lbl_prov_cuenta)
        self.fila_cuenta = QWidget()
        fc = QHBoxLayout(self.fila_cuenta)
        fc.setContentsMargins(0, 8, 0, 2)
        fc.setSpacing(8)
        self.lbl_sesion = QLabel()
        self.lbl_sesion.setWordWrap(True)
        fc.addWidget(self.lbl_sesion, 1)
        self.b_pc, self.b_salir, self.b_entrar = QPushButton(), QPushButton("Cerrar sesión"), QPushButton()
        for b, accion in ((self.b_pc, lambda: self._dejar_cuenta(True)),
                          (self.b_salir, lambda: self._dejar_cuenta(False)), (self.b_entrar, self._entrar_cuenta)):
            b.setObjectName("chip")
            b.clicked.connect(lambda _=False, accion=accion: accion())
            fc.addWidget(b, 0, Qt.AlignVCenter)
        self.fila_cuenta.hide()
        self.cuenta_lista.connect(self._pintar_cuenta)
        inf.addWidget(self.fila_cuenta)
'''),
        ("        self._actualizar_info(p)\n        self.tabla_modelos(p or {})\n",
         "        self._actualizar_info(p)\n        self._mostrar_cuenta(self._cli_actual())\n"
         "        self.tabla_modelos(p or {})\n"),
        ("    def _menu_proveedor(self, nombre: str, boton) -> None:\n",
         METODOS + "    def _menu_proveedor(self, nombre: str, boton) -> None:\n"),
        ("·  sin clave API  ·  usa tu sesión ya iniciada", "·  sin clave API"),
        ('f"Sin clave API: usa tu sesión ya iniciada con el comando «{cmd}» en este PC."',
         'f"Sin clave API: entra con tu cuenta de {cuentas.NOMBRES[cmd]} en Proveedores."'),
    ],
    "nucleo/termia.py": [
        ('''        for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "OPENAI_API_KEY", "CODEX_API_KEY"):
            env.pop(k, None)
''', '''        import cuentas
        env = cuentas.entorno(cmd, env)     # y con la cuenta propia de ConnorAi, si la hay
'''),
        ('''Abre la pestaña Terminal, escribe "
               f"«{orden}» y entra con tu cuenta; después vuelve a enviar el mensaje.")''',
         '''Ve a Proveedores, elige "
               f"{nombre} y entra con tu cuenta; después vuelve a enviar el mensaje.")'''),
        ('''    nombre, orden = ("Claude", "claude auth login") if cmd == "claude" else ("ChatGPT", "codex login")
''', '''    nombre = "Claude" if cmd == "claude" else "ChatGPT"
'''),
        ('''            p / "termia.log"]
''', '''            p / "termia.log",
            *(datos_dir() / "Cuentas" / d / f for d, f in (("claude", ".credentials.json"), ("codex", "auth.json")))]
'''),
    ],
}


def aplicar(copia: str) -> None:
    shutil.copy2(os.path.join(AQUI, "cuentas.py"), os.path.join(copia, "nucleo"))
    for rel, pares in CAMBIOS.items():
        p = os.path.join(copia, rel)
        with open(p, encoding="utf-8") as f:
            s = f.read()
        for a, b in pares:
            if s.count(a) != 1:
                raise SystemExit(f"{rel}: {a[:80]!r} aparece {s.count(a)} veces y se esperaba 1; revisar")
            s = s.replace(a, b)
        with open(p, "w", encoding="utf-8") as f:
            f.write(s)
