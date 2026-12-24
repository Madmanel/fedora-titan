"""Pruebas unitarias de la lógica de la Tienda (sin red ni procesos externos).

Ejecutar con:
    QT_QPA_PLATFORM=offscreen python3 -m unittest discover -s tests -v
"""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(1, str(ROOT.parent / "desktop" / "bin"))   # titan_common
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("LXSTORE_MOTOR", "dnf")   # los datos de ejemplo son de Fedora

from PySide6.QtGui import QColor, QFontMetrics, QPalette  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from lxstore import backends, icons  # noqa: E402
from lxstore.catalog import Catalog  # noqa: E402
from lxstore.dnf_helper import friendly_error as dnf_friendly_error  # noqa: E402
from lxstore.models import (  # noqa: E402
    AppEntry,
    InstalledFlatpak,
    InstalledRpm,
    UpdateItem,
    format_date,
    format_size,
    normalize_search,
    parse_size,
    strip_accents,
)
from lxstore.store import Store, Task, _evr_key, clean_terminal_text  # noqa: E402
from lxstore.widgets import elide_lines  # noqa: E402

_app: QApplication | None = None


def setUpModule() -> None:
    global _app
    if QApplication.instance() is None:
        _app = QApplication([])


# ---------------------------------------------------------------------------
# Datos de ejemplo
# ---------------------------------------------------------------------------


def make_entry(**kw) -> AppEntry:
    defaults = dict(
        key="flathub:org.example.App", source="flathub", app_id="org.example.App",
        name="Ejemplo", summary="Una aplicación de ejemplo", icon_path=None,
        desktop_id="org.example.App.desktop", group_key="org.example.app.desktop",
        remote="flathub", arch="x86_64", branch="stable",
        ref="app/org.example.App/x86_64/stable",
    )
    defaults.update(kw)
    return AppEntry(**defaults)


def sample_entries() -> list[AppEntry]:
    return [
        make_entry(
            key="flathub:org.mozilla.firefox", app_id="org.mozilla.firefox", name="Firefox",
            summary="Navegador web rápido, privado y seguro", categories=["Network", "WebBrowser"],
            keywords=["navegador", "internet", "browser"], pkgname=None, remote="flathub",
            desktop_id="org.mozilla.firefox.desktop", group_key="org.mozilla.firefox.desktop",
            version="162.0", release_timestamp=1000,
        ),
        make_entry(
            key="dnf:org.mozilla.firefox", source="dnf", app_id="org.mozilla.firefox",
            name="Firefox", summary="Navegador web", categories=["Network", "WebBrowser"],
            keywords=["navegador"], pkgname="firefox", remote=None, ref=None, arch=None,
            branch=None, desktop_id="org.mozilla.firefox.desktop",
            group_key="org.mozilla.firefox.desktop", version="158.0",
        ),
        make_entry(
            key="flathub:org.gimp.GIMP", app_id="org.gimp.GIMP", name="GNU Image Manipulation Program",
            summary="Editor de imágenes", categories=["Graphics", "RasterGraphics"],
            keywords=["fotos", "imagen", "photoshop"], desktop_id="org.gimp.GIMP.desktop",
            group_key="org.gimp.gimp.desktop", release_timestamp=2000,
        ),
        make_entry(
            key="flathub:org.videolan.VLC", app_id="org.videolan.VLC", name="VLC",
            summary="Reproductor multimedia", categories=["AudioVideo", "Player"],
            keywords=["video", "música", "reproductor"], desktop_id="org.videolan.VLC.desktop",
            group_key="org.videolan.vlc.desktop", release_timestamp=3000,
        ),
        make_entry(
            key="flathub:com.example.Other", app_id="com.example.Other", name="Visor de Fotos",
            summary="Mira tus fotos y álbumes", categories=["Graphics"],
            keywords=["fotos"], desktop_id="com.example.Other.desktop",
            group_key="com.example.other.desktop", release_timestamp=500,
        ),
        make_entry(
            key="flathub:org.telegram.desktop", app_id="org.telegram.desktop", name="Telegram",
            summary="Mensajería instantánea", categories=["Network", "Chat"],
            keywords=["chat", "mensajería"], desktop_id="org.telegram.desktop.desktop",
            group_key="org.telegram.desktop.desktop", release_timestamp=4000,
        ),
        make_entry(
            key="dnf:gimp.desktop", source="dnf", app_id="gimp.desktop", name="GIMP",
            summary="Editor de imágenes", categories=["Graphics"], pkgname="gimp",
            remote=None, ref=None, arch=None, branch=None, desktop_id="gimp.desktop",
            group_key="gimp.desktop", local_only=False, icon_path="/usr/share/icons/gimp.png",
        ),
    ]


