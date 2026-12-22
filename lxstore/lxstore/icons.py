"""Iconos vectoriales dibujados con QPainter.

La tienda no depende del tema de iconos del sistema: todos los iconos de la
interfaz se dibujan aquí mismo con un estilo de trazo coherente, por lo que se
ven igual con Papirus, Adwaita, Breeze o cualquier otro tema.
"""
from __future__ import annotations

import functools
import math
import os

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
)

VIEW = 24.0


def _pen(color: QColor, width: float = 2.0) -> QPen:
    pen = QPen(color, width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return pen


def _line(p: QPainter, x1, y1, x2, y2):
    p.drawLine(QPointF(x1, y1), QPointF(x2, y2))


def _poly(p: QPainter, *pts, close=False):
    poly = QPolygonF([QPointF(x, y) for x, y in pts])
    if close:
        p.drawPolygon(poly)
    else:
        p.drawPolyline(poly)


def _arc(p: QPainter, cx, cy, r, start_deg, span_deg):
    rect = QRectF(cx - r, cy - r, 2 * r, 2 * r)
    p.drawArc(rect, int(start_deg * 16), int(span_deg * 16))


# ---------------------------------------------------------------------------
# Dibujantes (coordenadas 24x24)
# ---------------------------------------------------------------------------


def d_back(p, c):
    _poly(p, (14.5, 5.5), (8, 12), (14.5, 18.5))


def d_forward(p, c):
    _poly(p, (9.5, 5.5), (16, 12), (9.5, 18.5))


def d_chevron_down(p, c):
    _poly(p, (6, 9), (12, 15), (18, 9))


def d_chevron_right(p, c):
    _poly(p, (9.5, 5.5), (16, 12), (9.5, 18.5))


def d_chevron_left(p, c):
    _poly(p, (14.5, 5.5), (8, 12), (14.5, 18.5))


def d_search(p, c):
    p.drawEllipse(QRectF(3.5, 3.5, 13, 13))
    _line(p, 15, 15, 20.5, 20.5)


def d_close(p, c):
    _line(p, 6.5, 6.5, 17.5, 17.5)
    _line(p, 17.5, 6.5, 6.5, 17.5)


def d_menu(p, c):
    _line(p, 4, 7, 20, 7)
    _line(p, 4, 12, 20, 12)
    _line(p, 4, 17, 20, 17)


def d_refresh(p, c):
    _arc(p, 12, 12, 7.5, 40, 260)
    _poly(p, (15.2, 2.8), (18.6, 6.2), (14.6, 8.6))


def d_updates(p, c):
    # Dos flechas circulares (estilo «actualizar»)
    _arc(p, 12, 12, 8, 20, 130)
    _poly(p, (19.6, 3.2), (19.6, 8.2), (14.8, 7.5))
    _arc(p, 12, 12, 8, 200, 130)
    _poly(p, (4.4, 20.8), (4.4, 15.8), (9.2, 16.5))


def d_download(p, c):
    _line(p, 12, 3.5, 12, 14.5)
    _poly(p, (7, 10), (12, 15), (17, 10))
    _line(p, 5, 20, 19, 20)


def d_trash(p, c):
    _line(p, 4, 6.5, 20, 6.5)
    _poly(p, (9, 6.5), (9.5, 4), (14.5, 4), (15, 6.5))
    _poly(p, (6, 6.5), (7, 19.5), (17, 19.5), (18, 6.5))
    _line(p, 10, 10.5, 10, 15.5)
    _line(p, 14, 10.5, 14, 15.5)


def d_open(p, c):
    _poly(p, (13.5, 4.5), (19.5, 4.5), (19.5, 10.5))
    _line(p, 19.5, 4.5, 11.5, 12.5)
    path = QPainterPath()
    path.moveTo(17.5, 13.5)
    path.lineTo(17.5, 18.5)
    path.quadTo(17.5, 19.5, 16.5, 19.5)
    path.lineTo(5.5, 19.5)
    path.quadTo(4.5, 19.5, 4.5, 18.5)
    path.lineTo(4.5, 7.5)
    path.quadTo(4.5, 6.5, 5.5, 6.5)
    path.lineTo(10.5, 6.5)
    p.drawPath(path)


def d_check(p, c):
    _poly(p, (5, 12.5), (10, 17.5), (19, 7))


def d_check_circle(p, c):
    p.drawEllipse(QRectF(3, 3, 18, 18))
    _poly(p, (8, 12.3), (11, 15.3), (16.2, 9))


def d_check_circle_filled(p, c):
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(c))
    p.drawEllipse(QRectF(2, 2, 20, 20))
    p.setPen(_pen(QColor("#ffffff"), 2.4))
    _poly(p, (7.5, 12.3), (10.8, 15.6), (16.5, 8.8))


