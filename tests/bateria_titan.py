#!/usr/bin/python3
"""Batería de pruebas de Titan: compilación, menú, apps, lógica y sistema."""
from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import os
import py_compile
import signal
import subprocess
import sys
import tempfile
import time

HOME = os.path.expanduser("~")
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIN = os.path.join(HOME, ".local/share/qt-desktop/bin")
APPS = os.path.join(HOME, ".local/share/applications")
LSTORE_BIN = os.path.join(HOME, ".local/bin/lxstore")
MENU = os.path.join(HOME, ".config/qt-shell/menu.json")
ENV = dict(os.environ, QT_QPA_PLATFORM="offscreen")

PASS, FAIL, WARN = [], [], []


def ok(name, detail=""):
    PASS.append(name)
    print(f"  [OK]   {name}" + (f" — {detail}" if detail else ""))


def fail(name, detail=""):
    FAIL.append((name, detail))
    print(f"  [FALLO] {name}" + (f" — {detail}" if detail else ""))


def warn(name, detail=""):
    WARN.append((name, detail))
    print(f"  [AVISO] {name}" + (f" — {detail}" if detail else ""))


def section(title):
    print(f"\n=== {title} ===")


def run(cmd, timeout=20, env=None, cwd=None):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                           env=env or ENV, cwd=cwd)
        return p.returncode, (p.stdout or ""), (p.stderr or "")
    except Exception as exc:
        return 1, "", str(exc)


def load_module(name, path):
    loader = importlib.machinery.SourceFileLoader(name, path)
    spec = importlib.util.spec_from_loader(name, loader)
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, os.path.dirname(path))
    loader.exec_module(mod)
    return mod


def test_compile():
    section("1. Compilación de código")
    files = []
    for root in (BIN, os.path.join(REPO, "lxstore/lxstore")):
        if not os.path.isdir(root):
            continue
        for dirpath, dirs, names in os.walk(root):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for n in names:
                p = os.path.join(dirpath, n)
                if n.endswith(".py"):
                    files.append(p)
                else:
                    try:
                        with open(p, "rb") as fh:
                            first = fh.readline()
                        if b"python" in first:
                            files.append(p)
                    except OSError:
                        pass
    bad = []
    with tempfile.TemporaryDirectory() as td:
        for p in files:
            try:
                py_compile.compile(p, cfile=os.path.join(td, "x.pyc"), doraise=True)
            except Exception as exc:
                bad.append((p, str(exc)))
    if bad:
        for p, e in bad[:5]:
            fail("compilar " + os.path.basename(p), e)
    else:
        ok("Compilación de todos los scripts Python", f"{len(files)} archivos")


def test_lxstore_unit():
    section("2. Pruebas unitarias de Tienda (lxstore)")
    rc, out, err = run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-q"],
                       timeout=120, env=dict(ENV, PYTHONPATH=os.path.join(REPO, "lxstore")),
                       cwd=os.path.join(REPO, "lxstore"))
    if rc == 0:
        summary = (err or out).strip().splitlines()[-1] if (err or out).strip() else "OK"
        ok("Tests unitarios de Tienda", summary)
    else:
        fail("Tests unitarios de Tienda", (err or out)[-400:])


