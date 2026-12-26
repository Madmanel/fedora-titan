"""Lo que queda en cada proveedor, en Proveedores y al pie de la conversación.

Copia limites.py y limites_ui.py a nucleo/ y los une con la ventana. Lo aplica 16_connorai.py, después de
connorai_cuentas.py."""
import os
import shutil

AQUI = os.path.dirname(os.path.abspath(__file__))

CAMBIOS = {
    "nucleo/termia.py": [
        ('''    try:
        return urllib.request.urlopen(req, timeout=timeout, context=ssl_context())
    except urllib.error.HTTPError as e:
''', '''    import limites
    modelo = str(body.get("model") or "") if isinstance(body, dict) else ""
    try:
        r = urllib.request.urlopen(req, timeout=timeout, context=ssl_context())
        limites.anotar(url, r.headers, modelo)
        return r
    except urllib.error.HTTPError as e:
        limites.anotar(url, e.headers, modelo)
'''),
    ],
    "connorai.py": [
        ("import cuentas  # noqa: E402\n", "import cuentas  # noqa: E402\nimport limites  # noqa: E402\n"
                                           "from limites_ui import Limites, VistaLimites  # noqa: E402\n"),
        ('''    def construir(self) -> None:
        raiz = QWidget()
''', '''    def construir(self) -> None:
        self.limites = Limites(self)
        self.limites.cambiado.connect(self._limite_cambiado)
        raiz = QWidget()
'''),
        ('''    def actualizar_contexto(self) -> None:
''', '''    def _limite_cambiado(self, nombre: str) -> None:
        self.prov_panel.pintar_limites()
        p = self.current_provider()
        if p and p.get("nombre") == nombre:
            self.actualizar_contexto()

    def actualizar_contexto(self) -> None:
'''),
        ('''            if self.lbl_contexto.text() != txt:
''', '''            queda, pct_queda = limites.corto(self.limites.de(p))
            if queda:
                txt = txt.replace(" · incluido en tu suscripción", "") + f" · te queda{'n' if '$' in queda else ''} {queda}"
                if pct_queda is not None and pct_queda <= 10:
                    color = self.colores()["warn"] if not color else color
            if self.lbl_contexto.text() != txt:
'''),
        # Al terminar una respuesta y al elegir proveedor
        ('''                self._actualizar_cola()
                self.actualizar_contexto()
                if self.busy:
''', '''                self._actualizar_cola()
                self.actualizar_contexto()
                if self.current_provider():
                    self.limites.pedir([self.current_provider()], 60)
                if self.busy:
'''),
        ('''        self.provider_changed()
        p, m = self.current_provider(), self.current_model()
        if p:
''', '''        self.provider_changed()
        p, m = self.current_provider(), self.current_model()
        if p:
            self.limites.pedir([p], 300)
'''),
        # Lista de proveedores
        ('''        lay.addWidget(self.lbl, 1)
        self.b = QPushButton("⋯")
        self.b.setObjectName("icono")
        self.b.setFixedSize(26, 26)
        self.b.setToolTip("Opciones: editar datos, guardar y cargar modelos, borrar")
''', '''        lay.addWidget(self.lbl, 1)
        self.queda = QLabel()
        self.queda.setObjectName("estado")
        self.queda.setAttribute(Qt.WA_TransparentForMouseEvents)
        lay.addWidget(self.queda)
        self.b = QPushButton("⋯")
        self.b.setObjectName("icono")
        self.b.setFixedSize(26, 26)
        self.b.setToolTip("Opciones: editar datos, guardar y cargar modelos, borrar")
'''),
        ('''        self.lbl.setText(self.lbl.fontMetrics().elidedText(self.nombre, Qt.ElideRight, max(20, self.lbl.width())))
''', '''        self.lbl.setText(self.lbl.fontMetrics().elidedText(self.nombre, Qt.ElideRight, max(20, self.lbl.width())))

    def poner_queda(self, txt: str) -> None:
        self.queda.setText(txt)
        self.layout().activate()        # el nombre se recorta con el sitio que le queda ahora
        self.lbl.setText(self.lbl.fontMetrics().elidedText(self.nombre, Qt.ElideRight, max(20, self.lbl.width())))
'''),
        ("izq.setFixedWidth(176 if con_lateral else 244)", "izq.setFixedWidth(216 if con_lateral else 244)"),
        # Ficha del proveedor
        ('''        inf.addWidget(self.fila_cuenta)
''', '''        inf.addWidget(self.fila_cuenta)
        self.vista_limites = VistaLimites()
        self.vista_limites.actualizar.connect(self._actualizar_limites)
        inf.addWidget(self.vista_limites)
'''),
        ('''por si cambió mientras no se veía)."""
        self.items = [dict(p) for p in self.app.providers]
''', '''por si cambió mientras no se veía)."""
        self.items = [dict(p) for p in self.app.providers]
        self.app.limites.pedir(self.items)
'''),
        ('''        self._mostrar_cuenta(self._cli_actual())
        self.tabla_modelos(p or {})
''', '''        self._mostrar_cuenta(self._cli_actual())
        self.pintar_limites()
        self.tabla_modelos(p or {})
'''),
        ('''    def _entrar_cuenta(self) -> None:
''', '''    # ---------- lo que queda ----------
    def _actualizar_limites(self) -> None:
        if self.idx is not None:
            self.app.limites.pedir([self.items[self.idx]], 0)
            self.pintar_limites()

    def pintar_limites(self) -> None:
        p = self.items[self.idx] if self.idx is not None and self.idx < len(self.items) else None
        self.vista_limites.setVisible(p is not None)
        if p is not None:
            self.vista_limites.poner(self.app.limites.de(p), self.app.limites.pendiente(p))
        for i, q in enumerate(self.items):
            fila = self.lb.itemWidget(self.lb.item(i)) if i < self.lb.count() else None
            if fila is not None:
                fila.poner_queda(limites.corto(self.app.limites.de(q))[0])

    def _cuenta_cambiada(self) -> None:
        self.app.limites.olvidar()
        self.app.limites.pedir(self.items)
        self.pintar_limites()

    def _entrar_cuenta(self) -> None:
'''),
        ('''            self.decir(f"√ ConnorAi ya usa tu cuenta de {cuentas.NOMBRES[cmd]}.", "ok")
''', '''            self.decir(f"√ ConnorAi ya usa tu cuenta de {cuentas.NOMBRES[cmd]}.", "ok")
            self._cuenta_cambiada()
'''),
        ('''            (cuentas.usar_la_del_pc if volver_al_pc else cuentas.cerrar_sesion)(cmd)
            d = cuentas.estado(cmd)
            try:
                self.cuenta_lista.emit(cmd, d)
''', '''            (cuentas.usar_la_del_pc if volver_al_pc else cuentas.cerrar_sesion)(cmd)
            d = cuentas.estado(cmd)
            try:
                self.cuenta_lista.emit(cmd, d)
                self.cuenta_dejada.emit()
'''),
        ("    cuenta_lista = Signal(str, object)\n", "    cuenta_lista = Signal(str, object)\n    cuenta_dejada = Signal()\n"),
        ("        self.cuenta_lista.connect(self._pintar_cuenta)\n",
         "        self.cuenta_lista.connect(self._pintar_cuenta)\n        self.cuenta_dejada.connect(self._cuenta_cambiada)\n"),
        ("    QProgressBar#proyBarra {{", '''    QProgressBar#limBarra {{ background: {c['line']}; border: none; border-radius: 3px; }}
    QProgressBar#limBarra::chunk {{ background: {c['accent']}; border-radius: 3px; }}
    QProgressBar#limBarra[poco="true"]::chunk {{ background: {c['warn']}; }}
    QProgressBar#proyBarra {{'''),
    ],
}


def aplicar(copia: str) -> None:
    for f in ("limites.py", "limites_ui.py"):
        shutil.copy2(os.path.join(AQUI, f), os.path.join(copia, "nucleo"))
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