# ---------------------------------------------------------------------------
# Modelos y formato
# ---------------------------------------------------------------------------


class FormatTests(unittest.TestCase):
    def test_format_size(self):
        self.assertEqual(format_size(0), "—")
        self.assertEqual(format_size(None), "—")
        self.assertEqual(format_size(512), "512 B")
        self.assertEqual(format_size(5563), "5,6 kB")
        self.assertEqual(format_size(55630), "56 kB")
        self.assertEqual(format_size(133_000_000), "133 MB")
        self.assertEqual(format_size(1_100_000_000), "1,1 GB")
        self.assertEqual(format_size(2_500_000_000_000), "2,5 TB")

    def test_parse_size(self):
        self.assertEqual(parse_size("685.2\xa0MB"), 685_200_000)
        self.assertEqual(parse_size("1.1 GB"), 1_100_000_000)
        self.assertEqual(parse_size("77.1 kB"), 77_100)
        self.assertEqual(parse_size("151.6 kB"), 151_600)
        self.assertEqual(parse_size(""), 0)
        self.assertEqual(parse_size("desconocido"), 0)

    def test_format_date(self):
        self.assertEqual(format_date(0), "")
        self.assertEqual(format_date(1), "1 ene 1970")

    def test_normalize_and_accents(self):
        self.assertEqual(strip_accents("Aplicación rápida"), "Aplicacion rapida")
        self.assertEqual(normalize_search("  Vídeo  "), "video")
        self.assertEqual(normalize_search("Ãrbol"), "arbol")


