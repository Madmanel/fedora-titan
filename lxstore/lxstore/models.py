"""Modelos de datos y utilidades compartidas por el catálogo, los backends y la UI."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Iterable, Optional

from oliba_idioma import coma
from . import motor

# ---------------------------------------------------------------------------
# Fuentes / orígenes
# ---------------------------------------------------------------------------

SOURCE_LABELS = {
    "flathub": "Flathub",
    "fedora-flatpak": "Fedora Flatpak",
    "dnf": motor.DISTRO,
}

# Orden de preferencia cuando una misma aplicación está disponible en varias fuentes.
SOURCE_PRIORITY = {"flathub": 0, "fedora-flatpak": 1, "dnf": 2}


def source_priority(source: str) -> int:
    return SOURCE_PRIORITY.get(source, 9)


# ---------------------------------------------------------------------------
# Entrada de aplicación (un "paquete" concreto de una fuente concreta)
# ---------------------------------------------------------------------------


@dataclass
class AppEntry:
    key: str                      # identificador único: "<source>:<app_id>"
    source: str                   # flathub | fedora-flatpak | dnf
    app_id: str                   # id flatpak (org.mozilla.firefox) o id appstream (firefox.desktop)
    name: str
    summary: str = ""
    description: str = ""         # HTML saneado
    developer: str = ""
    icon_path: Optional[str] = None
    icon_name: Optional[str] = None
    categories: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    version: str = ""
    license: str = ""
    homepage: str = ""
    screenshots: list[str] = field(default_factory=list)
    release_timestamp: int = 0
    size_download: int = 0
    size_installed: int = 0
    pkgname: Optional[str] = None       # solo dnf
    ref: Optional[str] = None           # flatpak: app/<id>/<arch>/<branch>
    branch: Optional[str] = None
    arch: Optional[str] = None
    remote: Optional[str] = None         # nombre del remoto flatpak
    desktop_id: Optional[str] = None     # p. ej. org.mozilla.firefox.desktop
    group_key: str = ""                  # agrupa alternativas de la misma app
    group_desc: str = ""                 # project_group (GNOME, KDE, LXQt…)
    local_only: bool = False             # entrada creada desde un .desktop local (solo instaladas)

    # -- propiedades ------------------------------------------------------
    @property
    def source_label(self) -> str:
        if self.local_only:
            return "Sistema" if self.pkgname else "Local"
        return SOURCE_LABELS.get(self.source, self.source)

    @property
    def origin_label(self) -> str:
        """Origen con su formato: «Flathub · Flatpak», «Fedora · RPM», «Local»."""
        if self.local_only and not self.pkgname:
            return self.source_label
        return f"{self.source_label} · {'Flatpak' if self.is_flatpak else motor.FORMATO}"

    @property
    def is_flatpak(self) -> bool:
        return self.source != "dnf"

    @property
    def flatpak_ref(self) -> str:
        if self.ref:
            return self.ref
        arch = self.arch or "x86_64"
        branch = self.branch or "stable"
        return f"app/{self.app_id}/{arch}/{branch}"

    @property
    def launch_desktop_id(self) -> str:
        if self.desktop_id:
            return self.desktop_id
        if self.is_flatpak:
            return f"{self.app_id}.desktop"
        return self.app_id if self.app_id.endswith(".desktop") else f"{self.app_id}.desktop"

    # -- serialización ----------------------------------------------------
    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "AppEntry":
        known = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        return cls(**{k: v for k, v in data.items() if k in known})


# ---------------------------------------------------------------------------
# Estado de instalación / actualizaciones
# ---------------------------------------------------------------------------


@dataclass
class InstalledFlatpak:
    app_id: str
    ref: str
    name: str = ""
    version: str = ""
    branch: str = ""
    arch: str = ""
    origin: str = ""
    installation: str = "system"     # system | user
    size: int = 0
    active: str = ""
    latest: str = ""
    options: str = ""

    @property
    def has_update(self) -> bool:
        return bool(self.latest and self.active and self.latest != self.active)


@dataclass
class InstalledRpm:
    name: str
    evr: str = ""
    size: int = 0
    arch: str = ""
    summary: str = ""


@dataclass
class UpdateItem:
    """Una actualización pendiente (de Flatpak o de DNF)."""
    key: str                     # identidad para la UI y para lanzar la tarea
    kind: str                    # "flatpak" | "dnf"
    name: str                    # nombre visible
    source: str                  # flathub | fedora-flatpak | dnf | flatpak-runtime
    current_version: str = ""
    new_version: str = ""
    size: int = 0
    ref: Optional[str] = None            # flatpak
    installation: Optional[str] = None   # flatpak
    pkgname: Optional[str] = None        # dnf
    entry_key: Optional[str] = None      # entrada del catálogo si se conoce
    icon_path: Optional[str] = None
    icon_name: Optional[str] = None
    app_id: Optional[str] = None


# ---------------------------------------------------------------------------
# Categorías (equivalentes a las de GNOME Software)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Category:
    id: str
    label: str
    icon: str
    tags: frozenset
    description: str = ""


CATEGORIES: list[Category] = [
    Category("internet", "Internet", "globe", frozenset({"Network"}),
             "Navegadores, correo, mensajería y descargas"),
    Category("multimedia", "Sonido y vídeo", "music", frozenset({"AudioVideo"}),
             "Reproductores, editores de vídeo y herramientas de audio"),
    Category("graphics", "Gráficos", "palette", frozenset({"Graphics"}),
             "Fotografía, ilustración, diseño 3D y dibujo"),
    Category("office", "Oficina", "briefcase", frozenset({"Office"}),
             "Documentos, hojas de cálculo y productividad"),
    Category("games", "Juegos", "gamepad", frozenset({"Game"}),
             "Juegos y emuladores"),
    Category("development", "Desarrollo", "code", frozenset({"Development"}),
             "Editores de código, IDE y herramientas para programar"),
    Category("education", "Educación", "book", frozenset({"Education"}),
             "Aprender idiomas, matemáticas y mucho más"),
    Category("science", "Ciencia", "flask", frozenset({"Science"}),
             "Matemáticas, astronomía, química y análisis de datos"),
    Category("system", "Sistema", "gear", frozenset({"System"}),
             "Monitorización, terminales y administración del sistema"),
    Category("utilities", "Utilidades", "wrench", frozenset({"Utility"}),
             "Calculadoras, archivos, editores de texto y accesorios"),
    Category("settings", "Configuración", "sliders", frozenset({"Settings"}),
             "Ajustes y personalización del escritorio"),
    Category("accessibility", "Accesibilidad", "accessibility", frozenset({"Accessibility"}),
             "Herramientas de accesibilidad"),
]

CATEGORY_BY_ID = {c.id: c for c in CATEGORIES}


def app_matches_category(entry: AppEntry, category: Category) -> bool:
    return any(tag in category.tags for tag in entry.categories)


# ---------------------------------------------------------------------------
# Selección editorial (ids de Flatpak y nombres de paquete RPM populares)
# ---------------------------------------------------------------------------

# Orden aproximado de popularidad. Se usa para "Populares", para el banner
# destacado y para ordenar las páginas de categoría.
POPULAR_IDS: list[str] = [
    # Navegadores e internet
    "org.mozilla.firefox", "org.mozilla.Thunderbird", "org.chromium.Chromium",
    "io.gitlab.librewolf-community", "org.telegram.desktop", "com.discordapp.Discord",
    "im.riot.Riot", "org.signal.Signal", "org.qbittorrent.qBittorrent",
    "com.transmissionbt.Transmission", "org.localsend.localsend_app",
    "com.nextcloud.desktopclient.nextcloud", "com.bitwarden.desktop",
    # Multimedia
    "org.videolan.VLC", "com.obsproject.Studio", "org.kde.kdenlive",
    "org.audacityteam.Audacity", "org.shotcut.Shotcut", "fr.handbrake.ghb",
    "tv.kodi.Kodi", "io.mpv.Mpv", "com.github.taiko2k.tauonmb", "org.musescore.MuseScore",
    # Gráficos
    "org.gimp.GIMP", "org.inkscape.Inkscape", "org.kde.krita", "org.blender.Blender",
    "org.darktable.Darktable", "org.kde.gwenview", "org.kde.okular",
    # Oficina
    "org.libreoffice.LibreOffice", "org.onlyoffice.desktopeditors", "md.obsidian.Obsidian",
    "net.cozic.joplin_desktop", "org.gnome.Calendar", "org.gnome.Contacts",
    # Juegos
    "com.valvesoftware.Steam", "org.libretro.RetroArch", "net.lutris.Lutris",
    "com.heroicgameslauncher.hgl", "com.usebottles.bottles",
    # Desarrollo
    "com.visualstudio.code", "com.vscodium.codium", "org.gnome.Builder",
    "org.kde.kate", "io.github.shiftey.Desktop", "com.jetbrains.IntelliJ-IDEA-Community",
    # Utilidades y sistema
    "com.github.tchx84.Flatseal", "io.missioncenter.MissionCenter",
    "org.gnome.Calculator", "org.gnome.TextEditor", "org.gnome.SystemMonitor",
    "app.devsuite.Ptyxis", "com.mattjakeman.ExtensionManager",
    "org.kde.spectacle", "org.kde.ark", "org.kde.kclock", "org.gnome.clocks",
    "org.gnome.Maps", "org.gnome.Weather",
    # Nombres de paquete RPM (Fedora)
    "firefox", "thunderbird", "chromium", "qutebrowser", "transmission-qt",
    "qbittorrent", "filezilla", "pidgin", "telegram-desktop", "thunderbird",
    "vlc", "mpv", "audacity", "obs-studio", "kdenlive", "shotcut", "handbrake",
    "kodi", "rhythmbox", "totem", "musescore", "gimp", "inkscape", "krita",
    "blender", "darktable", "digikam", "rawtherapee", "gwenview", "okular",
    "libreoffice", "onlyoffice-desktopeditors", "calligra", "gnumeric",
    "abiworld", "steam", "lutris", "retroarch", "featherpad", "qterminal",
    "pcmanfm-qt", "lxqt-about", "lxqt-config", "lxqt-archiver", "qalculate-qt",
    "kcalc", "gnome-calculator", "gnome-system-monitor", "dnfdragora",
    "dnf5", "cockpit", "virt-manager", "gnome-boxes", "virt-viewer", "remmina",
    "code", "kate", "kdevelop", "bluefish", "meld", "git-cola", "geany",
    "jupyter-notebook", "zeal", "godot", "arduino", "kicad", "freecad",
    "celestia", "stellarium", "kstars", "kalzium", "goldendict", "anki",
    "calibre", "zim", "cherrytree", "rednotebook", "xournalpp", "drawing",
    "syncthing", "keepassxc", "timeshift", "gparted", "htop", "neofetch",
    "fastfetch", "tmux", "tilix", "gnome-terminal", "kitty", "alacritty",
]

# Aplicaciones destacadas en el banner de la página de inicio (ids preferentes).
# Frases en español para el banner (los catálogos suelen traerlas solo en inglés).
FEATURED_TAGLINES: dict[str, str] = {
    "firefox": "Navega rápido y con tu privacidad protegida",
    "libreoffice": "Documentos, hojas de cálculo y presentaciones",
    "gimp": "Crea imágenes y retoca tus fotografías",
    "vlc": "Reproduce casi cualquier vídeo o música",
    "krita": "Pintura digital para ilustración y cómic",
    "inkscape": "Dibujo vectorial para logotipos y carteles",
}


FEATURED_IDS: list[str] = [
    "org.mozilla.firefox",
    "org.libreoffice.LibreOffice",
    "org.gimp.GIMP",
    "org.videolan.VLC",
    "org.kde.krita",
    "org.inkscape.Inkscape",
    "com.obsproject.Studio",
    "org.kde.kdenlive",
    "org.blender.Blender",
    "org.gnome.Builder",
    "com.nextcloud.desktopclient.nextcloud",
    "org.telegram.desktop",
    "org.gnome.Maps",
    "md.obsidian.Obsidian",
    "com.github.tchx84.Flatseal",
]


# ---------------------------------------------------------------------------
# Utilidades de texto y formato
# ---------------------------------------------------------------------------


def strip_accents(text: str) -> str:
    """Elimina diacríticos (para búsquedas insensibles a tildes)."""
    if text.isascii():
        return text
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def normalize_search(text: str) -> str:
    return strip_accents(text or "").casefold().strip()


def _clean_spaces(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


def elide(text: str, limit: int) -> str:
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)].rstrip() + "…"


_MONTHS_ES = ["ene", "feb", "mar", "abr", "may", "jun",
              "jul", "ago", "sep", "oct", "nov", "dic"]


def format_date(timestamp: int) -> str:
    if not timestamp:
        return ""
    try:
        dt = datetime.fromtimestamp(int(timestamp))
    except (OverflowError, OSError, ValueError):
        return ""
    return f"{dt.day} {_MONTHS_ES[dt.month - 1]} {dt.year}"


def format_datetime(dt: Optional[datetime]) -> str:
    if dt is None:
        return ""
    now = datetime.now()
    if dt.date() == now.date():
        return f"hoy a las {dt.hour:02d}:{dt.minute:02d}"
    return f"{dt.day} {_MONTHS_ES[dt.month - 1]} a las {dt.hour:02d}:{dt.minute:02d}"


def format_size(num_bytes: int | float | None) -> str:
    """Formatea un tamaño en unidades decimales al estilo GNOME: «95,4 MB»."""
    try:
        value = float(num_bytes or 0)
    except (TypeError, ValueError):
        return "—"
    if value <= 0:
        return "—"
    units = ["B", "kB", "MB", "GB", "TB"]
    idx = 0
    while value >= 1000.0 and idx < len(units) - 1:
        value /= 1000.0
        idx += 1
    if idx == 0:
        return f"{int(value)} B"
    if value < 10:
        text = coma(f"{value:.1f}")
    elif value < 1000:
        text = f"{value:.0f}"
    else:
        text = f"{value:,.0f}".replace(",", ".")
    return f"{text} {units[idx]}"


_SIZE_RE = re.compile(r"([\d.,]+)\s*([A-Za-z]+)")
_SIZE_MULT = {
    "B": 1, "bytes": 1, "byte": 1,
    "kB": 1e3, "KB": 1e3, "MB": 1e6, "GB": 1e9, "TB": 1e12,
    "KiB": 1024, "MiB": 1024 ** 2, "GiB": 1024 ** 3, "TiB": 1024 ** 4,
}


def parse_size(text: str) -> int:
    """Convierte cadenas de flatpak como «685.2 MB» o «1.2 GB» a bytes."""
    if not text:
        return 0
    match = _SIZE_RE.search(text.replace("\xa0", " "))
    if not match:
        return 0
    number = match.group(1).replace(".", "").replace(",", ".") if match.group(1).count(",") == 1 and match.group(1).count(".") > 1 else match.group(1).replace(",", ".")
    try:
        value = float(number)
    except ValueError:
        return 0
    return int(value * _SIZE_MULT.get(match.group(2), 1))


def human_list(items: Iterable[str], limit: int = 3) -> str:
    items = list(items)
    if len(items) <= limit:
        return ", ".join(items)
    return ", ".join(items[:limit]) + f" y {len(items) - limit} más"


def parallel_map(fn, items, max_workers: int = 4) -> list:
    """Como map(fn, items) pero repartiendo el trabajo en varios hilos.

    Usa hilos de `threading` en lugar de ThreadPoolExecutor para funcionar
    también desde hilos de Qt (QThread) sin sorpresas con las importaciones
    perezosas de Python 3.15. Si alguna llamada lanza una excepción, se
    propaga la primera de ellas.
    """
    import threading

    items = list(items)
    if not items:
        return []
    results: list = [None] * len(items)
    errors: list[BaseException] = []
    lock = threading.Lock()
    pending = iter(range(len(items)))

    def worker() -> None:
        while True:
            with lock:
                try:
                    index = next(pending)
                except StopIteration:
                    return
            try:
                value = fn(items[index])
            except BaseException as exc:  # noqa: BLE001 - se reenvía al llamante
                with lock:
                    errors.append(exc)
                return
            results[index] = value

    threads = [threading.Thread(target=worker, daemon=True)
               for _ in range(max(1, min(max_workers, len(items))))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    if errors:
        raise errors[0]
    return results