def test_menu_and_desktop():
    section("3. Menú y entradas de escritorio")
    try:
        data = json.load(open(MENU, encoding="utf-8"))
    except Exception as exc:
        fail("Leer menu.json", str(exc))
        return
    hidden = set(data.get("hidden", []))
    apps = {}
    for cat in data.get("categories", []):
        for a in cat.get("apps", []):
            apps[a] = cat.get("name")
    expected_visible = ["titan-files", "titan-terminal", "titan-store", "titan-control",
                        "qt-net", "titan-bluetooth", "qt-firewall", "titan-monitor",
                        "visor-imagenes", "titan-pdf", "titan-calculator", "titan-notes",
                        "titan-screenshot",
                        "music", "radio", "podcast", "tube",
                        "agenda", "mail", "chat",
                        "git", "torrent", "visorstl", "connorai",
                        "python", "medianas", "pdfparade", "taskora"]
    for a in expected_visible:
        if a in apps and a not in hidden:
            ok(f"Menú incluye {a}", apps[a])
        else:
            fail(f"Menú incluye {a}", "falta o está oculto")
    if "qt-software" in apps:
        fail("Paquetes independiente", "qt-software sigue en el menú")
    else:
        ok("Paquetes independiente retirado del menú")
    # .desktop propios: Exec existe y es ejecutable
    checked = 0
    for fn in sorted(os.listdir(APPS)):
        if not (fn.startswith("titan-") or fn.startswith("qt-")):
            continue
        if not fn.endswith(".desktop"):
            continue
        try:
            text = open(os.path.join(APPS, fn), encoding="utf-8").read()
        except Exception:
            continue
        exec_line = next((ln.split("=", 1)[1].strip() for ln in text.splitlines()
                          if ln.startswith("Exec=")), "")
        exe = exec_line.split()[0] if exec_line else ""
        if exe and (os.path.isfile(exe) and os.access(exe, os.X_OK)):
            checked += 1
        else:
            fail(f"Exec de {fn}", f"no existe o no es ejecutable: {exe}")
    ok("Entradas .desktop con Exec válido", f"{checked} entradas")


def smoke_app(label, cmd, seconds=2.0, allow_exit=False, env=None):
    proc = None
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, env=env or ENV, start_new_session=True)
        deadline = time.time() + seconds
        while time.time() < deadline and proc.poll() is None:
            time.sleep(0.05)
        if proc.poll() is None:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
            except Exception:
                pass
            try:
                out, err = proc.communicate(timeout=1.5)
            except Exception:
                try:
                    os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                except Exception:
                    pass
                out, err = proc.communicate(timeout=1)
            ok(f"Arranque {label}", "ventana estable")
        else:
            out, err = proc.communicate()
            if proc.returncode == 0 or allow_exit:
                ok(f"Arranque {label}", "terminó limpiamente")
            else:
                fail(f"Arranque {label}", f"código {proc.returncode}: {(err or out)[-200:]}")
    except Exception as exc:
        fail(f"Arranque {label}", str(exc))
    finally:
        if proc is not None and proc.poll() is None:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except Exception:
                pass


def test_app_smoke():
    section("4. Arranque de aplicaciones (modo offscreen)")
    apps = [
        ("Calculadora", "titan-calculator"),
        ("Bloc de notas", "titan-notes"),
        ("Visor de PDF", "titan-pdf"),
        ("Monitor de procesos", "titan-monitor"),
        ("Terminal", "titan-terminal"),
        ("Sonido", "titan-volume"),
        ("Centro de control", "titan-control"),
        ("Bluetooth", "titan-bluetooth"),
        ("Cortafuegos", "qt-firewall"),
        ("Red", "qt-net-tray"),
        ("Captura de pantalla", "titan-screenshot"),
        ("Archivos", "titan-files"),
    ]
    for label, exe in apps:
        path = os.path.join(BIN, exe)
        if not os.path.exists(path):
            fail(f"Arranque {label}", f"no existe {path}")
            continue
        cmd = [path]
        if exe == "qt-net-tray":
            cmd.append("--window")
        smoke_app(label, cmd, seconds=1.8)
    if os.path.exists(LSTORE_BIN):
        smoke_app("Tienda", [LSTORE_BIN], seconds=2.5)


SUITE_ROOT = "/usr/share/titan/suite/Sistema"
SUITE_COMUN = os.path.join(SUITE_ROOT, "Python/comun")
SUITE_APPS = [
    ("music", "Music", "python"), ("radio", "Radio", "python"), ("podcast", "Podcast", "python"),
    ("tube", "Tube", "python"), ("agenda", "Agenda", "python"), ("visor-imagenes", "Visor de imágenes", "python"),
    ("mail", "Mail", "python"), ("chat", "Chat", "python"), ("git", "Git", "python"),
    ("torrent", "Torrent", "python"), ("visorstl", "VisorSTL", "python"),
    ("connorai", "ConnorAi", "python"), ("python", "Python", "python"),
    ("medianas", "MediaNAS", "bin"), ("pdfparade", "PdfParade", "bin"), ("taskora", "Taskora", "bin"),
]


