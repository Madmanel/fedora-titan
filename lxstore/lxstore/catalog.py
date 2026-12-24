"""Catálogo de aplicaciones.

Construye un catálogo unificado a partir de los metadatos AppStream que ya
están en el sistema:

* Flathub y Fedora Flatpak  -> /var/lib/flatpak/appstream/<remoto>/<arch>/…
* Fedora (paquetes RPM)     -> /usr/share/swcatalog/xml/*.xml(.gz)
* Debian (paquetes DEB)     -> /var/lib/swcatalog/yaml/*.yml(.gz)

El resultado se cachea en ~/.cache/lxstore/catalog.json para que los arranques
posteriores sean instantáneos. La caché se invalida sola cuando cambian los
archivos de AppStream.
"""
from __future__ import annotations

import glob
import gzip
import json
import os
import platform
import re
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from html import escape as _html_escape
from pathlib import Path
from typing import Callable, Iterable, Optional

from . import motor
from .models import (
    AppEntry,
    CATEGORY_BY_ID,
    FEATURED_IDS,
    POPULAR_IDS,
    app_matches_category,
    normalize_search,
    parallel_map,
    parse_size,
    source_priority,
)

XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"
CACHE_SCHEMA = 8

APPSTREAM_TYPES = ("desktop", "desktop-application")


# ---------------------------------------------------------------------------
# Rutas
# ---------------------------------------------------------------------------


def cache_dir() -> Path:
    base = os.environ.get("XDG_CACHE_HOME") or os.path.join(Path.home(), ".cache")
    path = Path(base) / "lxstore"
    path.mkdir(parents=True, exist_ok=True)
    return path


def cache_file() -> Path:
    return cache_dir() / "catalog.json"


def data_arch() -> str:
    machine = platform.machine().lower()
    return {"amd64": "x86_64", "arm64": "aarch64"}.get(machine, machine)


