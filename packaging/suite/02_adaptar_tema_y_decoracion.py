#!/usr/bin/python3
import os, re, glob, shutil
ROOT = "/tmp/opencode/titan-suite-stage/usr/share/titan/suite/Sistema"
COMUN = os.path.join(ROOT, "Python/comun")
APPS = os.path.join(ROOT, "Apps")

# ---------------- tema_suite.py: adaptar a Titan ----------------
p = os.path.join(COMUN, "tema_suite.py")
s = open(p, encoding="utf-8").read()

titan_pal = '''
TITAN_THEME = Path.home() / ".config" / "qt-shell" / "theme.json"


def _titan_colores():
    """Paleta de las apps SuiteKey adaptada al tema claro/oscuro y acento de Titan."""
    modo = "light"
    acento = "#007aff"
    try:
        d = json.loads(TITAN_THEME.read_text(encoding="utf-8"))
        modo = str(d.get("mode") or "light").lower()
        acento = str(d.get("accent") or acento)
    except Exception:
        pass
    if modo == "dark":
        base = _tema("#171922", "#222633", "#222633", "#343a4a", "#f2f5fb", "#9aa5b8", acento,
                     acento, "#ffffff", "#2c303d", "#2c3a52", "#111318", "#e6e8ef", "#30d158",
                     "#ff9f0a", "#ff453a", "#7e8aa0", "#1b1e28")
        nombre = "Titan oscuro"
    else:
        base = _tema("#f3f5fa", "#ffffff", "#ffffff", "#dce2ec", "#1d1d1f", "#6d7582", acento,
                     acento, "#ffffff", "#eef3fb", "#d8e7ff", "#ffffff", "#1d1d1f", "#2e7d32",
                     "#b25000", "#c62828", "#858899", "#ffffff")
        nombre = "Titan claro"
    return _con_apariencia(_copiar(base, nombre, modo == "dark"))


def _barra_oculta(ventana):
    """Sustituye a la barra de título propia de SuiteKey: Titan usa la decoración nativa de Wayfire."""
    try:
        from PySide6.QtWidgets import QWidget
        w = QWidget(ventana)
        w.setFixedHeight(0)
        w.hide()
        w.btn_min = w.btn_max = w.btn_cerrar = w.lbl_titulo = w.icono = None
        return w
    except Exception:
        return None

'''
assert "def _copiar(" in s
s = s.replace("def _bool_env(", titan_pal + "\ndef _bool_env(", 1)

# reemplazar apariencia_actual
start = s.index("def apariencia_actual() -> dict:")
end = s.index("\ndef _con_apariencia(", start)
new_ap = '''def apariencia_actual() -> dict:
    ap = dict(APARIENCIA_DEFECTO)
    ap.update({"radio_ventana": 0, "esquinas_redondeadas": False, "sin_marco": False,
               "barra_propia": False, "barra_titulo": 0})
    return ap
'''
s = s[:start] + new_ap + s[end:]

# _oscuro_sistema lee Titan
start = s.index("def _oscuro_sistema() -> bool:")
end = s.index("\ndef normalizar_clave", start)
new_osc = '''def _oscuro_sistema() -> bool:
    try:
        d = json.loads(TITAN_THEME.read_text(encoding="utf-8"))
        return str(d.get("mode") or "light").lower() == "dark"
    except Exception:
        return False
'''
s = s[:start] + new_osc + s[end:]

# paleta_activa -> Titan
start = s.index("def paleta_activa() -> dict:")
end = s.index("\ndef colores(clave) -> dict:", start)
new_pal = '''def paleta_activa() -> dict:
    return _titan_colores()
'''
s = s[:start] + new_pal + s[end:]

# colores: suite y sistema -> Titan
old = '''    k = ALIAS_APP.get(k, k)
    if k == "suite":
        return paleta_activa()
    k = TEMAS_ANTIGUOS.get(k, k)
    if k not in TEMAS:
        k = "sistema"
    nombre, p = TEMAS[k]
    if p is None:
        base = OSCURO if _oscuro_sistema() else CLARO
        return _con_apariencia(_copiar(base, "Oscuro" if es_oscuro_hex(base["bg"]) else "Claro"))
    return _con_apariencia(_copiar(p, nombre))
'''
new = '''    k = ALIAS_APP.get(k, k)
    if k in ("suite", "sistema", "auto", "system", ""):
        return _titan_colores()
    k = TEMAS_ANTIGUOS.get(k, k)
    if k not in TEMAS:
        return _titan_colores()
    nombre, p = TEMAS[k]
    if p is None:
        return _titan_colores()
    return _con_apariencia(_copiar(p, nombre))
'''
assert old in s; s = s.replace(old, new, 1)

# cargar_fuentes: preferir Adwaita Sans
s = s.replace('fam = next((x for x in ("Inter", "Adwaita Sans", "Cantarell", "Noto Sans", "DejaVu Sans") if x in hay),',
              'fam = next((x for x in ("Adwaita Sans", "Inter", "Cantarell", "Noto Sans", "DejaVu Sans") if x in hay),')
