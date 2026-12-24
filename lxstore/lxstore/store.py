"""Estado central de la tienda: catálogo, instalaciones, actualizaciones y tareas.

Store es el único punto que habla con Flatpak, RPM y dnf5daemon. La interfaz
se suscribe a sus señales y llama a sus métodos de alto nivel (install,
remove, update_item, update_all, refresh_catalog…).
"""
from __future__ import annotations

import itertools
import json
import os
import re
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Optional

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QThread, QTimer, Signal

from . import backends, motor
from .backends import (
    C_ENV,
    flatpak_available,
    flatpak_available_updates,
    flatpak_installed,
    flatpak_runtime_updates,
    friendly_flatpak_error,
    launch_desktop,
    rpm_installed,
)
from .catalog import Catalog, load_catalog, load_catalog_quick
from . import settings as app_settings
from . import translations
from .models import (
    AppEntry,
    InstalledFlatpak,
    InstalledRpm,
    UpdateItem,
    parallel_map,
    parse_size,
)

PACKAGE_ROOT = str(Path(__file__).resolve().parent.parent)


# ---------------------------------------------------------------------------
# Hilo genérico para llamadas síncronas
# ---------------------------------------------------------------------------


class BackgroundCall(QThread):
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn: Callable[[], Any], parent: Optional[QObject] = None):
        super().__init__(parent)
        self._fn = fn

    def run(self) -> None:  # noqa: D401
        try:
            result = self._fn()
        except Exception as exc:  # pragma: no cover - salvaguarda
            self.failed.emit(str(exc))
            return
        self.done.emit(result)


# ---------------------------------------------------------------------------
# Tareas
# ---------------------------------------------------------------------------


class Task:
    _ids = itertools.count(1)

    def __init__(self, kind: str, title: str, *, entry_key: Optional[str] = None,
                 entry: Optional[AppEntry] = None, cancellable: bool = True,
                 short_name: Optional[str] = None, meta: Optional[dict] = None):
        self.id = next(Task._ids)
        self.kind = kind
        self.title = title
        self.entry_key = entry_key
        self.entry = entry
        self.cancellable = cancellable
        self.meta = dict(meta or {})
        if short_name:
            self.meta.setdefault("short_name", short_name)
        self.status = ""
        self.pct = -1
        self.state = "queued"      # queued | running | done | failed | cancelled
        self.message = ""
        self.cancelled = False


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------

_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[=>]")
_EVR_SPLIT = re.compile(r"(\d+)")


def _evr_key(evr: str) -> tuple:
    """Clave de ordenación aproximada para cadenas EVR de RPM."""
    if not evr:
        return ()
    epoch = 0
    if ":" in evr:
        head, evr = evr.split(":", 1)
        try:
            epoch = int(head)
        except ValueError:
            epoch = 0
    parts = [int(p) if p.isdigit() else p for p in _EVR_SPLIT.split(evr) if p != ""]
    return (epoch, tuple(parts))


def clean_terminal_text(text: str) -> str:
    text = _ANSI_RE.sub("", text)
    return text.replace("\u2026", "…").strip()


def _helper_env() -> dict:
    env = dict(C_ENV)
    env["PYTHONPATH"] = PACKAGE_ROOT + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    env["PYTHONIOENCODING"] = "utf-8"
    env["TITAN_IDIOMA"] = os.environ.get("LC_ALL") or os.environ.get("LANG") or ""   # C_ENV lo pisa
    return env


def run_helper_sync(args: list[str], timeout: float = 40) -> tuple[bool, list[dict], str]:
    """Ejecuta el ayudante del motor de forma síncrona (para hilos de trabajo).

    Devuelve (ok, eventos, error).
    """
    proc = backends.run_cmd([sys.executable, "-m", motor.AYUDANTE, *args],
                            timeout=timeout, env=_helper_env())
    events: list[dict] = []
    for line in proc.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            events.append(json.loads(line))
        except ValueError:
            continue
    error = ""
    for ev in reversed(events):
        if ev.get("event") == "done":
            error = "" if ev.get("ok") else str(ev.get("message") or "")
            break
    if proc.returncode != 0 and not error:
        error = clean_terminal_text(proc.stderr.splitlines()[-1]) if proc.stderr.strip() else f"Error del ayudante de {motor.GESTOR}"
    if proc.returncode == 124:
        error = f"Tiempo de espera agotado al consultar los repositorios de {motor.DISTRO}."
    ok = proc.returncode == 0 and not any(ev.get("event") == "done" and not ev.get("ok") for ev in events)
    return ok, events, error


def _parse_flatpak_size(row: dict, *keys: str) -> int:
    for key in keys:
        if row.get(key):
            size = parse_size(str(row[key]))
            if size:
                return size
    return 0


# ---------------------------------------------------------------------------
# Store
# ---------------------------------------------------------------------------


