"""Backends del sistema: Flatpak, RPM y lanzamiento de aplicaciones.

Las consultas síncronas de este módulo se ejecutan en hilos de trabajo
(ver store.py); las operaciones largas (instalar, quitar, actualizar) se
lanzan como QProcess desde Store para no bloquear la interfaz.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Optional

from .models import InstalledFlatpak, InstalledRpm, parse_size

C_ENV = {**os.environ, "LC_ALL": "C", "LANG": "C"}


def run_cmd(args: list[str], timeout: float = 60, env: Optional[dict] = None) -> subprocess.CompletedProcess:
    """Ejecuta una orden capturando stdout/stderr como texto (nunca lanza por código de salida)."""
    merged = {**C_ENV, **(env or {})}
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout, env=merged)
    except FileNotFoundError:
        return subprocess.CompletedProcess(args, 127, "", f"{args[0]}: orden no encontrada")
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(args, 124, "", f"{args[0]}: tiempo de espera agotado")


def flatpak_available() -> bool:
    return bool(shutil_which("flatpak"))


def shutil_which(name: str) -> Optional[str]:
    from shutil import which
    return which(name)


# ---------------------------------------------------------------------------
# Flatpak — consultas
# ---------------------------------------------------------------------------


def _row_get(row: dict, *names: str, default=""):
    for name in names:
        if name in row and row[name] is not None:
            return row[name]
    for name in names:
        alt = name.replace("_", "-")
        if alt in row and row[alt] is not None:
            return row[alt]
    return default


def flatpak_installed() -> dict[str, InstalledFlatpak]:
    """Aplicaciones Flatpak instaladas (todas las instalaciones)."""
    result: dict[str, InstalledFlatpak] = {}
    proc = run_cmd([
        "flatpak", "list", "--app", "--json",
        "--columns=application,name,version,branch,arch,origin,installation,ref,size,options,active,latest",
    ], timeout=30)
    if proc.returncode != 0 or not proc.stdout.strip():
        return result
    try:
        rows = json.loads(proc.stdout)
    except ValueError:
        return result
    for row in rows:
        try:
            app_id = str(_row_get(row, "application_id", "application", "id"))
            if not app_id:
                continue
            inst = InstalledFlatpak(
                app_id=app_id,
                ref=str(_row_get(row, "ref")),
                name=str(_row_get(row, "name")),
                version=str(_row_get(row, "version")),
                branch=str(_row_get(row, "branch")),
                arch=str(_row_get(row, "arch")),
                origin=str(_row_get(row, "origin")),
                installation=str(_row_get(row, "installation") or "system"),
                size=parse_size(str(_row_get(row, "installed_size", "size"))),
                active=str(_row_get(row, "active_commit", "active")),
                latest=str(_row_get(row, "latest_commit", "latest")),
                options=str(_row_get(row, "options")),
            )
            if inst.latest in ("-", "(none)"):
                inst.latest = ""
            # Si la misma app está instalada para sistema y usuario, nos
            # quedamos con la instalación del sistema (la primera).
            prev = result.get(app_id)
            if prev is None or (prev.installation != "system" and inst.installation == "system"):
                result[app_id] = inst
        except (TypeError, ValueError):
            continue
    return result


def flatpak_available_updates(cached: bool = False) -> list[dict]:
    """Refs de apps Flatpak instaladas que tienen actualización en el remoto.

    Con cached=True se usan los metadatos locales sin salir a la red (ideal
    para la comprobación automática); con cached=False se refrescan.
    """
    cmd = [
        "flatpak", "remote-ls", "--updates", "--app", "--json",
        "--columns=application,name,version,branch,arch,origin,ref,download-size,installed-size,options",
    ]
    if cached:
        cmd.append("--cached")
    proc = run_cmd(cmd, timeout=30)
    if proc.returncode != 0:
        raise RuntimeError(friendly_flatpak_error(proc.stderr) or "Flatpak no ha respondido.")
    if not proc.stdout.strip():
        return []
    try:
        rows = json.loads(proc.stdout)
    except ValueError:
        return []
    return rows if isinstance(rows, list) else []


def flatpak_runtime_updates(installed_apps_updates: list[dict] | None = None,
                            cached: bool = False) -> list[dict]:
    """Runtimes/extensions instalados con actualización disponible."""
    cmd = [
        "flatpak", "remote-ls", "--updates", "--runtime", "--json",
        "--columns=ref,origin,branch,arch,download-size,installed-size,name,options",
    ]
    if cached:
        cmd.append("--cached")
    proc = run_cmd(cmd, timeout=30)
    if proc.returncode != 0:
        raise RuntimeError(friendly_flatpak_error(proc.stderr) or "Flatpak no ha respondido.")
    if not proc.stdout.strip():
        return []
    try:
        rows = json.loads(proc.stdout)
    except ValueError:
        return []
    return [r for r in rows if isinstance(r, dict) and str(r.get("ref", "")).startswith("runtime/")]


# ---------------------------------------------------------------------------
# RPM — consultas
# ---------------------------------------------------------------------------


def rpm_installed() -> dict[str, InstalledRpm]:
    """Paquetes RPM instalados, indexados por nombre."""
    # Nota: no pedimos %{SUMMARY} porque no se usa y hace la consulta más lenta.
    fmt = "%{NAME}\\t%{EPOCHNUM}\\t%{VERSION}\\t%{RELEASE}\\t%{SIZE}\\t%{ARCH}\\n"
    proc = run_cmd(["rpm", "-qa", "--qf", fmt], timeout=30)
    result: dict[str, InstalledRpm] = {}
    if proc.returncode != 0:
        return result
    for line in proc.stdout.splitlines():
        parts = line.split("\t", 5)
        if len(parts) < 5:
            continue
        name, epoch, version, release, size = parts[:5]
        arch = parts[5] if len(parts) > 5 else ""
        summary = ""
        evr = f"{version}-{release}"
        try:
            if epoch and epoch != "0" and epoch != "(none)":
                evr = f"{epoch}:{evr}"
            size_i = int(size) if size.isdigit() else 0
        except ValueError:
            size_i = 0
        result[name] = InstalledRpm(name=name, evr=evr, size=size_i, arch=arch, summary=summary)
    return result


# ---------------------------------------------------------------------------
# Lanzar aplicaciones instaladas
# ---------------------------------------------------------------------------


def _desktop_search_dirs() -> list[Path]:
    data_home = Path(os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share"))
    data_dirs = [Path(p) for p in os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":") if p]
    dirs = [
        data_home / "applications",
        data_home / "flatpak" / "exports" / "share" / "applications",
        *[d / "applications" for d in data_dirs],
        Path("/var/lib/flatpak/exports/share/applications"),
    ]
    out: list[Path] = []
    for d in dirs:
        if d not in out:
            out.append(d)
    return out


def find_desktop_file(desktop_id: str) -> Optional[Path]:
    if not desktop_id:
        return None
    names = [desktop_id] if desktop_id.endswith(".desktop") else [f"{desktop_id}.desktop"]
    for directory in _desktop_search_dirs():
        for name in names:
            candidate = directory / name
            if candidate.is_file():
                return candidate
    return None


def _desktop_exec(desktop_file: Path) -> Optional[list[str]]:
    """Extrae el comando Exec de un archivo .desktop (respetando Exec locales)."""
    try:
        text = desktop_file.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    exec_line = None
    in_section = False
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("["):
            in_section = line == "[Desktop Entry]"
            continue
        if not in_section or line.startswith("#"):
            continue
        if line.startswith("Exec=") and exec_line is None:
            exec_line = line[len("Exec="):].strip()
    if not exec_line:
        return None
    try:
        tokens = shlex.split(exec_line)
    except ValueError:
        tokens = exec_line.split()
    clean: list[str] = []
    for tok in tokens:
        if tok in ("%f", "%F", "%u", "%U", "%d", "%D", "%n", "%N", "%i", "%c", "%k", "%v", "%m"):
            continue
        clean.append(tok.replace("%%", "%"))
    return clean or None


def launch_desktop(desktop_id: str) -> tuple[bool, str]:
    """Lanza una aplicación instalada a partir de su id de escritorio.

    Devuelve (ok, mensaje_de_error).
    """
    from PySide6.QtCore import QProcess

    if not desktop_id:
        return False, "La aplicación no tiene un identificador de escritorio."
    desktop_file = find_desktop_file(desktop_id)

    def _started(result) -> bool:
        return bool(result[0]) if isinstance(result, tuple) else bool(result)

    # 1) gtk-launch entiende tanto apps RPM como Flatpak exportadas.
    if shutil_which("gtk-launch") and (desktop_file is not None or not desktop_id.endswith(".desktop")):
        name = desktop_id[:-len(".desktop")] if desktop_id.endswith(".desktop") else desktop_id
        if _started(QProcess.startDetached("gtk-launch", [name])):
            return True, ""

    # 2) gio launch con la ruta del archivo .desktop.
    if desktop_file is not None and shutil_which("gio"):
        if _started(QProcess.startDetached("gio", ["launch", str(desktop_file)])):
            return True, ""

    # 3) Último recurso: ejecutar directamente la línea Exec=.
    if desktop_file is not None:
        cmd = _desktop_exec(desktop_file)
        if cmd:
            if _started(QProcess.startDetached(cmd[0], cmd[1:])):
                return True, ""
            return False, f"No se pudo ejecutar «{cmd[0]}»."

    return False, "No se encontró el archivo .desktop de la aplicación. Prueba a reinstalarla."


# ---------------------------------------------------------------------------
# Mensajes de error de Flatpak
# ---------------------------------------------------------------------------


def friendly_flatpak_error(output: str) -> str:
    """Traduce los errores más habituales de flatpak a mensajes claros."""
    lines = [ln.strip() for ln in re.split(r"[\r\n]+", output or "") if ln.strip()]
    raw = ""
    for line in reversed(lines):
        if line.lower().startswith("error:"):
            raw = line[len("error:"):].strip()
            break
    if not raw and lines:
        raw = lines[-1]
    low = raw.casefold()
    if "not authorized" in low or "not authorised" in low or "authentication" in low:
        return "Autorización cancelada o denegada. No se han aplicado cambios."
    if "already installed" in low:
        return "La aplicación ya está instalada."
    if "no remote refs found" in low or "no such ref" in low:
        return "La aplicación ya no está disponible en el remoto. Prueba a actualizar el catálogo."
    if "nothing to do" in low or "no updates" in low or "already up to date" in low:
        return ""
    if "cancelled" in low or "canceled" in low or "aborted" in low:
        return "Operación cancelada."
    if "busy" in low or "lock" in low:
        return "Flatpak está ocupado con otra operación. Inténtalo de nuevo en unos segundos."
    if "no space left" in low or "no space" in low:
        return "No hay suficiente espacio en disco."
    if "network" in low or "resolve" in low or "timed out" in low or "could not" in low:
        return f"No se pudo completar la operación (¿problema de red?). {raw}".strip()
    return raw or "Flatpak ha fallado sin dar detalles."


def parse_percentage(line: str) -> Optional[int]:
    """Extrae el porcentaje de una línea de progreso de flatpak."""
    match = re.search(r"(\d{1,3})\s*%", line)
    if not match:
        return None
    try:
        value = int(match.group(1))
    except ValueError:
        return None
    return max(0, min(100, value))


def clean_progress_line(line: str) -> str:
    """Deja una línea de salida de flatpak presentable para la barra de estado."""
    text = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", line)
    text = text.replace("…", "...").replace("Installing", "Instalando")
    return text.strip()