def d_warning(p, c):
    path = QPainterPath()
    path.moveTo(12, 3.8)
    path.lineTo(21, 19)
    path.quadTo(21.6, 20.2, 20.2, 20.2)
    path.lineTo(3.8, 20.2)
    path.quadTo(2.4, 20.2, 3, 19)
    path.closeSubpath()
    p.drawPath(path)
    _line(p, 12, 9.5, 12, 14)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(c))
    p.drawEllipse(QRectF(11, 16, 2, 2))


def d_info(p, c):
    p.drawEllipse(QRectF(3.5, 3.5, 17, 17))
    _line(p, 12, 11, 12, 16.5)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(c))
    p.drawEllipse(QRectF(11, 6.8, 2, 2))


def d_globe(p, c):
    p.drawEllipse(QRectF(3, 3, 18, 18))
    p.drawEllipse(QRectF(8, 3, 8, 18))
    _line(p, 3.3, 9, 20.7, 9)
    _line(p, 3.3, 15, 20.7, 15)


def d_briefcase(p, c):
    p.drawRoundedRect(QRectF(3, 7.5, 18, 12.5), 2.2, 2.2)
    _poly(p, (9, 7.5), (9, 5.8), (10.3, 4.5), (13.7, 4.5), (15, 5.8), (15, 7.5))
    _line(p, 3, 13.2, 21, 13.2)
    _line(p, 12, 12, 12, 14.6)


def d_palette(p, c):
    p.setBrush(Qt.BrushStyle.NoBrush)
    path = QPainterPath()
    path.moveTo(12, 3.2)
    path.cubicTo(6.2, 3.2, 3, 7.6, 3, 12.2)
    path.cubicTo(3, 17, 6.8, 20.8, 11, 20.8)
    path.cubicTo(13.2, 20.8, 13.6, 19.4, 12.8, 18.2)
    path.cubicTo(12.1, 17.1, 12.6, 15.6, 14.3, 15.6)
    path.lineTo(16.4, 15.6)
    path.cubicTo(19, 15.6, 21, 13.9, 21, 11.2)
    path.cubicTo(21, 6.6, 17, 3.2, 12, 3.2)
    path.closeSubpath()
    p.drawPath(path)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(c))
    for x, y in ((7.6, 12.6), (9.4, 8.2), (13.6, 6.6), (17, 9.2)):
        p.drawEllipse(QPointF(x, y), 1.15, 1.15)


def d_music(p, c):
    _line(p, 9, 17.5, 9, 5.5)
    _line(p, 19, 15.5, 19, 3.5)
    _poly(p, (9, 5.5), (19, 3.5), (19, 7.5), (9, 9.5))
    p.setPen(_pen(c, 1.9))
    p.drawEllipse(QRectF(4.6, 15.6, 4.6, 3.6))
    p.drawEllipse(QRectF(14.6, 13.6, 4.6, 3.6))


def d_video(p, c):
    p.drawRoundedRect(QRectF(3, 5, 18, 14), 2.4, 2.4)
    _poly(p, (10, 9), (15.2, 12), (10, 15), close=True)


def d_music_video(p, c):
    p.drawRoundedRect(QRectF(2.6, 4.2, 18.8, 15.6), 2.6, 2.6)
    _poly(p, (10, 9), (15.4, 12), (10, 15), close=True)