# ---------------------------------------------------------------------------
# Catálogo
# ---------------------------------------------------------------------------


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.catalog = Catalog(sample_entries())

    def test_groups_and_sources(self):
        self.assertEqual(len(self.catalog.groups["org.mozilla.firefox.desktop"]), 2)
        self.assertEqual(self.catalog.stats()["flathub"], 5)
        self.assertEqual(self.catalog.stats()["dnf"], 2)

    def test_resolve_group_prefers_installed(self):
        gkey = "org.mozilla.firefox.desktop"
        self.assertEqual(self.catalog.resolve_group(gkey).key, "flathub:org.mozilla.firefox")
        resolved = self.catalog.resolve_group(gkey, {"dnf:org.mozilla.firefox"})
        self.assertEqual(resolved.key, "dnf:org.mozilla.firefox")

    def test_search_by_name_ranks_first(self):
        results = self.catalog.search("firefox")
        self.assertEqual(results[0].key, "flathub:org.mozilla.firefox")

    def test_search_ignores_accents(self):
        results = self.catalog.search("musica")
        keys = [e.key for e in results]
        self.assertIn("flathub:org.videolan.VLC", keys)
        results2 = self.catalog.search("mensajeria")
        self.assertIn("flathub:org.telegram.desktop", [e.key for e in results2])

    def test_search_by_keyword_and_summary(self):
        keys = [e.key for e in self.catalog.search("navegador")]
        self.assertEqual(keys[0], "flathub:org.mozilla.firefox")
        keys = [e.key for e in self.catalog.search("fotos")]
        self.assertEqual({keys[0], keys[1]}, {"flathub:org.gimp.GIMP", "flathub:com.example.Other"})

    def test_search_multiple_tokens(self):
        keys = [e.key for e in self.catalog.search("telegram mensajeria")]
        self.assertEqual(keys, ["flathub:org.telegram.desktop"])
        self.assertEqual(self.catalog.search("zzzz"), [])

    def test_search_respects_installed_tiebreak(self):
        results = self.catalog.search("navegador", {"dnf:org.mozilla.firefox"})
        # La búsqueda devuelve la entrada mejor puntuada; el representante
        # instalado se elige luego con resolve_group.
        rep = self.catalog.representative(results[0], {"dnf:org.mozilla.firefox"})
        self.assertEqual(rep.key, "dnf:org.mozilla.firefox")

    def test_category_entries(self):
        net = self.catalog.category_entries("internet")
        names = [e.name for e in net]
        self.assertIn("Firefox", names)
        self.assertIn("Telegram", names)
        self.assertNotIn("VLC", names)
        graphics = self.catalog.category_entries("graphics")
        self.assertTrue(all("Graphics" in e.categories for e in graphics))
        self.assertEqual(self.catalog.category_entries("noexiste"), [])

    def test_popular_and_fedora_apps(self):
        popular = self.catalog.popular(limit=5)
        self.assertEqual(popular[0].name, "Firefox")
        self.assertTrue(all(not e.local_only for e in popular))
        fedora = self.catalog.fedora_apps(limit=5)
        self.assertTrue(fedora)
        self.assertTrue(all(e.source == "dnf" for e in fedora))
        # El representante instalado de Firefox se usa en "Populares"
        popular_inst = self.catalog.popular({"dnf:org.mozilla.firefox"}, limit=1)
        self.assertEqual(popular_inst[0].source, "dnf")

    def test_recent_orders_by_timestamp_and_excludes(self):
        recent = self.catalog.recent(limit=10)
        timestamps = [e.release_timestamp for e in recent]
        self.assertEqual(timestamps, sorted(timestamps, reverse=True))
        excluded = self.catalog.recent(limit=10, exclude_groups={"org.telegram.desktop.desktop"})
        self.assertNotIn("Telegram", [e.name for e in excluded])

    def test_entry_serialization_roundtrip(self):
        entry = sample_entries()[0]
        restored = AppEntry.from_dict(entry.to_dict())
        self.assertEqual(entry, restored)
        extra = dict(entry.to_dict(), campo_desconocido=123)
        self.assertEqual(AppEntry.from_dict(extra), entry)

    def test_popular_rank_accepts_pkgname(self):
        dnf_firefox = self.catalog.by_key["dnf:org.mozilla.firefox"]
        self.assertEqual(self.catalog.popular_rank(dnf_firefox), 0)


# ---------------------------------------------------------------------------
# Backends: errores y utilidades
# ---------------------------------------------------------------------------


