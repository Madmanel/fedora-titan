#!/usr/bin/python3
"""Construye el árbol de instalación de Oliba en usr/, listo para el ISO y el RPM."""
import json
import os
import re
import shutil
import stat
import subprocess
import sys

# Todo sale del repositorio (desktop/, lxstore/): nada del home de quien compila.
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, "desktop")
BUILD = os.environ.get("OLIBA_BUILD_DIR") or os.path.join(os.path.dirname(REPO), "fedora-titan-build")
P = os.path.join(BUILD, "payload")
SKEL_SRC = os.path.join(SRC, "skel")
ICONS = os.path.join(SRC, "icons")
APPS = os.path.join(SRC, "desktop-entries")
# Plugins de Wayfire ya compilados: OLIBA_WAYFIRE_LIBS, BUILD/wayfire o los instalados
WAYFIRE_LIBS = [x for x in (os.environ.get("OLIBA_WAYFIRE_LIBS"), os.path.join(BUILD, "wayfire"),
                            "/usr/lib64/oliba/wayfire") if x]
PY_SITE = "/usr/lib/python3.15/site-packages"
# Fedora: /usr/lib64/nautilus/extensions-4; Debian: /usr/lib/x86_64-linux-gnu/nautilus/extensions-4
# Si la extensión ya está compilada en otro sitio (un contenedor), $OLIBA_NAUTILUS_HECHA dice en qué carpeta.
NAUTILUS_HECHA = os.environ.get("OLIBA_NAUTILUS_HECHA")
NAUTILUS_EXTENSIONES = "/usr/lib64/nautilus/extensions-4" if NAUTILUS_HECHA else subprocess.run(
    ["pkg-config", "--variable=extensiondir", "libnautilus-extension-4"],
    capture_output=True, text=True, check=True).stdout.strip()
WAYFIRE_PLUGINS = "/usr/lib64/oliba/wayfire"
WAYFIRE_META = "/usr/share/oliba/wayfire/metadata"


def d(rel):
    return os.path.join(P, rel.lstrip("/"))


def ensure_dir(path):
    os.makedirs(path, exist_ok=True)


def write(rel, text, mode=0o644):
    path = d(rel)
    ensure_dir(os.path.dirname(path))
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.chmod(path, mode)
    return path


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def copy_file(src, rel, mode=None):
    dst = d(rel)
    ensure_dir(os.path.dirname(dst))
    shutil.copy2(src, dst)
    if mode is not None:
        os.chmod(dst, mode)
    return dst


def copy_tree(src, rel, ignore=None):
    dst = d(rel)
    ensure_dir(os.path.dirname(dst))
    shutil.copytree(src, dst, ignore=ignore, dirs_exist_ok=True)
    return dst


def replace(path, pairs):
    s = read(path)
    for old, new in pairs:
        if old not in s:
            raise SystemExit(f"NO ENCONTRADO en {path}: {old[:80]!r}")
        s = s.replace(old, new)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(s)


def replace_required(path, old, new):
    replace(path, [(old, new)])


# ---------------------------------------------------------------------------
if os.path.isdir(P):
    shutil.rmtree(P)
ensure_dir(P)

# 1. Aplicaciones Python y Qt -> /usr/bin
for name in ("oliba-archive", "oliba-calculator", "oliba-control",
             "oliba-monitor", "oliba-movil", "oliba-movil-llamada", "oliba-notes", "oliba-partitions", "oliba-pdf",
             "oliba-screenshot", "oliba-images", "oliba-remote", "oliba-terminal", "oliba-volume", "oliba-bluetooth", "oliba-videos",
             "oliba-mail", "oliba-mail-check", "oliba-app-remove", "oliba-polkit-agent", "oliba-gtk-theme", "qt-firewall", "qt-net-tray", "qt-webapp"):
    copy_file(os.path.join(SRC, "bin", name), f"usr/bin/{name}", 0o755)
# Explorador de archivos: Nautilus, el de la distribución. Nuestra app Archivos (desktop/bin/oliba-files) sigue en
# el repositorio, pero no se instala; «oliba-files» es ahora la orden que abre Nautilus.
copy_file(os.path.join(SRC, "bin", "oliba-nautilus"), "usr/bin/oliba-files", 0o755)
if NAUTILUS_HECHA:
    copy_file(os.path.join(NAUTILUS_HECHA, "liboliba-nautilus.so"),
              os.path.join(NAUTILUS_EXTENSIONES, "liboliba-nautilus.so").lstrip("/"), 0o755)
else:
    subprocess.run(["bash", os.path.join(SRC, "src/nautilus/compilar.sh"), d(NAUTILUS_EXTENSIONES)], check=True)
# El indexador que trae Nautilus leería todos los archivos y se quedaría en memoria: sin él busca igual por nombre
os.makedirs(d("etc/systemd/user"), exist_ok=True)
for _u in ("localsearch-3", "localsearch-control-3", "localsearch-writeback-3"):
    if not os.path.islink(d(f"etc/systemd/user/{_u}.service")):
        os.symlink("/dev/null", d(f"etc/systemd/user/{_u}.service"))
copy_file(os.path.join(SRC, "bin", "oliba_common.py"), f"{PY_SITE}/oliba_common.py", 0o644)
copy_file(os.path.join(SRC, "bin", "oliba_idioma.py"), f"{PY_SITE}/oliba_idioma.py", 0o644)
# Equipos que vienen de las versiones con los nombres antiguos: ajustes del usuario, del sistema y la vuelta atrás
copy_file(os.path.join(SRC, "bin", "oliba_traslado.py"), f"{PY_SITE}/oliba_traslado.py", 0o644)
copy_file(os.path.join(SRC, "bin", "oliba-traslado-sistema"), "usr/libexec/oliba-traslado-sistema", 0o755)
copy_file(os.path.join(SRC, "bin", "volver-atras.sh"), "usr/share/oliba/volver-atras.sh", 0o755)
copy_file(os.path.join(SRC, "bin", "oliba_mpv.py"), f"{PY_SITE}/oliba_mpv.py", 0o644)
copy_file(os.path.join(SRC, "bin", "oliba_pantalla.py"), f"{PY_SITE}/oliba_pantalla.py", 0o644)
copy_file(os.path.join(SRC, "bin", "oliba_cuentas.py"), f"{PY_SITE}/oliba_cuentas.py", 0o644)
copy_file(os.path.join(SRC, "bin", "oliba_movil.py"), f"{PY_SITE}/oliba_movil.py", 0o644)
# El secreto de cliente de Google (el de GNOME Online Accounts) no está en el repo: se lee de
# fedora-titan-build/secretos/google_client_secret o de $OLIBA_GOOGLE_CLIENT_SECRET.
_sec = os.environ.get("OLIBA_GOOGLE_CLIENT_SECRET", "")
_fsec = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "fedora-titan-build",
                     "secretos", "google_client_secret")
