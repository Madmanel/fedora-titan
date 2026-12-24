"""Carga de iconos de aplicaciones y de capturas de pantalla (con caché)."""
from __future__ import annotations

import hashlib
import os
from collections import OrderedDict
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QByteArray, QObject, QRectF, Qt, QUrl, Signal
from PySide6.QtGui import QBrush, QColor, QIcon, QPainter, QPixmap
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from . import motor
from . import icons
from .catalog import cache_dir
from .models import AppEntry

# ---------------------------------------------------------------------------
# Iconos de aplicaciones
# ---------------------------------------------------------------------------

# Caché de iconos acotada (LRU) para no consumir memoria en sesiones largas.
_ICON_CACHE: "OrderedDict[tuple, QPixmap]" = OrderedDict()
_ICON_CACHE_MAX = 400


def _cache_get(key: tuple) -> Optional[QPixmap]:
    pm = _ICON_CACHE.get(key)
    if pm is not None:
        _ICON_CACHE.move_to_end(key)
    return pm


def _cache_put(key: tuple, pm: QPixmap) -> None:
    _ICON_CACHE[key] = pm
    _ICON_CACHE.move_to_end(key)
    while len(_ICON_CACHE) > _ICON_CACHE_MAX:
        _ICON_CACHE.popitem(last=False)


def _placeholder_pixmap(entry: Optional[AppEntry], size: int, theme) -> QPixmap:
    dpr = 2
    px = size * dpr
    pm = QPixmap(px, px)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
    rect = QRectF(1, 1, px - 2, px - 2)
    radius = px * 0.24
    bg = QColor(theme.accent_soft)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(bg))
    p.drawRoundedRect(rect, radius, radius)
    # Icono genérico centrado
    glyph = icons.pixmap("app_placeholder", theme.accent, int(px * 0.52), dpr=1.0)
    glyph.setDevicePixelRatio(1.0)
    gx = (px - glyph.width()) // 2
    gy = (px - glyph.height()) // 2
    p.drawPixmap(gx, gy, glyph)
    p.end()
    pm.setDevicePixelRatio(dpr)
    return pm


def app_pixmap(entry: Optional[AppEntry], size: int, theme) -> QPixmap:
    """Devuelve el icono de una aplicación al tamaño pedido (nunca falla)."""
    key = (entry.key if entry else None, entry.icon_path if entry else None,
           entry.icon_name if entry else None, entry.name if entry else None, size, theme.is_dark)
    cached = _cache_get(key)
    if cached is not None:
        return cached

    pm: Optional[QPixmap] = None
    if entry is not None:
        if entry.icon_path and os.path.isfile(entry.icon_path):
            pm = QIcon(entry.icon_path).pixmap(size, size)
        if (pm is None or pm.isNull()) and entry.icon_name:
            ic = QIcon.fromTheme(entry.icon_name)
            if not ic.isNull():
                pm = ic.pixmap(size, size)
        if (pm is None or pm.isNull()) and entry.is_flatpak:
            # Los iconos de apps Flatpak suelen estar exportados en hicolor.
            for theme_dir in ("/var/lib/flatpak/exports/share/icons/hicolor",
                              str(Path.home() / ".local/share/flatpak/exports/share/icons/hicolor")):
                for dim in ("128x128", "64x64", "256x256"):
                    for candidate in (Path(theme_dir) / dim / "apps" / f"{entry.app_id}.png",
                                      Path(theme_dir) / dim / "apps" / f"{entry.app_id}.svg"):
                        if candidate.is_file():
                            pm = QIcon(str(candidate)).pixmap(size, size)
                            break
                    if pm is not None and not pm.isNull():
                        break
                if pm is not None and not pm.isNull():
                    break
    if pm is None or pm.isNull():
        pm = _placeholder_pixmap(entry, size, theme)
    _cache_put(key, pm)
    return pm


