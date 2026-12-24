"""Genera capturas de las distintas páginas para revisar el diseño.

Uso:
    QT_QPA_PLATFORM=offscreen python3 tests/snapshots.py [directorio_salida]

No forma parte de la aplicación: es una herramienta de desarrollo.
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(1, str(ROOT.parent / "desktop" / "bin"))   # titan_common

from PySide6.QtCore import QEventLoop, QTimer, Qt  # noqa: E402
from PySide6.QtGui import QColor, QPalette  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from lxstore.app import create_context  # noqa: E402
from lxstore.main_window import MainWindow  # noqa: E402


def apply_system_palette(app: QApplication) -> None:
    """Replica la paleta del tema Lumina de LXQt (la del escritorio real)."""
    pal = app.palette()
    roles = {
        QPalette.ColorRole.Window: "#f4f6fa",
        QPalette.ColorRole.WindowText: "#1b2430",
        QPalette.ColorRole.Base: "#ffffff",
        QPalette.ColorRole.AlternateBase: "#f5f5f5",
        QPalette.ColorRole.Text: "#1b2430",
        QPalette.ColorRole.Button: "#f4f6fa",
        QPalette.ColorRole.ButtonText: "#1b2430",
        QPalette.ColorRole.Highlight: "#2f6ac4",
        QPalette.ColorRole.HighlightedText: "#ffffff",
        QPalette.ColorRole.ToolTipBase: "#ffffff",
        QPalette.ColorRole.ToolTipText: "#1b2430",
        QPalette.ColorRole.Link: "#1f5bb5",
        QPalette.ColorRole.PlaceholderText: "#7a8392",
    }
    for role, value in roles.items():
        pal.setColor(role, QColor(value))
    app.setPalette(pal)


def wait_until(cond, timeout: float = 20.0, step: int = 50) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        app = QApplication.instance()
        app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 50)
        if cond():
            return True
        time.sleep(step / 1000.0)
    return cond()


def settle(ms: int = 350) -> None:
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def grab(widget, path: Path) -> None:
    widget.repaint()
    settle(120)
    pix = widget.grab()
    pix.save(str(path))
    print("captura:", path, pix.width(), "x", pix.height())


def main() -> int:
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/tmp/lxstore-shots")
    out_dir.mkdir(parents=True, exist_ok=True)
    only = set(os.environ.get("SHOTS", "").split(",")) - {""}

    app = QApplication(sys.argv[:1])
    # Por defecto se usa la paleta Lumina (la del escritorio de pruebas) para
    # que las capturas sean reproducibles; con LXSTORE_SNAP_SYSTEM_THEME=1 se
    # usa el tema real del sistema (paleta + iconos de LXQt).
    if os.environ.get("LXSTORE_SNAP_SYSTEM_THEME") != "1":
        apply_system_palette(app)
    ctx = create_context(app)
    win = MainWindow(ctx)
    win.resize(1000, 660)
    win.show()

    def wanted(name: str) -> bool:
        return not only or name in only

    QTimer.singleShot(0, ctx.store.start)
    wait_until(lambda: ctx.store.catalog is not None, timeout=90)
    wait_until(lambda: bool(ctx.store.installed_keys), timeout=10)
    wait_until(lambda: ctx.store.updates_checked_at is not None and not ctx.store.checking_updates, timeout=40)
    settle(700)
    if wanted("home"):
        grab(win, out_dir / "01-home.png")
        # segunda diapositiva del banner
        if len(win.home_page.hero.slides) > 1:
            win.home_page.hero.go_to(1)
            settle(200)
            grab(win, out_dir / "01b-home-slide2.png")
            win.home_page.hero.go_to(0)

    if wanted("search"):
        win.header.search.setFocus()
        win.header.search.setText("firefox")
        win._on_search_changed("firefox")
        settle(700)
        grab(win, out_dir / "02-search-firefox.png")
        win.header.search.setText("navegador")
        win._on_search_changed("navegador")
        settle(600)
        grab(win, out_dir / "02b-search-navegador.png")
        win.header.search.setText("zzzzqqq")
        win._on_search_changed("zzzzqqq")
        settle(500)
        grab(win, out_dir / "02c-search-empty.png")
        win.header.search.setText("")
        win._on_search_changed("")
        settle(400)
        win.header.search.setText("juegos")
        win._on_search_changed("juegos")
        settle(400)
        win.search_page._set_filter("installed")
        settle(500)
        grab(win, out_dir / "02d-search-empty-filter.png")
        win.header.search.setText("")
        win._on_search_changed("")
        settle(400)

    if wanted("detail"):
        entry = ctx.store.catalog.by_key.get("flathub:org.mozilla.firefox")
        if entry is None:
            print("No se encontró flathub:org.mozilla.firefox")
        else:
            win.open_detail(ctx.store.representative(entry))
            settle(3500)
            grab(win, out_dir / "03-detail-firefox.png")
            # desplazamiento hasta la descripción / información
            bar = win.detail_page.scroll.verticalScrollBar()
            bar.setValue(bar.maximum())
            settle(400)
            grab(win, out_dir / "03b-detail-firefox-bottom.png")
            # versión dnf
            if win.detail_page.members:
                win.detail_page.source_combo.setCurrentIndex(len(win.detail_page.members) - 1)
                settle(900)
                grab(win, out_dir / "03c-detail-firefox-dnf.png")

    if wanted("category"):
        win.navigate(("category", "internet"))
        settle(900)
        grab(win, out_dir / "04-category-internet.png")
        win.navigate(("category", "graphics"))
        settle(1200)
        grab(win, out_dir / "04b-category-graphics.png")
        if win.category_page.cards:
            win.open_detail(win.category_page.cards[0].entry)
            settle(2500)
            grab(win, out_dir / "03d-detail-graphics-first.png")

    if wanted("installed"):
        win.navigate(("installed",))
        settle(900)
        grab(win, out_dir / "05-installed.png")

    if wanted("updates"):
        win.navigate(("updates",))
        settle(1200)
        grab(win, out_dir / "06-updates.png")
        bar = win.updates_page.scroll.verticalScrollBar()
        bar.setValue(900)
        settle(500)
        grab(win, out_dir / "06b-updates-scrolled.png")

    if wanted("menu"):
        win.go_home()
        settle(400)
        win.header._open_menu()
        settle(400)
        # el menú es una ventana emergente: capturamos la pantalla completa si se puede
        popup = win.header.menu
        grab(popup, out_dir / "07-menu.png")
        popup.close()

    if wanted("about"):
        from lxstore.main_window import AboutDialog
        dlg = AboutDialog(ctx, win)
        dlg.show()
        settle(400)
        grab(dlg, out_dir / "08-about.png")
        dlg.close()

    if wanted("hero"):
        pass
    ctx.store.shutdown(20000)
    print("hecho")
    return 0


if __name__ == "__main__":
    sys.exit(main())