class BackendHelpersTests(unittest.TestCase):
    def test_parse_percentage(self):
        self.assertEqual(backends.parse_percentage("Installing… 42% 1.2 MB/s"), 42)
        self.assertEqual(backends.parse_percentage("100%"), 100)
        self.assertIsNone(backends.parse_percentage("Installing app/org.gnome.Builder/x86_64/stable"))
        self.assertEqual(backends.parse_percentage("250%"), 100)

    def test_friendly_flatpak_error(self):
        self.assertIn("Autorización", backends.friendly_flatpak_error("error: Not authorized"))
        self.assertIn("ya está instalada", backends.friendly_flatpak_error("error: org.x.App is already installed"))
        self.assertIn("remoto", backends.friendly_flatpak_error("error: No remote refs found for ‘flathub’"))
        self.assertEqual(backends.friendly_flatpak_error("Nothing to do."), "")
        self.assertIn("espacio", backends.friendly_flatpak_error("error: No space left on device"))
        self.assertEqual(backends.friendly_flatpak_error("error: algo raro"), "algo raro")
        self.assertTrue(backends.friendly_flatpak_error(""))

    def test_clean_terminal_text(self):
        raw = "\x1b[1mInstalling…\x1b[22m \x1b[2m#####\x1b[22m 45%\x1b]9;4;1;45\x07\r"
        cleaned = clean_terminal_text(raw)
        self.assertEqual(cleaned, "Installing… ##### 45%")
        self.assertEqual(clean_terminal_text("\x1b[6n"), "")

    def test_evr_ordering(self):
        self.assertLess(_evr_key("1.0-1.fc45"), _evr_key("1.2-1.fc45"))
        self.assertLess(_evr_key("1.2-1.fc45"), _evr_key("1.10-1.fc45"))
        self.assertLess(_evr_key("2.0-1.fc45"), _evr_key("1:1.0-1.fc45"))

    def test_dnf_friendly_error(self):
        class FakeError(Exception):
            def __init__(self, name, msg):
                super().__init__(msg)
                self._name = name
                self._msg = msg

            def get_dbus_name(self):
                return self._name

            def get_dbus_message(self):
                return self._msg

        self.assertIn("Autorización", dnf_friendly_error(FakeError("org.rpm.dnf.v0.Error", "Not authorized")))
        self.assertIn("repositorios", dnf_friendly_error(FakeError("x", "No match for argument: foo")))
        self.assertIn("gestor de paquetes", dnf_friendly_error(FakeError("x", "Failed to obtain lock, another process is running")))
        self.assertEqual(dnf_friendly_error(FakeError("org.rpm.dnf.v0.Error", "org.rpm.dnf.v0.Error: fallo raro")), "fallo raro")


# ---------------------------------------------------------------------------
# Store (sin procesos externos)
# ---------------------------------------------------------------------------