def d_gamepad(p, c):
    path = QPainterPath()
    path.moveTo(7, 7.5)
    path.lineTo(17, 7.5)
    path.cubicTo(19.8, 7.5, 21.6, 11.4, 21.8, 15)
    path.cubicTo(22, 18.2, 19.4, 19.2, 17.6, 16.9)
    path.lineTo(16, 15)
    path.lineTo(8, 15)
    path.lineTo(6.4, 16.9)
    path.cubicTo(4.6, 19.2, 2, 18.2, 2.2, 15)
    path.cubicTo(2.4, 11.4, 4.2, 7.5, 7, 7.5)
    path.closeSubpath()
    p.drawPath(path)
    _line(p, 7, 10, 7, 13)
    _line(p, 5.5, 11.5, 8.5, 11.5)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(c))
    p.drawEllipse(QPointF(16.2, 10.6), 1.0, 1.0)
    p.drawEllipse(QPointF(18, 12.4), 1.0, 1.0)


def d_code(p, c):
    _poly(p, (8, 7), (3, 12), (8, 17))
    _poly(p, (16, 7), (21, 12), (16, 17))
    _line(p, 13.8, 5, 10.2, 19)


def d_book(p, c):
    path = QPainterPath()
    path.moveTo(12, 6.4)
    path.cubicTo(10.2, 4.9, 7.2, 4.4, 3.2, 4.9)
    path.lineTo(3.2, 18.6)
    path.cubicTo(7.2, 18.1, 10.2, 18.6, 12, 20.1)
    path.cubicTo(13.8, 18.6, 16.8, 18.1, 20.8, 18.6)
    path.lineTo(20.8, 4.9)
    path.cubicTo(16.8, 4.4, 13.8, 4.9, 12, 6.4)
    path.closeSubpath()
    p.drawPath(path)
    _line(p, 12, 6.4, 12, 20.1)
    _line(p, 6.2, 8.8, 9.2, 9.3)
    _line(p, 6.2, 12.2, 9.2, 12.7)
    _line(p, 14.8, 9.3, 17.8, 8.8)
    _line(p, 14.8, 12.7, 17.8, 12.2)


def d_flask(p, c):
    _poly(p, (9, 3.5), (9, 9.2), (4, 18.2), (4.6, 19.8), (5.8, 20.5), (18.2, 20.5),
          (19.4, 19.8), (20, 18.2), (15, 9.2), (15, 3.5))
    _line(p, 7.8, 3.5, 16.2, 3.5)
    _line(p, 6.8, 14, 17.2, 14)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(c))
    p.drawEllipse(QPointF(10.4, 17), 1.0, 1.0)
    p.drawEllipse(QPointF(14.2, 17.6), 0.8, 0.8)


def d_gear(p, c):
    p.drawEllipse(QRectF(8.4, 8.4, 7.2, 7.2))
    import math as _m
    cx, cy = 12, 12
    for i in range(8):
        ang = math.radians(i * 45)
        x1 = cx + math.cos(ang) * 6.2
        y1 = cy + math.sin(ang) * 6.2
        x2 = cx + math.cos(ang) * 8.8
        y2 = cy + math.sin(ang) * 8.8
        _line(p, x1, y1, x2, y2)


def d_wrench(p, c):
    path = QPainterPath()
    path.moveTo(14.7, 6.9)
    path.cubicTo(13.4, 5.6, 13.6, 3.4, 15.3, 2.4)
    path.lineTo(17.4, 4.6)
    path.lineTo(19.4, 2.6)
    path.lineTo(21.6, 4.8)
    path.lineTo(19.6, 6.8)
    path.lineTo(21.6, 8.7)
    path.cubicTo(20.4, 10.6, 18.2, 10.6, 16.9, 9.4)
    path.lineTo(9.2, 17.1)
    path.cubicTo(9.5, 18.4, 9.3, 19.6, 8.3, 20.6)
    path.cubicTo(7, 21.9, 4.6, 21.9, 3.3, 20.5)
    path.cubicTo(2, 19.2, 2, 16.9, 3.4, 15.6)
    path.cubicTo(4.4, 14.6, 5.6, 14.4, 6.9, 14.7)
    path.closeSubpath()
    p.drawPath(path)


def d_sliders(p, c):
    _line(p, 4, 6.5, 20, 6.5)
    _line(p, 4, 12, 20, 12)
    _line(p, 4, 17.5, 20, 17.5)
    p.setBrush(QBrush(QColor(0, 0, 0, 0)))
    for x, y, col in ((8.5, 6.5, None), (15, 12, None), (7.5, 17.5, None)):
        p.setPen(_pen(c, 2.2))
        p.setBrush(QColor(0, 0, 0, 0))
        p.drawEllipse(QPointF(x, y), 2.1, 2.1)


