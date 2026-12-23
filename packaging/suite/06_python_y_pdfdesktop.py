#!/usr/bin/python3
import os
ROOT = "/tmp/opencode/titan-suite-stage/usr/share/titan/suite/Sistema"
p = os.path.join(ROOT, "Apps/Python/app/pythonkey/paths.py")
s = open(p, encoding="utf-8").read()
a = s.index("HOME = _detect_home()")
b = s.index("\n\n# Dentro de una suite")
new = '''HOME = _detect_home()
# En Titan la app va instalada como RPM y guarda sus datos en las carpetas del usuario,
# no en modo «portátil» (USB) junto al programa.
PORTABLE = False
IS_WINDOWS = sys.platform == "win32"


def platform_key():
    system = "windows" if IS_WINDOWS else "macos" if sys.platform == "darwin" else "linux"
    arch = {"amd64": "x86_64", "x86_64": "x86_64",
            "aarch64": "aarch64", "arm64": "aarch64"}.get(platform.machine().lower(), platform.machine().lower())
    return "%s-%s" % (system, arch)


PLATFORM = platform_key()

_config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "titan" / "python"
_data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "titan" / "python"
CONFIG_DIR = _config
PYTHONS_DIR = _data / "pythons" / PLATFORM
AI_DIR = _data / "ai"'''
s = s[:a] + new + s[b:]
open(p, "w", encoding="utf-8").write(s)

p = os.path.join(ROOT, "Apps/Python/app/pythonkey/app.py")
s = open(p, encoding="utf-8").read()
s = s.replace('"Versión %s · %s" % (__version__, "portátil" if PORTABLE else "instalado")',
              '"Versión %s · instalado" % __version__')
s = s.replace('''        text = QLabel("Tu editor de Python en una llave USB: funciona en Linux y en Windows, "
                      "con su propio Python y un asistente de IA libre que trabaja sin conexión.\\n\\n"
                      "Hecho con Qt (PySide6), jedi y llama.cpp. Modelos Qwen2.5-Coder (Apache 2.0).",''',
              '''        text = QLabel("Tu editor de Python para Titan: usa el Python del sistema y un asistente "
                      "de IA libre que trabaja sin conexión.\\n\\n"
                      "Hecho con Qt (PySide6), jedi y llama.cpp. Modelos Qwen2.5-Coder (Apache 2.0).",''')
open(p, "w", encoding="utf-8").write(s)

# lanzador python sin PYTHONKEY_HOME
p = "/tmp/opencode/make_suite_assets.py"
s = open(p, encoding="utf-8").read()
s = s.replace('''        lines += ['export PYTHONKEY_HOME="$DATA"', 'mkdir -p "$DATA/data" "$DATA/ai"']''',
              '''        lines += ['mkdir -p "$DATA"']''')
# alias desktop para PdfParade (Qt usa el basename del binario como app_id)
s = s.replace('''    open(os.path.join(DESK, f"titan-{slug}.desktop"), "w").write(desk)''',
              '''    open(os.path.join(DESK, f"titan-{slug}.desktop"), "w").write(desk)
    if slug == "pdfparade":
        alias = desk.replace("Name=PdfParade", "Name=PdfParade").replace("NoDisplay", "NoDisplay")
        alias = alias.replace("[Desktop Entry]\\n", "[Desktop Entry]\\nNoDisplay=true\\n", 1)
        open(os.path.join(DESK, "PdfParade.desktop"), "w").write(alias)''')
open(p, "w", encoding="utf-8").write(s)

# build script: incluir PdfParade.desktop en el RPM de pdfparade
p = "/tmp/opencode/build_suite_rpms.py"
s = open(p, encoding="utf-8").read()
s = s.replace('''    # iconos existentes''',
              '''    if slug == "pdfparade":
        files.append("%{_datadir}/applications/PdfParade.desktop")
    # iconos existentes''', 1)
s = s.replace('''    for base in ("/usr/share/icons/hicolor/scalable/apps", "/usr/share/icons/hicolor/256x256/apps"):
        d = os.path.join(STAGE, base.lstrip("/"))
        for f in os.listdir(d) if os.path.isdir(d) else []:''',
              '''    if slug == "pdfparade":
        install += "install -m 644 /tmp/opencode/titan-suite-stage/usr/share/applications/PdfParade.desktop %{buildroot}/usr/share/applications/\\n"
    for base in ("/usr/share/icons/hicolor/scalable/apps", "/usr/share/icons/hicolor/256x256/apps"):
        d = os.path.join(STAGE, base.lstrip("/"))
        for f in os.listdir(d) if os.path.isdir(d) else []:''', 1)
open(p, "w", encoding="utf-8").write(s)
print("titan3 ok")
