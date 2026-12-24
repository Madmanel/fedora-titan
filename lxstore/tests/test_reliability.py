"""Pruebas de fiabilidad: errores visibles, cancelación, claves y duplicados.

No instalan nada: el servicio de Fedora se sustituye por uno simulado.
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(1, str(ROOT.parent / "desktop" / "bin"))   # titan_common
sys.path.insert(0, str(ROOT / "tests"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from lxstore.catalog import Catalog  # noqa: E402
from lxstore.dnf_helper import explain_remove_problems, is_trusted_key_url  # noqa: E402
from lxstore.store import Store, Task  # noqa: E402
from test_core import make_entry  # noqa: E402

_app = QApplication.instance() or QApplication([])

# Servicio simulado: descarga, pide una clave y espera la respuesta o la cancelación.
FAKE_DNF = r"""
import sys, types
from gi.repository import GLib
from lxstore import dnf_helper as h
MODE = sys.argv[1]
handlers = {}
class Iface:
    def connect_to_signal(self, name, cb): handlers[name] = cb
class Goal(Iface):
    reply = error = None
    def resolve(self, opts, timeout=0):
        return ([] if MODE == "nada" else ["algo"]), (1 if MODE in ("aviso", "nada") else 0)
    def get_transaction_problems_string(self): return ["aviso de prueba"]
    def reset(self): pass
    def cancel(self):
        print('{"event": "cancel-recibido"}', flush=True)
        GLib.idle_add(lambda: self.error(Exception("cancelada")) and False)
    def do_transaction(self, opts, reply_handler, error_handler, timeout):
        self.error = error_handler
        def begin():
            if MODE == "clave":
                handlers["repo_key_import_request"]("/s", "ABCD", ["Alguien"], "FF00", "https://ejemplo.test/k", 0)
            elif MODE == "clave-local":
                handlers["repo_key_import_request"]("/s", "ABCD", ["Fedora"], "FF00", "file:///etc/pki/rpm-gpg/K", 0)
            elif MODE == "aviso":
                reply_handler()
            elif MODE == "aplicando":
                handlers["transaction_before_begin"]("/s", 1)
                GLib.timeout_add(700, lambda: reply_handler() and False)
            else:
                handlers["download_add_new"]("/s", "1", "x", 100)
            return False
        GLib.idle_add(begin)
        self.done = reply_handler
class Repo(Iface):
    def confirm_key(self, key, ok):
        print('{"event": "clave", "ok": %s}' % str(bool(ok)).lower(), flush=True)
        GLib.idle_add(lambda: goal.done() and False)
goal = Goal()
class Rpm(Iface):
    def install(self, specs, opts, timeout=0): pass
class Session:
    def __init__(self): self.goal, self.repo, self.rpm, self.base = goal, Repo(), Rpm(), Iface()
    def close(self): pass
