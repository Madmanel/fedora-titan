#!/usr/bin/python3
import os
from rutas import SISTEMA as ROOT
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
              '''        text = QLabel("Tu editor de Python para ComiOS: usa el Python del sistema y un asistente "
                      "de IA libre que trabaja sin conexión.\\n\\n"
                      "Hecho con Qt (PySide6), jedi y llama.cpp. Modelos Qwen2.5-Coder (Apache 2.0).",''')
open(p, "w", encoding="utf-8").write(s)

print("python ok")
