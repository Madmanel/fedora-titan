#!/usr/bin/python3
"""Actualizar desde una versión con los nombres antiguos («titan») y volver atrás, en una carpeta personal de mentira."""
import json
import os
import subprocess
import sys
import tempfile
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(AQUI, "../desktop/bin")
RAIZ = tempfile.mkdtemp(prefix="oliba-raiz-")
CASA = tempfile.mkdtemp(prefix="oliba-casa-")
ENT = {"PATH": os.environ["PATH"], "HOME": CASA, "OLIBA_RAIZ": RAIZ, "PYTHONPATH": BIN, "PYTHONDONTWRITEBYTECODE": "1"}
CORREO = "ana@gmail.com"


def poner(ruta, texto="", modo=None):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "w", encoding="utf-8") as fh:
        fh.write(texto)
    if modo:
        os.chmod(ruta, modo)


def leer(ruta):
    with open(os.path.join(CASA, ruta), encoding="utf-8") as fh:
        return fh.read()


def hay(ruta):
    return os.path.lexists(os.path.join(CASA, ruta))


def traslado(orden, entrada=None):
    r = subprocess.run([sys.executable, "-m", "oliba_traslado", orden], env=ENT, capture_output=True, text=True, input=entrada)
    assert not r.stderr and (r.returncode == 0 or orden == "limpiar"), r.stderr
    return r.stdout


def sembrar():
    """Lo que deja usar una versión antigua."""
    for x in ("control", "files", "terminal", "mail", "images", "wayfire-session", "screenshot", "remote", "monitor"):
        poner(f"{RAIZ}/usr/bin/oliba-{x}")
    for x in ("control", "files", "terminal", "mail", "images", "remote", "monitor"):
        poner(f"{RAIZ}/usr/share/applications/oliba-{x}.desktop")
    poner(f"{RAIZ}/usr/share/applications/titan-agenda.desktop")            # una app sin actualizar
    poner(f"{RAIZ}/var/lib/oliba/traslado", "111\n")
    c = lambda ruta, *a: poner(os.path.join(CASA, ruta), *a)
    c(".config/Titan/Terminal.conf", "[General]\nfuente=12\n")
    c(".config/Titan/Files.conf", "[General]\nabrir=/usr/bin/titan-terminal\n")
    c(".config/titan/escritorio-remoto.json", '{"equipos": 1}')
    c(".config/titan-mail/ajustes.json", '{"firma": "Ana, de Titan"}')
    c(".local/share/titan/notas/notas.json", '{"nota": "leche"}')
    c(f".local/share/titan-mail/salida/{int(time.time()) + 9999}-1-1.eml",
      f"X-Titan-Cuenta: {CORREO}\nSubject: Hola titan-files\n\nX-Titan-Cuenta: no tocar\n")
    c(".local/state/titan/primeros-pasos")
    c(".local/state/titan-mail/reglas.json", "[]")
    c(".config/qt-shell/pinned.json", json.dumps({"pinned": ["titan-terminal", "firefox", "titan-agenda", "titan-mail", "mi-titan-files"]}))
    c(".config/qt-shell/menu.json", json.dumps({"categories": [{"apps": ["titan-control", "titan-agenda"]}], "hidden": ["titan-monitor"]}))
    c(".config/qt-shell/theme.json", json.dumps({"wallpaper": "/usr/share/backgrounds/titan/oliba-lago-claro.png", "accent": "#ff0000"}))
    c(".config/wayfire.ini", "# Titan\n[autostart]\ntitan = /usr/bin/titan-wayfire-session\n[command]\nbinding_mio = <super> KEY_K\n"
      f"command_mio = {CASA}/.local/share/qt-desktop/bin/titan-terminal -e htop\ncommand_otro = $HOME/.local/bin/titan-mio\n"
      "command_captura = /usr/bin/titan-screenshot --full\n", 0o644)
    c(".config/lxqt/lxqt.conf", "[General]\nicon_theme=Titan-Dark\n")
    c(".config/mimeapps.list", "[Default Applications]\nimage/png=titan-images.desktop;titan-agenda.desktop;\n")
    c(".local/share/applications/titan-images.desktop", "[Desktop Entry]\nExec=titan-images\n")
    c(".config/rclone/rclone.conf", f"[otro]\ntype = s3\n\n[titan-{CORREO}]\ntype = drive\nscope = drive\ntoken = {{\"a\":\"[b]\"}}\n", 0o600)
    c(f".cache/rclone/vfs/titan-{CORREO}/pendiente.txt", "sin subir")
    d = os.path.join(CASA, ".config/systemd/user/titan-session.target.wants")
    os.makedirs(d)
    os.symlink("/usr/lib/systemd/user/titan-drive@.service", f"{d}/titan-drive@ana\\x40gmail.com.service")