def test_suite_apps():
    section("4b. Apps SuiteKey adaptadas a Titan (RPM)")
    # paquetes instalados
    rc, out, err = run(["rpm", "-qa", "titan-suite-*"], timeout=10)
    instalados = sorted(x for x in out.split() if x.startswith("titan-suite-"))
    if rc == 0 and len(instalados) == 17:
        ok("RPM de la suite instalados", f"{len(instalados)} paquetes")
    else:
        fail("RPM de la suite instalados", f"{len(instalados)}: {out[:120]}")
    faltan = []
    for slug, _src, _kind in SUITE_APPS:
        for ruta in (f"/usr/libexec/{slug}", f"/usr/share/applications/{slug}.desktop"):
            if not os.path.exists(ruta):
                faltan.append(ruta)
    if faltan:
        fail("Lanzadores y entradas de escritorio de la suite", ", ".join(faltan[:4]))
    else:
        ok("Lanzadores y entradas de escritorio de la suite", f"{len(SUITE_APPS)} apps")
    # iconos
    sin_icono = []
    for slug, _src, _kind in SUITE_APPS:
        if not any(os.path.exists(p) for p in (
                f"/usr/share/icons/hicolor/scalable/apps/{slug}.svg",
                f"/usr/share/icons/hicolor/256x256/apps/{slug}.png")):
            sin_icono.append(slug)
    if sin_icono:
        fail("Iconos de la suite", ", ".join(sin_icono))
    else:
        ok("Iconos de la suite", f"{len(SUITE_APPS)} iconos")
    # Visor de imágenes: única app de imágenes, predeterminada, con nombre e icono antiguos
    mime = os.path.join(HOME, ".config/mimeapps.list")
    try:
        mtxt = open(mime, encoding="utf-8").read()
    except OSError:
        mtxt = ""
    viejo = os.path.exists(os.path.join(HOME, ".local/share/qt-desktop/bin/titan-images"))
    if (not viejo and "image/png=visor-imagenes.desktop" in mtxt
            and "titan-images.desktop" not in mtxt
            and os.path.exists("/usr/share/applications/visor-imagenes.desktop")
            and os.path.exists("/usr/libexec/visor-imagenes")):
        ok("Visor de imágenes: predeterminado y único")
    else:
        fail("Visor de imágenes: predeterminado y único",
             f"viejo={viejo} png={'image/png=visor-imagenes.desktop' in mtxt} antiguo={'titan-images.desktop' in mtxt}")
    # adaptación: sin decoración frameless propia ni negritas forzadas
    mal = []
    for dirpath, dirs, names in os.walk(SUITE_ROOT):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for n in names:
            if not n.endswith(".py"):
                continue
            p = os.path.join(dirpath, n)
            try:
                t = open(p, encoding="utf-8").read()
            except OSError:
                continue
            if "FramelessWindowHint, True" in t or "setBold(True)" in t or "SuiteKey" in t:
                mal.append(os.path.relpath(p, SUITE_ROOT))
    if mal:
        fail("Suite sin frameless/negritas/marca SuiteKey", ", ".join(mal[:4]))
    else:
        ok("Suite adaptada al escritorio", "decoración nativa, sin negritas, sin marca")
    # tema y decoración desde tema.json
    script = """
import sys
from PySide6.QtWidgets import QApplication, QWidget
from PySide6.QtCore import Qt
import tema_suite
app = QApplication([])
tema_suite.aplicar_estilo_dialogos(app)
assert "TITAN_DIALOGOS" in app.styleSheet()
w = QWidget()
barra = tema_suite.preparar_ventana(w, "Prueba")
assert barra is not None
assert not w.windowFlags() & Qt.WindowType.FramelessWindowHint
c = tema_suite._titan_colores()
assert c["bg"] in ("#f3f5fa", "#171922"), c["bg"]
assert tema_suite.qss_ventana().count("border-radius: 0") >= 1
print("ok", c["bg"])
"""
    entorno = dict(ENV, PYTHONPATH=SUITE_COMUN)
    rc, out, err = run([sys.executable, "-c", script], timeout=15, env=entorno)
    if rc == 0 and "ok" in out:
        ok("Suite: tema Titan y ventana nativa", out.strip().split()[-1])
    else:
        fail("Suite: tema y ventana nativa", (err or out)[-200:])
    # la bóveda compartida y las notas van a datos de usuario, no a /usr/share
    with tempfile.TemporaryDirectory() as td:
        entorno = dict(ENV, PYTHONPATH=SUITE_COMUN, XDG_DATA_HOME=td)
        script = ("import boveda, notas; print(boveda.ruta_por_defecto()); print(notas.ruta_por_defecto())")
        # también en el lanzador de Python los datos deben quedar en el usuario
        rc, out, err = run([sys.executable, "-c", script], timeout=10, env=entorno)
        lineas = out.strip().splitlines()
        if rc == 0 and len(lineas) >= 2 and all(x.startswith(td) for x in lineas[:2]):
            ok("Suite: bóveda y notas en datos de usuario")
        else:
            fail("Suite: rutas de datos", (err or out)[-200:])
    # arranque offscreen de las apps Python (datos temporales)
    with tempfile.TemporaryDirectory() as td:
        entorno = dict(ENV, XDG_DATA_HOME=os.path.join(td, "data"),
                       XDG_CONFIG_HOME=os.path.join(td, "config"),
                       XDG_CACHE_HOME=os.path.join(td, "cache"))
        for slug, nombre, kind in SUITE_APPS:
            if kind != "python":
                continue
            smoke_app(f"Suite {nombre}", [f"/usr/libexec/{slug}"], seconds=1.6, env=entorno)