def d_accessibility(p, c):
    p.drawEllipse(QRectF(9.6, 2.2, 4.8, 4.8))
    _line(p, 4.5, 8.4, 19.5, 8.4)
    _poly(p, (12, 8.4), (12, 13.5), (8.4, 21))
    _poly(p, (12, 13.5), (15.6, 21))


def d_home(p, c):
    _poly(p, (3.5, 11), (12, 4), (20.5, 11))
    _poly(p, (5.8, 9.6), (5.8, 20), (18.2, 20), (18.2, 9.6))
    _poly(p, (10, 20), (10, 14.2), (14, 14.2), (14, 20))


def d_package(p, c):
    _poly(p, (12, 2.8), (20.5, 7.3), (20.5, 16.7), (12, 21.2), (3.5, 16.7), (3.5, 7.3), close=True)
    _poly(p, (3.8, 7.5), (12, 12), (20.2, 7.5))
    _line(p, 12, 12, 12, 21)


def d_layers(p, c):
    _poly(p, (12, 3), (21, 7.8), (12, 12.6), (3, 7.8), close=True)
    _poly(p, (3.6, 12.3), (12, 16.9), (20.4, 12.3))
    _poly(p, (3.6, 16.4), (12, 21), (20.4, 16.4))


def d_grid(p, c):
    for x, y in ((4, 4), (13.5, 4), (4, 13.5), (13.5, 13.5)):
        p.drawRoundedRect(QRectF(x, y, 6.5, 6.5), 1.6, 1.6)


def d_star(p, c):
    pts = []
    for i in range(10):
        ang = math.radians(-90 + i * 36)
        r = 9.2 if i % 2 == 0 else 4.1
        pts.append(QPointF(12 + r * math.cos(ang), 12.6 + r * math.sin(ang)))
    p.drawPolygon(QPolygonF(pts))


def d_sparkles(p, c):
    def star(cx, cy, r):
        pts = []
        for i in range(8):
            ang = math.radians(i * 45)
            rr = r if i % 2 == 0 else r * 0.32
            pts.append(QPointF(cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
        p.drawPolygon(QPolygonF(pts))
    star(10, 10, 6.6)
    star(18, 17.5, 3.8)


def d_clock(p, c):
    p.drawEllipse(QRectF(3, 3, 18, 18))
    _poly(p, (12, 7.2), (12, 12), (15.6, 14.2))


def d_shield(p, c):
    path = QPainterPath()
    path.moveTo(12, 3)
    path.lineTo(19.5, 5.8)
    path.lineTo(19.5, 11.6)
    path.cubicTo(19.5, 16, 16.4, 19.4, 12, 21)
    path.cubicTo(7.6, 19.4, 4.5, 16, 4.5, 11.6)
    path.lineTo(4.5, 5.8)
    path.closeSubpath()
    p.drawPath(path)
    _poly(p, (8.8, 12), (11.2, 14.4), (15.4, 9.6))


def d_user(p, c):
    p.drawEllipse(QRectF(8, 3.5, 8, 8))
    path = QPainterPath()
    path.moveTo(4, 20.5)
    path.cubicTo(4, 16.2, 7.6, 14, 12, 14)
    path.cubicTo(16.4, 14, 20, 16.2, 20, 20.5)
    p.drawPath(path)


def d_desktop(p, c):
    p.drawRoundedRect(QRectF(3, 4, 18, 12), 2.0, 2.0)
    _line(p, 9, 20, 15, 20)
    _line(p, 12, 16, 12, 20)


def d_app_placeholder(p, c):
    # Icono genérico de aplicación: ventana con tres puntos
    p.drawRoundedRect(QRectF(3.5, 4, 17, 16), 3.2, 3.2)
    _line(p, 3.8, 8.8, 20.2, 8.8)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(c))
    for x in (6.6, 9.2, 11.8):
        p.drawEllipse(QPointF(x, 6.4), 0.75, 0.75)


def d_play(p, c):
    _poly(p, (8, 5.5), (18.5, 12), (8, 18.5), close=True)


def d_arrow_right(p, c):
    _line(p, 4, 12, 19, 12)
    _poly(p, (13.5, 6.5), (19.5, 12), (13.5, 17.5))


def d_clean(p, c):
    _poly(p, (4, 20), (6.5, 13.5), (15.5, 4.5), (19.5, 8.5), (10.5, 17.5), close=True)
    _line(p, 12.5, 7.5, 16.5, 11.5)
    _line(p, 14, 20, 20, 20)


def d_bolt(p, c):
    _poly(p, (13, 2.5), (4.5, 13.5), (11, 13.5), (10, 21.5), (19.5, 10), (13, 10), close=True)


def d_tag(p, c):
    path = QPainterPath()
    path.moveTo(3.5, 11.5)
    path.lineTo(11.5, 3.5)
    path.lineTo(20.5, 3.5)
    path.lineTo(20.5, 12.5)
    path.lineTo(12.5, 20.5)
    path.closeSubpath()
    p.drawPath(path)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(c))
    p.drawEllipse(QRectF(15.6, 6.4, 2.6, 2.6))