class Store(QObject):
    catalog_loading = Signal(bool)
    catalog_progress = Signal(str)
    catalog_ready = Signal()
    state_changed = Signal()
    updates_checking = Signal(bool)
    task_added = Signal(object)
    task_started = Signal(object)
    task_updated = Signal(object)
    task_finished = Signal(object)
    toast = Signal(str, str)
    key_requested = Signal(object, dict)   # (tarea, datos de la clave GPG por confirmar)

    def __init__(self, parent: Optional[QObject] = None):
        super().__init__(parent)
        self.catalog: Optional[Catalog] = None
        self.catalog_loading_flag = False
        self.flatpak_installed: dict[str, InstalledFlatpak] = {}
        self.rpm_installed: dict[str, InstalledRpm] = {}
        self.flatpak_runtimes: list[dict] = []
        self.installed_keys: set[str] = set()
        self.flatpak_updates: list[UpdateItem] = []
        self.dnf_updates: list[UpdateItem] = []
        self.updates_checked_at: Optional[datetime] = None
        self.checking_updates = False
        self.updates_error = ""          # por qué falló la última comprobación (vacío = bien)

        self.tasks: list[Task] = []
        self.queue: list[Task] = []      # tareas en espera (además de la activa)
        self.current_task: Optional[Task] = None
        self._proc: Optional[QProcess] = None
        self._proc_buf = ""
        self._proc_tail = ""
        self._proc_done_cb: Optional[Callable[[bool, str], None]] = None
        self._helper_events: dict[str, Any] = {}
        self._threads: set[BackgroundCall] = set()
        self._dnf_info_cache: dict[str, dict] = {}
        self._dnf_info_waiters: dict[str, list[Callable[[dict], None]]] = {}
        self._permissions_cache: dict[str, str] = {}
        self._updates_timer = QTimer(self)
        self._updates_timer.setSingleShot(True)
        self._updates_timer.setInterval(450)
        self._updates_timer.timeout.connect(lambda: self.check_updates(silent=True))
        self._refresh_after_catalog = False

        self.has_flatpak = flatpak_available()
        self.has_dnf = any(backends.shutil_which(p) for p in motor.PROGRAMAS)
        self._flatpak_has_dnf_helper = True

    # ------------------------------------------------------------------
    # Hilos
    # ------------------------------------------------------------------
    def _spawn(self, fn: Callable[[], Any], on_done: Callable[[Any], None],
               on_failed: Optional[Callable[[str], None]] = None) -> BackgroundCall:
        thread = BackgroundCall(fn, self)
        self._threads.add(thread)

        def cleanup() -> None:
            self._threads.discard(thread)
            thread.deleteLater()

        thread.done.connect(on_done)
        thread.done.connect(lambda *_: cleanup())
        if on_failed is not None:
            thread.failed.connect(on_failed)
        else:
            thread.failed.connect(lambda msg: self.toast.emit(msg, "error"))
        thread.failed.connect(lambda *_: cleanup())
        thread.start()
        return thread

    # ------------------------------------------------------------------
    # Catálogo
    # ------------------------------------------------------------------
    def start(self) -> None:
        # Primero mostramos la caché local sin validar (inicio instantáneo) y
        # después validamos/recargamos el catálogo en segundo plano.
        if self.catalog is not None:
            self.load_catalog(force=False)
            return
        self.catalog_progress.emit("Cargando el catálogo de aplicaciones…")

        def quick_done(catalog) -> None:
            if catalog is not None and self.catalog is None:
                self.catalog = catalog
                self._recompute_installed_keys()
                self.catalog_loading.emit(False)
                self.catalog_ready.emit()
                self.state_changed.emit()
                self.refresh_installed(then=self._after_catalog_installed)
            self.load_catalog(force=False)

        self._spawn(load_catalog_quick, quick_done,
                    lambda msg: self.load_catalog(force=False))

    def load_catalog(self, force: bool = False) -> None:
        if self.catalog_loading_flag:
            return
        self.catalog_loading_flag = True
        self.catalog_loading.emit(True)
        self.catalog_progress.emit("Cargando el catálogo de aplicaciones…")

        def work() -> Catalog:
            return load_catalog(progress=lambda msg: self.catalog_progress.emit(msg), force=force)

        self._spawn(work, lambda catalog: self._on_catalog_loaded(catalog, force),
                    lambda msg: self._on_catalog_failed(msg))

    def _on_catalog_loaded(self, catalog: Catalog, reloaded: bool = False) -> None:
        self.catalog_loading_flag = False
        self.catalog = catalog
        self._dnf_info_cache.clear()
        self._recompute_installed_keys()
        self.catalog_loading.emit(False)
        self.catalog_ready.emit()
        self.state_changed.emit()
        self.refresh_installed(then=self._after_catalog_installed)

    def _on_catalog_failed(self, message: str) -> None:
        self.catalog_loading_flag = False
        self.catalog_loading.emit(False)
        self.toast.emit(f"No se pudo cargar el catálogo: {message}", "error")

    def _after_catalog_installed(self) -> None:
        if not app_settings.get_bool("auto_check_updates", True):
            self.updates_checking.emit(False)
            self.state_changed.emit()
            return
        self.check_updates(silent=True)

    # ------------------------------------------------------------------
    # Estado de instalación
    # ------------------------------------------------------------------
    def refresh_installed(self, then: Optional[Callable[[], None]] = None) -> None:
        def work():
            fp = flatpak_installed() if self.has_flatpak else {}
            rp = rpm_installed()
            return fp, rp

        def apply(result) -> None:
            fp, rp = result
            self.flatpak_installed = fp
            self.rpm_installed = rp
            self._recompute_installed_keys()
            self.state_changed.emit()
            if then is not None:
                then()

        self._spawn(work, apply, lambda msg: self.toast.emit(f"No se pudo leer el estado del sistema: {msg}", "error"))

    def _recompute_installed_keys(self) -> None:
        keys: set[str] = set()
        catalog = self.catalog
        if catalog is None:
            self.installed_keys = keys
            return
        fp = self.flatpak_installed
        rp = self.rpm_installed
        for entry in catalog.entries:
            if entry.local_only:
                # Proviene de un .desktop presente en el sistema: está instalada.
                keys.add(entry.key)
            elif entry.source == "dnf":
                if entry.pkgname and entry.pkgname in rp:
                    keys.add(entry.key)
            else:
                inst = fp.get(entry.app_id)
                if inst is not None and (not inst.origin or not entry.remote or inst.origin == entry.remote):
                    keys.add(entry.key)
        self.installed_keys = keys

    def is_installed(self, entry: Optional[AppEntry]) -> bool:
        return entry is not None and entry.key in self.installed_keys

    def installed_info(self, entry: AppEntry):
        if entry.key not in self.installed_keys:
            return None
        if entry.source == "dnf":
            return self.rpm_installed.get(entry.pkgname or "")
        return self.flatpak_installed.get(entry.app_id)

    def installed_version(self, entry: AppEntry) -> str:
        info = self.installed_info(entry)
        if info is None:
            return ""
        if isinstance(info, InstalledFlatpak):
            return info.version
        return info.evr

    def installed_installation(self, entry: AppEntry) -> str:
        info = self.installed_info(entry)
        if isinstance(info, InstalledFlatpak):
            return info.installation or "system"
        return "system"

    def installed_entries(self) -> list[AppEntry]:
        """Aplicaciones instaladas (entradas del catálogo), ordenadas por nombre."""
        if self.catalog is None:
            return []
        entries = [e for e in self.catalog.entries if e.key in self.installed_keys]
        entries.sort(key=lambda e: (e.name.casefold(), e.source))
        return entries

    def resolve_group(self, group_key: str) -> Optional[AppEntry]:
        if self.catalog is None:
            return None
        return self.catalog.resolve_group(group_key, self.installed_keys)

    def representative(self, entry: AppEntry) -> AppEntry:
        if self.catalog is None:
            return entry
        return self.catalog.representative(entry, self.installed_keys)

    def entry_for_key(self, key: Optional[str]) -> Optional[AppEntry]:
        if not key or self.catalog is None:
            return None
        return self.catalog.by_key.get(key)

    def category_entries(self, category_id: str) -> list[AppEntry]:
        if self.catalog is None:
            return []
        return self.catalog.category_entries(category_id, self.installed_keys)

    # ------------------------------------------------------------------
    # Actualizaciones
    # ------------------------------------------------------------------
    @property
    def updates_count(self) -> int:
        return len(self.flatpak_updates) + len(self.dnf_updates)

    def all_updates(self) -> list[UpdateItem]:
        return [*self.flatpak_updates, *self.dnf_updates]

    def check_updates(self, silent: bool = False) -> None:
        if self.checking_updates:
            return
        self.checking_updates = True
        self.updates_checking.emit(True)

        def work():
            # Las consultas son independientes: las lanzamos en paralelo para
            # que la comprobación de actualizaciones sea más rápida.
            cached = bool(silent)

            def flatpak_apps() -> list[dict]:
                return flatpak_available_updates(cached=cached) if self.has_flatpak else []

            def flatpak_runtimes() -> tuple[list[dict], list[dict]]:
                if not self.has_flatpak:
                    return [], []
                runtimes = flatpak_runtime_updates(cached=cached)
                installed_rt: list[dict] = []
                if runtimes:
                    proc = backends.run_cmd([
                        "flatpak", "list", "--runtime", "--json",
                        "--columns=ref,installation,name,version,branch,arch,size,active,latest",
                    ], timeout=30)
                    try:
                        installed_rt = json.loads(proc.stdout) if proc.returncode == 0 and proc.stdout.strip() else []
                    except ValueError:
                        installed_rt = []
                return runtimes, installed_rt

            def dnf_upgrades() -> tuple[list[dict], str]:
                if not (self.has_dnf and self._flatpak_has_dnf_helper):
                    return [], ""
                ok, events, error = run_helper_sync(["upgrades"], timeout=35)
                if not ok:
                    return [], error
                for ev in events:
                    if ev.get("event") == "result":
                        return ev.get("items") or [], ""
                return [], ""

            def safe(fn):
                try:
                    return True, fn()
                except Exception as exc:  # noqa: BLE001
                    return False, str(exc)

            jobs = [flatpak_apps, flatpak_runtimes, dnf_upgrades]
            outcomes = parallel_map(safe, jobs, max_workers=3)

            ok_apps, apps_value = outcomes[0]
            fp_apps = apps_value if ok_apps else []
            ok_rts, rts_value = outcomes[1]
            fp_runtimes, fp_runtime_installed = rts_value if ok_rts else ([], [])
            ok_dnf, dnf_value = outcomes[2]
            if ok_dnf:
                dnf_rows, dnf_error = dnf_value
            else:
                dnf_rows, dnf_error = [], str(dnf_value)
            if not ok_apps and not ok_rts and not ok_dnf:
                raise RuntimeError(str(apps_value))
            fp_error = "" if ok_apps and ok_rts else str(rts_value if ok_apps else apps_value)
            return fp_apps, fp_runtimes, fp_runtime_installed, dnf_rows, dnf_error, fp_error

        self._spawn(work, lambda res: self._apply_updates(res, silent),
                    lambda msg: self._updates_failed(msg, silent))

    def _updates_failed(self, message: str, silent: bool) -> None:
        self.checking_updates = False
        self.updates_error = message or "Error desconocido."
        self.updates_checking.emit(False)
        self.state_changed.emit()
        if not silent:
            self.toast.emit(f"No se pudieron comprobar las actualizaciones: {message}", "error")

    def _match_catalog_entry(self, *, app_id: Optional[str] = None, pkgname: Optional[str] = None,
                             remote: Optional[str] = None) -> Optional[AppEntry]:
        catalog = self.catalog
        if catalog is None:
            return None
        if app_id:
            source = "flathub" if remote == "flathub" else ("fedora-flatpak" if remote == "fedora" else (remote or ""))
            entry = catalog.by_key.get(f"{source}:{app_id}")
            if entry is not None:
                return entry
            for entry in catalog.entries:
                if entry.is_flatpak and entry.app_id == app_id:
                    return entry
            return None
        if pkgname:
            for entry in catalog.by_source.get("dnf", []):
                if entry.pkgname == pkgname:
                    return entry
        return None

    def _apply_updates(self, result, silent: bool) -> None:
        fp_apps, fp_runtimes, fp_runtime_installed, dnf_rows, dnf_error, *rest = result
        fp_error = rest[0] if rest else ""
        self.checking_updates = False
        flatpak_updates: list[UpdateItem] = []
        seen_fp: set[str] = set()

        # 1) Aplicaciones Flatpak con actualización
        for row in fp_apps:
            app_id = str(row.get("application_id") or row.get("application") or "")
            if not app_id or app_id in seen_fp:
                continue
            seen_fp.add(app_id)
            origin = str(row.get("origin") or "")
            inst = self.flatpak_installed.get(app_id)
            entry = self._match_catalog_entry(app_id=app_id, remote=origin)
            size = _parse_flatpak_size(row, "download_size", "download-size")
            new_version = str(row.get("version") or "")
            if entry is not None and not new_version:
                new_version = entry.version
            flatpak_updates.append(UpdateItem(
                key=f"fp-app:{row.get('ref') or app_id}",
                kind="flatpak",
                name=entry.name if entry is not None else (str(row.get("name") or app_id)),
                source=(entry.source if entry is not None else
                        ("flathub" if origin == "flathub" else "fedora-flatpak")),
                current_version=inst.version if inst is not None else "",
                new_version=new_version,
                size=size,
                ref=str(row.get("ref") or (f"app/{app_id}/{row.get('arch') or 'x86_64'}/{row.get('branch') or 'stable'}")),
                installation=(inst.installation if inst is not None else "system"),
                entry_key=entry.key if entry is not None else None,
                icon_path=entry.icon_path if entry is not None else None,
                icon_name=entry.icon_name if entry is not None else None,
                app_id=app_id,
            ))

        # 2) Runtimes / extensiones Flatpak con actualización
        installed_rt = {str(r.get("ref") or ""): r for r in fp_runtime_installed}
        for row in fp_runtimes:
            ref = str(row.get("ref") or "")
            if not ref or ref.startswith("runtime/"):
                pass
            else:
                continue
            inst_row = installed_rt.get(ref, {})
            origin = str(row.get("origin") or inst_row.get("origin") or "")
            label = ref[len("runtime/"):] if ref.startswith("runtime/") else ref
            parts = label.split("/")
            nice_name = f"{parts[0]} ({parts[-1]})" if len(parts) >= 3 else label
            flatpak_updates.append(UpdateItem(
                key=f"fp-rt:{ref}",
                kind="flatpak",
                name=nice_name,
                source="flatpak-runtime",
                current_version=str(inst_row.get("version") or ""),
                new_version=str(row.get("version") or ""),
                size=_parse_flatpak_size(row, "download_size", "download-size"),
                ref=ref,
                installation=str(inst_row.get("installation") or "system"),
                app_id=None,
            ))

        # 3) Paquetes DNF actualizables
        dnf_updates: list[UpdateItem] = []
        for row in dnf_rows:
            name = str(row.get("name") or "")
            if not name:
                continue
            installed = self.rpm_installed.get(name)
            entry = self._match_catalog_entry(pkgname=name)
            try:
                size = int(row.get("download_size") or 0)
            except (TypeError, ValueError):
                size = 0
            dnf_updates.append(UpdateItem(
                key=f"dnf:{name}",
                kind="dnf",
                name=entry.name if entry is not None else name,
                source="dnf",
                current_version=installed.evr if installed is not None else "",
                new_version=str(row.get("evr") or ""),
                size=size,
                pkgname=name,
                entry_key=entry.key if entry is not None else None,
                icon_path=entry.icon_path if entry is not None else None,
                icon_name=entry.icon_name if entry is not None else None,
            ))

        # Orden: apps Flatpak conocidas, runtimes, apps Fedora conocidas, resto de paquetes
        catalog = self.catalog

        def fp_key(item: UpdateItem):
            if item.entry_key and catalog is not None:
                entry = catalog.by_key.get(item.entry_key)
                return (0, catalog.popular_rank(entry) if entry else 5000, item.name.casefold())
            return (1, 0, item.name.casefold())

        def dnf_key(item: UpdateItem):
            if item.entry_key and catalog is not None:
                entry = catalog.by_key.get(item.entry_key)
                return (0, catalog.popular_rank(entry) if entry else 5000, item.name.casefold())
            return (1, 0, item.name.casefold())

        flatpak_apps = sorted([u for u in flatpak_updates if u.source != "flatpak-runtime"], key=fp_key)
        flatpak_rts = sorted([u for u in flatpak_updates if u.source == "flatpak-runtime"], key=lambda u: u.name.casefold())
        dnf_sorted = sorted(dnf_updates, key=dnf_key)

        # Si un origen no ha respondido, conservamos lo último que se supo de él.
        if not fp_error:
            self.flatpak_updates = flatpak_apps + flatpak_rts
        if not dnf_error:
            self.dnf_updates = dnf_sorted
        self.updates_error = "\n".join(
            f"{name}: {err}" for name, err in (("Flatpak", fp_error), (motor.DISTRO, dnf_error)) if err)
        self.updates_checked_at = datetime.now()
        self.updates_checking.emit(False)
        self.state_changed.emit()
        if not silent and self.updates_error:
            self.toast.emit("No se han podido comprobar todas las actualizaciones.", "error")
        # Si el usuario está viendo la página de actualizaciones, la señal
        # state_changed ya la hace reconstruirse.

    def update_for_entry(self, entry: AppEntry) -> Optional[UpdateItem]:
        for item in self.all_updates():
            if item.entry_key == entry.key:
                return item
        return None

    # ------------------------------------------------------------------
    # Información extra de paquetes DNF (bajo demanda)
    # ------------------------------------------------------------------
    def get_flatpak_permissions(self, app_id: str, installation: str, cache_key: str,
                                callback: Callable[[str], None]) -> None:
        """Consulta (en hilo) los permisos de una app Flatpak instalada."""
        key = f"{installation}:{app_id}"
        cached = self._permissions_cache.get(key)
        if cached is not None:
            callback(cached)
            return

        def work() -> str:
            return backends.flatpak_permissions(app_id, installation)

        def done(text: str) -> None:
            value = text or ""
            self._permissions_cache[key] = value
            callback(value)

        self._spawn(work, done, lambda _msg: callback(""))

    def translate_entry_async(self, entry: AppEntry,
                              callback: Callable[[str, Optional[dict]], None]) -> None:
        """Traduce una ficha en segundo plano y devuelve (clave, traducción|None)."""
        cached = translations.cached(entry)
        if cached is not None:
            callback(entry.key, cached)
            return

        def work() -> dict:
            return translations.translate_entry(entry)

        def done(data: dict) -> None:
            callback(entry.key, data)

        self._spawn(work, done, lambda _msg: callback(entry.key, None))

    # ------------------------------------------------------------------
    # Herramienta de paquetes del sistema (RPM / dnf5)
    # ------------------------------------------------------------------
    def search_system_packages(self, pattern: str,
                               callback: Callable[[list[dict], str], None]) -> None:
        def work():
            ok, events, error = run_helper_sync(["search", pattern], timeout=60)
            items: list[dict] = []
            for ev in events:
                if ev.get("event") == "result":
                    items = ev.get("items") or []
                    break
            return items, ("" if ok else (error or "No se pudo buscar en los repositorios."))

        self._spawn(work, lambda res: callback(*res),
                    lambda msg: callback([], msg or "No se pudo buscar en los repositorios."))

    def list_installed_packages(self, callback: Callable[[list[dict], str], None]) -> None:
        def work():
            ok, events, error = run_helper_sync(["installed"], timeout=40)
            items: list[dict] = []
            for ev in events:
                if ev.get("event") == "result":
                    items = ev.get("items") or []
                    break
            return items, ("" if ok else (error or "No se pudo leer la lista de paquetes instalados."))

        self._spawn(work, lambda res: callback(*res),
                    lambda msg: callback([], msg or "No se pudo leer la lista de paquetes instalados."))

    def preview_remove_names(self, names: list[str],
                             callback: Callable[[list[str], str], None]) -> None:
        names = [n for n in names if n]
        if not names:
            callback([], "")
            return

        def work():
            ok, events, error = run_helper_sync(["preview-remove", *names], timeout=60)
            items = next((ev.get("items") or [] for ev in events if ev.get("event") == "result"), [])
            extra = sorted({str(i.get("name")) for i in items} - set(names) - {""})
            return extra, ("" if ok else (error or f"No se pudo consultar a {motor.DISTRO}."))

        self._spawn(work, lambda res: callback(*res),
                    lambda msg: callback([], msg or f"No se pudo consultar a {motor.DISTRO}."))

    def install_system_packages(self, names: list[str]) -> None:
        names = [n for n in names if n]
        if not names:
            return
        short = names[0] if len(names) == 1 else f"{len(names)} paquetes"
        self._enqueue(Task("dnf-install", f"Instalando {short}", short_name=short,
                           cancellable=False, meta={"specs": names}))

    def remove_system_packages(self, names: list[str]) -> None:
        names = [n for n in names if n]
        if not names:
            return
        short = names[0] if len(names) == 1 else f"{len(names)} paquetes"
        self._enqueue(Task("dnf-remove", f"Desinstalando {short}", short_name=short,
                           cancellable=False, meta={"specs": names}))

    def upgrade_system_packages(self, names: list[str]) -> None:
        names = [n for n in names if n]
        if not names:
            return
        short = names[0] if len(names) == 1 else f"{len(names)} paquetes"
        self._enqueue(Task("dnf-upgrade", f"Actualizando {short}", short_name=short,
                           cancellable=False, meta={"specs": names}))

    def upgrade_all_system_packages(self) -> None:
        self._enqueue(Task("dnf-upgrade-all", f"Actualizando el sistema {motor.DISTRO}",
                           cancellable=False, short_name=f"Sistema {motor.DISTRO}"))

    def refresh_system_repositories(self) -> None:
        self._enqueue(Task("dnf-refresh", f"Actualizando repositorios de {motor.DISTRO}",
                           cancellable=False, short_name=f"Repositorios de {motor.DISTRO}"))

    def undo_system_transaction(self, tx_id: int) -> None:
        self._enqueue(Task("dnf-history-undo", f"Revirtiendo transacción {tx_id}",
                           short_name=f"Transacción {tx_id}", cancellable=False,
                           meta={"specs": [str(tx_id)]}))

    def system_history(self, callback: Callable[[list[dict], str], None]) -> None:
        def work():
            if motor.ES_APT:
                ok, events, error = run_helper_sync(["history"], timeout=25)
                rows = next((ev.get("items") or [] for ev in events if ev.get("event") == "result"), [])
                return rows, ("" if ok else error)
            proc = backends.run_cmd(["dnf5", "history", "list", "--json"], timeout=25, env=C_ENV)
            if proc.returncode != 0:
                err = (proc.stderr or "").strip().splitlines()
                return [], (err[-1] if err else f"No se pudo leer el historial de {motor.GESTOR}.")
            try:
                data = json.loads(proc.stdout or "[]")
            except ValueError:
                return [], f"El historial de {motor.GESTOR} no devolvió datos válidos."
            return (data if isinstance(data, list) else []), ""

        self._spawn(work, lambda res: callback(*res),
                    lambda msg: callback([], msg or f"No se pudo leer el historial de {motor.GESTOR}."))

    def system_history_info(self, tx_id: int,
                            callback: Callable[[dict, str], None]) -> None:
        def work():
            if motor.ES_APT:
                ok, events, error = run_helper_sync(["history-info", str(tx_id)], timeout=25)
                rows = next((ev.get("items") or [] for ev in events if ev.get("event") == "result"), [])
                return (rows[0] if rows else {}), ("" if ok else error)
            proc = backends.run_cmd(["dnf5", "history", "info", str(tx_id), "--json"],
                                    timeout=25, env=C_ENV)
            if proc.returncode != 0:
                err = (proc.stderr or "").strip().splitlines()
                return {}, (err[-1] if err else "No se pudo leer la transacción.")
            try:
                data = json.loads(proc.stdout or "[]")
            except ValueError:
                return {}, "La transacción no devolvió datos válidos."
            if isinstance(data, list) and data:
                return data[0], ""
            return {}, "No se encontró la transacción."

        self._spawn(work, lambda res: callback(*res),
                    lambda msg: callback({}, msg or "No se pudo leer la transacción."))

    def get_dnf_info(self, pkgname: str, callback: Callable[[dict], None]) -> None:
        if not pkgname:
            callback({})
            return
        cached = self._dnf_info_cache.get(pkgname)
        if cached is not None:
            callback(cached)
            return
        waiters = self._dnf_info_waiters.get(pkgname)
        if waiters is not None:
            waiters.append(callback)
            return
        self._dnf_info_waiters[pkgname] = [callback]

        def work():
            ok, events, _err = run_helper_sync(["info", pkgname], timeout=30)
            items: list[dict] = []
            if ok:
                for ev in events:
                    if ev.get("event") == "result":
                        items = ev.get("items") or []
                        break
            return items

        def done(items) -> None:
            info = self._pick_dnf_info(pkgname, items)
            self._dnf_info_cache[pkgname] = info
            for cb in self._dnf_info_waiters.pop(pkgname, []):
                try:
                    cb(info)
                except RuntimeError:
                    pass

        def failed(_msg: str) -> None:
            info = self._pick_dnf_info(pkgname, [])
            self._dnf_info_cache[pkgname] = info
            for cb in self._dnf_info_waiters.pop(pkgname, []):
                try:
                    cb(info)
                except RuntimeError:
                    pass

        self._spawn(work, done, failed)

    def preview_remove(self, entry: AppEntry, callback: Callable[[list[str], str], None]) -> None:
        """Consulta qué otros paquetes se irían con este: callback(nombres, error)."""
        def work():
            ok, events, error = run_helper_sync(["preview-remove", entry.pkgname or ""], timeout=40)
            items = next((ev.get("items") or [] for ev in events if ev.get("event") == "result"), [])
            return ([] if not ok else sorted({str(i.get("name")) for i in items} - {entry.pkgname, ""}),
                    "" if ok else (error or f"No se pudo consultar a {motor.DISTRO}."))

        self._spawn(work, lambda res: callback(*res), lambda msg: callback([], msg))

    @staticmethod
    def _pick_dnf_info(pkgname: str, items: list[dict]) -> dict:
        info: dict[str, Any] = {"name": pkgname}
        available = [it for it in items
                     if str(it.get("scope")) == "available" and it.get("repo_id") not in (None, "", "@System")]
        installed = [it for it in items if str(it.get("scope")) == "installed" or it.get("repo_id") == "@System"]

        def score(it: dict):
            return (_evr_key(str(it.get("evr") or "")),)
        if available:
            best = sorted(available, key=score)[-1]
            info["evr"] = str(best.get("evr") or "")
            info["download_size"] = int(best.get("download_size") or 0)
            info["install_size"] = int(best.get("install_size") or 0)
            info["repo_id"] = str(best.get("repo_id") or "")
            info["summary"] = str(best.get("summary") or "")
            info["arch"] = str(best.get("arch") or "")
            for field in ("description", "license", "url"):
                info[field] = str(best.get(field) or "")
        if installed:
            inst = installed[0]
            info["installed_evr"] = str(inst.get("evr") or "")
            info["installed_size"] = int(inst.get("install_size") or 0)
            for field in ("summary", "arch", "description", "license", "url", "repo_id"):
                if not info.get(field):
                    info[field] = str(inst.get(field) or "")
        return info

    # ------------------------------------------------------------------
    # Tareas: consulta y encolado
    # ------------------------------------------------------------------
    def active_task_for(self, key: Optional[str]) -> Optional[Task]:
        if not key:
            return None
        if self.current_task is not None and self.current_task.entry_key == key:
            return self.current_task
        for task in self.queue:
            if task.entry_key == key:
                return task
        return None

    def queued_count(self) -> int:
        return len(self.queue)

    def _enqueue(self, task: Task) -> Task:
        self.tasks.append(task)
        self.task_added.emit(task)
        if self.current_task is None:
            self._start_task(task)
        else:
            self.queue.append(task)
        return task

    def _start_task(self, task: Task) -> None:
        self.current_task = task
        task.state = "running"
        task.status = "Iniciando…"
        self.task_started.emit(task)
        self.task_updated.emit(task)
        QTimer.singleShot(0, lambda t=task: self._run_task(t))

    # ------------------------------------------------------------------
    # Acciones de alto nivel
    # ------------------------------------------------------------------
    def install(self, entry: AppEntry) -> None:
        if self.active_task_for(entry.key) is not None or self.is_installed(entry):
            return
        if entry.source == "dnf":
            if not entry.pkgname:
                self.toast.emit(f"Esta aplicación no tiene un paquete de {motor.DISTRO} asociado.", "error")
                return
            task = Task("dnf-install", f"Instalando {entry.name}", entry_key=entry.key, entry=entry,
                        short_name=entry.name, meta={"specs": [entry.pkgname]})
        else:
            remote = entry.remote or "flathub"
            task = Task("flatpak-install", f"Instalando {entry.name}", entry_key=entry.key, entry=entry,
                        short_name=entry.name,
                        meta={"app_id": entry.app_id, "ref": entry.flatpak_ref, "remote": remote})
        self._enqueue(task)

    def remove(self, entry: AppEntry, delete_data: bool = False) -> None:
        if self.active_task_for(entry.key) is not None or not self.is_installed(entry):
            return
        if entry.source == "dnf":
            task = Task("dnf-remove", f"Desinstalando {entry.name}", entry_key=entry.key, entry=entry,
                        short_name=entry.name, meta={"specs": [entry.pkgname]})
        else:
            inst = self.flatpak_installed.get(entry.app_id)
            ref = inst.ref if inst is not None and inst.ref else entry.flatpak_ref
            installation = inst.installation if inst is not None else "system"
            task = Task("flatpak-remove", f"Desinstalando {entry.name}", entry_key=entry.key, entry=entry,
                        short_name=entry.name,
                        meta={"app_id": entry.app_id, "ref": ref, "installation": installation,
                              "delete_data": bool(delete_data)})
        self._enqueue(task)

    def update_item(self, item: UpdateItem) -> None:
        if self.active_task_for(item.key) is not None:
            return
        if item.kind == "flatpak":
            task = Task("flatpak-update", f"Actualizando {item.name}", entry_key=item.key,
                        short_name=item.name,
                        meta={"ref": item.ref, "installation": item.installation or "system",
                              "app_id": item.app_id})
        else:
            if not item.pkgname:
                return
            task = Task("dnf-upgrade", f"Actualizando {item.name}", entry_key=item.key,
                        short_name=item.name, meta={"specs": [item.pkgname]})
        self._enqueue(task)

    def update_all(self) -> None:
        if self.current_task is not None or self.queue:
            # Evitamos duplicar una actualización completa ya en marcha.
            busy = any(t.kind in ("flatpak-update-all", "dnf-upgrade-all") for t in
                       ([self.current_task] if self.current_task else []) + self.queue)
            if busy:
                return
        if any(u.kind == "flatpak" for u in self.flatpak_updates):
            self._enqueue(Task("flatpak-update-all", "Actualizando Flatpak",
                               cancellable=True, short_name="Flatpak"))
        if any(u.kind == "dnf" for u in self.dnf_updates):
            self._enqueue(Task("dnf-upgrade-all", f"Actualizando el sistema {motor.DISTRO}",
                               cancellable=True, short_name=motor.DISTRO))

    def refresh_catalog(self) -> None:
        if any(t.kind == "catalog-refresh" for t in
               ([self.current_task] if self.current_task else []) + self.queue):
            self.toast.emit("El catálogo ya se está actualizando.", "info")
            return
        self._enqueue(Task("catalog-refresh", "Actualizando catálogo", cancellable=False))

    def launch(self, entry: AppEntry) -> None:
        ok, error = launch_desktop(entry.launch_desktop_id)
        if not ok:
            self.toast.emit(error, "error")

    def cancel_task(self, task: Optional[Task]) -> None:
        if task is None:
            return
        if task.state == "queued":
            task.cancelled = True
            task.state = "cancelled"
            task.message = "Operación cancelada."
            if task in self.queue:
                self.queue.remove(task)
            self.task_finished.emit(task)
            return
        if task is self.current_task and task.state == "running":
            if task.meta.get("committing"):
                self.toast.emit(f"{motor.DISTRO} ya está aplicando los cambios; hay que esperar a que termine.", "info")
                return
            task.cancelled = True
            if self._proc is not None:
                task.status = "Cancelando…"
                self.task_updated.emit(task)
                self._proc.terminate()
                QTimer.singleShot(2500, lambda p=self._proc: self._force_kill(p))

    def _force_kill(self, proc: Optional[QProcess]) -> None:
        task = self.current_task
        if task is not None and task.meta.get("committing"):
            return   # matar el proceso ahora dejaría paquetes a medio instalar
        if proc is not None and proc is self._proc and proc.state() != QProcess.ProcessState.NotRunning:
            proc.kill()

    # ------------------------------------------------------------------
    # Ejecución de tareas
    # ------------------------------------------------------------------
    def _run_task(self, task: Task) -> None:
        if task is not self.current_task:
            return
        if task.cancelled:   # cancelada antes de arrancar: hay que cerrarla para que siga la cola
            self._finish_task(task, False, "Operación cancelada.")
            return
        kind = task.kind
        if kind == "flatpak-install":
            args = ["install", "-y", "--system", task.meta.get("remote") or "flathub", task.meta["ref"]]
            self._start_flatpak(task, args)
        elif kind == "flatpak-remove":
            args = ["uninstall", "-y", "--user" if task.meta.get("installation") == "user" else "--system"]
            if task.meta.get("delete_data"):
                args.append("--delete-data")
            args.append(task.meta["ref"])
            self._start_flatpak(task, args)
        elif kind == "flatpak-update":
            args = ["update", "-y", "--user" if task.meta.get("installation") == "user" else "--system",
                    task.meta["ref"]]
            self._start_flatpak(task, args)
        elif kind == "flatpak-update-all":
            self._start_flatpak(task, ["update", "-y"])
        elif kind == "dnf-install":
            self._start_dnf_transaction(task, "install", task.meta.get("specs") or [])
        elif kind == "dnf-remove":
            self._start_dnf_transaction(task, "remove", task.meta.get("specs") or [])
        elif kind == "dnf-upgrade":
            self._start_dnf_transaction(task, "upgrade", task.meta.get("specs") or [])
        elif kind == "dnf-upgrade-all":
            self._start_dnf_transaction(task, "upgrade-all", [])
        elif kind == "dnf-refresh":
            self._start_dnf_transaction(task, "refresh", [])
        elif kind == "dnf-history-undo":
            self._start_dnf_transaction(task, "history-undo", task.meta.get("specs") or [])
        elif kind == "catalog-refresh":
            self._start_catalog_refresh(task)
        else:  # pragma: no cover
            self._finish_task(task, False, f"Tipo de tarea desconocido: {kind}")

    def _new_process(self, program: str, args: list[str], *, merged: bool, env: dict) -> QProcess:
        proc = QProcess(self)
        proc.setProgram(program)
        proc.setArguments(args)
        proc.setProcessChannelMode(
            QProcess.ProcessChannelMode.MergedChannels if merged
            else QProcess.ProcessChannelMode.SeparateChannels
        )
        qenv = QProcessEnvironment.systemEnvironment()
        for key, value in env.items():
            qenv.insert(key, str(value))
        proc.setProcessEnvironment(qenv)
        self._proc = proc
        self._proc_buf = ""
        self._proc_tail = ""
        return proc

    # -- Flatpak -----------------------------------------------------------
    def _start_flatpak(self, task: Task, flatpak_args: list[str]) -> None:
        env = dict(C_ENV)
        env["PYTHONPATH"] = PACKAGE_ROOT
        env["PYTHONIOENCODING"] = "utf-8"
        env["TERM"] = "xterm-256color"
        env["COLUMNS"] = "120"
        proc = self._new_process(
            sys.executable, ["-m", "lxstore.pty_run", "flatpak", *flatpak_args],
            merged=True, env=env,
        )
        self._proc_done_cb = lambda ok, msg: self._finish_task(task, ok, msg)
        proc.readyReadStandardOutput.connect(lambda p=proc: self._on_flatpak_output(task, p))
        proc.finished.connect(lambda code, status, p=proc: self._on_proc_finished(p, code, status))
        proc.errorOccurred.connect(lambda err, p=proc: self._on_proc_error(p, err))
        task.status = "Iniciando Flatpak…"
        proc.start()

    def _on_flatpak_output(self, task: Task, proc: QProcess) -> None:
        if proc is not self._proc:
            return
        data = bytes(proc.readAllStandardOutput().data()).decode("utf-8", errors="replace")
        self._proc_tail = (self._proc_tail + data)[-12000:]
        text = self._proc_buf + data
        parts = re.split(r"[\r\n]", text)
        self._proc_buf = parts.pop() if parts else ""
        changed = False
        short = task.meta.get("short_name") or ""
        for raw in parts:
            line = clean_terminal_text(raw)
            if not line:
                continue
            pct = backends.parse_percentage(line)
            low = line.casefold()
            if ("nothing to update" in low or "nothing to do" in low
                    or "nada que actualizar" in low):
                task.meta["no_changes"] = True
            stage = None
            if low.startswith("installing app/"):
                stage = f"Instalando {short}…" if short else "Instalando la aplicación…"
            elif low.startswith("installing runtime/"):
                stage = "Instalando componentes necesarios…"
            elif low.startswith("uninstalling"):
                stage = f"Desinstalando {short}…" if short else "Desinstalando…"
            elif low.startswith("updating"):
                stage = f"Actualizando {short}…" if short else "Actualizando…"
            elif low.startswith("looking for matches"):
                stage = "Buscando la aplicación…"
            elif low.startswith("downloading"):
                stage = "Descargando…"
            elif low.startswith("checking for updates"):
                stage = "Buscando actualizaciones…"
            elif low.startswith("nothing to do") or "already up to date" in low:
                stage = "Todo está al día"
            if stage is not None and (task.status != stage or pct is None):
                task.status = stage
                changed = True
            if pct is not None and task.pct != pct:
                task.pct = pct
                changed = True
            if pct is not None and task.status in ("", "Iniciando…", "Iniciando Flatpak…",
                                                   "Buscando la aplicación…", "Buscando actualizaciones…"):
                verbs = {"flatpak-install": "Instalando", "flatpak-remove": "Desinstalando",
                         "flatpak-update": "Actualizando", "flatpak-update-all": "Actualizando"}
                verb = verbs.get(task.kind, "Procesando")
                new_status = f"{verb} {short}…" if short else f"{verb}…"
                if task.status != new_status:
                    task.status = new_status
                    changed = True
        if changed:
            self.task_updated.emit(task)

    # -- DNF ---------------------------------------------------------------
    def _start_dnf_transaction(self, task: Task, action: str, specs: list[str]) -> None:
        env = _helper_env()
        proc = self._new_process(
            sys.executable, ["-m", motor.AYUDANTE, action, *specs],
            merged=False, env=env,
        )
        self._helper_events = {"done": None}
        self._proc_done_cb = lambda ok, msg: self._finish_task(task, ok, msg)
        proc.readyReadStandardOutput.connect(lambda p=proc: self._on_helper_stdout(task, p))
        proc.readyReadStandardError.connect(lambda p=proc: self._on_helper_stderr(p))
        proc.finished.connect(lambda code, status, p=proc: self._on_helper_finished(task, p, code, status))
        proc.errorOccurred.connect(lambda err, p=proc: self._on_proc_error(p, err))
        task.status = "Conectando con el gestor de paquetes…"
        proc.start()

    def _on_helper_stdout(self, task: Task, proc: QProcess) -> None:
        if proc is not self._proc:
            return
        data = bytes(proc.readAllStandardOutput().data()).decode("utf-8", errors="replace")
        text = self._proc_buf + data
        lines = text.split("\n")
        self._proc_buf = lines.pop() if lines else ""
        changed = False
        for line in lines:
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except ValueError:
                self._proc_tail = (self._proc_tail + line + "\n")[-8000:]
                continue
            kind = event.get("event")
            if kind == "progress":
                pct = event.get("pct", -1)
                try:
                    pct = int(pct)
                except (TypeError, ValueError):
                    pct = -1
                text_ = str(event.get("text") or task.status)
                if task.pct != pct or task.status != text_:
                    task.pct = pct
                    task.status = text_
                    changed = True
            elif kind == "committing":
                task.meta["committing"] = True
                task.cancellable = False
                changed = True
            elif kind == "key":
                self.key_requested.emit(task, event)
            elif kind == "log":
                self._proc_tail = (self._proc_tail + str(event.get("text", "")) + "\n")[-8000:]
            elif kind == "done":
                self._helper_events["done"] = event
        if changed:
            self.task_updated.emit(task)

    def answer_key(self, task: Task, key_id: str, accept: bool) -> None:
        """Responde al ayudante si el usuario confía o no en la clave de un repositorio."""
        if task is self.current_task and self._proc is not None:
            self._proc.write((json.dumps({"id": key_id, "accept": bool(accept)}) + "\n").encode())

    def _on_helper_stderr(self, proc: QProcess) -> None:
        if proc is not self._proc:
            return
        data = bytes(proc.readAllStandardError().data()).decode("utf-8", errors="replace")
        self._proc_tail = (self._proc_tail + data)[-8000:]

    def _on_helper_finished(self, task: Task, proc: QProcess, code: int, status) -> None:
        if proc is not self._proc:
            return
        self._proc = None
        done_event = self._helper_events.get("done")
        if task.meta.get("committing"):
            task.cancelled = False   # llegó tarde la cancelación: cuenta el resultado real
        if task.cancelled:
            self._finish_task(task, False, "Operación cancelada.")
            return
        if done_event is not None:
            self._finish_task(task, bool(done_event.get("ok")), str(done_event.get("message") or ""))
            return
        if status == QProcess.ExitStatus.NormalExit and code == 0:
            self._finish_task(task, True, "")
            return
        tail = self._proc_tail.strip().splitlines()
        message = clean_terminal_text(tail[-1]) if tail else f"El gestor de paquetes terminó con código {code}."
        if not message or "Traceback" in message or "Error" in self._proc_tail:
            lines = [clean_terminal_text(ln) for ln in tail if ln.strip()]
            message = lines[-1] if lines else message
        self._finish_task(task, False, message)

    # -- Finalización de procesos -----------------------------------------
    def _on_proc_error(self, proc: QProcess, error) -> None:
        if proc is not self._proc:
            return
        if error == QProcess.ProcessError.FailedToStart:
            self._proc = None
            cb = self._proc_done_cb
            self._proc_done_cb = None
            if cb is not None:
                cb(False, "No se pudo iniciar el proceso necesario (¿está instalado Flatpak?).")

    def _on_proc_finished(self, proc: QProcess, code: int, status) -> None:
        if proc is not self._proc:
            return
        self._proc = None
        cb = self._proc_done_cb
        self._proc_done_cb = None
        if cb is None:
            return
        ok = status == QProcess.ExitStatus.NormalExit and code == 0
        if ok:
            cb(True, "")
            return
        message = friendly_flatpak_error(self._proc_tail)
        if not message:
            message = "La operación no se pudo completar."
        cb(False, message)

    # -- Actualización del catálogo ---------------------------------------
    def _start_catalog_refresh(self, task: Task) -> None:
        task.status = "Actualizando los metadatos de Flatpak…"
        task.pct = -1
        self.task_updated.emit(task)
        env = dict(C_ENV)
        env["TERM"] = "xterm-256color"
        env["COLUMNS"] = "120"
        proc = self._new_process("flatpak", ["update", "--appstream", "--noninteractive", "-y"],
                                 merged=True, env=env)
        self._catalog_refresh_task = task
        proc.readyReadStandardOutput.connect(lambda p=proc: p.readAllStandardOutput())
        proc.finished.connect(lambda code, status, p=proc: self._on_appstream_done(task, code, status))
        proc.errorOccurred.connect(lambda err, p=proc: self._on_proc_error(p, err))
        self._proc_done_cb = lambda ok, msg: self._finish_task(task, False, msg)
        proc.start()

    def _on_appstream_done(self, task: Task, code: int, status) -> None:
        if task is not self.current_task or task.cancelled:
            return
        # Paso 2: refrescar metadatos de DNF con el ayudante
        task.status = f"Actualizando los metadatos de {motor.DISTRO}…"
        self.task_updated.emit(task)
        env = _helper_env()
        proc = self._new_process(sys.executable, ["-m", motor.AYUDANTE, "refresh"],
                                 merged=False, env=env)
        self._helper_events = {"done": None}
        self._proc_done_cb = lambda ok, msg: self._finish_task(task, False, msg)
        proc.readyReadStandardOutput.connect(lambda p=proc: self._on_helper_stdout(task, p))
        proc.readyReadStandardError.connect(lambda p=proc: self._on_helper_stderr(p))
        proc.finished.connect(lambda c, s, p=proc: self._on_dnf_refresh_done(task, c, s))
        proc.errorOccurred.connect(lambda err, p=proc: self._on_proc_error(p, err))
        proc.start()

    def _on_dnf_refresh_done(self, task: Task, code: int, status) -> None:
        if task is not self.current_task or task.cancelled:
            return
        self._proc = None
        # Aunque DNF falle (p. ej. sin red), intentamos reconstruir el catálogo
        # con lo que haya en disco.
        task.status = "Reconstruyendo el catálogo…"
        self.task_updated.emit(task)

        def work():
            return load_catalog(progress=lambda msg: self.catalog_progress.emit(msg), force=True)

        def done(catalog) -> None:
            self._finish_task(task, True, "")
            self._on_catalog_loaded(catalog, reloaded=True)
            self.refresh_installed()

        self._spawn(work, done, lambda msg: self._finish_task(task, False, msg))

    # -- Fin de tarea ------------------------------------------------------
    def _finish_task(self, task: Task, ok: bool, message: str) -> None:
        if task.state in ("done", "failed", "cancelled"):
            return
        task.message = message or ""
        if task.cancelled:
            task.state = "cancelled"
            task.message = "Operación cancelada."
        elif ok:
            task.state = "done"
        else:
            task.state = "failed"
        self.current_task = None
        self._proc = None
        self.task_finished.emit(task)
        self._notify_task_result(task)

        needs_refresh = task.kind in ("flatpak-install", "flatpak-remove", "flatpak-update",
                                      "flatpak-update-all", "dnf-install", "dnf-remove",
                                      "dnf-upgrade", "dnf-upgrade-all", "dnf-history-undo")
        if needs_refresh:
            self.refresh_installed(then=self._schedule_updates_check)
        elif task.kind == "catalog-refresh" and ok:
            self.refresh_installed(then=self._schedule_updates_check)

        if self.queue:
            nxt = self.queue.pop(0)
            self._start_task(nxt)

    def shutdown(self, wait_ms: int = 2500) -> bool:
        """Detiene temporizadores y tareas en curso y espera a los hilos de fondo.

        Devuelve True si todos los hilos han terminado dentro del plazo.
        """
        self._updates_timer.stop()
        self.updates_checking.emit(False)
        for task in list(self.queue):
            self.cancel_task(task)
        if self.current_task is not None:
            self.cancel_task(self.current_task)
        deadline = time.time() + max(0, wait_ms) / 1000.0
        proc = self._proc
        if proc is not None and proc.state() != QProcess.ProcessState.NotRunning:
            remaining = max(0, int((deadline - time.time()) * 1000))
            proc.waitForFinished(min(remaining, 800))
        for thread in list(self._threads):
            remaining = int((deadline - time.time()) * 1000)
            if remaining > 0:
                thread.wait(remaining)
        return not any(t.isRunning() for t in list(self._threads))

    def _schedule_updates_check(self) -> None:
        self._updates_timer.start()

    def _notify_task_result(self, task: Task) -> None:
        short = task.meta.get("short_name") or ""
        if task.state == "cancelled":
            self.toast.emit(task.message or "Operación cancelada.", "info")
            return
        if task.state == "failed":
            self.toast.emit(task.message or "La operación ha fallado.", "error")
            return
        kind = task.kind
        if kind in ("flatpak-install", "dnf-install"):
            self.toast.emit(f"{short} se ha instalado correctamente.", "success")
        elif kind in ("flatpak-remove", "dnf-remove"):
            self.toast.emit(f"{short} se ha desinstalado.", "success")
        elif kind in ("flatpak-update", "dnf-upgrade"):
            if task.meta.get("no_changes"):
                self.toast.emit("No hay actualizaciones pendientes para este elemento.", "info")
            else:
                self.toast.emit(f"{short} se ha actualizado correctamente.", "success")
        elif kind == "flatpak-update-all":
            if task.meta.get("no_changes"):
                self.toast.emit("No hay actualizaciones pendientes en Flatpak.", "info")
            else:
                self.toast.emit("Las aplicaciones Flatpak se han actualizado.", "success")
        elif kind == "dnf-upgrade-all":
            self.toast.emit(f"El sistema {motor.DISTRO} se ha actualizado.", "success")
        elif kind == "dnf-refresh":
            self.toast.emit(f"Metadatos de los repositorios de {motor.DISTRO} actualizados.", "success")
        elif kind == "dnf-history-undo":
            self.toast.emit("La transacción se ha revertido.", "success")
        elif kind == "catalog-refresh":
            stats = self.catalog.stats() if self.catalog else {}
            total = sum(stats.values())
            self.toast.emit(f"Catálogo actualizado: {total} aplicaciones disponibles.", "success")