s = s.replace('mono = next((x for x in ("JetBrains Mono", "Cascadia Mono", "DejaVu Sans Mono", "Liberation Mono") if x in hay),',
              'mono = next((x for x in ("Adwaita Sans Mono", "JetBrains Mono", "Cascadia Mono", "DejaVu Sans Mono", "Liberation Mono") if x in hay),')

# qss_ventana plano
start = s.index("def qss_ventana(colores_dict=None) -> str:")
end = s.index("\ndef instalar_esquinas(", start)
new_qss = '''def qss_ventana(colores_dict=None) -> str:
    c = colores_dict or _titan_colores()
    return f"""
    QFrame#marcoVentana {{ background: {c['bg']}; border: none; border-radius: 0; }}
    QFrame#barraTitulo {{ max-height: 0px; min-height: 0px; height: 0px; border: none; }}
    QLabel#tituloVentana {{ color: {c['text']}; background: transparent; }}
    """
'''
s = s[:start] + new_qss + s[end:]

# instalar_esquinas y bordes no-op
start = s.index("def instalar_esquinas(ventana, radio=None) -> int:")
end = s.index("\ndef barra_titulo(", start)
new_inst = '''def instalar_esquinas(ventana, radio=None) -> int:
    return 0


def instalar_bordes(ventana, margen=5):
    return None

'''
s = s[:start] + new_inst + s[end:]

# barra_titulo y preparar_ventana
start = s.index("def barra_titulo(ventana, titulo: str, icono=None, con_min_max: bool = True):")
new_tail = '''def barra_titulo(ventana, titulo: str, icono=None, con_min_max: bool = True):
    return _barra_oculta(ventana)


def preparar_ventana(ventana, titulo: str | None = None, icono=None, con_min_max: bool = True,
                     sin_marco: bool | None = None, radio=None):
    """En Titan las ventanas usan la decoración nativa de Wayfire y el tema del escritorio."""
    if titulo is not None:
        return _barra_oculta(ventana)
    return None
'''
s = s[:start] + new_tail
open(p, "w", encoding="utf-8").write(s)

# ---------------- decorador.py: ventanas nativas ----------------
p = os.path.join(COMUN, "decorador.py")
s = open(p, encoding="utf-8").read()
old = '''def BarraTitulo(ventana, titulo="", icono=None, controles=True, cerrar=None, alto=None):
    """Barra de título canónica (tema_suite): icono, título, arrastrar y botones − □ ✕."""
    ventana.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
    barra = tema_suite.barra_titulo(ventana, titulo, icono=icono, con_min_max=bool(controles))
    return barra


def preparar_ventana(ventana, titulo, icono=None, controles=True, redimensionable=True, radio=None):
    """Deja una ventana/diálogo como SuiteKey/ConnorAi: sin marco, redondeada, con barra propia y bordes."""
    ventana.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
    tema_suite.instalar_esquinas(ventana, radio)
    if redimensionable:
        b = BordesVentana(ventana, _MARGEN_BORDES)
        ventana._bordes_suite = b
    return BarraTitulo(ventana, titulo, icono=icono, controles=controles)
'''
new = '''def BarraTitulo(ventana, titulo="", icono=None, controles=True, cerrar=None, alto=None):
    return tema_suite.barra_titulo(ventana, titulo, icono=icono, con_min_max=bool(controles))


def preparar_ventana(ventana, titulo, icono=None, controles=True, redimensionable=True, radio=None):
    return BarraTitulo(ventana, titulo, icono=icono, controles=controles)
'''
assert old in s; s = s.replace(old, new, 1)
s = s.replace('self.setWindowFlags(self.windowFlags() | Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)',
              'self.setWindowFlags(self.windowFlags() | Qt.WindowType.Dialog)')
s = s.replace('self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)', 'self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)')
# cualquier otro FramelessWindowHint
s = re.sub(r'\.setWindowFlag\(Qt\.WindowType\.FramelessWindowHint,\s*True\)', '.setWindowFlag(Qt.WindowType.FramelessWindowHint, False)', s)
open(p, "w", encoding="utf-8").write(s)

# ---------------- apps: nombres visibles y flags ----------------
nombres = [("MusicKey", "Music"), ("RadioKey", "Radio"), ("PodcastKey", "Podcast"), ("TubeKey", "Tube"),
           ("AgendaKey", "Agenda"), ("CalendarioKey", "Calendario"), ("ContactosKey", "Contactos"),
           ("FotosKey", "Fotos"), ("MailKey", "Mail"), ("ChatKey", "Chat"), ("GitKey", "Git"),
           ("TorrentKey", "Torrent"), ("PythonKey", "Python")]
desktop_ids = {"Music": "titan-music", "Radio": "titan-radio", "Podcast": "titan-podcast",
               "Tube": "titan-tube", "Agenda": "titan-agenda", "Fotos": "titan-fotos",
               "Mail": "titan-mail", "Chat": "titan-chat", "Git": "titan-git",
               "Torrent": "titan-torrent", "VisorSTL": "titan-visorstl",
               "ConnorAi": "titan-connorai", "Python": "titan-python"}

