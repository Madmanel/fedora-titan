"""ConnorAi sobria: la conversación es la protagonista y casi todo lo demás desaparece.

Una sola columna centrada, sin marco; tus mensajes en un recuadro neutro; las respuestas con la letra de la
interfaz (la de código, solo para el código) y sin títulos ni negritas de colores; lo que hace la IA por dentro,
en gris y plegado; y una única caja de escritura con el proveedor y el modelo dentro. Lo aplica 16_connorai.py."""
import os
import re

HOJA = '''
    #columna, #lienzo, #chatMarco {{ background: {c['bg']}; border: none; border-radius: 0; }}
    #burbuja {{ background: {neutro}; color: {c['text']}; border-radius: 12px; padding: 9px 14px; }}
    #respuesta {{ font-family: "{fam}"; }}
    #terminal {{ background: transparent; border: none; border-left: 2px solid {c['line']}; border-radius: 0; }}
    #terminaltexto {{ font-size: {max(tam_ia - 2, 8)}pt; color: {c['sub']}; }}
    #compositor {{ background: {c['card']}; border: 1px solid {c['line']}; border-radius: 12px; }}
    #compositor[foco="true"] {{ border-color: {c['accent']}; }}
    #compositor QComboBox {{ background: transparent; border: none; color: {c['sub']}; padding: 4px 24px 4px 8px; }}
    #compositor QComboBox:hover {{ background: {c['hover']}; color: {c['text']}; }}
    QPushButton#enviar {{ border-radius: 8px; font-size: 12pt; font-weight: 400; }}
    QPushButton#redondo {{ border-radius: 8px; font-size: 13pt; }}
    QPushButton#enlace {{ font-size: {max(tam - 1, 8)}pt; }}
    #bienvenida {{ font-size: 17pt; font-weight: 600; }}
    #inicioSub {{ font-size: {tam}pt; }}
'''

COLUMNA = 760