def probar_ida():
    traslado("mirar")
    assert not hay(".config/Oliba")
    traslado("hacer")
    assert "fuente=12" in leer(".config/Oliba/Terminal.conf") and "/usr/bin/oliba-terminal" in leer(".config/Oliba/Files.conf")
    assert leer(".config/oliba-mail/ajustes.json") == '{"firma": "Ana, de Titan"}'          # lo que escribe la persona, intacto
    assert hay(".config/oliba/escritorio-remoto.json") and "leche" in leer(".local/share/oliba/notas/notas.json")
    assert hay(".local/state/oliba/primeros-pasos") and hay(".local/state/oliba-mail/reglas.json")
    assert json.loads(leer(".config/qt-shell/pinned.json"))["pinned"] == ["oliba-terminal", "firefox", "titan-agenda", "oliba-mail", "mi-titan-files"]
    m = json.loads(leer(".config/qt-shell/menu.json"))
    assert m["categories"][0]["apps"] == ["oliba-control", "titan-agenda"] and m["hidden"] == ["oliba-monitor"]
    assert json.loads(leer(".config/qt-shell/theme.json")) == {"wallpaper": "/usr/share/backgrounds/oliba/oliba-lago-claro.png", "accent": "#ff0000"}
    w = leer(".config/wayfire.ini")
    assert "\noliba = /usr/bin/oliba-wayfire-session\n" in w and "command_mio = /usr/bin/oliba-terminal -e htop\n" in w, w
    assert "$HOME/.local/bin/titan-mio" in w and "/usr/bin/oliba-screenshot --full" in w
    assert os.stat(os.path.join(CASA, ".config/wayfire.ini")).st_mode & 0o777 == 0o644
    assert "icon_theme=Oliba-Dark" in leer(".config/lxqt/lxqt.conf")
    assert "image/png=oliba-images.desktop;titan-agenda.desktop;" in leer(".config/mimeapps.list")
    assert not hay(".local/share/applications/titan-images.desktop")
    r = leer(".config/rclone/rclone.conf")
    assert r.count(f"[titan-{CORREO}]") == r.count(f"[oliba-{CORREO}]") == r.count("[otro]") == 1 and r.count('{"a":"[b]"}') == 2, r
    assert os.stat(os.path.join(CASA, ".config/rclone/rclone.conf")).st_mode & 0o777 == 0o600
    assert leer(f".cache/rclone/vfs/oliba-{CORREO}/pendiente.txt") == "sin subir"
    e = os.path.join(CASA, ".config/systemd/user/oliba-session.target.wants/oliba-drive@ana\\x40gmail.com.service")
    assert os.readlink(e) == "/usr/lib/systemd/user/oliba-drive@.service"
    cola = os.listdir(os.path.join(CASA, ".local/share/oliba-mail/salida"))
    assert len(cola) == 1 and not os.listdir(os.path.join(CASA, ".local/share/titan-mail/salida"))
    s = leer(".local/share/oliba-mail/salida/" + cola[0])
    assert s.startswith(f"X-Oliba-Cuenta: {CORREO}\nSubject: Hola titan-files\n") and s.endswith("\nX-Titan-Cuenta: no tocar\n")
    assert hay(".config/Titan/Terminal.conf") and hay(".local/state/oliba/antes/.config/wayfire.ini")