h.DaemonSession = Session
sys.exit(h.cmd_transaction("install", ["x"], "Instalando", "Hecho"))
"""


def spawn(mode: str) -> subprocess.Popen:
    return subprocess.Popen([sys.executable, "-c", FAKE_DNF, mode], cwd=ROOT, text=True,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            env={**os.environ, "PYTHONPATH": str(ROOT)})


def read_until(proc: subprocess.Popen, needle: str) -> list[dict]:
    events = []
    for line in proc.stdout:
        events.append(json.loads(line))
        if needle in line:
            return events
    raise AssertionError(f"no llegó {needle!r}: {events} {proc.stderr.read()}")


class DnfHelperTests(unittest.TestCase):
    def finish(self, proc: subprocess.Popen, stdin: str | None = None) -> list[dict]:
        out, err = proc.communicate(stdin, timeout=15)
        self.assertNotIn("Traceback", err)
        return [json.loads(line) for line in out.splitlines()]

    def test_sigterm_asks_dnf_to_cancel(self):
        proc = spawn("descarga")
        read_until(proc, "Descargando")
        proc.send_signal(signal.SIGTERM)
        events = self.finish(proc)
        self.assertIn("cancel-recibido", [e["event"] for e in events])
        self.assertFalse(events[-1]["ok"])

    def test_sigterm_is_ignored_while_applying(self):
        proc = spawn("aplicando")
        read_until(proc, "committing")
        proc.send_signal(signal.SIGTERM)
        events = self.finish(proc)
        self.assertNotIn("cancel-recibido", [e["event"] for e in events])
        self.assertTrue(events[-1]["ok"])

    def test_unknown_key_waits_for_the_user(self):
        for accept in (True, False):
            with self.subTest(accept=accept):
                proc = spawn("clave")
                events = read_until(proc, '"key"')
                self.assertNotIn("clave", [e["event"] for e in events])
                rest = self.finish(proc, json.dumps({"id": "ABCD", "accept": accept}) + "\n")
                self.assertIn({"event": "clave", "ok": accept}, rest)

    def test_fedora_key_is_trusted(self):
        events = self.finish(spawn("clave-local"))
        self.assertIn({"event": "clave", "ok": True}, events)
        self.assertNotIn("key", [e["event"] for e in events])

    def test_warnings_do_not_block(self):
        self.assertTrue(self.finish(spawn("aviso"))[-1]["ok"])
        self.assertFalse(self.finish(spawn("nada"))[-1]["ok"])

    def test_trusted_urls(self):
        self.assertTrue(is_trusted_key_url("file:///etc/pki/rpm-gpg/RPM-GPG-KEY-fedora"))
        self.assertFalse(is_trusted_key_url("https://ejemplo.test/clave.asc"))
        self.assertFalse(is_trusted_key_url("file:///etc/pki/rpm-gpg/../../../home/x"))

    def test_remove_problem_is_readable(self):
        text = "installed package pcmanfm-qt-2.5.0-1.fc45.x86_64 requires qterminal, but none"
        self.assertEqual(explain_remove_problems([text, text]),
                         "Lo necesitan otros programas instalados: pcmanfm-qt.")


class PtyRunTests(unittest.TestCase):
    def test_sigterm_reaches_the_child(self):
        proc = subprocess.Popen([sys.executable, "-m", "lxstore.pty_run", "sh", "-c",
                                 "trap 'echo recibido; exit 7' TERM; echo listo; while :; do sleep 0.1; done"],
                                cwd=ROOT, stdout=subprocess.PIPE, text=True)
        self.assertIn("listo", proc.stdout.readline())
        proc.send_signal(signal.SIGTERM)
        out, _ = proc.communicate(timeout=10)
        self.assertIn("recibido", out)
        self.assertEqual(proc.returncode, 7)


class StoreReliabilityTests(unittest.TestCase):
    def setUp(self):
        self.store = Store()
        self.store.catalog = Catalog([make_entry()])

    def test_failed_check_is_not_up_to_date(self):
        previous = object()
        self.store.dnf_updates = [previous]
        self.store._apply_updates(([], [], [], [], "sin conexión", ""), silent=True)
        self.assertIn("sin conexión", self.store.updates_error)
        self.assertEqual(self.store.dnf_updates, [previous])   # no se olvida lo que ya se sabía
        self.store._apply_updates(([], [], [], [], "", ""), silent=True)
        self.assertEqual(self.store.updates_error, "")

    def test_cannot_cancel_while_applying(self):
        class Proc:
            terminated = False

            def terminate(self):
                self.terminated = True

        task = Task("dnf-install", "Instalando", entry_key="x")
        task.state, task.meta["committing"] = "running", True
        self.store.current_task, self.store._proc = task, Proc()
        self.store.cancel_task(task)
        self.assertFalse(self.store._proc.terminated)
        self.assertFalse(task.cancelled)
        self.store.current_task = self.store._proc = None


class CatalogDuplicatesTests(unittest.TestCase):
    def entry(self, source: str, ident: str, name: str):
        return make_entry(key=f"{source}:{ident}", source=source, app_id=ident, name=name,
                          desktop_id=ident + ".desktop", group_key=ident.casefold() + ".desktop")

    def test_same_app_is_merged(self):
        cat = Catalog([self.entry("flathub", "org.chromium.Chromium", "Chromium"),
                       self.entry("dnf", "chromium-browser", "Chromium")])
        self.assertEqual(len(cat.groups), 1)
        self.assertEqual(len(cat.members_of(cat.by_key["dnf:chromium-browser"])), 2)

    def test_different_apps_are_kept(self):
        cat = Catalog([self.entry("flathub", "org.gnome.Calculator", "Calculadora"),
                       self.entry("dnf", "org.kde.kcalc", "Calculadora"),
                       self.entry("flathub", "com.otro.Calculator", "Calculadora")])
        self.assertEqual(len(cat.groups), 3)

    def test_local_label(self):
        local = make_entry(source="dnf", local_only=True, pkgname=None)
        self.assertEqual((local.source_label, local.origin_label), ("Local", "Local"))


if __name__ == "__main__":
    unittest.main()
