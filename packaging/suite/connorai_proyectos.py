"""Pestaña Proyectos en ConnorAi: instrucciones, memoria y archivos que comparten varias conversaciones.

Copia proyectos.py y proyectos_ui.py a nucleo/ y los une con la ventana y el motor. Lo aplica 16_connorai.py."""
import os
import shutil

AQUI = os.path.dirname(os.path.abspath(__file__))

CAMBIOS = {
    "nucleo/termia.py": [
        # La instrucción puede llevar muchos archivos: como argumento no cabe (128 KB en Linux)
        ('''            args += ["--system-prompt", sistema]
''', '''            f_sis = Path(workdir) / "instrucciones.txt"
            f_sis.write_text(sistema, encoding="utf-8")
            args += ["--system-prompt-file", str(f_sis)]
'''),
        ('''        tools = None
        if use_files:
''', '''        import proyectos
        pid = "" if bench else proyectos.de_sesion(self)
        if pid:
            sistema += proyectos.contexto(pid, text, proyectos.contexto_de(
                self.provider_by_name(prov.nombre), model))
        tools = None
        if use_files:
'''),
        ('''"favorito": bool(d.get("favorito")), "etiquetas": etiquetas, "tamano": st.st_size,
''', '''"favorito": bool(d.get("favorito")), "etiquetas": etiquetas, "tamano": st.st_size,
            "proyecto": str(d.get("proyecto") or ""),
'''),
    ],
    "connorai.py": [
        ("import cuentas  # noqa: E402\n", "import cuentas  # noqa: E402\nimport proyectos as PR  # noqa: E402\n"
                                           "from proyectos_ui import ConProyectos, ProyectosPanel  # noqa: E402\n"),
        ("class Ventana(QMainWindow, Motor):", "class Ventana(ConProyectos, QMainWindow, Motor):"),
        # ---- el proyecto de cada conversación
        ('        self.modelo = ""\n        self.estado = ""\n        self.cargado = False\n',
         '        self.modelo = ""\n        self.proyecto = ""\n        self.estado = ""\n        self.cargado = False\n'),
        ('''                "modelo": self.modelo or self.current_model() or "",
''', '''                "modelo": self.modelo or self.current_model() or "",
                "proyecto": self.proyecto,
'''),
        ('''        s.modelo = str(data.get("modelo") or "")
        s.estado = ""
''', '''        s.modelo = str(data.get("modelo") or "")
        s.proyecto = str(data.get("proyecto") or "")
        s.estado = ""
'''),
        ('''        s.prov_nombre = ""
        s.modelo = ""
        s.estado = ""
''', '''        s.prov_nombre = ""
        s.modelo = ""
        s.proyecto = ""
        s.estado = ""
'''),
        # ---- pestaña
        ('        for tipo, texto in (("historial", "Historial"), ("proveedores", "Proveedores"),\n',
         '        for tipo, texto in (("proyectos", "Proyectos"), ("historial", "Historial"), '
         '("proveedores", "Proveedores"),\n'),
        ('        self.pestana_term, self.pestana_aj = fijas["terminal"], fijas["ajustes"]\n',
         '        self.pestana_term, self.pestana_aj = fijas["terminal"], fijas["ajustes"]\n'
         '        self.pestana_proy = fijas["proyectos"]\n'),
        ('''        self.pila_principal.addWidget(pagina_aj)
''', '''        self.pila_principal.addWidget(pagina_aj)

        # ---------- Pestaña Proyectos (pantalla completa) ----------
        self.proyectos = ProyectosPanel(self)
        pagina_proy = QWidget()
        vy = QVBoxLayout(pagina_proy)
        vy.setContentsMargins(0, 12, 0, 0)
        vy.addWidget(self.proyectos)
        self.pila_principal.addWidget(pagina_proy)
'''),
        ('''        self.pestana_term.set_activa(tipo == "terminal")
''', '''        self.pestana_term.set_activa(tipo == "terminal")
        self.pestana_proy.set_activa(tipo == "proyectos")
'''),
        ('''        if tipo == "historial":
            self.pila_principal.setCurrentIndex(2)
''', '''        if tipo == "proyectos":
            self.pila_principal.setCurrentIndex(6)
            self.proyectos.recargar()
        elif tipo == "historial":
            self.pila_principal.setCurrentIndex(2)
'''),
        # ---- caja de escritura
        ('''        self.marco_chat = QFrame()
''', '''        self.b_proyecto = QPushButton()
        self.b_proyecto.setObjectName("secundario")
        self.b_proyecto.hide()
        self.b_proyecto.clicked.connect(lambda: self.menu_del_proyecto())
        fila_sel.addWidget(self.b_proyecto, 0, Qt.AlignVCenter)

        self.marco_chat = QFrame()
'''),
        ('''        a.triggered.connect(lambda: self.limpiar_pantalla())
        m.exec(''', '''        a.triggered.connect(lambda: self.limpiar_pantalla())
        m.addSeparator()
        self.menu_proyecto(m, self.sesion_actual.proyecto, lambda pid: self.mover_a_proyecto(None, pid))
        if self.sesion_actual.proyecto:
            m.addAction("Guardar en la memoria…").triggered.connect(lambda: self.guardar_en_memoria())
        m.exec('''),
        ('''        m.addAction("Etiquetas…").triggered.connect(lambda: self._editar_etiquetas(cid))
''', '''        m.addAction("Etiquetas…").triggered.connect(lambda: self._editar_etiquetas(cid))
        self.menu_proyecto(m, data.get("proyecto") or "", lambda pid: self.mover_a_proyecto(cid, pid))
'''),
        ('''        if not hasattr(self, "lbl_contexto"):
            return
''', '''        if not hasattr(self, "lbl_contexto"):
            return
        self.pintar_proyecto()
'''),
        ('''            txt = f"Contexto: ~{self._fmt_tok(total)} tok"
''', '''            if self.sesion_actual.proyecto:     # lo que añade el proyecto va en cada mensaje
                extra = PR.tokens_enviados(self.sesion_actual.proyecto, self.contexto_del_modelo())
                tok_in, total = tok_in + extra, total + extra
            txt = f"Contexto: ~{self._fmt_tok(total)} tok"
'''),
        # ---- Historial y copia de seguridad
        ('''        total_guardadas = len(T.list_conversations())
''', '''        total_guardadas = len(T.list_conversations())
        nombres_proy = {d["id"]: d["nombre"] for d in PR.lista()}
'''),
        ('''            info.append(f"{T.human_size(c.get('tamano', 0))}")
''', '''            info.append(f"{T.human_size(c.get('tamano', 0))}")
            proy = nombres_proy.get(c.get("proyecto"), "")
            if proy:
                info.append(f"Proyecto: {proy}")
'''),
        ('''            detalle = f"{c['actualizada']} · {T.human_size(c.get('tamano', 0))}"
''', '''            detalle = (f"{proy} · " if proy else "") + f"{c['actualizada']} · {T.human_size(c.get('tamano', 0))}"
'''),
        ('''                    z.write(p, f"Conversaciones/{p.name}")
''', '''                    z.write(p, f"Conversaciones/{p.name}")
                PR.exportar(z)
'''),
        ('''            conv_src = tmp / "Conversaciones"
''', '''            PR.importar(tmp / "Proyectos")
            conv_src = tmp / "Conversaciones"
'''),
        ('"Guarda en un archivo tus proveedores, ajustes y conversaciones, o recupéralos.")',
         '"Guarda en un archivo tus proveedores, ajustes, conversaciones y proyectos, o recupéralos.")'),
        ("Se importarán proveedores, ajustes y conversaciones del archivo,",
         "Se importarán proveedores, ajustes, conversaciones y proyectos del archivo,"),
        # ---- estilo
        ("    #mensaje {{ color: {c['sub']}; }}\n", '''    #mensaje {{ color: {c['sub']}; }}
    QPlainTextEdit#proyTexto {{ background: {c['input']}; border: 1px solid {c['line']}; border-radius: 8px;
        padding: 4px 6px; selection-background-color: {c['accent']}; }}
    QPlainTextEdit#proyTexto:focus {{ border-color: {c['accent']}; }}
    QProgressBar#proyBarra {{ background: {c['line']}; border: none; border-radius: 2px; }}
    QProgressBar#proyBarra::chunk {{ background: {c['accent']}; border-radius: 2px; }}
'''),
    ],
}


def aplicar(copia: str) -> None:
    for f in ("proyectos.py", "proyectos_ui.py"):
        shutil.copy2(os.path.join(AQUI, f), os.path.join(copia, "nucleo"))
    for rel, pares in CAMBIOS.items():
        p = os.path.join(copia, rel)
        with open(p, encoding="utf-8") as f:
            s = f.read()
        for a, b in pares:
            if s.count(a) != 1:
                raise SystemExit(f"{rel}: {a[:80]!r} aparece {s.count(a)} veces y se esperaba 1; revisar")
            s = s.replace(a, b)
        # Al ir a una conversación o al inicio, ninguna sección queda marcada
        if rel == "connorai.py":
            a = "        self.pestana_term.set_activa(False)\n"
            if s.count(a) != 2:
                raise SystemExit(f"connorai.py: {a!r} aparece {s.count(a)} veces y se esperaban 2; revisar")
            s = s.replace(a, a + "        self.pestana_proy.set_activa(False)\n")
        with open(p, "w", encoding="utf-8") as f:
            f.write(s)