def d_photo(p, c):
    p.drawRoundedRect(QRectF(3, 4.5, 18, 15), 2.6, 2.6)
    p.drawEllipse(QRectF(7, 8, 3, 3))
    _poly(p, (4, 17.5), (9.5, 12.5), (13, 15.8), (16, 13.2), (20, 17.2))


DRAWERS = {
    "back": d_back, "forward": d_forward, "chevron_down": d_chevron_down,
    "chevron_right": d_chevron_right, "chevron_left": d_chevron_left,
    "search": d_search, "close": d_close, "menu": d_menu, "refresh": d_refresh,
    "updates": d_updates, "download": d_download, "trash": d_trash, "open": d_open,
    "check": d_check, "check_circle": d_check_circle, "check_circle_filled": d_check_circle_filled,
    "warning": d_warning, "info": d_info, "globe": d_globe, "briefcase": d_briefcase,
    "palette": d_palette, "music": d_music, "video": d_video, "music_video": d_music_video,
    "gamepad": d_gamepad, "code": d_code, "book": d_book, "flask": d_flask,
    "gear": d_gear, "wrench": d_wrench, "sliders": d_sliders,
    "accessibility": d_accessibility, "home": d_home, "package": d_package,
    "layers": d_layers, "grid": d_grid, "star": d_star, "sparkles": d_sparkles,
    "clock": d_clock, "shield": d_shield, "user": d_user, "desktop": d_desktop,
    "app_placeholder": d_app_placeholder, "play": d_play, "arrow_right": d_arrow_right,
    "clean": d_clean, "bolt": d_bolt, "tag": d_tag, "photo": d_photo,
}

# Iconos que se dibujan rellenos (sin trazo)
FILLED_ICONS = {"star", "sparkles", "play", "bolt"}


