#!/usr/bin/python3
import os, re, glob
from rutas import SISTEMA as ROOT
COMUN = os.path.join(ROOT, "Python/comun")
APPS = os.path.join(ROOT, "Apps")

DESKTOP = {
    "Music": "music", "Radio": "radio", "Podcast": "podcast", "Tube": "tube",
    "Agenda": "agenda", "Fotos": "fotos", "Mail": "mail", "Chat": "chat",
    "Git": "git", "Torrent": "torrent", "VisorSTL": "visorstl",
    "ConnorAi": "connorai", "Python": "python",
}

def read(p): return open(p, encoding="utf-8").read()
def write(p, s): open(p, "w", encoding="utf-8").write(s)

# 1) IDs de escritorio sin prefijo oliba-
for f in glob.glob(os.path.join(APPS, "**", "*.py"), recursive=True):
    s = read(f); o = s
    s = re.sub(r'"(oliba-[a-z]+)"', lambda m: '"' + m.group(1)[6:] + '"', s)
    # FotosKey/VisorSTL etc already converted; desktop ids don't include "key" now
    if s != o:
        write(f, s)

# 2) Textos visibles sin marca "Oliba"
reemplazos = [
    ("Bóveda compartida de Oliba", "Bóveda compartida"),
    ("bóveda compartida de Oliba", "bóveda de credenciales compartida"),
    ("bóveda de credenciales de Oliba", "bóveda de credenciales compartida"),
    ("bóveda de Oliba", "bóveda de credenciales compartida"),
    ("buzón de avisos de Oliba", "buzón de avisos"),
    ("campana de Oliba", "campana de avisos"),
    ("cartera de contraseñas compartida de Oliba", "cartera de contraseñas compartida"),
    ("Tu correo dentro de Oliba: varias cuentas", "Tu correo: varias cuentas"),
    ("Python común de Oliba", "Python del sistema"),
    ("Una aplicación de Oliba para llevar", "Una aplicación para llevar"),
    ("En Oliba, ", "En este equipo, "),
    ("Oliba para Windows lo trae Git.", "En Windows lo trae Git."),
    ("Oliba y ConnorAi solo lo lee", "La aplicación solo lo lee"),
    ("Frase maestra de la bóveda de Oliba", "Frase maestra de la bóveda compartida"),
    ("con un disco Oliba conectado", "con una copia de los datos conectada"),
    ("en un disco Oliba", "en los datos compartidos"),
    ("disco de Oliba", "disco"),
    ("de Oliba;", ";"),
    ("de Oliba.", "."),
    ("(de Oliba)", ""),
    ("Mis carpetas (Oliba)", "Mis carpetas"),
    ("Oliba usa Adwaita Sans", "Usa Adwaita Sans"),
    ("sigue el claro/oscuro de Oliba", "sigue el claro/oscuro del escritorio"),
    ("Tema de ConnorAi", "Tema de ConnorAi"),
    ("Oliba lo guarda", "Se guarda"),
]
for f in glob.glob(os.path.join(APPS, "**", "*.py"), recursive=True):
    s = read(f); o = s
    for a, b in reemplazos:
        s = s.replace(a, b)
    s = s.replace('AGENTE = "Agenda/1.0 (Oliba)"', 'AGENTE = "Agenda/1.0"')
    s = s.replace('PRODID:-//Oliba//Agenda//ES', 'PRODID:-//Agenda//ES')
    s = s.replace('app.setOrganizationName("Oliba")', 'app.setOrganizationName("Apps")')
    # avisos de Chat en sus propios datos
    s = s.replace('AVISOS_SUITE = (os.path.join(_SISTEMA, "Datos", "avisos", "chatkey.json")',
                  'AVISOS_SUITE = (os.path.join(DATOS, "avisos", "chat.json")')
    if s != o:
        write(f, s)

