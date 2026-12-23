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
                        "titan-images", "titan-pdf", "titan-calculator", "titan-notes",
                        "titan-screenshot"]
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


def smoke_app(label, cmd, seconds=2.0, allow_exit=False):
    proc = None
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, env=ENV, start_new_session=True)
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
        ("Visor de imágenes", "titan-images"),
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
