#!/usr/bin/python3
import os, re, glob
ROOT = "/tmp/opencode/titan-suite-stage/usr/share/titan/suite/Sistema"
COMUN = os.path.join(ROOT, "Python/comun")
APPS = os.path.join(ROOT, "Apps")

def read(p): return open(p, encoding="utf-8").read()
def write(p, s): open(p, "w", encoding="utf-8").write(s)

# 1) Marca visible SuiteKey -> Titan en apps y módulos comunes
for f in glob.glob(os.path.join(APPS, "**", "*.py"), recursive=True) + glob.glob(os.path.join(COMUN, "**", "*.py"), recursive=True):
    s = read(f); o = s
    s = s.replace("SuiteKey", "Titan")
    # no tocar variables de entorno SUITEKEY_* ni el formato interno de la bóveda
    if s != o:
        write(f, s)

# 2) Bóveda compartida en datos de usuario (instalada en /usr/share sería solo lectura)
p = os.path.join(COMUN, "boveda.py")
s = read(p)
old = s[s.index("def ruta_por_defecto():"):s.index("\n\ndef existe(")]
new = '''def ruta_por_defecto():
    """Dónde vive la bóveda compartida de Titan (se puede cambiar con SUITEKEY_BOVEDA o TITAN_BOVEDA)."""
    env = os.environ.get("SUITEKEY_BOVEDA") or os.environ.get("TITAN_BOVEDA")
    if env:
        return os.path.abspath(os.path.expanduser(env))
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "titan", "boveda", "boveda.json")'''
s = s.replace(old, new, 1)
write(p, s)

# 3) Notas en datos de usuario
p = os.path.join(COMUN, "notas.py")
s = read(p)
old = s[s.index("def ruta_por_defecto() -> Path:"):s.index("\n\ndef _ahora()")]
new = '''def ruta_por_defecto() -> Path:
    """Notas de Titan en ~/.local/share/titan/notas/notas.json (o SUITEKEY_NOTAS)."""
    personalizada = os.environ.get("SUITEKEY_NOTAS") or os.environ.get("TITAN_NOTAS")
    if personalizada:
        return Path(personalizada)
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return Path(base) / "titan" / "notas" / "notas.json"'''
s = s.replace(old, new, 1)
write(p, s)

# 4) abrir.py: abrir con las apps de Titan instaladas (/usr/bin/titan-*)
p = os.path.join(COMUN, "abrir.py")
s = read(p)
old = s[s.index("def _script_app("):s.index("\ndef _lanzar_app(")]
new = '''def _script_app(nombre_app: str) -> str:
    """Busca la app de Titan instalada (/usr/bin/titan-*) o el iniciar.sh del disco."""
    mapa = {"FotosKey": "titan-fotos", "VisorSTL": "titan-visorstl", "TorrentKey": "titan-torrent"}
    binario = shutil.which(mapa.get(nombre_app, "titan-" + nombre_app.lower().replace("key", "")))
    if binario:
        return binario
    carpeta = SISTEMA / "Apps" / nombre_app
    nombre = "iniciar.bat" if os.name == "nt" else "iniciar.sh"
    ruta = carpeta / nombre
    return str(ruta) if ruta.is_file() else ""'''
s = s.replace(old, new, 1)
s = s.replace('''        else:
            subprocess.Popen(["sh", script, ruta], cwd=cwd, start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True''', '''        else:
            if os.access(script, os.X_OK) and not script.endswith(".sh"):
                cmd = [script, ruta]
            else:
                cmd = ["sh", script, ruta]
            subprocess.Popen(cmd, cwd=cwd, start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True''')
write(p, s)

# 5) boveda_auto: migración desde la ruta nueva de Git
p = os.path.join(COMUN, "boveda_auto.py")
s = read(p)
s = s.replace('    ruta = os.path.join(sistema, "Apps", "GitKey", "datos", "ajustes.json")',
              '    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")\n    ruta = os.path.join(os.environ.get("GITKEY_DATOS") or os.path.join(base, "titan", "git"), "ajustes.json")')
