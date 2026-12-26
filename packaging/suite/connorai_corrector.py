"""El corrector de ConnorAi pasa a ser el común del escritorio (oliba_corrector.py): castellano, catalán e inglés.

El suyo, solo en castellano, queda de reserva por si el escritorio instalado es anterior y no trae el común.
Lo aplica 16_connorai.py al final."""
import os

CAMBIOS = {
    "connorai.py": [
        ('import segno  # noqa: E402\n', '''import segno  # noqa: E402
try:
    import oliba_corrector  # noqa: E402
    if not oliba_corrector.disponible() or not hasattr(oliba_corrector, "autocorrige"):
        oliba_corrector = None
except ImportError:
    oliba_corrector = None
'''),
        ('''        self.resaltado = Subrayado(app, self.document())
''', '''        if oliba_corrector:
            self.resaltado = app.poner_corrector(self)
            app.corrector = self.resaltado
        else:
            self.resaltado = Subrayado(app, self.document())
'''),
        ('''    def _cargar_corrector(self) -> None:
''', '''    def poner_corrector(self, editor):
        """Subraya las faltas de una caja de texto y las corrige con el botón derecho."""
        if oliba_corrector:
            return oliba_corrector.poner(editor, lambda: self.settings.get("corrector", True) is not False,
                                         T.prov_dir() / "palabras.txt")

    def _cargar_corrector(self) -> None:
        if oliba_corrector:     # carga cada diccionario cuando hace falta
            return
'''),
        ('''        ch = QCheckBox("Corrector ortográfico al escribir")
''', '''        ch = QCheckBox("Corrector ortográfico al escribir" + (" (castellano, catalán e inglés)" if oliba_corrector else ""))
'''),
        # la autocorrección, también la común: un solo ajuste para todas las apps
        ('''        if not self.app.corrector_auto():
''', '''        if oliba_corrector or not self.app.corrector_auto():
'''),
        ('''        ch_auto = QCheckBox("Corrector automático (cambia la palabra al pulsar espacio o puntuación)")
        ch_auto.setChecked(bool(self.app.settings.get("qt_corrector_auto", False)))
''', '''        ch_auto = QCheckBox("Autocorregir al escribir: corrige las faltas claras sin preguntar (la tecla de borrar lo deshace)"
                            if oliba_corrector else
                            "Corrector automático (cambia la palabra al pulsar espacio o puntuación)")
        ch_auto.setChecked(oliba_corrector.autocorrige() if oliba_corrector else
                           bool(self.app.settings.get("qt_corrector_auto", False)))
'''),
        ('''        ch_auto.toggled.connect(lambda on: self.guardar("qt_corrector_auto", on))
''', '''        ch_auto.toggled.connect(oliba_corrector.autocorregir if oliba_corrector else
                                lambda on: self.guardar("qt_corrector_auto", on))
'''),
        ('''                                   (self.ch_auto, "qt_corrector_auto", False),
''', '''                                   *([] if oliba_corrector else [(self.ch_auto, "qt_corrector_auto", False)]),
'''),
        ('''        self.ch_auto.setEnabled(self.ch_corrector.isChecked())
''', '''        if oliba_corrector:
            self.ch_auto.setChecked(oliba_corrector.autocorrige())
        self.ch_auto.setEnabled(self.ch_corrector.isChecked())
'''),
        # el menú del botón derecho (Copiar, Pegar…), también en castellano
        ('''    w = Ventana()
    app.styleHints()''', '''    from PySide6.QtCore import QLibraryInfo, QTranslator
    traductor = QTranslator(app)
    if traductor.load("qtbase_es", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(traductor)
    w = Ventana()
    app.styleHints()'''),
        ('''        self.prompt.setFixedHeight(72)
''', '''        self.prompt.setFixedHeight(72)
        app.poner_corrector(self.prompt)
'''),
    ],
}


def aplicar(copia: str) -> None:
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