def _flatpak_bases() -> list[Path]:
    bases = [Path("/var/lib/flatpak")]
    user_base = Path(os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share")) / "flatpak"
    bases.append(user_base)
    return bases


def _flatpak_remotes() -> list[str]:
    """Remotos flatpak configurados (del sistema y del usuario)."""
    names: list[str] = []
    try:
        out = subprocess.run(
            ["flatpak", "remotes", "--columns=name,options"],
            capture_output=True, text=True, timeout=15,
            env={**os.environ, "LC_ALL": "C"},
        )
        for line in out.stdout.splitlines():
            parts = line.split("\t")
            if not parts or not parts[0].strip():
                continue
            name = parts[0].strip()
            options = parts[1] if len(parts) > 1 else ""
            if "disabled" in options.split(","):
                continue
            if name not in names:
                names.append(name)
    except (OSError, subprocess.SubprocessError):
        pass
    if not names:
        names = ["flathub", "fedora"]
    return names


def _find_flatpak_appstream(remote: str) -> Optional[Path]:
    arch = data_arch()
    for base in _flatpak_bases():
        arch_dir = base / "appstream" / remote / arch
        candidates = [
            arch_dir / "active" / "appstream.xml.gz",
            arch_dir / "appstream.xml.gz",
        ]
        candidates += sorted(arch_dir.glob("*/appstream.xml.gz"), reverse=True)
        for cand in candidates:
            try:
                if cand.is_file() and cand.stat().st_size > 0:
                    return cand
            except OSError:
                continue
    return None


def _dnf_appstream_files() -> list[Path]:
    dirs = [
        "/usr/share/swcatalog/xml",
        "/var/lib/swcatalog/xml",
        "/usr/share/app-info/xmls",
        "/var/lib/app-info/xmls",
    ]
    files: list[Path] = []
    seen = set()
    for directory in dirs:
        for pattern in ("*.xml.gz", "*.xml"):
            for path in sorted(glob.glob(os.path.join(directory, pattern))):
                real = os.path.realpath(path)
                if real in seen:
                    continue
                seen.add(real)
                files.append(Path(path))
    return files


def _dnf_icon_dirs(origin: str) -> list[Path]:
    candidates = []
    for base in ("/usr/share/swcatalog/icons", "/var/lib/swcatalog/icons",
                 "/usr/share/app-info/icons", "/var/lib/app-info/icons"):
        for size in ("128x128", "64x64"):
            candidates.append(Path(base) / origin / size)
    return [c for c in candidates if c.is_dir()]


# ---------------------------------------------------------------------------
# Firma de la caché
# ---------------------------------------------------------------------------


def _source_files() -> list[Path]:
    files: list[Path] = []
    for remote in _flatpak_remotes():
        xml = _find_flatpak_appstream(remote)
        if xml is not None:
            files.append(xml)
    files.extend(_dnf_appstream_files())
    files.extend(motor.catalogos_yaml())
    return files


def _desktop_dirs() -> list[Path]:
    """Directorios de archivos .desktop de aplicaciones locales.

    Se excluyen las exportaciones de Flatpak: esas aplicaciones ya están en el
    catálogo AppStream y, además, así la caché no se invalida cada vez que se
    instala o desinstala una app Flatpak.
    """
    data_home = Path(os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share"))
    data_dirs = [Path(p) for p in os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":") if p]
    candidates = [data_home / "applications", *[d / "applications" for d in data_dirs], Path("/usr/share/applications")]
    out: list[Path] = []
    for directory in candidates:
        text = str(directory)
        if "flatpak" in text and "exports" in text:
            continue
        if directory not in out:
            out.append(directory)
    return out


def compute_signature() -> dict:
    items = []
    for path in _source_files():
        try:
            st = path.stat()
        except OSError:
            continue
        items.append([str(path), st.st_mtime_ns, st.st_size])
    # Los .desktop instalados localmente también forman parte del catálogo
    # (para la página de aplicaciones instaladas).
    for directory in sorted(set(_desktop_dirs())):
        try:
            st = directory.stat()
        except OSError:
            continue
        items.append([f"dir:{directory}", st.st_mtime_ns, 0])
    return {"schema": CACHE_SCHEMA, "files": sorted(items)}


# ---------------------------------------------------------------------------
# Utilidades de parseo AppStream
# ---------------------------------------------------------------------------


def _pick_localized(elements: Iterable[ET.Element]) -> Optional[ET.Element]:
    default = None
    spanish = None
    spanish_any = None
    for el in elements:
        lang = el.get(XML_LANG)
        if lang is None:
            if default is None:
                default = el
        elif lang == "es" and spanish is None:
            spanish = el
        elif lang.startswith("es") and spanish_any is None:
            spanish_any = el
    # «or» no vale: un Element sin hijos cuenta como falso y se perdería el texto en español
    for el in (spanish, spanish_any, default):
        if el is not None:
            return el
    return None


def _loc_text(comp: ET.Element, tag: str) -> str:
    el = _pick_localized(comp.findall(tag))
    return re.sub(r"\s+", " ", (el.text or "")).strip() if el is not None and el.text else ""


def _sanitize_description(comp: ET.Element) -> str:
    el = _pick_localized(comp.findall("description"))
    if el is None:
        return ""
    allowed = {"p", "ul", "ol", "li", "em", "b", "strong", "code", "br", "i"}

    def render(node: ET.Element) -> str:
        tag = node.tag.lower() if isinstance(node.tag, str) else ""
        parts: list[str] = []
        if node.text:
            parts.append(_html_escape(node.text))
        for child in node:
            ctag = child.tag.lower() if isinstance(child.tag, str) else ""
            inner = render(child)
            if ctag in allowed:
                if ctag == "br":
                    parts.append("<br>")
                elif ctag in ("em", "i"):
                    parts.append(f"<i>{inner}</i>")
                elif ctag in ("b", "strong"):
                    parts.append(f"<b>{inner}</b>")
                else:
                    parts.append(f"<{ctag}>{inner}</{ctag}>")
            else:
                parts.append(inner)
            if child.tail:
                parts.append(_html_escape(child.tail))
        return "".join(parts)

    html = render(el)          # con sus <p> y <ul> de primer nivel: si no, se pegan los párrafos
    html = re.sub(r"<p>\s*</p>", "", html)
    return html.strip()


def _clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


def _parse_screenshots(comp: ET.Element) -> list[str]:
    shots: list[str] = []
    for shot in comp.findall("screenshots/screenshot"):
        if shot.get("type") == "video":
            continue
        images = shot.findall("image")
        thumbs: list[tuple[int, str]] = []
        source = ""
        for img in images:
            url = (img.text or "").strip()
            if not url.startswith(("http://", "https://")):
                continue
            kind = img.get("type") or "source"
            if kind == "source":
                source = url
            elif kind == "thumbnail":
                try:
                    width = int(img.get("width") or 0)
                except ValueError:
                    width = 0
                thumbs.append((width, url))
        chosen = ""
        good_thumbs = [t for t in thumbs if 500 <= t[0] <= 900]
        if good_thumbs:
            chosen = max(good_thumbs, key=lambda t: t[0])[1]
        elif thumbs:
            chosen = max(thumbs, key=lambda t: t[0])[1]
        elif source:
            chosen = source
        if chosen and chosen not in shots:
            shots.append(chosen)
        if len(shots) >= 8:
            break
    return shots


def _parse_keywords(comp: ET.Element) -> list[str]:
    kws: list[str] = []
    seen = set()
    # Preferimos los términos en español + los que no llevan idioma.
    spanish: list[str] = []
    default: list[str] = []
    for kw in comp.findall("keywords/keyword"):
        lang = kw.get(XML_LANG)
        text = _clean_text(kw.text or "")
        if not text:
            continue
        if lang == "es":
            spanish.append(text)
        elif lang is None:
            default.append(text)
    for text in spanish + default:
        low = text.casefold()
        if low not in seen:
            seen.add(low)
            kws.append(text)
    return kws[:40]


def _parse_icon(comp: ET.Element, icon_dirs: list[Path]) -> tuple[Optional[str], Optional[str]]:
    """Devuelve (ruta_icono_cacheado, nombre_icono_tema)."""
    cached: list[tuple[int, str]] = []
    stock: Optional[str] = None
    for icon in comp.findall("icon"):
        kind = icon.get("type") or ""
        text = (icon.text or "").strip()
        if not text:
            continue
        if kind == "cached":
            try:
                width = int(icon.get("width") or 0)
            except ValueError:
                width = 0
            cached.append((width, text))
        elif kind in ("stock", "local") and stock is None:
            stock = text
    cached.sort(key=lambda item: item[0], reverse=True)
    for _width, filename in cached:
        for directory in icon_dirs:
            candidate = directory / filename
            try:
                if candidate.is_file() and candidate.stat().st_size > 0:
                    return str(candidate), None
            except OSError:
                continue
    return None, stock


def _parse_release(comp: ET.Element) -> tuple[str, int]:
    best_ts = -1
    best_version = ""
    for release in comp.findall("releases/release"):
        version = (release.get("version") or "").strip()
        try:
            ts = int(release.get("timestamp") or 0)
        except ValueError:
            ts = 0
        if ts > best_ts or (ts == best_ts and not best_version and version):
            best_ts = ts
            best_version = version
    if best_ts < 0:
        best_ts = 0
    # Algunos componentes usan el atributo "version" directamente.
    if not best_version:
        best_version = (comp.get("version") or comp.findtext("version") or "").strip()
    return best_version, best_ts


def _parse_desktop_id(comp: ET.Element) -> Optional[str]:
    for launch in comp.findall("launchable"):
        if launch.get("type") in (None, "desktop-id") and (launch.text or "").strip():
            return launch.text.strip()
    for prov in comp.findall("provides/id"):
        if (prov.text or "").strip().endswith(".desktop"):
            return prov.text.strip()
    return None


def _component_to_entry(comp: ET.Element, *, source: str, icon_dirs: list[Path],
                        remote: Optional[str] = None,
                        size_info: Optional[dict] = None) -> Optional[AppEntry]:
    comp_id = (comp.findtext("id") or "").strip()
    if not comp_id:
        return None
    name = _loc_text(comp, "name") or comp_id
    summary = _loc_text(comp, "summary")
    developer = ""
    dev = comp.find("developer")
    if dev is not None:
        developer = _loc_text(dev, "name")
    if not developer:
        developer = _loc_text(comp, "developer_name")

    icon_path, icon_name = _parse_icon(comp, icon_dirs)
    version, release_ts = _parse_release(comp)
    description = _sanitize_description(comp)
    screenshots = _parse_screenshots(comp)
    categories = [(c.text or "").strip() for c in comp.findall("categories/category") if (c.text or "").strip()]
    keywords = _parse_keywords(comp)
    license_ = _clean_text(comp.findtext("project_license") or "")
    homepage = ""
    for url in comp.findall("url"):
        if url.get("type") == "homepage" and (url.text or "").strip():
            homepage = url.text.strip()
            break
    desktop_id = _parse_desktop_id(comp)
    group_desc = _clean_text(comp.findtext("project_group") or "")
    if not group_desc and developer and developer.casefold() in ("gnome", "kde", "lxqt", "xfce", "mozilla"):
        group_desc = developer

    pkgname: Optional[str] = None
    ref = branch = arch = None
    size_download = size_installed = 0
    if source == "dnf":
        pkgname = _clean_text(comp.findtext("pkgname") or "")
        if not pkgname:
            for val in comp.findall("metadata/value"):
                if val.get("key") == "X-Fedora-PkgName" and (val.text or "").strip():
                    pkgname = val.text.strip()
                    break
        if not pkgname:
            return None
        app_id = comp_id
        key = f"{source}:{comp_id}"
    else:
        app_id = comp_id
        key = f"{source}:{comp_id}"
        branch = "stable"
        arch = data_arch()
        if size_info:
            size_download = int(size_info.get("download", 0))
            size_installed = int(size_info.get("installed", 0))
            ref = size_info.get("ref") or f"app/{app_id}/{arch}/{branch}"
            arch = size_info.get("arch") or arch
            branch = size_info.get("branch") or branch
            if not version and size_info.get("version"):
                version = size_info["version"]
            if not name or name == app_id:
                name = size_info.get("name") or name
        else:
            ref = f"app/{app_id}/{arch}/{branch}"

    group_key = (desktop_id or app_id).casefold()
    return AppEntry(
        key=key,
        source=source,
        app_id=app_id,
        name=name,
        summary=summary,
        description=description,
        developer=developer,
        icon_path=icon_path,
        icon_name=icon_name,
        categories=categories,
        keywords=keywords,
        version=version,
        license=license_,
        homepage=homepage,
        screenshots=screenshots,
        release_timestamp=release_ts,
        size_download=size_download,
        size_installed=size_installed,
        pkgname=pkgname,
        ref=ref,
        branch=branch,
        arch=arch,
        remote=remote,
        desktop_id=desktop_id,
        group_key=group_key,
        group_desc=group_desc,
    )


# ---------------------------------------------------------------------------
# Obtención de tamaños para Flatpak (flatpak remote-ls --json)
# ---------------------------------------------------------------------------


def _flatpak_remote_apps(remote: str, timeout: int = 45) -> dict[str, dict]:
    """Tamaños/versiones de las apps de un remoto flatpak, indexados por id."""
    result: dict[str, dict] = {}
    cmd = [
        "flatpak", "remote-ls", "--app", remote,
        "--columns=application,ref,arch,branch,origin,download-size,installed-size,name,version",
        "--json",
    ]
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout,
            env={**os.environ, "LC_ALL": "C", "LANG": "C"},
        )
        rows = json.loads(proc.stdout) if proc.returncode == 0 and proc.stdout.strip() else []
    except (OSError, subprocess.SubprocessError, ValueError):
        rows = []
    for row in rows:
        try:
            app_id = row.get("application_id") or row.get("application") or ""
            branch = row.get("branch") or ""
            if not app_id or (branch and branch != "stable"):
                continue
            info = {
                "download": parse_size(row.get("download_size") or ""),
                "installed": parse_size(row.get("installed_size") or ""),
                "ref": row.get("ref") or "",
                "arch": row.get("arch") or "",
                "branch": branch or "stable",
                "name": row.get("name") or "",
                "version": row.get("version") or "",
            }
            # Si hay varias ramas estables para la misma app, preferimos la de
            # nuestra arquitectura.
            prev = result.get(app_id)
            if prev is None or (info["arch"] == data_arch() and prev.get("arch") != data_arch()):
                result[app_id] = info
        except (KeyError, TypeError, ValueError):
            continue
    return result