CAMBIOS = [
    # ---- hoja de estilo
    ('    return estilo_comun.qss(c) + f"""\n    #principal {{ border: none; border-radius: 0; }}\n',
     '    neutro = _mezcla(c["bg"], c["text"], 0.07).name()\n'
     '    return estilo_comun.qss(c) + f"""\n    #principal {{ border: none; border-radius: 0; }}\n' + HOJA),
    ("def _hoja_escritorio(c: dict) -> str:", "def _hoja_escritorio(c: dict, fam: str, tam: int, tam_ia: int) -> str:"),
    ('""" + _hoja_escritorio(c)\n', '""" + _hoja_escritorio(c, fam, tam, tam_ia)\n'),
    # ---- respuestas: letra de la interfaz; la de código solo en el código, sobre un fondo suave
    ("            f = QFont(self.app.mono)\n            f.setPointSize(self.app.tam_ia)",
     "            f = QFont(self.app.fam)\n            f.setPointSize(self.app.tam_ia)"),
    ('''            html_txt = html_txt.replace("font-family:'monospace';",
                                        f"font-family:'{self.app.mono}'; color:{c['ok']};")
            html_txt = re.sub(r"font-family:'[^']*';", f"font-family:'{self.app.mono}';", html_txt)
            for tag, col in (("h1", c["accent"]), ("h2", c["accent"]), ("h3", c["accent"]),
                             ("h4", c["warn"]), ("h5", c["warn"]), ("h6", c["warn"])):
                html_txt = html_txt.replace(f"<{tag} style=\\"", f"<{tag} style=\\" color:{col};")
            html_txt = html_txt.replace(
                "<span style=\\" font-weight:700;\\">",
                f"<span style=\\" font-weight:700; color:{c['warn']};\\">")
''', '''            suave = _mezcla(c["bg"], c["text"], 0.06).name()
            html_txt = re.sub(r"(<span style=[^>]*?)font-family:'[^']*';",
                              lambda m: f"{m.group(1)}font-family:'{self.app.mono}'; background-color:{suave};", html_txt)
            html_txt = html_txt.replace('<pre style="', f'<pre style=" background-color:{suave};')
            html_txt = html_txt.replace("font-weight:700;", "font-weight:600;")
            for tag, pt in (("h1", 4), ("h2", 3), ("h3", 1)):      # títulos discretos
                html_txt = re.sub(rf"(<{tag} style.*?</{tag}>)", lambda m, pt=pt: re.sub(
                    r"font-size:[\\w-]+;", f"font-size:{self.app.tam_ia + pt}pt;", m.group(1)), html_txt, flags=re.S)
'''),
    ('lambda m: m.group(1) + f" color:{c[\'ok\']};", html_txt)', 'lambda m: m.group(1) + f" color:{c[\'accent\']};", html_txt)'),
    ('        pie.addStretch(1)\n        pie.addWidget(self.b_copiar)\n',
     '        pie.addWidget(self.b_copiar)\n        pie.addLayout(self.caja_codigos)\n        pie.addStretch(1)\n'),
    ('QPushButton("Copiar respuesta")', 'QPushButton("Copiar")'),
    ("self.caja_codigos.addWidget(b, 0, Qt.AlignRight)", "self.caja_codigos.addWidget(b)"),
    ("        self.caja_codigos = QVBoxLayout()\n", "        self.caja_codigos = QHBoxLayout()\n"),
    ("        lay.addLayout(self.caja_codigos)\n        pie = QHBoxLayout()\n", "        pie = QHBoxLayout()\n"),
    # ---- tus mensajes
    ('"""Lo que escribe el usuario: burbuja azul a la derecha."""',
     '"""Lo que escribe el usuario: un recuadro neutro a la derecha."""'),
    ("        self.lbl.setMaximumWidth(760)\n", "        self.lbl.setMaximumWidth(600)\n"),
    ("self.lbl.setFixedWidth(min(max(ancho + 34, 30), 760))", "self.lbl.setFixedWidth(min(max(ancho + 34, 30), 600))"),
    # ---- lo que hace por dentro: en gris y plegado
    ("        self.c = colores\n        lay = QVBoxLayout(self)\n        lay.setContentsMargins(12, 8, 12, 8)\n",
     "        self.c = dict(colores, termtext=colores[\"sub\"], accent=colores[\"sub\"], ok=colores[\"sub\"])\n"
     "        lay = QVBoxLayout(self)\n        lay.setContentsMargins(12, 2, 0, 2)\n"),
    ("    MAX_LINEAS = 12\n", "    MAX_LINEAS = 4\n"),
    # ---- «Pensando…» sin el logo animado
    ('''        ruta_gif = RECURSOS / "pensando_transparente.gif"
        if not ruta_gif.exists():
            ruta_gif = RECURSOS / "pensando.gif"
        self.anim = Animacion(ruta_gif, 20)
        lay.addWidget(self.anim)
''', '''        self.anim = Puntos()
        lay.addWidget(self.anim)
'''),
    ('la C de ConnorAi animada y lo que está haciendo', 'tres puntos y lo que está haciendo'),
    ("class Pensando(QWidget):", '''class Puntos(QWidget):
    """Tres puntos que se encienden por turnos mientras la IA trabaja."""

    def __init__(self) -> None:
        super().__init__()
        self.setFixedSize(26, 16)
        self.paso = 0
        self.reloj = QTimer(self)
        self.reloj.setInterval(350)
        self.reloj.timeout.connect(self._avanzar)

    def _avanzar(self) -> None:
        self.paso = (self.paso + 1) % 3
        self.update()

    def correr(self, si: bool) -> None:
        self.reloj.start() if si else self.reloj.stop()

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        for i in range(3):
            color = QColor(self.palette().color(self.foregroundRole()))
            color.setAlpha(200 if i == self.paso else 70)
            p.setBrush(color)
            p.drawEllipse(2 + i * 8, 5, 5, 5)


class Pensando(QWidget):'''),
    # ---- columna de lectura
    ("self.col.setFixedWidth(max(200, self.viewport().width() - 32))",
     f"self.col.setFixedWidth(max(200, min({COLUMNA}, self.viewport().width() - 32)))\n"
     "        for w in self.piezas:\n            if isinstance(w, Bienvenida):\n"
     "                w.setMinimumHeight(max(0, self.viewport().height() - 60))"),
    ("        if self.modo_antes:\n            self.antes_nuevos.append(w)\n",
     "        if isinstance(w, Bienvenida):\n            w.setMinimumHeight(max(0, self.viewport().height() - 60))\n"
     "        if self.modo_antes:\n            self.antes_nuevos.append(w)\n"),
    ("        self.lay.setSpacing(10)\n        self.b_antes", "        self.lay.setSpacing(16)\n        self.b_antes"),
    # ---- conversación vacía: solo la pregunta, en el centro
    ('''        lay.setContentsMargins(0, 50, 0, 0)
        lay.setSpacing(10)
        t = QLabel("¿En qué te ayudo?")''', '''        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        lay.addStretch(1)
        t = QLabel("¿En qué te ayudo?")'''),
    ('''        eq = QLabel("   ·   ".join(v for _, v in T.info_equipo()))
        eq.setObjectName("estado")
        eq.setWordWrap(True)
        eq.setAlignment(Qt.AlignCenter)
        lay.addSpacing(18)
        lay.addWidget(eq)
''', ""),
    ("            m.setAlignment(Qt.AlignCenter)\n            lay.addWidget(m)\n",
     "            m.setAlignment(Qt.AlignCenter)\n            lay.addWidget(m)\n        lay.addStretch(1)\n"),
    # ---- sin conversaciones abiertas
    ('''        sub = QLabel("Pulsa ＋ en las pestañas para abrir una conversación nueva.")
        sub.setObjectName("inicioSub")
        sub.setAlignment(Qt.AlignCenter)
        sub.setWordWrap(True)
        vi.addWidget(sub)
''', '''        b_nueva = QPushButton("Nueva conversación")
        b_nueva.setObjectName("primario")
        b_nueva.setCursor(Qt.PointingHandCursor)
        b_nueva.setToolTip("Ctrl+N")
        b_nueva.clicked.connect(lambda: self._nueva_conversacion_tab())
        vi.addSpacing(6)
        vi.addWidget(b_nueva, 0, Qt.AlignHCenter)
'''),
    ("            QTimer.singleShot(500, self.open_providers)\n",
     "            QTimer.singleShot(500, self.open_providers)\n        elif self.providers:\n"
     "            QTimer.singleShot(0, self._abrir_primera)\n"),
    ("    def _mostrar_inicio(self) -> None:", '''    def _abrir_primera(self) -> None:
        """Al arrancar se puede escribir ya, sin tener que abrir antes una conversación."""
        if not self.pestanas_chat and self.pila_principal.currentIndex() == 0:
            self._nueva_conversacion_tab()

    def _mostrar_inicio(self) -> None:'''),
    # Se escribe directamente: la conversación toma el nombre de la primera pregunta (se cambia con clic derecho)
    ("        self._activar_estilos_chat(p)\n        if not silencio:\n",
     "        self._activar_estilos_chat(p)\n        if not silencio and not MARCO_SISTEMA:\n"),
    # ---- caja de escritura: el texto arriba; adjuntar, modelo y enviar debajo
    ('''        fila_sel = QHBoxLayout()
        fila_sel.setContentsMargins(0, 0, 0, 8)
        fila_sel.setSpacing(8)
''', '''        fila_sel = QHBoxLayout()
        fila_sel.setContentsMargins(0, 0, 0, 0)
        fila_sel.setSpacing(2)
'''),
    ("        self.cb_prov.setMinimumWidth(170)\n",
     "        self.cb_prov.setSizeAdjustPolicy(QComboBox.AdjustToContents)\n        self.cb_prov.setMaximumWidth(170)\n"),
    ("        self.cb_model.setMinimumWidth(240)\n",
     "        self.cb_model.setSizeAdjustPolicy(QComboBox.AdjustToContents)\n        self.cb_model.setMaximumWidth(300)\n"
     "        self.cb_model.view().setMinimumWidth(320)\n"),
    ("        fila_sel.addWidget(self.cb_model, 1)\n", "        fila_sel.addWidget(self.cb_model)\n"),
    ("        fila_sel.addWidget(self.lbl_aviso_modelo, 0, Qt.AlignVCenter)\n        dv.addLayout(fila_sel)\n",
     "        fila_sel.addWidget(self.lbl_aviso_modelo, 0, Qt.AlignVCenter)\n"),
    ("        dv.setContentsMargins(12, 10, 12, 4)\n", "        dv.setContentsMargins(0, 0, 0, 0)\n"),
    ("        vm.setContentsMargins(10, 10, 10, 10)\n", "        vm.setContentsMargins(0, 0, 0, 0)\n"),
    ("        av.setContentsMargins(24, 6, 24, 10)\n", "        av.setContentsMargins(0, 6, 0, 8)\n"),
    ("        cv.setContentsMargins(10, 4, 10, 4)\n", "        cv.setContentsMargins(12, 10, 8, 8)\n"),
    ("        fila.addWidget(self.b_limpiar, 0, Qt.AlignBottom)\n", ""),
    ("        fila.addWidget(self.b_guardar, 0, Qt.AlignBottom)\n", ""),
    ("        self.b_limpiar = QPushButton()\n", "        self.b_limpiar = QPushButton(self.compositor)\n        self.b_limpiar.hide()\n"),
    ("        self.b_guardar = QPushButton()\n", '''        self.b_guardar = QPushButton(self.compositor)
        self.b_guardar.hide()
        self.b_mas = QPushButton("⋯")
        self.b_mas.setObjectName("redondo")
        self.b_mas.setFixedSize(34, 34)
        self.b_mas.setToolTip("Guardar la conversación o limpiar la pantalla")
        self.b_mas.clicked.connect(self._menu_conversacion)
'''),
    ("        fila.addWidget(self.b_adj, 0, Qt.AlignBottom)\n",
     "        fila.addWidget(self.b_adj)\n        fila.addWidget(self.b_mas)\n        fila.addLayout(fila_sel)\n"
     "        fila.addStretch(1)\n"),
    ("        fila.addWidget(self.inp, 1)\n", "        cv.addWidget(self.inp)\n"),
    ("        fila.addWidget(self.b_enviar, 0, Qt.AlignBottom)\n", "        fila.addWidget(self.b_enviar)\n"),
    ("        fila.setSpacing(6)\n        self.b_limpiar", "        fila.setSpacing(2)\n        self.b_limpiar"),
    ("for b in (self.b_limpiar, self.b_guardar, self.b_adj, self.b_enviar):",
     "for b in (self.b_limpiar, self.b_guardar, self.b_adj, self.b_mas, self.b_enviar):"),
    ('''        fila_comp.addStretch(1)
        fila_comp.addWidget(self.compositor, 100)
        fila_comp.addStretch(1)
        av.addLayout(fila_comp)
''', '''        fila_comp.addWidget(self.compositor)
        av.addLayout(fila_comp)
'''),
    ("        dv.addWidget(abajo)\n", f'''        abajo.setMaximumWidth({COLUMNA})
        fila_abajo = QHBoxLayout()
        fila_abajo.setContentsMargins(16, 0, 16, 0)
        fila_abajo.addStretch(1)
        fila_abajo.addWidget(abajo, 1000)
        fila_abajo.addStretch(1)
        dv.addLayout(fila_abajo)
        # Con la barra de desplazamiento a la vista, la caja sigue alineada con la conversación
        barra_v = self.chat.verticalScrollBar()
        barra_v.rangeChanged.connect(lambda _a, b: fila_abajo.setContentsMargins(
            16, 0, 16 + (barra_v.sizeHint().width() if b > 0 else 0), 0))
'''),
    ("    def limpiar_pantalla(self) -> None:", '''    def _menu_conversacion(self) -> None:
        m = QMenu(self)
        a = m.addAction("Guardar la conversación\\tCtrl+S")
        a.triggered.connect(lambda: self.guardar_conversacion_boton())
        a = m.addAction("Limpiar la pantalla\\tCtrl+L")
        a.triggered.connect(lambda: self.limpiar_pantalla())
        m.exec(self.b_mas.mapToGlobal(QPoint(0, -m.sizeHint().height() - 4)))

    def limpiar_pantalla(self) -> None:'''),
    ('            "Fuente de la IA", "Respuestas de la IA, terminal y bloques de código.",',
     '            "Fuente del código", "Terminal, bloques de código y tamaño de las respuestas de la IA.",'),
]


def aplicar(copia: str) -> None:
    p = os.path.join(copia, "connorai.py")
    s = open(p, encoding="utf-8").read()
    fallos = []
    for a, b in CAMBIOS:
        if s.count(a) != 1:
            fallos.append(f"connorai.py: {a[:80]!r} aparece {s.count(a)} veces y se esperaba 1; revisar")
        s = s.replace(a, b)
    s, n = re.subn(r"^class Animacion\(QLabel\):.*?(?=^class )", "", s, flags=re.S | re.M)
    if n != 1:
        fallos.append("no aparece Animacion")
    if fallos:
        raise SystemExit("\n".join(fallos))
    open(p, "w", encoding="utf-8").write(s)