def patch_text(path, fn):
    try:
        t = open(path, encoding="utf-8").read()
    except Exception:
        return
    t2 = fn(t)
    if t2 != t:
        open(path, "w", encoding="utf-8").write(t2)

for appdir in os.listdir(APPS):
    ad = os.path.join(APPS, appdir)
    if not os.path.isdir(ad):
        continue
    for f in glob.glob(os.path.join(ad, "**", "*.py"), recursive=True):
        def fn(t):
            for a, b in nombres:
                t = t.replace(a, b)
            # desktop file names
            for slug, did in desktop_ids.items():
                # reemplazar el valor concreto de setDesktopFileName
                pass
            t = re.sub(r'setDesktopFileName\("(?:musickey|radiokey|podcastkey|tubekey|agendakey|fotoskey|mailkey|chatkey(?:-pc)?|gitkey|torrentkey|visorstl|connorai[^"]*|pythonkey)"\)',
                       lambda m: f'setDesktopFileName("{desktop_ids.get(appdir, "titan-" + appdir.lower())}")', t)
            # flags frameless
            t = t.replace('self.setWindowFlag(Qt.FramelessWindowHint, True)', 'self.setWindowFlag(Qt.FramelessWindowHint, False)')
            t = t.replace('self.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)', 'self.setWindowFlag(Qt.WindowType.FramelessWindowHint, False)')
            t = t.replace('self.setWindowFlags(self.windowFlags() | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)',
                          'self.setWindowFlags(self.windowFlags() | Qt.WindowStaysOnTopHint)')
            t = t.replace('self.setWindowFlags(self.windowFlags() | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)',
                          'self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)')
            t = re.sub(r'\s*\|\s*Qt\.(?:WindowType\.)?FramelessWindowHint', '', t)
            return t
        patch_text(f, fn)

# ---------------- rutas de datos ----------------
def patch(path, old, new, count=1):
    p = os.path.join(APPS, path)
    s = open(p, encoding="utf-8").read()
    if old not in s:
        print("NO ENCONTRADO", path, old[:60]); return
    s = s.replace(old, new, count)
    open(p, "w", encoding="utf-8").write(s)

patch("Radio/app/main.py", 'DATOS = os.path.join(os.path.dirname(APP), "datos")',
      'DATOS = os.environ.get("RADIO_DATOS") or os.path.join(os.path.expanduser("~/.local/share/titan"), "radio")')
patch("Tube/app/main.py", 'DATOS = os.path.join(os.path.dirname(APP), "datos")',
      'DATOS = os.environ.get("TUBE_DATOS") or os.path.join(os.path.expanduser("~/.local/share/titan"), "tube")')
patch("Mail/app/main.py", 'DATOS = os.path.join(RAIZ, "datos")',
      'DATOS = os.environ.get("MAIL_DATOS") or os.path.join(os.path.expanduser("~/.local/share/titan"), "mail")')
patch("Mail/app/main.py", 'AVISOS = os.path.join(os.path.dirname(os.path.dirname(RAIZ)), "Datos", "avisos")',
      'AVISOS = os.path.join(DATOS, "avisos")')
patch("Chat/app/main.py", 'INSTALADA = os.path.isfile(os.path.join(RAIZ, "instalada"))', 'INSTALADA = True')
patch("Chat/app/main.py",
      '''DATOS = (os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "chatkey")
         if INSTALADA else os.path.join(RAIZ, "datos", "qt"))''',
      '''DATOS = os.environ.get("CHAT_DATOS") or os.path.join(os.path.expanduser("~/.local/share/titan"), "chat")''')
# Mail/Git: añadir setDesktopFileName si no existe
for path, line in [("Mail/app/main.py", '    application.setApplicationName("Mail")\n'),
                   ("Git/app/main.py", '    app.setApplicationName("Git")\n')]:
    p = os.path.join(APPS, path); s = open(p, encoding="utf-8").read()
    if line in s and 'setDesktopFileName' not in s.split(line,1)[1][:300]:
        did = "titan-mail" if "Mail" in path else "titan-git"
        var = "application" if "Mail" in path else "app"
        s = s.replace(line, line + f'    {var}.setDesktopFileName("{did}")\n', 1)
        open(p, "w", encoding="utf-8").write(s)

# TorrentKey: revisar ruta de datos
p = os.path.join(APPS, "Torrent/app/main.py"); s = open(p).read()
if "TORRENTKEY_DATOS" in s:
    print("Torrent ya soporta TORRENTKEY_DATOS")
# ConnorAi desktop id
p = os.path.join(APPS, "ConnorAi/connorai.py"); s = open(p).read()
s = s.replace('app.setDesktopFileName(APP_ID)', 'app.setDesktopFileName("titan-connorai")')
open(p, "w").write(s)

print("stage parcheado")
