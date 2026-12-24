"""Qué gestor de paquetes usa este sistema y cómo se le nombra en pantalla.

La Tienda es la misma en Fedora y en Debian. Lo que cambia está aquí y en el ayudante de
cada motor (dnf_helper.py y apt_helper.py), que aceptan las mismas órdenes y devuelven los
mismos eventos JSON.

Los nombres internos «dnf» (AppEntry.source, claves «dnf:…», tareas «dnf-install»…)
significan «paquetes del sistema» en los dos casos; están en cachés y ajustes ya guardados.
"""
from __future__ import annotations

import os
import platform
import subprocess
from pathlib import Path
from typing import Optional


def _detectar() -> str:
    """«apt» en Debian y derivadas; «dnf» en lo demás."""
    forzado = os.environ.get("LXSTORE_MOTOR")
    if forzado in ("apt", "dnf"):
        return forzado
    try:
        datos = platform.freedesktop_os_release()
    except OSError:
        return "dnf"
    return "apt" if "debian" in f"{datos.get('ID', '')} {datos.get('ID_LIKE', '')}".split() else "dnf"


MOTOR = _detectar()
ES_APT = MOTOR == "apt"

DISTRO = "Debian" if ES_APT else "Fedora"
FORMATO = "DEB" if ES_APT else "RPM"
GESTOR = "apt" if ES_APT else "dnf5"
AYUDANTE = "lxstore.apt_helper" if ES_APT else "lxstore.dnf_helper"
# Programas que delatan que el motor está instalado
PROGRAMAS = ("apt-get",) if ES_APT else ("dnf5daemon-server", "dnf5")
# Cómo describe la ventana «Acerca de» la forma de instalar
INSTALACION = "apt (con autorización de PolicyKit)" if ES_APT else "dnf5daemon (D-Bus)"


def propietario(ruta: str) -> Optional[str]:
    """Paquete al que pertenece un archivo, o None."""
    orden = ["dpkg-query", "-S", ruta] if ES_APT else ["rpm", "-qf", "--qf", "%{NAME}", ruta]
    try:
        proc = subprocess.run(orden, capture_output=True, text=True, timeout=10,
                              env={**os.environ, "LC_ALL": "C"})
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    nombre = (proc.stdout or "").strip()
    if ES_APT:
        # «paquete:arq: /ruta»; con varios dueños, «uno, otro: /ruta»; las desviaciones no valen
        lineas = [ln for ln in nombre.splitlines() if not ln.startswith("diversion ")]
        nombre = lineas[0].rsplit(": ", 1)[0].split(",")[0].split(":")[0].strip() if lineas else ""
    if nombre and " " not in nombre and "\n" not in nombre:
        return nombre
    return None


def catalogos_yaml() -> list[Path]:
    """Catálogos AppStream en YAML (DEP-11), que son los que descarga apt."""
    if not ES_APT:
        return []
    vistos: dict[str, Path] = {}
    for carpeta in ("/var/lib/swcatalog/yaml", "/var/lib/app-info/yaml"):
        for patron in ("*.yml.gz", "*.yml"):
            for ruta in sorted(Path(carpeta).glob(patron)):
                vistos.setdefault(os.path.realpath(ruta), ruta)
    return list(vistos.values())


def yaml_a_xml(ruta: Path, destino: Path) -> bool:
    """Convierte un catálogo YAML al XML que lee catalog.py."""
    try:
        proc = subprocess.run(["appstreamcli", "convert", "--format=xml", str(ruta), str(destino)],
                              capture_output=True, timeout=120)
    except (OSError, subprocess.SubprocessError):
        return False
    return proc.returncode == 0 and destino.is_file()