class StoreStateTests(unittest.TestCase):
    def setUp(self):
        self.store = Store()
        self.store.catalog = Catalog(sample_entries())
        self.store.flatpak_installed = {
            "org.videolan.VLC": InstalledFlatpak(
                app_id="org.videolan.VLC", ref="app/org.videolan.VLC/x86_64/stable",
                name="VLC", version="3.0.21", branch="stable", arch="x86_64",
                origin="flathub", installation="system", size=70_000_000,
            )
        }
        self.store.rpm_installed = {
            "firefox": InstalledRpm(name="firefox", evr="158.0.1-2.fc45", size=310_000_000),
            "gimp": InstalledRpm(name="gimp", evr="3.0.0-1.fc45", size=200_000_000),
        }
        self.store._recompute_installed_keys()

    def test_installed_keys_and_entries(self):
        keys = self.store.installed_keys
        self.assertIn("flathub:org.videolan.VLC", keys)
        self.assertIn("dnf:org.mozilla.firefox", keys)
        self.assertNotIn("flathub:org.mozilla.firefox", keys)  # instalada por RPM, no Flathub
        self.assertNotIn("flathub:org.gimp.GIMP", keys)
        names = [e.name for e in self.store.installed_entries()]
        self.assertEqual(names, sorted(names, key=str.casefold))
        self.assertIn("VLC", names)
        self.assertEqual(self.store.installed_version(self.store.catalog.by_key["dnf:org.mozilla.firefox"]), "158.0.1-2.fc45")
        self.assertEqual(self.store.installed_installation(self.store.catalog.by_key["flathub:org.videolan.VLC"]), "system")

    def test_local_only_entry_is_installed(self):
        local = make_entry(key="dnf:pcmanfm-qt.desktop", source="dnf", app_id="pcmanfm-qt.desktop",
                           name="PCManFM-Qt", pkgname=None, remote=None, ref=None, arch=None, branch=None,
                           desktop_id="pcmanfm-qt.desktop", group_key="pcmanfm-qt.desktop", local_only=True)
        self.store.catalog = Catalog(sample_entries() + [local])
        self.store._recompute_installed_keys()
        self.assertTrue(self.store.is_installed(local))

    def test_representative_prefers_installed_source(self):
        flathub_ff = self.store.catalog.by_key["flathub:org.mozilla.firefox"]
        rep = self.store.representative(flathub_ff)
        self.assertEqual(rep.key, "dnf:org.mozilla.firefox")

    def test_updates_flow(self):
        result = (
            [{"application_id": "org.videolan.VLC", "ref": "app/org.videolan.VLC/x86_64/stable",
              "origin": "flathub", "version": "3.0.22", "branch": "stable", "arch": "x86_64",
              "download_size": "12.5 MB"}],
            [{"ref": "runtime/org.freedesktop.Platform/x86_64/25.08", "origin": "flathub",
              "download_size": "50 MB", "version": "25.08-3"}],
            [{"ref": "runtime/org.freedesktop.Platform/x86_64/25.08", "installation": "system", "version": "25.08-2"}],
            [{"name": "firefox", "evr": "162.0-1.fc45", "download_size": 98_000_000},
             {"name": "libfoo", "evr": "1.2-1.fc45", "download_size": 1000}],
            "",
        )
        self.store.checking_updates = True
        self.store._apply_updates(result, silent=True)
        self.assertFalse(self.store.checking_updates)
        self.assertEqual(self.store.updates_count, 4)
        fp = self.store.flatpak_updates
        self.assertEqual(fp[0].kind, "flatpak")
        self.assertEqual(fp[0].name, "VLC")
        self.assertEqual(fp[0].new_version, "3.0.22")
        self.assertEqual(fp[0].current_version, "3.0.21")
        self.assertEqual(fp[0].installation, "system")
        self.assertEqual(fp[0].entry_key, "flathub:org.videolan.VLC")
        self.assertEqual(fp[0].size, 12_500_000)
        # runtime con su versión instalada
        rt = [u for u in fp if u.source == "flatpak-runtime"][0]
        self.assertIn("org.freedesktop.Platform", rt.name)
        self.assertEqual(rt.current_version, "25.08-2")
        # DNF: primero la app conocida, después el paquete genérico
        dnf = self.store.dnf_updates
        self.assertEqual([u.pkgname for u in dnf], ["firefox", "libfoo"])
        self.assertEqual(dnf[0].name, "Firefox")
        self.assertEqual(dnf[0].entry_key, "dnf:org.mozilla.firefox")
        self.assertIsNone(dnf[1].entry_key)
        self.assertEqual(self.store.updates_checked_at is not None, True)
        # update_for_entry encuentra la actualización de la entrada instalada
        entry = self.store.catalog.by_key["dnf:org.mozilla.firefox"]
        self.assertIsNotNone(self.store.update_for_entry(entry))
        self.assertIsNone(self.store.update_for_entry(self.store.catalog.by_key["dnf:gimp.desktop"]))

    def test_tasks_queue_and_cancel(self):
        store = self.store
        t1 = Task("flatpak-update", "Actualizando VLC", entry_key="flathub:org.videolan.VLC", short_name="VLC")
        t2 = Task("flatpak-update", "Actualizando Telegram", entry_key="flathub:org.telegram.desktop", short_name="Telegram")
        # Simulamos una tarea en curso para no lanzar procesos reales
        store.current_task = t1
        t1.state = "running"
        store.queue.append(t2)
        store.tasks.extend([t1, t2])
        self.assertIs(store.active_task_for("flathub:org.videolan.VLC"), t1)
        self.assertIs(store.active_task_for("flathub:org.telegram.desktop"), t2)
        self.assertIsNone(store.active_task_for("otra"))
        self.assertEqual(store.queued_count(), 1)
        finished: list[Task] = []
        store.task_finished.connect(finished.append)
        store.cancel_task(t2)
        self.assertEqual(t2.state, "cancelled")
        self.assertEqual(store.queue, [])
        self.assertEqual(len(finished), 1)
        self.assertIsNone(store.active_task_for("flathub:org.telegram.desktop"))

    def test_dnf_info_pick(self):
        items = [
            {"scope": "available", "name": "firefox", "evr": "158.0.1-2.fc45", "repo_id": "fedora",
             "download_size": 95_000_000, "install_size": 307_000_000},
            {"scope": "available", "name": "firefox", "evr": "162.0-1.fc45", "repo_id": "updates",
             "download_size": 98_000_000, "install_size": 314_000_000},
            {"scope": "installed", "name": "firefox", "evr": "158.0.1-2.fc45", "repo_id": "@System",
             "install_size": 310_000_000, "download_size": 0},
        ]
        info = Store._pick_dnf_info("firefox", items)
        self.assertEqual(info["evr"], "162.0-1.fc45")
        self.assertEqual(info["download_size"], 98_000_000)
        self.assertEqual(info["installed_evr"], "158.0.1-2.fc45")
        self.assertEqual(Store._pick_dnf_info("x", [])["name"], "x")