# 3) Rutas de datos por defecto fuera de /usr/share y sin carpeta oliba/
apps_base = {
    "Music/app/main.py": ("MUSICKEY_DATOS", "music"),
    "Podcast/app/main.py": ("PODCASTKEY_DATOS", "podcast"),
    "Agenda/app/main.py": ("AGENDAKEY_DATOS", "agenda"),
    "Agenda/app/almacen.py": ("AGENDAKEY_DATOS", "agenda"),
    "Fotos/app/main.py": ("FOTOSKEY_DATOS", "fotos"),
    "Git/app/main.py": ("GITKEY_DATOS", "git"),
    "VisorSTL/app/main.py": ("VISORSTL_DATOS", "visorstl"),
}
for rel, (env, slug) in apps_base.items():
    p = os.path.join(APPS, rel); s = read(p); o = s
    s = re.sub(r'os\.environ\.get\("' + env + r'"\)\s+or\s+os\.path\.join\(BASE,\s*"datos"\)',
               f'os.environ.get("{env}") or os.path.join(os.path.expanduser("~/.local/share"), "{slug}")', s)
    if s != o:
        write(p, s)

# Radio/Tube/Mail/Chat: fallback ~/.local/share/oliba/<app> -> ~/.local/share/<app>
for rel, slug in [("Radio/app/main.py", "radio"), ("Tube/app/main.py", "tube"),
                  ("Mail/app/main.py", "mail"), ("Chat/app/main.py", "chat")]:
    p = os.path.join(APPS, rel); s = read(p); o = s
    s = s.replace(f'os.path.join(os.path.expanduser("~/.local/share/oliba"), "{slug}")',
                  f'os.path.join(os.path.expanduser("~/.local/share"), "{slug}")')
    if s != o:
        write(p, s)

# Torrent almacen fallback
p = os.path.join(APPS, "Torrent/app/almacen.py"); s = read(p)
s = s.replace('DATOS = Path(os.environ.get("TORRENTKEY_DATOS") or (BASE / "datos"))',
              'DATOS = Path(os.environ.get("TORRENTKEY_DATOS") or (Path(os.path.expanduser("~/.local/share")) / "torrent"))')
write(p, s)

# Mail ortografia cache
p = os.path.join(APPS, "Mail/app/ortografia.py"); s = read(p)
s = s.replace('os.path.join(os.path.expanduser("~/.local/share"), "oliba", "mail")',
              'os.path.join(os.path.expanduser("~/.local/share"), "mail")')
write(p, s)

# Python paths
p = os.path.join(APPS, "Python/app/pythonkey/paths.py"); s = read(p)
s = s.replace('Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "oliba" / "python"',
              'Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "python"')
s = s.replace('Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "oliba" / "python"',
              'Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "python"')
write(p, s)

# 4) Bóveda, notas, abrir y boveda_auto
p = os.path.join(COMUN, "boveda.py"); s = read(p)
s = s.replace('return os.path.join(base, "oliba", "boveda", "boveda.json")',
              'return os.path.join(base, "boveda", "boveda.json")')
s = s.replace('"""Dónde vive la bóveda compartida de Oliba', '"""Dónde vive la bóveda compartida')
write(p, s)

p = os.path.join(COMUN, "notas.py"); s = read(p)
s = s.replace('return Path(base) / "oliba" / "notas" / "notas.json"',
              'return Path(base) / "notas" / "notas.json"')
s = s.replace('"""Notas de Oliba en ~/.local/share/oliba/notas/notas.json', '"""Notas en ~/.local/share/notas/notas.json')
write(p, s)

p = os.path.join(COMUN, "boveda_auto.py"); s = read(p)
s = s.replace('os.path.join(base, "oliba", "git")', 'os.path.join(base, "git")')
write(p, s)

p = os.path.join(COMUN, "abrir.py"); s = read(p)
a = s.index("def _script_app(")
b = s.index("\ndef _lanzar_app(", a)
new = '''def _script_app(nombre_app: str) -> str:
    """Busca la app instalada (/usr/libexec/<app>) o el iniciar.sh del disco."""
    mapa = {"FotosKey": "fotos", "VisorSTL": "visorstl", "TorrentKey": "torrent"}
    destino = "/usr/libexec/" + mapa.get(nombre_app, nombre_app.lower().replace("key", ""))
    if os.path.isfile(destino) and os.access(destino, os.X_OK):
        return destino
    carpeta = SISTEMA / "Apps" / nombre_app
    nombre = "iniciar.bat" if os.name == "nt" else "iniciar.sh"
    ruta = carpeta / nombre
    return str(ruta) if ruta.is_file() else ""
'''
s = s[:a] + new + s[b:]
write(p, s)

print("bare patch ok")