@functools.lru_cache(maxsize=512)
def _render(name: str, rgba_key: int, size: int, dpr: float) -> QPixmap:
    color = QColor.fromRgba(rgba_key)
    px_size = max(1, int(round(size * dpr)))
    pm = QPixmap(px_size, px_size)
    pm.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    painter.scale(px_size / VIEW, px_size / VIEW)
    drawer = DRAWERS.get(name, d_app_placeholder)
    filled = name in FILLED_ICONS
    if filled:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(color))
    else:
        painter.setPen(_pen(color, 2.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
    drawer(painter, color)
    painter.end()
    pm.setDevicePixelRatio(dpr)
    return pm


def pixmap(name: str, color: QColor | str, size: int = 20, dpr: float = 1.0) -> QPixmap:
    c = QColor(color)
    return _render(name, int(c.rgba()), int(size), float(dpr))


# ---------------------------------------------------------------------------
# Iconos del tema del sistema (Papirus, Adwaita, Breeze…)
# ---------------------------------------------------------------------------
# Cada icono propio tiene su equivalente freedesktop. Si el tema de iconos del
# sistema (el de LXQt) tiene ese icono, se usa el del sistema; si no, se dibuja
# el nuestro. Los contextos que necesitan un color concreto (iconos blancos
# sobre botones de acento, avisos, etc.) piden prefer_theme=False.

THEME_NAMES: dict[str, str] = {
    "back": "go-previous", "forward": "go-next", "chevron_down": "go-down",
    "chevron_left": "go-previous", "chevron_right": "go-next",
    "search": "system-search", "close": "window-close", "menu": "open-menu",
    "refresh": "view-refresh", "updates": "system-software-update",
    "download": "folder-download", "trash": "user-trash", "open": "document-open",
    "check": "emblem-checked", "check_circle": "dialog-ok-apply",
    "warning": "dialog-warning", "info": "dialog-information",
    "globe": "applications-internet", "briefcase": "applications-office",
    "palette": "applications-graphics", "music": "applications-multimedia",
    "video": "applications-multimedia", "gamepad": "applications-games",
    "code": "applications-development", "book": "applications-education",
    "flask": "applications-science", "gear": "applications-system",
    "wrench": "applications-utilities", "sliders": "preferences-system",
    "accessibility": "preferences-desktop-accessibility", "home": "go-home",
    "package": "package-x-generic", "layers": "application-x-executable",
    "grid": "view-grid", "photo": "image-x-generic",
    "app_placeholder": "application-default-icon", "star": "starred",
    "clock": "preferences-system-time", "shield": "security-high",
    "play": "media-playback-start", "tag": "tag",
    "bolt": "preferences-system-power-management", "clean": "edit-clear-all",
    "desktop": "computer", "arrow_right": "go-next", "user": "user-identity",
    "sparkles": "applications-featured",
}

_THEME_ICON_CACHE: dict[str, QIcon] = {}


def theme_icons_enabled() -> bool:
    """Se pueden desactivar con LXSTORE_NO_THEME_ICONS=1."""
    return os.environ.get("LXSTORE_NO_THEME_ICONS", "").strip().lower() not in ("1", "true", "yes", "on")


def clear_theme_cache() -> None:
    """Olvida los iconos del tema cacheados (al cambiar el tema de iconos)."""
    _THEME_ICON_CACHE.clear()


def theme_icon(name: str) -> QIcon:
    """QIcon del tema del sistema para un icono semántico (o QIcon nulo)."""
    if not theme_icons_enabled():
        return QIcon()
    theme_name = THEME_NAMES.get(name)
    if not theme_name:
        return QIcon()
    cached = _THEME_ICON_CACHE.get(theme_name)
    if cached is None:
        cached = QIcon.fromTheme(theme_name)
        _THEME_ICON_CACHE[theme_name] = cached
    return cached


def theme_pixmap(name: str, size: int = 20, dpr: float = 2.0) -> QPixmap | None:
    """Pixmap del icono del sistema al tamaño pedido, o None si no existe."""
    ic = theme_icon(name)
    if ic.isNull():
        return None
    pm = ic.pixmap(QSize(int(size), int(size)), float(dpr))
    if pm is None or pm.isNull():
        return None
    return pm


def _faded(pm: QPixmap, opacity: float) -> QPixmap:
    """Copia semitransparente de un pixmap (para el estado desactivado)."""
    result = QPixmap(pm.size())
    result.setDevicePixelRatio(pm.devicePixelRatio())
    result.fill(Qt.GlobalColor.transparent)
    p = QPainter(result)
    p.setOpacity(opacity)
    p.drawPixmap(0, 0, pm)
    p.end()
    return result


def pixmap_auto(name: str, color: QColor | str, size: int = 20, *, prefer_theme: bool = True,
                dpr: float = 2.0) -> QPixmap:
    """Icono del tema del sistema si existe; si no, el dibujado por nosotros."""
    if prefer_theme:
        pm = theme_pixmap(name, size, dpr)
        if pm is not None:
            return pm
    return pixmap(name, color, size, dpr if prefer_theme else 1.0)


def icon(name: str, color: QColor | str, size: int = 20, disabled_color: QColor | str | None = None,
         checked_color: QColor | str | None = None, *, prefer_theme: bool = False) -> QIcon:
    """Crea un QIcon con variantes normal/desactivado/seleccionado.

    Con prefer_theme=True se usa el icono del tema del sistema si el tema de
    iconos activo lo proporciona; si no, se dibuja el icono propio con `color`.
    """
    if prefer_theme:
        pm = theme_pixmap(name, size)
        if pm is not None:
            ic = QIcon()
            ic.addPixmap(pm, QIcon.Mode.Normal, QIcon.State.Off)
            ic.addPixmap(pm, QIcon.Mode.Active, QIcon.State.Off)
            if disabled_color is not None:
                ic.addPixmap(_faded(pm, 0.35), QIcon.Mode.Disabled, QIcon.State.Off)
            if checked_color is not None:
                ic.addPixmap(pixmap(name, checked_color, size, 2.0), QIcon.Mode.Normal, QIcon.State.On)
                ic.addPixmap(pixmap(name, checked_color, size, 2.0), QIcon.Mode.Active, QIcon.State.On)
            return ic
    ic = QIcon()
    dpr = 2.0
    ic.addPixmap(pixmap(name, color, size, dpr), QIcon.Mode.Normal, QIcon.State.Off)
    ic.addPixmap(pixmap(name, color, size, dpr), QIcon.Mode.Active, QIcon.State.Off)
    if disabled_color is not None:
        ic.addPixmap(pixmap(name, disabled_color, size, dpr), QIcon.Mode.Disabled, QIcon.State.Off)
    if checked_color is not None:
        ic.addPixmap(pixmap(name, checked_color, size, dpr), QIcon.Mode.Normal, QIcon.State.On)
        ic.addPixmap(pixmap(name, checked_color, size, dpr), QIcon.Mode.Active, QIcon.State.On)
    return ic


# ---------------------------------------------------------------------------
# Icono de la aplicación (bolsa de la compra sobre degradado)
# ---------------------------------------------------------------------------


def app_icon_pixmap(size: int = 128, accent: QColor | str = "#2f6ac4",
                    highlight: QColor | str = "#3f8ee0") -> QPixmap:
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    s = size / 64.0
    p.scale(s, s)
    # Fondo redondeado con degradado
    grad = QLinearGradient(0, 0, 64, 64)
    grad.setColorAt(0.0, QColor(highlight))
    grad.setColorAt(1.0, QColor(accent))
    path = QPainterPath()
    path.addRoundedRect(QRectF(3, 3, 58, 58), 15, 15)
    p.fillPath(path, grad)
    # Brillo superior sutil
    sheen = QLinearGradient(0, 3, 0, 34)
    sheen.setColorAt(0.0, QColor(255, 255, 255, 58))
    sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
    p.fillPath(path, sheen)
    # Asa de la bolsa
    pen = QPen(QColor(255, 255, 255, 235), 3.4)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    arc = QPainterPath()
    arc.moveTo(22.5, 26.5)
    arc.cubicTo(22.5, 12.5, 41.5, 12.5, 41.5, 26.5)
    p.drawPath(arc)
    # Cuerpo de la bolsa
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#ffffff"))
    body = QPainterPath()
    body.moveTo(15.5, 25.5)
    body.lineTo(48.5, 25.5)
    body.quadTo(50.4, 25.5, 50.1, 27.4)
    body.lineTo(47.2, 48.6)
    body.quadTo(46.9, 51, 44.5, 51)
    body.lineTo(19.5, 51)
    body.quadTo(17.1, 51, 16.8, 48.6)
    body.lineTo(13.9, 27.4)
    body.quadTo(13.6, 25.5, 15.5, 25.5)
    body.closeSubpath()
    p.fillPath(body, QColor("#ffffff"))
    # Flecha de descarga en el centro de la bolsa
    arrow = QLinearGradient(0, 30, 0, 46)
    arrow.setColorAt(0.0, QColor(highlight))
    arrow.setColorAt(1.0, QColor(accent))
    pen = QPen(QBrush(arrow), 4.0)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.drawLine(QPointF(32, 31.5), QPointF(32, 43.5))
    p.drawPolyline(QPolygonF([QPointF(26.2, 38.2), QPointF(32, 44.0), QPointF(37.8, 38.2)]))
    p.end()
    pm.setDevicePixelRatio(1.0)
    return pm


def app_icon(accent: QColor | str = "#2f6ac4", highlight: QColor | str = "#3f8ee0") -> QIcon:
    ic = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        ic.addPixmap(app_icon_pixmap(size, accent, highlight))
    return ic