def generic_pixmap(icon_name: str, size: int, theme, tone: str = "accent") -> QPixmap:
    """Icono genérico (para actualizaciones de paquetes/runtimes sin icono propio)."""
    key = ("__generic__", icon_name, size, theme.is_dark, tone)
    cached = _cache_get(key)
    if cached is not None:
        return cached
    # Si el tema de iconos del sistema tiene el icono, se usa directamente.
    themed = icons.theme_pixmap(icon_name, size)
    if themed is not None:
        _cache_put(key, themed)
        return themed
    dpr = 2
    px = size * dpr
    pm = QPixmap(px, px)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    color = theme.accent if tone == "accent" else theme.muted
    bg = theme.accent_soft if tone == "accent" else theme.surface_alt
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(QColor(bg)))
    p.drawRoundedRect(QRectF(1, 1, px - 2, px - 2), px * 0.24, px * 0.24)
    glyph = icons.pixmap(icon_name, color, int(px * 0.52), dpr=1.0)
    glyph.setDevicePixelRatio(1.0)
    p.drawPixmap((px - glyph.width()) // 2, (px - glyph.height()) // 2, glyph)
    p.end()
    pm.setDevicePixelRatio(dpr)
    _cache_put(key, pm)
    return pm


def clear_icon_cache() -> None:
    _ICON_CACHE.clear()


# ---------------------------------------------------------------------------
# Cargador asíncrono de capturas de pantalla
# ---------------------------------------------------------------------------


class ImageLoader(QObject):
    """Descarga capturas con QNetworkAccessManager y las cachea en disco."""

    loaded = Signal(str, QPixmap)

    def __init__(self, parent: Optional[QObject] = None):
        super().__init__(parent)
        self._nam = QNetworkAccessManager(self)
        # Solo mantenemos en memoria las últimas capturas vistas; el resto
        # queda en la caché de disco y se recarga bajo demanda.
        self._memory: "OrderedDict[str, Optional[QPixmap]]" = OrderedDict()
        self._memory_max = 12
        self._inflight: dict[str, list[QNetworkReply]] = {}
        self._disk_dir = cache_dir() / "screenshots"
        self._disk_dir.mkdir(parents=True, exist_ok=True)

    # -- caché en disco ----------------------------------------------------
    def _disk_path(self, url: str) -> Path:
        digest = hashlib.sha1(url.encode("utf-8")).hexdigest()
        return self._disk_dir / f"{digest}.img"

    def _read_disk(self, url: str) -> Optional[QPixmap]:
        path = self._disk_path(url)
        try:
            if path.is_file() and path.stat().st_size > 0:
                data = path.read_bytes()
                pm = QPixmap()
                if pm.loadFromData(QByteArray(data)):
                    return pm
        except OSError:
            pass
        return None

    def _write_disk(self, url: str, data: bytes) -> None:
        try:
            tmp = self._disk_path(url).with_suffix(".tmp")
            tmp.write_bytes(data)
            os.replace(tmp, self._disk_path(url))
        except OSError:
            pass

    def _remember(self, url: str, pm: Optional[QPixmap]) -> None:
        self._memory[url] = pm
        self._memory.move_to_end(url)
        while len(self._memory) > self._memory_max:
            self._memory.popitem(last=False)

    # -- API ---------------------------------------------------------------
    def cached(self, url: str) -> Optional[QPixmap]:
        """Devuelve la captura si ya está en memoria; None si hay que pedirla."""
        return self._memory.get(url)

    def get(self, url: str) -> Optional[QPixmap]:
        """Devuelve la captura cacheada (memoria o disco) o lanza la descarga."""
        if url in self._memory:
            self._memory.move_to_end(url)
            pm = self._memory[url]
            return pm if pm is not None and not pm.isNull() else None
        disk = self._read_disk(url)
        if disk is not None:
            self._remember(url, disk)
            return disk
        self._fetch(url)
        return None

    def _fetch(self, url: str) -> None:
        if url in self._inflight:
            return
        request = QNetworkRequest(QUrl(url))
        request.setHeader(QNetworkRequest.KnownHeaders.UserAgentHeader, f"TiendaLXQt/1.0 ({motor.DISTRO} LXQt)")
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                             QNetworkRequest.RedirectPolicy.NoLessSafeRedirectPolicy)
        request.setTransferTimeout(15000)
        reply = self._nam.get(request)
        self._inflight[url] = [reply]
        reply.finished.connect(lambda r=reply, u=url: self._on_finished(u, r))

    def _on_finished(self, url: str, reply: QNetworkReply) -> None:
        self._inflight.pop(url, None)
        pm: Optional[QPixmap] = None
        try:
            if reply.error() == QNetworkReply.NetworkError.NoError:
                data = bytes(reply.readAll().data())
                candidate = QPixmap()
                if data and candidate.loadFromData(QByteArray(data)):
                    pm = candidate
                    self._write_disk(url, data)
        finally:
            reply.deleteLater()
        self._remember(url, pm)
        self.loaded.emit(url, pm if pm is not None else QPixmap())