# ---------------------------------------------------------------------------
# Widgets e iconos
# ---------------------------------------------------------------------------


class WidgetHelpersTests(unittest.TestCase):
    def test_elide_lines(self):
        metrics = QFontMetrics(QApplication.instance().font())
        text = "Una descripción bastante larga que no cabe en dos líneas de tarjeta de ninguna manera"
        out = elide_lines(text, metrics, 120, 2)
        lines = out.split("\n")
        self.assertLessEqual(len(lines), 2)
        self.assertTrue(lines[-1].endswith("…"))
        for line in lines:
            self.assertLessEqual(metrics.horizontalAdvance(line), 120)
        self.assertEqual(elide_lines("Corto", metrics, 300, 2), "Corto")
        self.assertEqual(elide_lines("", metrics, 120, 2), "")

    def test_all_icons_render(self):
        for name in icons.DRAWERS:
            pm = icons.pixmap(name, "#2f6ac4", 24)
            self.assertFalse(pm.isNull(), name)
            self.assertEqual((pm.width(), pm.height()), (24, 24), name)

    def test_app_icon(self):
        pm = icons.app_icon_pixmap(64)
        self.assertFalse(pm.isNull())
        self.assertEqual(pm.size().width(), 64)

    def test_theme_name_mapping(self):
        # Cada icono semántico con equivalente en el tema del sistema debe
        # existir también como icono dibujado (respaldo si el tema no lo tiene).
        for name, theme_name in icons.THEME_NAMES.items():
            self.assertIn(name, icons.DRAWERS, name)
            self.assertTrue(theme_name, name)
        # Con el tema de iconos desactivado se usa siempre el dibujo propio.
        from unittest import mock
        with mock.patch.dict(os.environ, {"LXSTORE_NO_THEME_ICONS": "1"}):
            icons.clear_theme_cache()
            self.assertIsNone(icons.theme_pixmap("back", 18))
            pm = icons.pixmap_auto("back", "#222222", 18)
            self.assertFalse(pm.isNull())
            self.assertEqual(pm.deviceIndependentSize().width(), 18.0)
            self.assertEqual(pm.deviceIndependentSize().height(), 18.0)
            ic = icons.icon("back", "#222222", 18)
            self.assertFalse(ic.isNull())
        icons.clear_theme_cache()
        # Con el tema activo (si el entorno lo tiene) nunca se devuelve algo nulo.
        self.assertFalse(icons.pixmap_auto("globe", "#222222", 20).isNull())
        self.assertFalse(icons.icon("open", "#222222", 14, prefer_theme=False).isNull())


