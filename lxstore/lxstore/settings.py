"""Preferencias persistentes de la Tienda (QSettings)."""
from __future__ import annotations

from PySide6.QtCore import QSettings

_ORG = "Titan"
_APP = "Store"


def _settings() -> QSettings:
    return QSettings(_ORG, _APP)


def get_bool(key: str, default: bool = True) -> bool:
    value = _settings().value(key, default)
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("1", "true", "yes", "on", "sí", "si")


def set_bool(key: str, value: bool) -> None:
    s = _settings()
    s.setValue(key, bool(value))
    s.sync()
