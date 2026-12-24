"""Prueba de flujo real de instalación/desinstalación Flatpak a través de la tienda.

Uso: QT_QPA_PLATFORM=offscreen python3 -u tests/flow_flatpak.py [app_id]

Es una herramienta de desarrollo: instala y desinstala una app pequeña de
Flathub usando el mismo código que la interfaz (sin diálogos modales).
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(1, str(ROOT.parent / "desktop" / "bin"))   # titan_common
sys.path.insert(0, str(ROOT / "tests"))

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from snapshots import apply_system_palette, grab, settle, wait_until  # noqa: E402
from lxstore.app import create_context  # noqa: E402
from lxstore.main_window import MainWindow  # noqa: E402

OUT = Path("/tmp/lxstore-shots")
T0 = time.time()


def log(*args) -> None:
    print(f"[{time.time() - T0:6.1f}s]", *args, flush=True)


def main() -> int:
    app_id = sys.argv[1] if len(sys.argv) > 1 else "io.github.fragglet.sdl_sopwith"
    out = OUT
    out.mkdir(parents=True, exist_ok=True)
    app = QApplication(sys.argv[:1])
    apply_system_palette(app)
    ctx = create_context(app)
    store = ctx.store
    win = MainWindow(ctx)
    win.resize(1000, 660)
    win.show()
    events: list[str] = []
    last = {"pct": None, "status": None}

    def on_update(t) -> None:
        if t is not store.current_task:
            return
        if t.pct != last["pct"] or t.status != last["status"]:
            last["pct"], last["status"] = t.pct, t.status
            log(f"  tarea {t.kind}: pct={t.pct} estado={t.status!r}")

    store.task_started.connect(lambda t: log(f"START {t.kind} {t.title}"))
    store.task_updated.connect(on_update)
    store.task_finished.connect(lambda t: log(f"FIN {t.kind} state={t.state} msg={t.message!r}"))
    store.toast.connect(lambda m, k: log(f"TOAST [{k}] {m}"))
    QTimer.singleShot(0, store.start)
    wait_until(lambda: store.catalog is not None, 60)
    wait_until(lambda: bool(store.installed_keys), 15)
    wait_until(lambda: store.updates_checked_at is not None and not store.checking_updates, 40)
    log("listo; instaladas:", len(store.installed_entries()))

    entry = store.catalog.by_key.get(f"flathub:{app_id}")
    if entry is None:
        log("No existe la entrada", app_id)
        return 1
    win.open_detail(entry)
    settle(800)

    if not store.is_installed(entry):
        store.install(entry)
        wait_until(lambda: store.current_task is not None, 5)
        grabbed = False
        deadline = time.time() + 240
        while time.time() < deadline:
            app.processEvents()
            t = store.current_task
            if t is not None and not grabbed and (t.pct >= 5 or (t.status and "Instalando" in t.status)):
                settle(120)
                grab(win, out / "10-flow-installing.png")
                grabbed = True
            if t is None and not store.queue:
                break
            time.sleep(0.05)
        log("instalación terminada; esperando refresco de estado…")
        wait_until(lambda: store.is_installed(entry) and store.current_task is None, 15)
        settle(400)
        log("instalada ahora:", store.is_installed(entry), "| versión:", store.installed_version(entry))
        grab(win, out / "11-flow-installed.png")
        win.navigate(("installed",))
        settle(900)
        grab(win, out / "12-flow-installed-page.png")
        win.open_detail(entry)
        settle(500)

    # Desinstalar (directamente en el store para no abrir el diálogo modal)
    if store.is_installed(entry):
        store.remove(entry)
        wait_until(lambda: store.current_task is None and not store.queue, 120, step=100)
        wait_until(lambda: not store.is_installed(entry), 15)
        settle(500)
        log("desinstalación terminada; instalada ahora:", store.is_installed(entry))
        grab(win, out / "13-flow-removed.png")
        win.navigate(("installed",))
        settle(700)
        grab(win, out / "14-flow-installed-page-after.png")

    log("--- eventos ---")
    for e in events:
        print("  ", e)
    store.shutdown(20000)
    log("hecho")
    return 0


if __name__ == "__main__":
    sys.exit(main())
