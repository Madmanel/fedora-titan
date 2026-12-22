"""Contexto compartido por los widgets de la interfaz."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from .theme import Theme

if TYPE_CHECKING:  # pragma: no cover
    from .images import ImageLoader
    from .store import Store


@dataclass
class AppContext:
    theme: Theme
    store: "Store"
    images: "ImageLoader"
    # Estado interno para reaplicar la fuente compacta al cambiar de tema.
    font_state: dict = field(default_factory=dict)
    icon_theme: str = ""     # nombre del tema de iconos activo al construir la UI