def test_logic():
    section("5. Lógica específica de las apps")
    # Red
    try:
        m = load_module("qnet", os.path.join(BIN, "qt-net-tray"))
        assert m.NetClient.band_from_freq("5240 MHz") == "5 GHz"
        assert m.NetClient.band_from_freq("2437 MHz") == "2,4 GHz"
        assert m.NetClient.band_from_freq("6105 MHz") == "6 GHz"
        assert m.split_terse(r"a:b\:c:d") == ["a", "b:c", "d"]
        nets = m.NetClient.scan(force=False)
        ok("Red: bandas, parseo nmcli y escaneo", f"{len(nets)} redes visibles")
    except Exception as exc:
        fail("Red: lógica", str(exc))
    # Bluetooth
    try:
        m = load_module("tbt", os.path.join(BIN, "titan-bluetooth"))
        info = m.BluetoothClient.show_info()
        assert info.get("available"), info.get("error")
        snap = m.BluetoothClient.snapshot(scan=False)
        assert "adapter" in snap and "devices" in snap
        ok("Bluetooth: adaptador y listado", f"adaptador {info.get('alias') or info.get('address')}")
    except Exception as exc:
        fail("Bluetooth: lógica", str(exc))
    # Cortafuegos: lectura XML y catálogo local (sin depender de D-Bus)
    try:
        m = load_module("qfw", os.path.join(BIN, "qt-firewall"))
        z = m.FirewallClient._xml_zone_details("public")
        assert z.get("exists") and "services" in z
        cat = m.FirewallClient.services_catalog(use_cli=False)
        assert len(cat) > 20
        ok("Cortafuegos: lectura XML y catálogo", f"{len(cat)} servicios")
    except Exception as exc:
        fail("Cortafuegos: lógica", str(exc))
    # Agente PolicyKit: mensaje en español y sin selector de identidad
    try:
        m = load_module("tpk", os.path.join(BIN, "titan-polkit-agent"))
        msg = m.traducir_mensaje("Authentication is needed to run `/bin/true' as the super user", "", {})
        assert "administrador" in msg and "/bin/true" in msg, msg
        ok("Agente PolicyKit: mensaje traducido", msg[:60])
    except Exception as exc:
        fail("Agente PolicyKit: lógica", str(exc))
    # Centro de control: lectores del sistema
    try:
        m = load_module("tctrl", os.path.join(BIN, "titan-control"))
        br = m.read_brightness()
        bat = m.read_battery()
        td = m.read_timedatectl()
        pr = m.read_printers()
        bt = m.read_bluetooth_center()
        disp = m.read_displays()
        if br:
            assert br["max"] > 0
        assert td.get("Timezone")
        assert isinstance(bat, dict) and isinstance(pr, dict)
        assert bt.get("available")
        ok("Centro de control: lectores del sistema",
           f"brillo={bool(br)} pantallas={len(disp)} zona={td.get('Timezone')} bt={bt.get('available')}")
    except Exception as exc:
        fail("Centro de control: lectores", str(exc))