# ---------------------------------------------------------------------------
# Construcción del catálogo
# ---------------------------------------------------------------------------


def _open_xml(path: Path) -> ET.Element:
    if path.name.endswith((".yml", ".yml.gz")):
        with tempfile.TemporaryDirectory(prefix="tienda-") as tmp:
            xml = Path(tmp) / "catalogo.xml"
            if not motor.yaml_a_xml(path, xml):
                raise OSError(f"no se pudo leer {path}")
            return ET.parse(xml).getroot()
    if str(path).endswith(".gz"):
        with gzip.open(path, "rb") as fh:
            return ET.parse(fh).getroot()
    return ET.parse(path).getroot()


def _source_for_remote(remote: str) -> str:
    if remote == "flathub":
        return "flathub"
    if remote == "fedora":
        return "fedora-flatpak"
    return remote


def build_entries(progress: Optional[Callable[[str], None]] = None) -> list[AppEntry]:
    entries: list[AppEntry] = []
    seen_keys: set[str] = set()
    seen_ids: dict[str, set[str]] = {}

    def report(msg: str) -> None:
        if progress:
            try:
                progress(msg)
            except Exception:  # pragma: no cover - la UI nunca debería romper esto
                pass

    # --- Flatpak (Flathub, Fedora Flatpak, …) -----------------------------
    remotes = _flatpak_remotes()
    for remote in remotes:
        xml_path = _find_flatpak_appstream(remote)
        if xml_path is None:
            continue
        source = _source_for_remote(remote)
        report(f"Leyendo catálogo de {remote}…")
        size_map = _flatpak_remote_apps(remote)
        icon_dirs = [xml_path.parent / "icons" / "128x128", xml_path.parent / "icons" / "64x64"]
        try:
            root = _open_xml(xml_path)
        except (OSError, ET.ParseError, EOFError):
            continue
        components = root.findall("component")
        report(f"Procesando {len(components)} componentes de {remote}…")
        ids = seen_ids.setdefault(source, set())
        for comp in components:
            if comp.get("type") not in APPSTREAM_TYPES:
                continue
            comp_id = (comp.findtext("id") or "").strip()
            if not comp_id or comp_id in ids:
                continue
            info = size_map.get(comp_id)
            if size_map and info is None:
                # La app ya no está en el remoto (metadatos obsoletos).
                continue
            entry = _component_to_entry(
                comp, source=source, icon_dirs=icon_dirs, remote=remote, size_info=info,
            )
            if entry is None or entry.key in seen_keys:
                continue
            ids.add(comp_id)
            seen_keys.add(entry.key)
            entries.append(entry)

    # --- DNF / Fedora RPM --------------------------------------------------
    dnf_ids = seen_ids.setdefault("dnf", set())
    for xml_path in [*_dnf_appstream_files(), *motor.catalogos_yaml()]:
        try:
            root = _open_xml(xml_path)
        except (OSError, ET.ParseError, EOFError):
            continue
        origin = (root.get("origin") or xml_path.name.split(".")[0] or "").strip()
        icon_dirs = _dnf_icon_dirs(origin)
        archivo = "" if motor.ES_APT else f" ({xml_path.name})"   # los de apt llevan la dirección entera
        report(f"Leyendo catálogo de {motor.DISTRO}{archivo}…")
        for comp in root.findall("component"):
            if comp.get("type") not in APPSTREAM_TYPES:
                continue
            comp_id = (comp.findtext("id") or "").strip()
            if not comp_id or comp_id in dnf_ids:
                continue
            entry = _component_to_entry(comp, source="dnf", icon_dirs=icon_dirs)
            if entry is None or entry.key in seen_keys:
                continue
            dnf_ids.add(comp_id)
            seen_keys.add(entry.key)
            entries.append(entry)

    # --- Aplicaciones locales con .desktop sin metadatos AppStream ---------
    # (sobre todo utilidades de LXQt y programas instalados a mano). Solo se
    # usan para que la página «Instaladas» y la búsqueda sean más completas.
    existing_desktop = {(e.desktop_id or "").casefold() for e in entries if e.desktop_id}
    entries.extend(_local_desktop_entries(existing_desktop))

    return entries