if not _sec and os.path.exists(_fsec):
    _sec = open(_fsec, encoding="utf-8").read().strip()
_dst = d(f"{PY_SITE}/oliba_cuentas.py")
_txt = open(_dst, encoding="utf-8").read()
if _sec:
    open(_dst, "w", encoding="utf-8").write(_txt.replace("@GOOGLE_CLIENT_SECRET@", _sec))
else:
    print("AVISO: sin secreto de cliente de Google: las cuentas de Google no funcionarán")
copy_file(os.path.join(SRC, "bin", "oliba_cuentas_ui.py"), f"{PY_SITE}/oliba_cuentas_ui.py", 0o644)
copy_file(os.path.join(SRC, "bin", "oliba_corrector.py"), f"{PY_SITE}/oliba_corrector.py", 0o644)
copy_file(os.path.join(SRC, "bin", "oliba_mail_html.py"), f"{PY_SITE}/oliba_mail_html.py", 0o644)
copy_file(os.path.join(SRC, "bin", "oliba_mail_ajustes.py"), f"{PY_SITE}/oliba_mail_ajustes.py", 0o644)
copy_file(os.path.join(SRC, "bin", "oliba_mail_motor.py"), f"{PY_SITE}/oliba_mail_motor.py", 0o644)
copy_file(os.path.join(SRC, "bin", "oliba_drive.py"), f"{PY_SITE}/oliba_drive.py", 0o644)
# Particiones: motor compartido y ayudante con permisos (solo se abre a través de pkexec)
copy_file(os.path.join(SRC, "bin", "oliba_particiones.py"), f"{PY_SITE}/oliba_particiones.py", 0o644)
copy_file(os.path.join(SRC, "bin", "oliba_salud.py"), f"{PY_SITE}/oliba_salud.py", 0o644)
copy_file(os.path.join(SRC, "bin", "oliba-partitions-helper"), "usr/libexec/oliba-partitions-helper", 0o755)
copy_file(os.path.join(SRC, "polkit", "org.oliba.partitions.policy"),
          "usr/share/polkit-1/actions/org.oliba.partitions.policy", 0o644)
# Datos del widget, en C: siempre están en marcha y en Python gastaban unos 8 MB más
ensure_dir(d("usr/libexec"))
subprocess.run([os.environ.get("CC", "gcc"), "-O2", "-Wall", "-Wextra", "-D_FORTIFY_SOURCE=3",
                "-fstack-protector-strong", "-fPIE", "-pie", "-Wl,-z,relro,-z,now", "-s",
                "-o", d("usr/libexec/oliba-stats"), os.path.join(SRC, "src/oliba-stats.c")], check=True)
# Motores de Escritorio remoto (RDP y VNC): solo están en marcha mientras hay una sesión abierta.
# Para compilarlos: dnf install gcc freerdp-devel libwinpr-devel libvncserver-devel
# Si ya están compilados en otro sitio (un contenedor), $OLIBA_MOTORES_HECHOS dice en qué carpeta.
_hechos = os.environ.get("OLIBA_MOTORES_HECHOS")
if _hechos:
    for _m in ("oliba-remote-vnc", "oliba-remote-rdp"):
        copy_file(os.path.join(_hechos, _m), f"usr/libexec/{_m}", 0o755)
else:
    subprocess.run(["bash", os.path.join(SRC, "src/remoto/compilar.sh"), d("usr/libexec")], check=True)
# USB de arranque
copy_file(os.path.join(SRC, "bin", "oliba-usb"), "usr/bin/oliba-usb", 0o755)
copy_file(os.path.join(SRC, "bin", "oliba_usb.py"), f"{PY_SITE}/oliba_usb.py", 0o644)
# Primeros pasos: ventana, ayudante con permisos (solo se abre a través de pkexec) y su permiso
copy_file(os.path.join(SRC, "bin", "oliba-welcome"), "usr/bin/oliba-welcome", 0o755)
copy_file(os.path.join(SRC, "bin", "oliba-welcome-helper"), "usr/libexec/oliba-welcome-helper", 0o755)
copy_file(os.path.join(SRC, "polkit", "org.oliba.welcome.policy"),
          "usr/share/polkit-1/actions/org.oliba.welcome.policy", 0o644)
# Lo común a los ayudantes que instalan paquetes
copy_file(os.path.join(SRC, "bin", "oliba_paquetes.py"), f"{PY_SITE}/oliba_paquetes.py", 0o644)
# Página «Hardware» del Centro de control: drivers y firmware
for _m in ("oliba_hardware.py", "oliba_hardware_ui.py"):
    copy_file(os.path.join(SRC, "bin", _m), f"{PY_SITE}/{_m}", 0o644)
copy_file(os.path.join(SRC, "bin", "oliba-hardware-helper"), "usr/libexec/oliba-hardware-helper", 0o755)
copy_file(os.path.join(SRC, "polkit", "org.oliba.hardware.policy"),
          "usr/share/polkit-1/actions/org.oliba.hardware.policy", 0o644)
# fwupd solo se despierta al buscar en esa página, no cada día por su cuenta
write("usr/lib/systemd/system-preset/80-oliba-hardware.preset", "disable fwupd-refresh.timer\n")
# fwupd trae passim, un servidor que reparte sus descargas por la red local: aquí solo gastaría RAM
os.makedirs(d("etc/systemd/system"), exist_ok=True)
if not os.path.islink(d("etc/systemd/system/passim.service")):
    os.symlink("/dev/null", d("etc/systemd/system/passim.service"))
# Instalador: el icono no va al menú, porque solo sirve en la sesión en vivo (lo pone oliba-wayfire-session)
copy_file(os.path.join(SRC, "bin", "oliba-instalador"), "usr/bin/oliba-instalador", 0o755)
copy_file(os.path.join(SRC, "bin", "oliba_instalador.py"), f"{PY_SITE}/oliba_instalador.py", 0o644)
copy_file(os.path.join(SRC, "bin", "oliba-instalador-helper"), "usr/libexec/oliba-instalador-helper", 0o755)
copy_file(os.path.join(SRC, "polkit", "org.oliba.instalador.policy"),
          "usr/share/polkit-1/actions/org.oliba.instalador.policy", 0o644)
copy_file(os.path.join(SRC, "polkit", "org.oliba.instalador.rules"),
          "usr/share/polkit-1/rules.d/org.oliba.instalador.rules", 0o644)
copy_file(os.path.join(SRC, "desktop-entries", "oliba-instalador.desktop"),
          "usr/share/oliba/instalador/oliba-instalador.desktop", 0o644)
# Cortafuegos: mirar no pide contraseña, cambiar sí
copy_file(os.path.join(SRC, "polkit", "org.oliba.cortafuegos.rules"),
          "usr/share/polkit-1/rules.d/org.oliba.cortafuegos.rules", 0o644)
print("apps copiadas")