def probar_repetir():
    """Lo que se cambia después no se pisa, y las apps que se actualizan más tarde también pasan."""
    poner(CASA + "/.config/Oliba/Terminal.conf", "[General]\nfuente=15\n")
    os.rename(f"{RAIZ}/usr/share/applications/titan-agenda.desktop", f"{RAIZ}/usr/share/applications/oliba-agenda.desktop")
    traslado("hacer")
    poner(f"{RAIZ}/var/lib/oliba/traslado", "222\n")
    traslado("hacer")
    assert "fuente=15" in leer(".config/Oliba/Terminal.conf")
    assert "oliba-agenda" in leer(".config/qt-shell/pinned.json") and "titan-agenda" not in leer(".config/mimeapps.list")
    assert leer(".config/rclone/rclone.conf").count("[oliba-") == 1


def probar_vuelta():
    """Volver atrás conserva también lo cambiado con la versión nueva, y se puede actualizar otra vez."""
    traslado("volver")
    assert "fuente=15" in leer(".config/Titan/Terminal.conf") and "/usr/bin/titan-terminal" in leer(".config/Titan/Files.conf")
    w = leer(".config/wayfire.ini")
    assert "\ntitan = /usr/bin/titan-wayfire-session\n" in w and "/usr/bin/titan-terminal -e htop" in w, w
    assert "/usr/share/backgrounds/titan/oliba-lago-claro.png" in leer(".config/qt-shell/theme.json")
    assert "titan-terminal" in leer(".config/qt-shell/pinned.json") and "icon_theme=Titan-Dark" in leer(".config/lxqt/lxqt.conf")
    assert hay(".local/share/applications/titan-images.desktop") and not hay(".local/state/titan/traslado")
    cola = os.listdir(os.path.join(CASA, ".local/share/titan-mail/salida"))
    assert len(cola) == 1 and not os.listdir(os.path.join(CASA, ".local/share/oliba-mail/salida"))
    assert leer(".local/share/titan-mail/salida/" + cola[0]).startswith("X-Titan-Cuenta: ")
    # El aviso de correo puede saltar antes de que se cambie el paquete: no repite el traslado. Al actualizar otra vez, sí
    abrir = [sys.executable, "-c", "import oliba_idioma"]
    subprocess.run(abrir, env=ENT, check=True)
    assert leer(".config/wayfire.ini") == w and "titan-terminal" in leer(".config/qt-shell/pinned.json")
    poner(f"{RAIZ}/var/lib/oliba/traslado", "333\n")
    if os.geteuid():
        subprocess.run(abrir, env=ENT, check=True)
        assert "oliba-terminal" in leer(".config/qt-shell/pinned.json")
    time.sleep(0.02)
    poner(CASA + "/.config/Titan/Terminal.conf", "[General]\nfuente=9\n")
    traslado("hacer")
    assert "fuente=9" in leer(".config/Oliba/Terminal.conf") and "oliba-terminal" in leer(".config/qt-shell/pinned.json")


def probar_limpiar():
    traslado("limpiar", "no\n")
    assert hay(".config/Titan")
    traslado("limpiar", "borrar\n")
    assert not hay(".config/Titan") and not hay(".local/share/titan-mail") and hay(".config/Oliba/Terminal.conf")
    r = leer(".config/rclone/rclone.conf")
    assert "titan" not in r and "[otro]" in r and f"[oliba-{CORREO}]" in r and '{"a":"[b]"}' in r


def probar_nueva():
    """Una cuenta nueva no tiene nada que trasladar: solo queda la marca."""
    casa = tempfile.mkdtemp(prefix="oliba-casa-")
    subprocess.run([sys.executable, "-m", "oliba_traslado", "hacer"], env={**ENT, "HOME": casa}, check=True)
    assert [os.path.relpath(os.path.join(b, a), casa) for b, _, aa in os.walk(casa) for a in aa] == [".local/state/oliba/traslado"]


if __name__ == "__main__":
    sembrar()
    for p in (probar_ida, probar_repetir, probar_vuelta, probar_limpiar, probar_nueva):
        p()
        print("bien:", p.__name__)