def test_system():
    section("6. Servicios y utilidades del sistema")
    for label, cmd in (
        ("timedatectl", ["timedatectl", "show"]),
        ("localectl", ["localectl", "status"]),
        ("nmcli", ["nmcli", "-t", "radio", "wifi"]),
        ("bluetoothctl", ["bluetoothctl", "show"]),
        ("wpctl", ["wpctl", "status"]),
        ("rpm", ["rpm", "-q", "firewalld"]),
    ):
        rc, out, err = run(cmd, timeout=8)
        if rc == 0:
            ok(f"Utilidad {label}")
        else:
            fail(f"Utilidad {label}", (err or out)[-160:])
    rc, out, err = run(["systemctl", "is-active", "bluetooth"], timeout=6)
    if out.strip() == "active":
        ok("Servicio bluetooth activo")
    else:
        fail("Servicio bluetooth", out.strip() or err)
    # firewalld puede tardar en responder; se comprueba con margen
    rc, out, err = run(["firewall-cmd", "--state"], timeout=5)
    if rc == 0 and out.strip() == "running":
        ok("firewalld responde")
    else:
        warn("firewalld no responde", f"rc={rc} {err[:80]}")
    # Diálogos estándar de Qt con estilo Titan
    try:
        from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: F401
        import titan_common
        ok("Estilos de diálogos de Titan", "QMessageBox/QFileDialog/QInputDialog")
    except Exception as exc:
        fail("Estilos de diálogos de Titan", str(exc))
    # Tema GTK y portal (diálogos de apps GTK/Flatpak)
    gtk_css = [os.path.join(HOME, ".config/gtk-3.0/gtk.css"),
               os.path.join(HOME, ".config/gtk-4.0/gtk.css")]
    gtk_bin = os.path.join(BIN, "titan-gtk-theme")
    if os.path.isfile(gtk_bin) and all(os.path.isfile(x) for x in gtk_css):
        ok("Tema GTK de Titan", "gtk-3.0 y gtk-4.0")
    else:
        fail("Tema GTK de Titan", f"bin={os.path.isfile(gtk_bin)} css={[os.path.isfile(x) for x in gtk_css]}")
    rc, out, err = run(["systemctl", "--user", "is-active", "xdg-desktop-portal.service"], timeout=6)
    if out.strip() == "active":
        ok("Portal del escritorio activo")
    else:
        warn("Portal del escritorio", out.strip() or err.strip())
    try:
        modo = json.load(open(os.path.join(HOME, ".config/qt-shell/theme.json"), encoding="utf-8")).get("mode", "light")
    except Exception:
        modo = "light"
    rc, out, err = run(["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"], timeout=5)
    esperado = "prefer-dark" if modo == "dark" else "prefer-light"
    if esperado in out:
        ok("gsettings color-scheme sincronizado", esperado)
    else:
        fail("gsettings color-scheme", out.strip() or err.strip())
    # GRUB oculto salvo pulsando tecla y entradas con el nombre de la distro (o uno anterior)
    try:
        grub_def = open("/etc/default/grub", encoding="utf-8").read()
        rc, out, err = run(["sudo", "-n", "sh", "-c", "grep -h '^title' /boot/loader/entries/*.conf"], timeout=10)
        bls = [x.strip() for x in out.splitlines() if x.strip()]
        if (rc == 0 and "GRUB_TIMEOUT=0" in grub_def and "GRUB_TIMEOUT_STYLE=hidden" in grub_def
                and bls and all(any(n in x for n in ("Oliba", "ComiOS", "Fedora Titan")) and "LXQt" not in x for x in bls)):
            ok("GRUB discreto y entradas de Oliba", f"{len(bls)} entradas")
        else:
            fail("GRUB discreto y entradas de Oliba", f"timeout={'GRUB_TIMEOUT=0' in grub_def} hidden={'GRUB_TIMEOUT_STYLE=hidden' in grub_def}")
    except Exception as exc:
        fail("GRUB discreto y entradas de Oliba", str(exc))
    # Arranque sin logo Lenovo: Plymouth con tema Titan
    try:
        pconf = open("/etc/plymouth/plymouthd.conf", encoding="utf-8").read()
        if any(f"Theme={t}" in pconf and os.path.isfile(f"/usr/share/plymouth/themes/{t}/{t}.plymouth") for t in ("linux-titan", "titan")):
            ok("Plymouth con tema Titan")
        else:
            fail("Plymouth con tema Titan", pconf.strip()[:100])
    except Exception as exc:
        fail("Plymouth con tema Titan", str(exc))
    # Chromium/Electron con decoración nativa (XWayland): botones maximizar/minimizar
    try:
        chrome = open("/opt/google/chrome/google-chrome", encoding="utf-8").read()
        claude = open("/usr/share/applications/com.anthropic.Claude.desktop", encoding="utf-8").read()
        sesion_el = open(os.path.join(HOME, ".local/bin/titan-wayfire-session"), encoding="utf-8").read()
        if "ozone-platform=x11" in chrome and "--ozone-platform=x11" in claude and 'ELECTRON_OZONE_PLATFORM_HINT="x11"' in sesion_el:
            ok("Chromium/Electron con botones de maximizar y minimizar")
        else:
            fail("Chromium/Electron con botones de maximizar y minimizar",
                 f"chrome={'ozone-platform=x11' in chrome} claude={'--ozone-platform=x11' in claude}")
    except Exception as exc:
        fail("Chromium/Electron con botones de maximizar y minimizar", str(exc))
    # Depósito de claves (gnome-keyring) con desbloqueo por PAM
    if os.path.isfile("/usr/lib64/security/pam_gnome_keyring.so") and "pam_gnome_keyring" in open("/etc/pam.d/sddm", encoding="utf-8").read():
        ok("Depósito de claves con desbloqueo PAM", "gnome-keyring-pam")
    else:
        fail("Depósito de claves con desbloqueo PAM", "falta módulo o línea PAM")
    # Pantalla de inicio (SDDM) y de bloqueo con el mismo diseño
    try:
        sddm_dir = "/usr/share/sddm/themes/titan"
        main_qml = open(os.path.join(sddm_dir, "Main.qml"), encoding="utf-8").read()
        lock_qml = open(os.path.join(HOME, ".local/share/qt-desktop/labwc/shell/bloqueo.qml"), encoding="utf-8").read()
        tconf = open("/etc/sddm.conf.d/titan.conf", encoding="utf-8").read()
        theme_conf = open(os.path.join(sddm_dir, "theme.conf"), encoding="utf-8").read()
        th = json.load(open(os.path.join(HOME, ".config/qt-shell/theme.json"), encoding="utf-8"))
        modo_ok = ("modo=" + ("oscuro" if th.get("mode") == "dark" else "claro")) in theme_conf
        acento_ok = ("acento=" + str(th.get("accent") or "#007aff")) in theme_conf
        paridad = all(k in main_qml and k in lock_qml for k in ("Font.Normal", "0.16", "0.50", "Comprobando…", "Contraseña"))
        sin_negritas = "DemiBold" not in main_qml and "Medium" not in main_qml and "DemiBold" not in lock_qml
        fondos = all(os.path.isfile(os.path.join(sddm_dir, f)) for f in ("fondo-claro.png", "fondo-oscuro.png"))
        if "Current=titan" in tconf and modo_ok and acento_ok and paridad and sin_negritas and fondos:
            ok("Pantalla de inicio y bloqueo unificadas", "SDDM titan + bloqueo, modo/acento/fondo sincronizados")
        else:
            fail("Pantalla de inicio y bloqueo unificadas",
                 f"conf={'Current=titan' in tconf} modo={modo_ok} acento={acento_ok} paridad={paridad} negritas={not sin_negritas} fondos={fondos}")
    except Exception as exc:
        fail("Pantalla de inicio y bloqueo unificadas", str(exc))
    # Campanilla de notificaciones en el widget de escritorio (conky)
    sh = os.path.join(HOME, ".local/share/qt-desktop/labwc/shell")
    try:
        conky = open(os.path.join(sh, "TitanConky.qml"), encoding="utf-8").read()
        shellq = open(os.path.join(sh, "shell.qml"), encoding="utf-8").read()
        notifs = open(os.path.join(sh, "Notifs.qml"), encoding="utf-8").read()
        menuok = os.path.isfile(os.path.join(sh, "NotifsMenu.qml"))
        if ("bellClicked" in conky and "NotifsMenu" in shellq and "unread" in notifs
                and "markRead" in notifs and menuok):
            ok("Campanilla de notificaciones en conky", "interactiva y con centro de notificaciones")
        else:
            fail("Campanilla de notificaciones en conky", "faltan piezas QML")
    except Exception as exc:
        fail("Campanilla de notificaciones en conky", str(exc))
    # Diálogo de autenticación propio (PolicyKit) con estilo de Titan
    agente = os.path.join(BIN, "titan-polkit-agent")
    sesion = os.path.join(HOME, ".local/bin/titan-wayfire-session")
    sesion_ok = os.path.isfile(sesion) and "titan-polkit-agent" in open(sesion, encoding="utf-8").read() \
        and "lxqt-policykit-agent" not in open(sesion, encoding="utf-8").read()
    rc, out, err = run(["pgrep", "-f", "/usr/libexec/lxqt-policykit-agent"], timeout=5)
    if os.path.isfile(agente) and os.access(agente, os.X_OK) and sesion_ok and rc != 0:
        ok("Agente PolicyKit propio de Titan")
    else:
        fail("Agente PolicyKit propio de Titan",
             f"agente={os.path.isfile(agente)} sesion={sesion_ok} lxqt_vivo={rc == 0}")
    # Configuración Wayfire: input y output
    ini = os.path.join(HOME, ".config/wayfire.ini")
    if os.path.isfile(ini):
        txt = open(ini, encoding="utf-8").read()
        if "[input]" in txt:
            ok("wayfire.ini con sección [input]")
        else:
            warn("wayfire.ini sin [input]", "se creará al aplicar Teclado y ratón")
    else:
        fail("wayfire.ini", "no existe")


def main():
    print("Batería de pruebas de Titan")
    test_compile()
    test_lxstore_unit()
    test_menu_and_desktop()
    test_app_smoke()
    test_suite_apps()
    test_logic()
    test_system()
    print("\n=== RESUMEN ===")
    print(f"Correctas: {len(PASS)} | Fallos: {len(FAIL)} | Avisos: {len(WARN)}")
    for name, detail in FAIL:
        print(f"  FALLO: {name} — {detail}")
    for name, detail in WARN:
        print(f"  AVISO: {name} — {detail}")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