write(p, s)

# 6) Mail: caché de ortografía en datos de usuario; base mail.db; textos
p = os.path.join(APPS, "Mail/app/ortografia.py")
s = read(p)
s = s.replace('CACHE = os.path.join(os.path.dirname(AQUI), "datos", "cache")',
              'CACHE = os.path.join(os.environ.get("MAIL_DATOS") or os.path.join(os.path.expanduser("~/.local/share"), "titan", "mail"), "cache")')
write(p, s)

p = os.path.join(APPS, "Mail/app/almacen.py")
s = read(p).replace('"mailkey.db"', '"mail.db"').replace("mailkey.db", "mail.db")
write(p, s)

p = os.path.join(APPS, "Mail/app/main.py")
s = read(p)
s = s.replace("mailkey.db", "mail.db")
s = s.replace('os.path.join(DATOS, "mailkey.log")', 'os.path.join(DATOS, "mail.log")')
s = s.replace("(detalles en datos/mailkey.log)", "(detalles en datos/mail.log)")
write(p, s)

# 7) Agenda: avisos en sus propios datos
p = os.path.join(APPS, "Agenda/app/main.py")
s = read(p)
s = s.replace('AVISOS_RUTA = os.path.join(SISTEMA, "Datos", "avisos", "agendakey.json")',
              'AVISOS_RUTA = os.path.join(DATOS, "avisos", "agenda.json")')
write(p, s)

# 8) Python: textos sin «portátil» visible y título limpio
p = os.path.join(APPS, "Python/app/pythonkey/app.py")
s = read(p)
s = s.replace('self.window.setWindowTitle("Python" + (" (portátil)" if PORTABLE else ""))',
              'self.window.setWindowTitle("Python")')
s = s.replace('self.window.setWindowTitle("%s — Python%s" % (ed.title, " (portátil)" if PORTABLE else ""))',
              'self.window.setWindowTitle("%s — Python" % ed.title)')
s = s.replace('"%s · %s" % (__version__, "portátil" if PORTABLE else "instalado")',
              '"%s · %s" % (__version__, "instalado")')
write(p, s)

# 9) ConnorAi: seguir el tema claro/oscuro de Titan por defecto
p = os.path.join(APPS, "ConnorAi/connorai.py")
s = read(p)
anchor = "# Claves retiradas → tema actual más parecido (para ajustes guardados antiguos)."
helper = '''def _tema_titan(guardado):
    """Tema de ConnorAi: si no hay uno propio guardado, sigue el claro/oscuro de Titan."""
    if guardado in TEMAS and guardado not in ("sistema", "auto", "suite", ""):
        return guardado
    try:
        d = json.loads((Path.home() / ".config" / "qt-shell" / "theme.json").read_text(encoding="utf-8"))
        return "grafito" if str(d.get("mode") or "light").lower() == "dark" else "claro"
    except Exception:
        return "claro"


'''
assert anchor in s
s = s.replace(anchor, helper + anchor, 1)
s = s.replace('''        tema_guardado = self.settings.get("qt_tema")
        tema_guardado = TEMAS_ANTIGUOS.get(tema_guardado, tema_guardado)
        self.tema = tema_guardado if tema_guardado in TEMAS else "grafito"''',
              '''        tema_guardado = self.settings.get("qt_tema")
        tema_guardado = TEMAS_ANTIGUOS.get(tema_guardado, tema_guardado)
        self.tema = _tema_titan(tema_guardado)''')
s = s.replace('''        tema = self.settings.get("qt_tema")
        tema = TEMAS_ANTIGUOS.get(tema, tema)
        self.tema = tema if tema in TEMAS else "grafito"''',
              '''        tema = self.settings.get("qt_tema")
        tema = TEMAS_ANTIGUOS.get(tema, tema)
        self.tema = _tema_titan(tema)''')
if "def _tema_titan" in s:
    # TEMAS and json/Path must exist before helper executes; helper is called at runtime so fine
    pass
write(p, s)

print("parche titan2 aplicado")