_LOCAL_SKIP_IDS = {
    "lxqt-leave", "lxqt-hibernate", "lxqt-lockscreen", "lxqt-logout", "lxqt-reboot",
    "lxqt-shutdown", "lxqt-suspend", "org.mageia.dnfdragora-updater", "pcmanfm-qt-desktop-pref",
    "qterminal-drop", "lxqt-openssh-askpass", "lxqt-sudo", "sddm_conf",
}


def _parse_desktop_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    in_main = False
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return values
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("["):
            in_main = line == "[Desktop Entry]"
            continue
        if in_main and "=" in line:
            key, val = line.split("=", 1)
            values.setdefault(key.strip(), val.strip())
    return values


def _desk_val(values: dict[str, str], key: str) -> str:
    for candidate in (f"{key}[es]", f"{key}[es_ES]", key):
        val = values.get(candidate)
        if val:
            return val
    return ""


def _local_desktop_entries(existing_desktop: set[str]) -> list[AppEntry]:
    files: list[tuple[Path, str]] = []
    seen_ids: set[str] = set()
    for directory in _desktop_dirs():
        try:
            candidates = sorted(directory.glob("*.desktop"))
        except OSError:
            continue
        for path in candidates:
            desktop_id = path.name
            stem = desktop_id[: -len(".desktop")].casefold()
            if desktop_id.casefold() in existing_desktop or stem in existing_desktop:
                continue
            if stem in _LOCAL_SKIP_IDS or stem.startswith("lxqt-config-") or stem.endswith("-drop"):
                continue
            if stem in seen_ids:
                continue
            seen_ids.add(stem)
            files.append((path, desktop_id))
    if not files:
        return []

    parsed: list[tuple[Path, str, dict[str, str], Optional[str]]] = []
    to_query: list[tuple[int, str]] = []
    for path, desktop_id in files:
        values = _parse_desktop_file(path)
        if not values:
            continue
        if values.get("Type", "Application") != "Application":
            continue
        if values.get("NoDisplay", "").lower() == "true" or values.get("Hidden", "").lower() == "true":
            continue
        if values.get("X-Flatpak"):
            continue
        exec_line = values.get("Exec", "")
        if not exec_line or exec_line.startswith("lxqt-leave"):
            continue
        if not _desk_val(values, "Name") or not _desk_val(values, "Icon"):
            continue
        try:
            real_path = str(path.resolve())
        except OSError:
            real_path = str(path)
        parsed.append((path, desktop_id, values, None))
        to_query.append((len(parsed) - 1, real_path))

    owners: dict[int, Optional[str]] = {}
    if to_query:
        try:
            owned = parallel_map(lambda item: motor.propietario(item[1]), to_query, max_workers=8)
            for (idx, _real_path), owner in zip(to_query, owned):
                owners[idx] = owner
        except Exception:
            owners = {}

    result: list[AppEntry] = []
    for idx, (path, desktop_id, values, _unused) in enumerate(parsed):
        name = _clean_text(_desk_val(values, "Name"))
        summary = _clean_text(_desk_val(values, "Comment") or _desk_val(values, "GenericName"))
        icon_name = _desk_val(values, "Icon") or None
        cats_raw = values.get("Categories", "")
        categories = [c.strip() for c in cats_raw.split(";") if c.strip()]
        keywords: list[str] = []
        for key in ("Keywords[es]", "Keywords[es_ES]", "Keywords"):
            for kw in values.get(key, "").split(";"):
                kw = kw.strip()
                if kw and kw.casefold() not in {k.casefold() for k in keywords}:
                    keywords.append(kw)
        pkgname = owners.get(idx)
        description = f"<p>{_html_escape(summary)}</p>" if summary else ""
        group_desc = ""
        if pkgname and (pkgname.casefold().startswith("lxqt") or pkgname.casefold().startswith("pcmanfm")
                        or pkgname.casefold().startswith("qterminal")):
            group_desc = "LXQt"
        result.append(AppEntry(
            key=f"dnf:{desktop_id}",
            source="dnf",
            app_id=desktop_id,
            name=name or desktop_id,
            summary=summary,
            description=description,
            developer="",
            icon_path=None,
            icon_name=icon_name,
            categories=categories,
            keywords=keywords[:30],
            version="",
            license="",
            homepage="",
            screenshots=[],
            release_timestamp=0,
            pkgname=pkgname,
            desktop_id=desktop_id,
            group_key=desktop_id.casefold(),
            group_desc=group_desc,
            local_only=True,
        ))
    return result


