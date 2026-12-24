"""Pestaña Inicio de ConnorAi, la primera y siempre a la vista. Al abrir la app se empieza en ella.
Los chats y los proyectos se abren desde ella, cada uno en su pestaña; las demás secciones van a la derecha.

Copia inicio_ui.py e instalar_ia.py a nucleo/. Lo aplica 16_connorai.py, después de connorai_limites.py."""
import os
import re
import shutil

AQUI = os.path.dirname(os.path.abspath(__file__))

CAMBIOS = [
    ('''            self.lbl_sesion.setText(f"Falta el programa «{cmd}» ({prog}). Instálalo para usar tu cuenta.")
''', '''            self.lbl_sesion.setText(f"Falta un componente oficial ({prog}). Se descarga solo al entrar.")
            self.b_entrar.setText("Entrar…")
            self.b_entrar.show()
'''),
    ('''        if DialogoCuenta(self, cmd).exec() == QDialog.DialogCode.Accepted:
            self.decir(''', '''        faltaba = not cuentas.programa(cmd)
        if not instalar_ia.asegurar(self, cmd):
            return
        if faltaba and cuentas.estado(cmd)["dentro"]:
            self._cuenta_cambiada()         # ya había una sesión en el PC
        elif DialogoCuenta(self, cmd).exec() == QDialog.DialogCode.Accepted:
            self.decir('''),
    ("        self.barra_tabs = BarraFichas(self.colores())\n", "        self.barra_tabs = BarraInicio(self.colores())\n"),
    ("        self.barra_tabs.nueva_pestana.connect(self._nueva_conversacion_tab)\n", ""),
    ("from proyectos_ui import ConProyectos, ProyectosPanel  # noqa: E402\n",
     "from proyectos_ui import ConProyectos, ProyectosPanel  # noqa: E402\nimport instalar_ia  # noqa: E402\nfrom inicio_ui import BarraInicio, InicioPanel  # noqa: E402\n"),
    ('''        if not self.providers and not self.prov_error:
            QTimer.singleShot(500, self.open_providers)
        elif self.providers:
            QTimer.singleShot(0, self._abrir_primera)
''', '''        self._mostrar_inicio()
'''),
    ('''        for tipo, texto in (("historial", "Historial"),''',
     '''        for tipo, texto in (("inicio", "Inicio"), ("historial", "Historial"),'''),
    ('''        self.pestana_term, self.pestana_aj = fijas["terminal"], fijas["ajustes"]
''', '''        self.pestana_term, self.pestana_aj = fijas["terminal"], fijas["ajustes"]
        self.pestana_inicio = fijas["inicio"]
'''),
    ('''        """Sin conversaciones abiertas: página de inicio y ninguna pestaña seleccionada."""
        self.pila_principal.setCurrentIndex(0)
''', '''        """Pestaña Inicio: al abrir la app, al pulsarla y al cerrar la última conversación."""
        if self.pila_principal.currentIndex() == 1 and self.pestana_chat_actual is not None:
            self._guardar_estado_pestana()
        self.inicio.recargar()
        self.pila_principal.setCurrentIndex(0)
        self.pestana_inicio.set_activa(True)
'''),
    ('''        self.pila_principal.setCurrentIndex(1)
        self._atajos_terminal(False)
''', '''        self.pila_principal.setCurrentIndex(1)
        self.pestana_inicio.set_activa(False)
        self._atajos_terminal(False)
'''),
    ('''    def _ir_a_fija(self, tipo: str) -> None:
''', '''    def _ir_a_fija(self, tipo: str) -> None:
        if tipo == "inicio":
            self._mostrar_inicio()
            return
        self.pestana_inicio.set_activa(False)
'''),
    ('''        hist = getattr(self, "historial", None)
        if hist is not None:
            hist.marcar_sucio(conv=True)
            if self''', '''        if self.pila_principal.currentIndex() == 0:
            QTimer.singleShot(0, self.inicio.recargar)
        hist = getattr(self, "historial", None)
        if hist is not None:
            hist.marcar_sucio(conv=True)
            if self'''),
]


def aplicar(copia: str) -> None:
    for x in ("inicio_ui.py", "instalar_ia.py"):
        shutil.copy2(os.path.join(AQUI, x), os.path.join(copia, "nucleo"))
    p = os.path.join(copia, "connorai.py")
    with open(p, encoding="utf-8") as f:
        s = f.read()
    for a, b in CAMBIOS:
        if s.count(a) != 1:
            raise SystemExit(f"connorai.py: {a[:80]!r} aparece {s.count(a)} veces y se esperaba 1; revisar")
        s = s.replace(a, b)
    for viejo, nuevo in (
            (r"        pagina_inicio = QWidget\(\)\n.*?        self\.pila_principal\.addWidget\(pagina_inicio\)\n",
             "        self.inicio = InicioPanel(self, DialogoCuenta)\n"
             "        self.pila_principal.addWidget(self.inicio)\n"),
            (r"    def _abrir_primera\(self\) -> None:.*?(?=    def _mostrar_inicio)", "")):
        s, n = re.subn(viejo, lambda _m, nuevo=nuevo: nuevo, s, flags=re.S)
        if n != 1:
            raise SystemExit(f"connorai.py: {viejo[:60]!r} aparece {n} veces; revisar")
    with open(p, "w", encoding="utf-8") as f:
        f.write(s)