# 2. Parches de oliba-control
tc = d("usr/bin/oliba-control")
replace(tc, [
    ('WALLPAPER_DEFAULT = os.path.join(HOME, ".local/share/backgrounds/oliba-valle-claro.jpg")',
     'WALLPAPER_DEFAULT = "/usr/share/backgrounds/oliba/oliba-valle-claro.jpg"'),
    # (las rutas de las apps ya vienen corregidas en el código: se lanzan por su nombre)
])

# 3. Scripts de sesión / utilidades
copy_file(os.path.join(SRC, "session/oliba-logout"), "usr/bin/oliba-logout", 0o755)

# carrusel de fondos: ~/Imágenes y, si está vacía, los del sistema
copy_file(os.path.join(REPO, "desktop/session/oliba-nasa-carousel"), "usr/bin/oliba-nasa-carousel", 0o755)

# lanzador de la Tienda
write("usr/bin/lxstore", """#!/bin/sh
# Lanzador de la Tienda (lxstore)
export PYTHONPATH="/usr/share/lxstore${PYTHONPATH:+:$PYTHONPATH}"
exec /usr/bin/python3 -s -m lxstore "$@"
""", 0o755)
copy_tree(os.path.join(REPO, "lxstore/lxstore"), "usr/share/lxstore/lxstore",
          ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
print("scripts copiados")

# Tema de iconos «Oliba» (carpetas a juego con los iconos de Oliba; hereda de Papirus)
import subprocess as _sp
_sp.run([sys.executable, os.path.join(REPO, "desktop/icons/tema-oliba/generar.py")], check=True,
        stdout=_sp.DEVNULL)
for _t in ("Oliba", "Oliba-Dark"):
    copy_tree(os.path.join(REPO, "desktop/icons/tema-oliba", _t), "usr/share/icons/" + _t)

# 4. Shell QML y configuración de labwc
SHELL_REL = "usr/lib/oliba/labwc/shell"
copy_tree(os.path.join(SRC, "shell"), SHELL_REL, ignore=shutil.ignore_patterns("*.log", "__pycache__"))
copy_tree(os.path.join(SRC, "labwc/config"), "usr/lib/oliba/labwc/config",
          ignore=shutil.ignore_patterns("*.log"))
copy_file(os.path.join(SRC, "labwc/modo.py"), "usr/lib/oliba/labwc/modo.py", 0o755)

# Parches QML (rutas de usuario -> comandos del sistema)
replace(d(f"{SHELL_REL}/Apps.qml"), [
    ('Quickshell.execDetached([Quickshell.env("HOME") + "/.local/share/qt-desktop/bin/oliba-terminal", "-e"].concat(app.command))',
     'Quickshell.execDetached(["oliba-terminal", "-e"].concat(app.command))'),
])
replace(d(f"{SHELL_REL}/Launcher.qml"), [
    ('Quickshell.execDetached([Quickshell.env("HOME") + "/.local/share/qt-desktop/bin/oliba-app-remove", appId])',
     'Quickshell.execDetached(["oliba-app-remove", appId])'),
])
replace(d(f"{SHELL_REL}/QuickSettings.qml"), [
    ('root.run([Quickshell.env("HOME") + "/.local/share/qt-desktop/bin/oliba-volume"])',
     'root.run(["oliba-volume"])'),
    ('root.run([Quickshell.env("HOME") + "/.local/share/qt-desktop/bin/oliba-control"])',
     'root.run(["oliba-control"])'),
])
replace(d(f"{SHELL_REL}/Theme.qml"), [
    ('pick("wallpaper", Quickshell.env("HOME") + "/.local/share/backgrounds/oliba-valle-claro.jpg")',
     'pick("wallpaper", "/usr/share/backgrounds/oliba/oliba-valle-claro.jpg")'),
])

# labwc: rc.xml, menu.xml, autostart
for rel in ("usr/lib/oliba/labwc/config/rc.xml", "usr/lib/oliba/labwc/config/menu.xml"):
    p = d(rel)
    s = read(p)
    s = s.replace("/home/manel/.local/share/qt-desktop/bin/", "/usr/bin/")
    s = s.replace("command=\"qt-shell-labwc", "command=\"/usr/bin/qt-shell-labwc")
    s = s.replace("/home/manel/.local/bin/", "/usr/bin/")
    write(rel, s)
p = d("usr/lib/oliba/labwc/config/autostart")
s = read(p)
s = s.replace('"$HOME/.local/bin/oliba-nasa-carousel"', '/usr/bin/oliba-nasa-carousel')
s = s.replace('"$HOME/.local/share/qt-desktop/bin/oliba-polkit-agent"', '/usr/bin/oliba-polkit-agent')
s = s.replace("qt-shell-labwc panel &", "/usr/bin/qt-shell-labwc panel &")
s = s.replace("qt-shell-labwc bloquear", "/usr/bin/qt-shell-labwc bloquear")
s = s.replace('systemctl --user start labwc-session.target', 'systemctl --user start oliba-session.target')
write("usr/lib/oliba/labwc/config/autostart", s, 0o755)
print("shell y labwc copiados")

# 5. Plugins de Wayfire (redondeo + decoración parcheada)
def _wayfire_lib(name):
    for base in WAYFIRE_LIBS:
        f = os.path.join(base, name)
        if os.path.isfile(f):
            return f
    raise SystemExit(f"Falta {name}: compílalo (desktop/wayfire) o indica OLIBA_WAYFIRE_LIBS")


for _lib in ("libdecoration.so", "librounded-corners.so"):
    _f = _wayfire_lib(_lib)
    print(f"  {_lib} <- {_f}")
    copy_file(_f, f"{WAYFIRE_PLUGINS}/{_lib}", 0o755)
copy_file(os.path.join(SRC, "wayfire/rounded-corners/metadata/rounded-corners.xml"),
          f"{WAYFIRE_META}/rounded-corners.xml", 0o644)
for sub in ("decoration", "rounded-corners"):
    src = os.path.join(SRC, "wayfire", sub)
    if os.path.isdir(src):
        copy_tree(src, f"usr/src/oliba/wayfire/{sub}",
                  ignore=shutil.ignore_patterns("*.o", "*.so", "config.h", "__pycache__", "build"))
print("plugins wayfire copiados")

# 6. Iconos y entradas .desktop
for f in os.listdir(ICONS):
    if f.endswith(".svg") and (f.startswith("oliba-") or f.startswith("qt-") or f == "lxstore.svg"):
        copy_file(os.path.join(ICONS, f), f"usr/share/icons/hicolor/scalable/apps/{f}", 0o644)

EXECS = {
    "oliba-archive.desktop": "/usr/bin/oliba-archive %U",
    "oliba-bluetooth.desktop": "/usr/bin/oliba-bluetooth",
    "oliba-calculator.desktop": "/usr/bin/oliba-calculator",
    "oliba-control.desktop": "/usr/bin/oliba-control",
    "oliba-files.desktop": "/usr/bin/oliba-files %U",
    "oliba-images.desktop": "/usr/bin/oliba-images %U",
    "oliba-mail.desktop": "/usr/bin/oliba-mail %u",
    "oliba-monitor.desktop": "/usr/bin/oliba-monitor %U",
    "oliba-movil.desktop": "/usr/bin/oliba-movil %F",
    "oliba-notes.desktop": "/usr/bin/oliba-notes %F",
    "oliba-polkit-agent.desktop": "/usr/bin/oliba-polkit-agent",
    "oliba-partitions.desktop": "/usr/bin/oliba-partitions",
    "oliba-pdf.desktop": "/usr/bin/oliba-pdf %U",
    "oliba-remote.desktop": "/usr/bin/oliba-remote",
    "oliba-screenshot.desktop": "/usr/bin/oliba-screenshot %U",
    "oliba-store.desktop": "/usr/bin/lxstore",
    "oliba-terminal.desktop": "/usr/bin/oliba-terminal %U",
    "oliba-usb.desktop": "/usr/bin/oliba-usb %f",
    "oliba-videos.desktop": "/usr/bin/oliba-videos %U",
    "oliba-volume.desktop": "/usr/bin/oliba-volume %U",
    "oliba-welcome.desktop": "/usr/bin/oliba-welcome",
    "qt-firewall.desktop": "/usr/bin/qt-firewall",
    "qt-net.desktop": "/usr/bin/qt-net-tray --window",
}
for fn, execline in EXECS.items():
    src = os.path.join(APPS, fn)
    s = read(src)
    s = re.sub(r"^Exec=.*$", "Exec=" + execline, s, flags=re.M)
    write(f"usr/share/applications/{fn}", s)
# Aplicación predeterminada de cada tipo de archivo, solo en la sesión Oliba
copy_file(os.path.join(APPS, "oliba-mimeapps.list"), "usr/share/applications/oliba-mimeapps.list", 0o644)
print("iconos y .desktop copiados")

# 7. Tema SDDM de Oliba y configuración (mismo fondo que el escritorio)
SDDM = "usr/share/sddm/themes/oliba"
copy_tree(os.path.join(REPO, "desktop/labwc/sddm/oliba"), SDDM)
try:
    _th = json.loads(read(os.path.join(SKEL_SRC, "theme.json")))
except Exception:
    _th = {}


def _fondo_repo(ruta):
    """Devuelve el fichero del repo para un fondo del sistema, o None."""
    prefijo = "/usr/share/backgrounds/oliba/"
    if str(ruta).startswith(prefijo):
        cand = os.path.join(REPO, "desktop/backgrounds", ruta[len(prefijo):])
        if os.path.isfile(cand):
            return cand
    return None


_bg_claro = _fondo_repo(_th.get("wallpaper")) or os.path.join(REPO, "desktop/backgrounds/oliba-valle-claro.jpg")
_bg_oscuro = _fondo_repo(_th.get("wallpaper_dark")) or os.path.join(REPO, "desktop/backgrounds/oliba-valle-oscuro.jpg")
# Se llaman .png aunque sean JPEG: Qt mira el contenido
copy_file(_bg_claro, f"{SDDM}/fondo-claro.png", 0o644)
copy_file(_bg_oscuro, f"{SDDM}/fondo-oscuro.png", 0o644)
write("etc/sddm.conf.d/oliba.conf", "[Theme]\nCurrent=oliba\n\n[X11]\nDisplayCommand=/usr/libexec/oliba-fondo-entrada\n"
      "\n[Wayland]\nCompositorCommand=/usr/libexec/oliba-entrada\n")

# 8. Fondos de pantalla
# Los de serie son los oliba-*, por parejas de día y de noche. Los Cupertino siguen por si alguien los tiene puestos.
for _f in sorted(os.listdir(os.path.join(SRC, "backgrounds"))):
    if _f.endswith((".png", ".jpg")):
        copy_file(os.path.join(SRC, "backgrounds", _f), "usr/share/backgrounds/oliba/" + _f, 0o644)
print("tema sddm y fondos copiados")

# 9. Configuración por defecto para usuarios nuevos (skel de Oliba)
SKEL = "usr/share/oliba/skel"
for name in sorted(os.listdir(SKEL_SRC)):
    if name == "wayfire.ini":
        continue
    write(f"{SKEL}/{name}", read(os.path.join(SKEL_SRC, name)))
if not os.path.isfile(d(f"{SKEL}/pinned.json")):
    write(f"{SKEL}/pinned.json", json.dumps({"pinned": [
        "oliba-files", "oliba-terminal", "oliba-images", "oliba-notes",
        "oliba-calculator", "oliba-store", "oliba-control",
    ]}, indent=2) + "\n")
# Plantilla de wayfire.ini (copia de desktop/skel/wayfire.ini)
write("usr/share/oliba/wayfire.ini", read(os.path.join(SKEL_SRC, "wayfire.ini")))
print("skel y wayfire.ini copiados")

# 10. Sesión de escritorio
write("usr/share/wayland-sessions/oliba.desktop", """[Desktop Entry]
Name=Oliba
Comment=Escritorio de Oliba (Wayfire + Quickshell)
Exec=/usr/bin/oliba-session
Type=Application
DesktopNames=Oliba;
""")

# 11. Scripts de sesión adaptados
write("usr/bin/qt-shell-labwc", r'''#!/bin/sh
# Oliba: panel y lanzador QML (Quickshell) para Wayfire y labwc.
#   qt-shell-labwc              arranca la sesión labwc (respaldo interno)
#   qt-shell-labwc panel        panel; lo relanza si se cae
#   qt-shell-labwc msg ORDEN    lanzador | ajustes | sesion | calendario | brillo N
#   qt-shell-labwc captura [zona]
#   qt-shell-labwc bloquear
#   qt-shell-labwc emergencia   menú de Ctrl+Alt+Supr
#   qt-shell-labwc modo claro|oscuro|alternar|actual
BASE="/usr/lib/oliba/labwc"
SHELL_DIR="$BASE/shell"
STATE="${XDG_STATE_HOME:-$HOME/.local/state}/oliba"
mkdir -p "$STATE" 2>/dev/null || STATE="$HOME/.cache/oliba"
mkdir -p "$STATE" 2>/dev/null || true

case "$1" in
panel)
    cd "$HOME"
    n=0
    while [ "$n" -lt 5 ]; do
        t=$(date +%s)
        quickshell -p "$SHELL_DIR" && exit 0
        sleep 0.5
        [ $(( $(date +%s) - t )) -gt 60 ] && n=0
        n=$((n + 1)); sleep 1
    done
    exit 1 ;;
msg)
    shift
    # Recién cambiado el nombre, y hasta reiniciar, el panel que está en marcha es el antiguo: se le habla por su número
    if [ -L /usr/lib/titan ] && p=$(pgrep -u "$(id -u)" -xf "quickshell -p /usr/lib/titan/labwc/shell"); then
        exec quickshell ipc --pid "$p" call shell "$@"
    fi
    exec quickshell -p "$SHELL_DIR" ipc call shell "$@" ;;
modo)
    exec /usr/bin/python3 -s "$BASE/modo.py" "$2" ;;
bloquear)
    f="${XDG_RUNTIME_DIR:?}/oliba-bloqueada"
    exec 9>"$f.lock"
    flock -n 9 || exit 0
    rm -f "$f"
    setsid "$0" _bloqueo </dev/null >>"$STATE/bloqueo.log" 2>&1 &
    exec 9>&-
    i=0
    while [ ! -e "$f" ] && [ "$i" -lt 50 ]; do sleep 0.1; i=$((i + 1)); done
    exit 0 ;;
_bloqueo)
    n=0
    while [ "$n" -lt 5 ]; do
        quickshell --no-color -p "$SHELL_DIR/bloqueo.qml" && { rm -f "$XDG_RUNTIME_DIR/oliba-bloqueada"; exit 0; }
        n=$((n + 1)); sleep 0.5
    done
    exec swaylock -c 5b6b8c --indicator-idle-visible ;;
emergencia)
    # Menú de Ctrl+Alt+Supr. Lo lanza Wayfire directamente, no el shell: se abre aunque este
    # se haya colgado, y no queda nada en memoria al cerrarlo. Otra pulsación lo cierra.
    d="${XDG_RUNTIME_DIR:?}"
    exec 8>"$d/oliba-bloqueada.lock"
    flock -n 8 || exit 0          # pantalla bloqueada
    exec 8>&-
    exec 9>"$d/oliba-emergencia.lock"
    if ! flock -n 9; then
        kill "$(cat "$d/oliba-emergencia.pid" 2>/dev/null)" 2>/dev/null
        exit 0
    fi
    quickshell --no-color -p "$SHELL_DIR/emergencia.qml" 9>&- >/dev/null 2>&1 &
    pid=$!
    echo "$pid" >"$d/oliba-emergencia.pid"
    wait "$pid"; r=$?
    rm -f "$d/oliba-emergencia.pid"
    exec 9>&-
    # 143: cerrado con otra pulsación. Con cualquier otro fallo, directo al monitor
    [ "$r" -eq 0 ] || [ "$r" -eq 143 ] || exec oliba-monitor --aplicaciones
    exit 0 ;;
captura)
    d="$(xdg-user-dir PICTURES 2>/dev/null || echo "$HOME")"
    f="$d/Captura $(date '+%F %H-%M-%S').png"
    if [ "$2" = zona ]; then g="$(slurp)" || exit 0; grim -g "$g" "$f"; else grim "$f"; fi &&
        notify-send -i camera-photo "$(case "$LANG" in ca*) echo "Captura desada" ;; en*) echo "Screenshot saved" ;; *) echo "Captura guardada" ;; esac)" "$f"
    exit ;;
esac

# --- Sesión labwc de respaldo (sin argumentos) ---
# El idioma que esté puesto ahora en el Centro de control, sin esperar a reiniciar el equipo
if [ -r /etc/locale.conf ]; then unset LC_ALL; set -a; . /etc/locale.conf; set +a; fi
/usr/bin/oliba-setup-user >/dev/null 2>&1 || true
LOG="$STATE/session.log"
[ -f "$LOG" ] && mv -f "$LOG" "$LOG.1"
export PATH="/usr/bin:/usr/local/bin:$PATH"
unset WAYLAND_DISPLAY DISPLAY
export XDG_SESSION_TYPE=wayland
export XDG_CURRENT_DESKTOP="labwc:wlroots"
export QT_QPA_PLATFORM="wayland;xcb" QT_QPA_PLATFORMTHEME=lxqt
export ELECTRON_OZONE_PLATFORM_HINT=x11 MOZ_ENABLE_WAYLAND=1
export XCURSOR_THEME="${XCURSOR_THEME:-Adwaita}" XCURSOR_SIZE="${XCURSOR_SIZE:-24}"

LAYOUT="$(localectl status 2>/dev/null | sed -n 's/^ *X11 Layout: *//p')"
VARIANT="$(localectl status 2>/dev/null | sed -n 's/^ *X11 Variant: *//p')"
export XKB_DEFAULT_LAYOUT="${LAYOUT:-es}"
[ -n "$VARIANT" ] && export XKB_DEFAULT_VARIANT="$VARIANT"

for c in /sys/class/drm/card[0-9]; do
    [ "$(cat "$c/device/boot_vga" 2>/dev/null)" = 1 ] || continue
    ls -d "$c/$(basename "$c")"-* >/dev/null 2>&1 && export WLR_DRM_DEVICES="/dev/dri/$(basename "$c")"
    break
done
# modo.py cambia los colores de las barras: se trabaja sobre una copia, no sobre /usr
CONF="${XDG_RUNTIME_DIR:?}/oliba-labwc"
rm -rf "$CONF"; cp -r "$BASE/config" "$CONF"
trap 'rm -rf "$CONF"' EXIT
/usr/bin/python3 -s "$BASE/modo.py" actual >/dev/null 2>&1 || true
labwc -C "$CONF" >"$LOG" 2>&1
''', 0o755)

write("usr/bin/oliba-wayfire-session", r'''#!/bin/sh
# Arranque de la sesión Oliba sobre Wayfire (lo lanza el autostart de Wayfire)
export PATH="/usr/bin:/usr/local/bin:$PATH"
# "Oliba" a secas: con "Wayfire" el portal de ajustes también carga wayfire-portals.conf
# (wlr;*) y arranca xdg-desktop-portal-gnome, que aquí solo gasta RAM.
export XDG_CURRENT_DESKTOP="Oliba"
export XDG_SESSION_TYPE="wayland"
export QT_QPA_PLATFORM="wayland;xcb"
export QT_QPA_PLATFORMTHEME="lxqt"
export ELECTRON_OZONE_PLATFORM_HINT="x11"
export MOZ_ENABLE_WAYLAND=1
export GSK_RENDERER=gl    # GTK 4 con OpenGL: con Vulkan, unos 20 MB más por aplicación
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
export XCURSOR_THEME="${XCURSOR_THEME:-Adwaita}"
export XCURSOR_SIZE="${XCURSOR_SIZE:-24}"
export WAYFIRE_PLUGIN_PATH="/usr/lib64/oliba/wayfire${WAYFIRE_PLUGIN_PATH:+:$WAYFIRE_PLUGIN_PATH}"
export WAYFIRE_PLUGIN_XML_PATH="/usr/share/oliba/wayfire/metadata${WAYFIRE_PLUGIN_XML_PATH:+:$WAYFIRE_PLUGIN_XML_PATH}"

dbus-update-activation-environment --systemd WAYLAND_DISPLAY DISPLAY XDG_CURRENT_DESKTOP XDG_SESSION_TYPE QT_QPA_PLATFORMTHEME QT_QPA_PLATFORM XDG_RUNTIME_DIR LANG GSK_RENDERER >/dev/null 2>&1
# graphical-session.target no admite arranque manual (RefuseManualStart): se activa
# a través de oliba-session.target (BindsTo=). Sin esto los portales no arrancan.
# El gestor de servicios de usuario sobrevive al cierre de sesión: si quedó una sesión
# gráfica anterior, se para primero para que los portales no sigan con su entorno viejo.
systemctl --user stop graphical-session.target >/dev/null 2>&1 || true
systemctl --user start oliba-session.target >/dev/null 2>&1 || true
# Los portales no se arrancan aquí: D-Bus los pone en marcha cuando una app los pide (~26 MB).

# Oliba solo tiene modo claro u oscuro, con iconos y colores fijos: se vuelven a poner
# en cada inicio para que ningún ajuste antiguo o externo deje el escritorio a medias.
timeout 10 /usr/bin/qt-shell-labwc modo actual >/dev/null 2>&1 || true

# Sesión en vivo de la ISO: el instalador sale el primero en el menú y se abre solo
VIVO=
if grep -qw rd.live.image /proc/cmdline; then
    VIVO=1
    mkdir -p "$HOME/.local/share/applications"
    cp -f /usr/share/oliba/instalador/oliba-instalador.desktop "$HOME/.local/share/applications/"
    FIJAS="$HOME/.config/qt-shell/pinned.json"
    grep -q oliba-instalador "$FIJAS" || sed -i 's/"pinned": \[/&\n    "oliba-instalador",/' "$FIJAS"
fi

# Lo que se abre solo espera a que se vea el escritorio: así no sale antes una ventana sobre un fondo vacío
LISTO="$XDG_RUNTIME_DIR/oliba-escritorio"
rm -f "$LISTO"
al_verse() { i=0; while [ ! -e "$LISTO" ] && [ "$i" -lt 600 ]; do sleep 0.2; i=$((i + 1)); done; sleep "$1"; }

# Shell de Oliba (fondo, widget, lanzador, hot corner, notificaciones...)
/usr/bin/qt-shell-labwc panel >/dev/null 2>&1 &

# Bloqueo/suspensión y carrusel de fondos (el agente PolicyKit va dentro del shell: PolkitDialog.qml)
# Bloquea a los 10 min y apaga la pantalla poco después; también al suspender y con loginctl lock-session
LOCK='/usr/bin/qt-shell-labwc bloquear'
# En una máquina virtual la pantalla no se apaga: el visor (Cajas) se quedaría sin imagen
if systemd-detect-virt --vm --quiet 2>/dev/null; then set --
else set -- timeout 610 'wlopm --off "*"' resume 'wlopm --on "*"'; fi
swayidle -w timeout 600 "$LOCK" "$@" before-sleep "$LOCK" lock "$LOCK" >/dev/null 2>&1 &
/usr/bin/oliba-nasa-carousel --daemon >/dev/null 2>&1 &
# Primeros pasos (códecs y Chrome): solo hasta que se atiende la primera vez
[ -e "${XDG_STATE_HOME:-$HOME/.local/state}/oliba/primeros-pasos" ] ||
    (al_verse 1; exec /usr/bin/oliba-welcome --inicio >/dev/null 2>&1) &
# Aviso si algo del equipo no funciona por falta de driver: mira una vez y termina
(sleep 8; exec /usr/bin/python3 -I -m oliba_hardware >/dev/null 2>&1) &
[ -n "$VIVO" ] && (al_verse 1; exec /usr/bin/oliba-instalador >/dev/null 2>&1) &
exit 0
''', 0o755)

# Firefox con la barra de título de Oliba (no la suya con las pestañas dentro). Es un valor
# por defecto: quien quiera puede volver a cambiarlo en «Personalizar barra de herramientas».
write("usr/lib64/firefox/browser/defaults/preferences/oliba-desktop.js", """// Oliba: barra de título del escritorio, como el resto de ventanas
pref("browser.tabs.inTitlebar", 0);
""")

write("usr/share/xdg-desktop-portal/oliba-portals.conf", """# Oliba: portales gtk (archivos, ajustes, impresión, notificaciones) y wlr (capturas).
# xdg-desktop-portal-gnome necesita GNOME Shell/Mutter: aquí solo gastaría RAM.
[preferred]
default=gtk
org.freedesktop.impl.portal.Screenshot=wlr
org.freedesktop.impl.portal.ScreenCast=wlr
org.freedesktop.impl.portal.Secret=gnome-keyring
org.freedesktop.impl.portal.Background=none
org.freedesktop.impl.portal.Clipboard=none
org.freedesktop.impl.portal.GlobalShortcuts=none
org.freedesktop.impl.portal.InputCapture=none
org.freedesktop.impl.portal.Lockdown=none
org.freedesktop.impl.portal.RemoteDesktop=none
org.freedesktop.impl.portal.Usb=none
org.freedesktop.impl.portal.Wallpaper=none
""")

write("usr/lib/systemd/user/oliba-session.target", """[Unit]
Description=Sesión gráfica de Oliba (Wayfire)
Documentation=man:systemd.special(7)
BindsTo=graphical-session.target
Wants=graphical-session-pre.target
After=graphical-session-pre.target
""")

# Google Drive (Centro de control → Cuentas): una instancia por correo, montada con rclone
write("usr/lib/systemd/user/oliba-drive@.service", """[Unit]
Description=Google Drive de %I (Oliba)
Documentation=man:rclone(1)
PartOf=oliba-session.target
After=oliba-session.target

[Service]
Type=notify
ExecStartPre=/usr/bin/mkdir -p "%h/Google Drive/%I"
ExecStart=/usr/bin/rclone mount "oliba-%I:" "%h/Google Drive/%I" --vfs-cache-mode full --vfs-cache-max-size 1G --vfs-cache-max-age 24h --dir-cache-time 30m --poll-interval 1m --volname "Google Drive"
ExecStop=/usr/bin/fusermount3 -uz "%h/Google Drive/%I"
Restart=on-failure
RestartSec=20

[Install]
WantedBy=oliba-session.target
""")

# Correo: avisos, reglas y envíos programados. Es un temporizador y no un servicio residente:
# el programa mira y termina, así que entre una vez y otra no ocupa memoria.
write("usr/lib/systemd/user/oliba-mail-check.service", """[Unit]
Description=Mira si hay correo nuevo (Oliba)

[Service]
Type=oneshot
ExecStart=/usr/bin/oliba-mail-check
TimeoutStartSec=5min
Nice=10
""")
write("usr/lib/systemd/user/oliba-mail-check.timer", """[Unit]
Description=Mira el correo cada 5 minutos (Oliba)
PartOf=oliba-session.target

[Timer]
OnActiveSec=1min
OnUnitInactiveSec=5min

[Install]
WantedBy=oliba-session.target
""")
ensure_dir(d("usr/lib/systemd/user/oliba-session.target.wants"))
os.symlink("../oliba-mail-check.timer", d("usr/lib/systemd/user/oliba-session.target.wants/oliba-mail-check.timer"))

write("usr/bin/oliba-session", r'''#!/bin/sh
# Sesión Oliba: Wayfire + Quickshell
# El idioma que esté puesto ahora en el Centro de control, sin esperar a reiniciar el equipo
if [ -r /etc/locale.conf ]; then unset LC_ALL; set -a; . /etc/locale.conf; set +a; fi
export PATH="/usr/bin:/usr/local/bin:$PATH"
# "Oliba" a secas: con "Wayfire" el portal de ajustes también carga wayfire-portals.conf
# (wlr;*) y arranca xdg-desktop-portal-gnome, que aquí solo gasta RAM.
export XDG_CURRENT_DESKTOP="Oliba"
export XDG_SESSION_TYPE="wayland"
export QT_QPA_PLATFORM="wayland;xcb"
export QT_QPA_PLATFORMTHEME="lxqt"
export ELECTRON_OZONE_PLATFORM_HINT="x11"
export MOZ_ENABLE_WAYLAND=1
export GSK_RENDERER=gl    # GTK 4 con OpenGL: con Vulkan, unos 20 MB más por aplicación
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
export XCURSOR_THEME="${XCURSOR_THEME:-Adwaita}"
export XCURSOR_SIZE="${XCURSOR_SIZE:-24}"
export WAYFIRE_PLUGIN_PATH="/usr/lib64/oliba/wayfire${WAYFIRE_PLUGIN_PATH:+:$WAYFIRE_PLUGIN_PATH}"
export WAYFIRE_PLUGIN_XML_PATH="/usr/share/oliba/wayfire/metadata${WAYFIRE_PLUGIN_XML_PATH:+:$WAYFIRE_PLUGIN_XML_PATH}"

# Valores por defecto para el usuario (solo crea lo que falte)
# En una cuenta nueva aún no existe ~/.cache. Sin poder abrir el registro, el shell no ejecutaría la orden
REGISTRO="$HOME/.cache/oliba-entrada.log"
mkdir -p "$HOME/.cache" 2>/dev/null
true 2>/dev/null >"$REGISTRO" || REGISTRO=/dev/null
/usr/bin/oliba-setup-user >"$REGISTRO" 2>&1 || true

LAYOUT="$(localectl status 2>/dev/null | sed -n 's/^ *X11 Layout: *//p')"
VARIANT="$(localectl status 2>/dev/null | sed -n 's/^ *X11 Variant: *//p')"
export XKB_DEFAULT_LAYOUT="${LAYOUT:-es}"
[ -n "$VARIANT" ] && export XKB_DEFAULT_VARIANT="$VARIANT"

for c in /sys/class/drm/card[0-9]; do
    [ "$(cat "$c/device/boot_vga" 2>/dev/null)" = 1 ] || continue
    ls -d "$c/$(basename "$c")"-* >/dev/null 2>&1 && export WLR_DRM_DEVICES="/dev/dri/$(basename "$c")"
    break
done
# En una máquina virtual con 3D, el puntero por hardware sale del revés y desplazado
systemd-detect-virt --vm --quiet 2>/dev/null && export WLR_NO_HARDWARE_CURSORS="${WLR_NO_HARDWARE_CURSORS:-1}"
wayfire
# Al salir, cerrar la sesión gráfica (portales y demás servicios ligados a ella)
systemctl --user stop oliba-session.target graphical-session.target >/dev/null 2>&1 || true
''', 0o755)

write("usr/bin/oliba-setup-user", r'''#!/usr/bin/python3
"""Crea la configuración inicial de Oliba en el home del usuario (solo lo que falte)."""
import json
import os
import re

from oliba_idioma import carpeta

# Lo primero, traer los ajustes de una versión con los nombres antiguos
try:
    import oliba_traslado
    oliba_traslado.hacer()
except Exception as e:
    print("oliba-setup-user:", e)

HOME = os.path.expanduser("~")
SKEL = "/usr/share/oliba/skel"
CFG = os.path.join(HOME, ".config")
QT = os.path.join(CFG, "qt-shell")


def ensure(path):
    os.makedirs(path, exist_ok=True)


def write_if_missing(path, content):
    if not os.path.exists(path):
        ensure(os.path.dirname(path))
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(content)
        os.replace(tmp, path)


ensure(QT)
for name in ("theme.json", "menu.json", "pinned.json",
             "nasa-carousel.json", "launcher.json"):
    src = os.path.join(SKEL, name)
    if os.path.isfile(src):
        with open(src, encoding="utf-8") as fh:
            data = fh.read().replace("@HOME@", HOME)
        write_if_missing(os.path.join(QT, name), data)

# Carpetas personales con el nombre en el idioma del sistema al crear la cuenta; si después se cambia de idioma, se
# quedan como están
DIRS = {"DESKTOP": "Escritorio", "DOCUMENTS": "Documentos", "DOWNLOAD": "Descargas",
        "MUSIC": "Música", "PICTURES": "Imágenes", "VIDEOS": "Vídeos",
        "TEMPLATES": "Plantillas", "PUBLICSHARE": "Público"}
for k, v in DIRS.items():
    ensure(carpeta(k, v))
IMAGENES = carpeta("PICTURES", DIRS["PICTURES"])
ud = os.path.join(CFG, "user-dirs.dirs")
if not os.path.exists(ud):
    ensure(CFG)
    lines = [f'XDG_{k}_DIR="$HOME/{v}"' for k, v in DIRS.items()]
    with open(ud, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")

# Los fondos de la NASA ya no vienen con el sistema: se quitan los enlaces antiguos a esa colección y la
# carpeta «fondos» de versiones anteriores si queda vacía. Nunca se borran archivos del usuario.
_nasa_sys = "/usr/share/oliba/backgrounds/nasa"
for _sub in ("fondos", "Fondos"):
    _link = os.path.join(IMAGENES, _sub, "nasa")
    if os.path.islink(_link) and os.path.realpath(_link) == os.path.realpath(_nasa_sys):
        try:
            os.unlink(_link)
        except OSError:
            pass
try:
    os.rmdir(os.path.join(IMAGENES, "fondos"))   # solo si está vacía
except OSError:
    pass

# Configuración de Qt/LXQt y Wayfire por defecto
lxqt = os.path.join(CFG, "lxqt", "lxqt.conf")
if not os.path.exists(lxqt) and os.path.isfile(os.path.join(SKEL, "lxqt.conf")):
    ensure(os.path.dirname(lxqt))
    with open(os.path.join(SKEL, "lxqt.conf"), encoding="utf-8") as fh:
        content = fh.read()
    with open(lxqt, "w", encoding="utf-8") as fh:
        fh.write(content)

wf = os.path.join(CFG, "wayfire.ini")
if not os.path.exists(wf) and os.path.isfile("/usr/share/oliba/wayfire.ini"):
    ensure(CFG)
    with open("/usr/share/oliba/wayfire.ini", encoding="utf-8") as fh:
        content = fh.read()
    # El teclado que se eligió al instalar
    try:
        with open("/etc/vconsole.conf", encoding="utf-8") as fh:
            m = re.search(r"^XKBLAYOUT=[\"']?([a-z]+)", fh.read(), re.M)
        if m:
            content = re.sub(r"(?m)^xkb_layout *=.*$", "xkb_layout = " + m.group(1), content, count=1)
    except OSError:
        pass
    with open(wf, "w", encoding="utf-8") as fh:
        fh.write(content)
elif os.path.exists(wf):
    # Atajos añadidos en versiones posteriores: se ponen en la configuración que ya existe,
    # sin tocar lo demás y solo si ni la orden ni la combinación están ya en uso.
    with open(wf, encoding="utf-8") as fh:
        content = fh.read()
    nuevo = content
    if not re.search(r"(?m)^background_color *=", content):    # el de la animación de arranque
        nuevo = nuevo.replace("[core]\n", "[core]\nbackground_color = 0.059 0.059 0.075 1.0\n", 1)
    if "command_emergencia" not in content and "[command]\n" in content \
            and not re.search(r"<ctrl> *<alt> *KEY_DELETE|<alt> *<ctrl> *KEY_DELETE", content):
        nuevo = nuevo.replace("[command]\n", "[command]\n"
                              "binding_emergencia = <ctrl> <alt> KEY_DELETE\n"
                              "command_emergencia = /usr/bin/qt-shell-labwc emergencia\n"
                              "always_binding_emergencia = disabled\n"
                              "release_binding_emergencia = disabled\n"
                              "repeatable_binding_emergencia = disabled\n", 1)
        if "[shortcuts-inhibit]" not in content:
            nuevo = nuevo.rstrip("\n") + ("\n\n[shortcuts-inhibit]\n"
                                          "break_grab = <ctrl> <alt> KEY_DELETE\n")
    if "org.gnome.Nautilus" not in content:    # la barra del escritorio; el valor de serie era «none», escrito o no
        sin = re.sub(r"(?m)^forced_views *= *none *\n", "", nuevo)
        if not re.search(r"(?m)^forced_views *=", sin):
            nuevo = sin.replace("[decoration]\n", '[decoration]\nforced_views = app_id is "org.gnome.Nautilus"\n', 1)
    if nuevo != content:
        wf = os.path.realpath(wf)       # puede ser un enlace
        tmp = wf + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(nuevo)
        os.replace(tmp, wf)

# Si el fondo elegido ya no existe (los de la NASA se quitaron), usar el de serie, con su pareja de noche
theme_path = os.path.join(QT, "theme.json")
try:
    with open(theme_path, encoding="utf-8") as fh:
        data = json.load(fh)
    wp, noche = data.get("wallpaper", ""), data.get("wallpaper_dark", "")
    if (wp and not os.path.exists(wp)) or (noche and not os.path.exists(noche)):
        data["wallpaper"] = "/usr/share/backgrounds/oliba/oliba-valle-claro.jpg"
        data["wallpaper_dark"] = "/usr/share/backgrounds/oliba/oliba-valle-oscuro.jpg"
        tmp = theme_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        os.replace(tmp, theme_path)
except Exception:
    pass
''', 0o755)

# 12. Ajustes del núcleo
# Swappiness baja por decisión de diseño: las aplicaciones se quedan en la RAM y abren antes.
# Prefijo 40: systemd ordena por nombre de archivo sin mirar la carpeta, así que cualquier
# archivo posterior de /etc/sysctl.d (p. ej. 99-swappiness.conf) manda sobre este.
write("usr/lib/sysctl.d/40-oliba.conf", """# Oliba: valores del núcleo por defecto.
# Para cambiarlos, no edites este archivo: crea /etc/sysctl.d/99-local.conf
vm.swappiness = 10
""")

# Con páginas enormes, el núcleo aparta ~67 MB (min_free_kbytes) y deja de contar como libres unos
# 200 MB. Hasta 8 GB de RAM se baja a 16 MB, el doble de su valor sin páginas enormes en 4 GB. En
# equipos mayores no se toca: no compensa y ahí esa reserva es proporcionada.
# Va antes de systemd-sysctl para que mande cualquier valor puesto en /etc/sysctl.d.
write("usr/lib/systemd/system/oliba-reserva.service", """[Unit]
Description=Oliba: reserva de memoria del núcleo en equipos de hasta 8 GB
ConditionMemory=<=8G
DefaultDependencies=no
Before=systemd-sysctl.service sysinit.target shutdown.target
Conflicts=shutdown.target

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/sbin/sysctl -q vm.min_free_kbytes=16384
""")
ensure_dir(d("usr/lib/systemd/system/sysinit.target.wants"))
os.symlink("../oliba-reserva.service", d("usr/lib/systemd/system/sysinit.target.wants/oliba-reserva.service"))

# Arranque sin saltos: la animación se queda en pantalla hasta que dibuja la pantalla de entrada o el escritorio
ARRANQUE = os.path.join(REPO, "desktop/arranque")
copy_file(os.path.join(ARRANQUE, "oliba-animacion"), "usr/libexec/oliba-animacion", 0o755)
copy_file(os.path.join(ARRANQUE, "oliba-fondo-entrada"), "usr/libexec/oliba-fondo-entrada", 0o755)
copy_file(os.path.join(ARRANQUE, "oliba-entrada"), "usr/libexec/oliba-entrada", 0o755)
copy_file(os.path.join(ARRANQUE, "weston-entrada.ini"), "usr/lib/oliba/weston-entrada.ini", 0o644)
copy_file(os.path.join(ARRANQUE, "grub-menu.sh"), "usr/lib/oliba/grub-menu.sh", 0o644)
copy_file(os.path.join(ARRANQUE, "oliba-animacion.service"), "usr/lib/systemd/system/oliba-animacion.service", 0o644)
copy_file(os.path.join(ARRANQUE, "plymouth-quit.conf"), "usr/lib/systemd/system/plymouth-quit.service.d/10-oliba.conf", 0o644)
copy_file(os.path.join(ARRANQUE, "display-manager.conf"), "usr/lib/systemd/system/sddm.service.d/10-oliba.conf", 0o644)
# Al apagar o reiniciar, sin el aviso de texto («Broadcast message…»), que se veía un momento al cerrarse el escritorio
write("usr/lib/systemd/logind.conf.d/10-oliba.conf", "[Login]\nWallMessages=no\n")
# El arranque lleva el cursor de texto apagado (vt.global_cursor_default=0): se enciende en las consolas de texto
write("usr/lib/issue.d/90-oliba-cursor.issue", "\033[?25h")

print("scripts de sesión escritos")

# Los textos en catalán e inglés: el último paso, con todo el árbol ya puesto
subprocess.run([sys.executable, os.path.join(REPO, "packaging/idiomas/idiomas.py"), "aplicar", P], check=True)
print("PAYLOAD LISTO en", P)