def _load_cache(signature: dict) -> Optional[list[AppEntry]]:
    path = cache_file()
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if data.get("signature") != signature:
            return None
        entries = [AppEntry.from_dict(item) for item in data.get("entries", [])]
        return entries or None
    except (OSError, ValueError, TypeError, KeyError):
        return None


def _save_cache(signature: dict, entries: list[AppEntry]) -> None:
    path = cache_file()
    tmp = path.with_suffix(".tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"signature": signature, "entries": [e.to_dict() for e in entries]}, fh,
                      ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, path)
    except OSError:
        try:
            tmp.unlink()
        except OSError:
            pass


def load_catalog(progress: Optional[Callable[[str], None]] = None,
                 force: bool = False) -> "Catalog":
    """Carga el catálogo (de caché si es válida; si no, lo reconstruye)."""
    started = time.time()
    signature = compute_signature()
    entries: Optional[list[AppEntry]] = None
    if not force:
        entries = _load_cache(signature)
    if entries is None:
        entries = build_entries(progress)
        _save_cache(signature, entries)
    catalog = Catalog(entries)
    catalog.load_seconds = time.time() - started
    return catalog


def load_catalog_quick() -> Optional["Catalog"]:
    """Lee la caché local sin validar su firma, para mostrar el inicio al instante.

    La validación y reconstrucción se hacen después en segundo plano con
    load_catalog(). Devuelve None si no hay caché utilizable.
    """
    path = cache_file()
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        entries = [AppEntry.from_dict(item) for item in data.get("entries", [])]
        if not entries:
            return None
        return Catalog(entries)
    except (OSError, ValueError, TypeError, KeyError):
        return None