class ThemeTests(unittest.TestCase):
    def _theme_with_colors(self, window: str, text: str, accent: str, base: str):
        from lxstore.theme import build_theme
        app = QApplication.instance()
        pal = QPalette()
        pal.setColor(QPalette.ColorRole.Window, QColor(window))
        pal.setColor(QPalette.ColorRole.WindowText, QColor(text))
        pal.setColor(QPalette.ColorRole.Highlight, QColor(accent))
        pal.setColor(QPalette.ColorRole.Base, QColor(base))

        class _FakeApp:
            def palette(self):
                return pal

            def font(self):
                return app.font()

        return build_theme(_FakeApp()), pal

    def test_theme_follows_palette_light_and_dark(self):
        light, pal_light = self._theme_with_colors("#f5f5f7", "#1d1d1f", "#007aff", "#ffffff")
        self.assertFalse(light.is_dark)
        self.assertEqual(light.accent.name(), "#007aff")
        self.assertEqual(light.bg.name(), "#f5f5f7")
        self.assertEqual(light.surface.name(), "#ffffff")
        dark, pal_dark = self._theme_with_colors("#23262d", "#f0f2f5", "#e6611c", "#2d3139")
        self.assertTrue(dark.is_dark)
        self.assertEqual(dark.accent.name(), "#e6611c")
        self.assertEqual(dark.bg.name(), "#23262d")
        # La hoja de estilos usa los colores derivados de la paleta
        self.assertIn("#23262d", dark.qss())
        self.assertIn("#e6611c", dark.qss())
        self.assertNotEqual(light.qss(), dark.qss())
        self.assertNotEqual(light.on_accent.name(), "#000000")
        del pal_light, pal_dark

    def test_hero_gradients_stay_in_accent_family(self):
        import colorsys
        for accent in ("#007aff", "#e6611c", "#2f6ac4", "#2a9d6f", "#9b59b6"):
            theme, _pal = self._theme_with_colors("#f5f5f7", "#1d1d1f", accent, "#ffffff")
            base_h = colorsys.rgb_to_hsv(*(c / 255.0 for c in theme.accent.getRgb()[:3]))[0] * 360.0
            for variant in range(6):
                start, end = theme.hero_colors(variant)
                for color in (start, end):
                    h = colorsys.rgb_to_hsv(*(c / 255.0 for c in color.getRgb()[:3]))[0] * 360.0
                    diff = abs(h - base_h)
                    diff = min(diff, 360.0 - diff)
                    self.assertLessEqual(diff, 25.0, (accent, variant, color.name(), diff))


class LiveThemeTests(unittest.TestCase):
    def test_theme_watcher_rebuilds_window_on_palette_change(self):
        """Al cambiar la paleta del sistema se reconstruye la ventana con el tema nuevo."""
        from PySide6.QtCore import QEventLoop, QTimer
        from PySide6.QtGui import QPalette
        from lxstore.app import create_context, ThemeWatcher
        from lxstore.main_window import MainWindow

        app = QApplication.instance()
        original = QPalette(app.palette())
        ctx = create_context(app)
        self.assertFalse(ctx.theme.is_dark)
        old = MainWindow(ctx)
        holder = {"window": old}
        watcher = ThemeWatcher(app, ctx, holder)
        old.show()
        try:
            dark = QPalette(app.palette())
            for role, value in ((QPalette.ColorRole.Window, "#23262d"),
                                (QPalette.ColorRole.Base, "#2d3139"),
                                (QPalette.ColorRole.WindowText, "#f0f2f5"),
                                (QPalette.ColorRole.Text, "#f0f2f5"),
                                (QPalette.ColorRole.Button, "#23262d"),
                                (QPalette.ColorRole.ButtonText, "#f0f2f5"),
                                (QPalette.ColorRole.Highlight, "#e6611c"),
                                (QPalette.ColorRole.HighlightedText, "#ffffff")):
                dark.setColor(role, QColor(value))
            app.setPalette(dark)
            loop = QEventLoop()
            QTimer.singleShot(1300, loop.quit)
            loop.exec()
            self.assertTrue(ctx.theme.is_dark)
            self.assertEqual(ctx.theme.accent.name(), "#e6611c")
            self.assertIsNot(holder["window"], old)
            self.assertIsNotNone(holder["window"])
            self.assertTrue(holder["window"].isVisible())
            new = holder["window"]
            new.hide()
            new.deleteLater()
            del watcher
        finally:
            app.setPalette(original)
            app.processEvents()
            ctx.store.shutdown(2000)
            settle = QEventLoop()
            QTimer.singleShot(150, settle.quit)
            settle.exec()


if __name__ == "__main__":
    unittest.main()