# ---------------------------------------------------------------------------
# Catálogo en memoria: índices, búsqueda y selecciones editoriales
# ---------------------------------------------------------------------------


@dataclass
class SearchHit:
    entry: AppEntry
    score: int


class Catalog:
    def __init__(self, entries: Iterable[AppEntry]):
        self.entries: list[AppEntry] = list(entries)
        self.by_key: dict[str, AppEntry] = {e.key: e for e in self.entries}
        self.groups: dict[str, list[AppEntry]] = {}
        for entry in self.entries:
            key = entry.group_key or entry.key
            self.groups.setdefault(key, []).append(entry)
        self._merge_same_apps()
        for members in self.groups.values():
            members.sort(key=lambda e: (source_priority(e.source), e.name.casefold()))
        self.by_source: dict[str, list[AppEntry]] = {}
        for entry in self.entries:
            self.by_source.setdefault(entry.source, []).append(entry)
        self.load_seconds = 0.0

        # Rango de popularidad por identificador (ids flatpak y nombres rpm).
        self._rank: dict[str, int] = {}
        for idx, ident in enumerate(POPULAR_IDS):
            self._rank.setdefault(ident.casefold(), idx)
        self._index: Optional[list[tuple[AppEntry, str, str, list[str], str]]] = None

    def _merge_same_apps(self) -> None:
        """Une los grupos de una misma app publicada con identificadores distintos.

        Thunderbird, por ejemplo, tiene un id en Flathub y otro en Fedora. Solo se unen
        si coinciden el nombre y el final del id (chromium / chromium-browser), y si no comparten origen (dos entradas
        del mismo origen con el mismo nombre son aplicaciones diferentes).
        """
        def tail(entry: AppEntry) -> str:
            ident = (entry.desktop_id or entry.app_id).casefold().removesuffix(".desktop")
            return "".join(ch for ch in ident.rsplit(".", 1)[-1] if ch.isalnum())

        seen: dict[str, list[tuple[str, str]]] = {}   # nombre → [(final del id, grupo)]
        for key in list(self.groups):
            members = self.groups[key]
            if any(e.local_only for e in members):
                continue
            mine = tail(members[0])
            known = seen.setdefault(members[0].name.strip().casefold(), [])
            target = next((group for other, group in known
                           if mine and other and (mine.startswith(other) or other.startswith(mine))
                           and not {e.source for e in self.groups[group]} & {e.source for e in members}), None)
            if target is None:
                known.append((mine, key))
                continue
            others = self.groups[target]
            for entry in members:
                entry.group_key = target
            others.extend(members)
            del self.groups[key]

    # -- popularidad --------------------------------------------------------
    def popular_rank(self, entry: AppEntry) -> int:
        candidates = [entry.app_id, entry.pkgname or "", entry.name]
        if entry.desktop_id and entry.desktop_id.endswith(".desktop"):
            candidates.append(entry.desktop_id[: -len(".desktop")])
        best = 10_000
        for cand in candidates:
            if not cand:
                continue
            rank = self._rank.get(cand.casefold())
            if rank is not None and rank < best:
                best = rank
        return best

    # -- grupos / alternativas ---------------------------------------------
    def group_members(self, group_key: str) -> list[AppEntry]:
        return self.groups.get(group_key, [])

    def members_of(self, entry: AppEntry) -> list[AppEntry]:
        return self.groups.get(entry.group_key or entry.key, [entry])

    def resolve_group(self, group_key: str, installed_keys: Optional[set[str]] = None) -> Optional[AppEntry]:
        """Elige la mejor entrada de un grupo: instalada primero, luego por origen."""
        members = self.groups.get(group_key)
        if not members:
            entry = self.by_key.get(group_key)
            return entry
        installed_keys = installed_keys or set()

        def sort_key(e: AppEntry):
            installed = e.key in installed_keys
            # Si hay varias instaladas, preferimos flatpak y luego flathub.
            return (0 if installed else 1, source_priority(e.source), e.name.casefold())

        return sorted(members, key=sort_key)[0]

    def representative(self, entry: AppEntry,
                       installed_keys: Optional[set[str]] = None) -> AppEntry:
        resolved = self.resolve_group(entry.group_key or entry.key, installed_keys)
        return resolved or entry

    # -- búsqueda -----------------------------------------------------------
    def _ensure_index(self) -> None:
        if self._index is not None:
            return
        index = []
        for entry in self.entries:
            name_n = normalize_search(entry.name)
            ident = " ".join(filter(None, [entry.app_id, entry.pkgname or "", entry.desktop_id or ""]))
            ident_n = normalize_search(ident)
            keys_n = [normalize_search(k) for k in entry.keywords[:40] if k]
            summary_n = normalize_search(entry.summary)
            index.append((entry, name_n, ident_n, keys_n, summary_n))
        self._index = index

    def search(self, query: str, installed_keys: Optional[set[str]] = None,
               limit: int = 80) -> list[AppEntry]:
        q = normalize_search(query)
        tokens = [t for t in q.split() if t]
        if not tokens:
            return []
        self._ensure_index()
        assert self._index is not None
        installed_keys = installed_keys or set()
        best: dict[str, tuple[int, int, AppEntry]] = {}
        for entry, name_n, ident_n, keys_n, summary_n in self._index:
            total = 0
            matched_all = True
            for token in tokens:
                score = 0
                if name_n.startswith(token):
                    score = 150
                elif token in name_n:
                    score = 120
                elif token in ident_n:
                    score = 100
                elif any(k.startswith(token) for k in keys_n):
                    score = 85
                elif any(token in k for k in keys_n):
                    score = 65
                elif token in summary_n:
                    score = 55
                    idx = summary_n.find(token)
                    if idx == 0 or summary_n[idx - 1] == " ":
                        score = 62
                if not score:
                    matched_all = False
                    break
                total += score
            if not matched_all:
                continue
            if len(tokens) > 1 and q == name_n:
                total += 200
            gkey = entry.group_key or entry.key
            # Desempate: preferimos la entrada instalada / de mejor origen.
            installed = entry.key in installed_keys
            tie = (0 if installed else 1) * 10 + source_priority(entry.source)
            prev = best.get(gkey)
            if prev is None or (total, -tie) > (prev[0], -prev[1]):
                best[gkey] = (total, tie, entry)
        hits = sorted(
            best.values(),
            key=lambda item: (-item[0], self.popular_rank(item[2]), item[2].name.casefold()),
        )
        return [item[2] for item in hits[:limit]]

    # -- selecciones --------------------------------------------------------
    def _representatives(self, installed_keys: Optional[set[str]] = None) -> list[AppEntry]:
        reps = []
        for gkey in self.groups:
            rep = self.resolve_group(gkey, installed_keys)
            if rep is not None:
                reps.append(rep)
        return reps

    def popular(self, installed_keys: Optional[set[str]] = None, limit: int = 14) -> list[AppEntry]:
        reps = [e for e in self._representatives(installed_keys) if self.popular_rank(e) < 10_000]
        reps.sort(key=lambda e: (self.popular_rank(e), e.name.casefold()))
        return reps[:limit]

    def featured(self, installed_keys: Optional[set[str]] = None, limit: int = 6) -> list[AppEntry]:
        reps = self._representatives(installed_keys)
        by_id: dict[str, AppEntry] = {}
        for e in reps:
            for ident in (e.app_id, e.pkgname or "", (e.desktop_id or "").removesuffix(".desktop")):
                if ident:
                    by_id.setdefault(ident.casefold(), e)
        by_name: dict[str, AppEntry] = {}
        for e in reps:
            by_name.setdefault(e.name.casefold(), e)
        out: list[AppEntry] = []
        seen: set[str] = set()
        for ident in FEATURED_IDS:
            entry = by_id.get(ident.casefold()) or by_name.get(ident.casefold())
            if entry is None:
                continue
            gkey = entry.group_key or entry.key
            if gkey in seen:
                continue
            seen.add(gkey)
            out.append(entry)
            if len(out) >= limit:
                break
        return out

    def recent(self, installed_keys: Optional[set[str]] = None, limit: int = 14,
               exclude_groups: Optional[set[str]] = None) -> list[AppEntry]:
        exclude_groups = exclude_groups or set()
        candidates = [e for e in self.entries
                      if e.release_timestamp > 0 and e.source in ("flathub", "fedora-flatpak")
                      and e.keywords is not None]
        candidates.sort(key=lambda e: -e.release_timestamp)
        out: list[AppEntry] = []
        seen: set[str] = set(exclude_groups)
        for entry in candidates:
            gkey = entry.group_key or entry.key
            if gkey in seen:
                continue
            seen.add(gkey)
            rep = self.resolve_group(gkey, installed_keys) or entry
            out.append(rep)
            if len(out) >= limit:
                break
        return out

    def fedora_apps(self, installed_keys: Optional[set[str]] = None, limit: int = 14) -> list[AppEntry]:
        """Entradas RPM de Fedora populares (sin sustituirlas por su versión Flatpak)."""
        dnf_entries = [e for e in self.by_source.get("dnf", []) if e.icon_path and not e.local_only]
        dnf_entries.sort(key=lambda e: (self.popular_rank(e), e.name.casefold()))
        picked: list[AppEntry] = []
        seen: set[str] = set()
        for entry in dnf_entries:
            gkey = entry.group_key or entry.key
            if gkey in seen:
                continue
            seen.add(gkey)
            picked.append(entry)
            if len(picked) >= limit:
                break
        return picked

    def category_entries(self, category_id: str, installed_keys: Optional[set[str]] = None) -> list[AppEntry]:
        category = CATEGORY_BY_ID.get(category_id)
        if category is None:
            return []
        reps = [e for e in self._representatives(installed_keys) if app_matches_category(e, category)]
        reps.sort(key=lambda e: (self.popular_rank(e), e.name.casefold()))
        return reps

    def stats(self) -> dict[str, int]:
        return {source: len(items) for source, items in self.by_source.items()}

