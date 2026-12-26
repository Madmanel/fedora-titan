"""Traducción al idioma del sistema de las fichas de aplicaciones (con caché local).

Algunas aplicaciones de Flathub no incluyen su traducción en los
metadatos AppStream. Para esas fichas se ofrece una traducción bajo demanda
(y opcionalmente automática) usando el servicio público de traducción de
Google. El resultado se guarda en caché para no repetir peticiones.
"""
from __future__ import annotations

import hashlib
import html
import json
import os
import re
import threading
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Optional

import oliba_idioma

from .models import AppEntry

IDIOMA = oliba_idioma.actual()
_CACHE_LOCK = threading.Lock()
_CACHE: Optional[dict] = None

_EN_WORDS = (
    "the", "and", "with", "your", "you", "for", "from", "this", "that", "are",
    "is", "to", "of", "in", "on", "can", "will", "not", "have", "use", "using",
    "more", "fast", "free", "open", "safe", "private", "easy", "tool", "online",
    "browser", "feature", "features", "support", "supports", "create", "edit",
    "manage", "files", "images", "video", "music", "game", "games", "app",
    "apps", "application", "applications", "built", "designed", "simple",
)
_ES_WORDS = (
    "el", "la", "los", "las", "de", "que", "y", "para", "con", "una", "un",
    "por", "en", "es", "del", "se", "su", "sus", "como", "más", "desde",
    "puedes", "aplicación", "aplicaciones", "rápido", "seguro", "privado",
    "gratis", "libre", "abierto", "herramienta", "archivos", "imágenes",
    "vídeo", "música", "juegos", "navegador", "crear", "editar", "gestionar",
)


def cache_file() -> Path:
    base = os.environ.get("XDG_CACHE_HOME") or os.path.join(Path.home(), ".cache")
    directory = Path(base) / "lxstore"
    directory.mkdir(parents=True, exist_ok=True)
    return directory / "translations.json"


def _load_cache() -> dict:
    global _CACHE
    if _CACHE is not None:
        return _CACHE
    try:
        with open(cache_file(), "r", encoding="utf-8") as fh:
            data = json.load(fh)
        _CACHE = data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        _CACHE = {}
    return _CACHE


def _save_cache() -> None:
    path = cache_file()
    tmp = path.with_suffix(".tmp")
    with _CACHE_LOCK:
        data = dict(_CACHE or {})
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, separators=(",", ":"))
            os.replace(tmp, path)
        except OSError:
            try:
                tmp.unlink()
            except OSError:
                pass


def _source_hash(entry: AppEntry) -> str:
    raw = ("" if IDIOMA == "es" else IDIOMA + "\0") + (entry.summary or "") + "\0" + (entry.description or "")
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def cached(entry: AppEntry) -> Optional[dict]:
    """Traducción guardada para la entrada, si sigue correspondiendo al texto actual."""
    with _CACHE_LOCK:
        data = _load_cache().get(entry.key)
    if not isinstance(data, dict):
        return None
    if data.get("hash") != _source_hash(entry):
        return None
    if not (data.get("summary") or data.get("description")):
        return None
    return data


def cached_summary(entry: AppEntry) -> str:
    data = cached(entry)
    if data and isinstance(data.get("summary"), str):
        return data["summary"]
    return ""


def html_to_text(value: str) -> str:
    """Convierte la descripción HTML del catálogo en texto plano."""
    if not value:
        return ""
    text = re.sub(r"(?i)<br\s*/?>", "\n", value)
    text = re.sub(r"(?i)</(p|div|li|h[1-6])>", "\n\n", text)
    text = re.sub(r"(?i)<li[^>]*>", "• ", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text).replace("\xa0", " ")
    return text


def html_to_paragraphs(value: str) -> list[str]:
    text = html_to_text(value)
    paragraphs = [re.sub(r"\s+", " ", part).strip() for part in re.split(r"\n\s*\n|\n", text)]
    return [p for p in paragraphs if p]


def looks_english(*texts: str) -> bool:
    """Heurística sencilla para detectar textos en inglés sin llamar a la red."""
    if IDIOMA == "en":
        return False        # ya se entiende: no hay nada que ofrecer
    plain = " ".join(t for t in texts if t).lower()
    if len(plain) < 12:
        return False
    en = len(re.findall(r"\b(" + "|".join(_EN_WORDS) + r")\b", plain))
    es = len(re.findall(r"\b(" + "|".join(_ES_WORDS) + r")\b", plain))
    return en >= 2 and en > es * 1.25


def _chunks(text: str, limit: int = 1800) -> list[str]:
    """Trocea un texto largo por frases para respetar el límite del traductor."""
    text = text.strip()
    if not text:
        return []
    if len(text) <= limit:
        return [text]
    pieces = re.split(r"(?<=[.!?;:])\s+", text)
    chunks: list[str] = []
    current = ""
    for piece in pieces:
        if len(piece) > limit:
            words = piece.split(" ")
            for word in words:
                if current and len(current) + len(word) + 1 > limit:
                    chunks.append(current)
                    current = ""
                current = (current + " " + word).strip() if current else word
            continue
        if current and len(current) + len(piece) + 1 > limit:
            chunks.append(current)
            current = piece
        else:
            current = (current + " " + piece).strip() if current else piece
    if current:
        chunks.append(current)
    return chunks


def _translate_text(text: str, target: str = IDIOMA) -> str:
    text = (text or "").strip()
    if not text:
        return ""
    result: list[str] = []
    for chunk in _chunks(text):
        params = urllib.parse.urlencode({
            "client": "gtx", "sl": "auto", "tl": target, "dt": "t", "q": chunk,
        })
        req = urllib.request.Request(
            "https://translate.googleapis.com/translate_a/single?" + params,
            headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) lxstore"},
        )
        with urllib.request.urlopen(req, timeout=15) as response:
            payload = json.loads(response.read().decode("utf-8"))
        pieces = payload[0] if isinstance(payload, list) and payload else []
        translated = "".join(
            part[0] for part in pieces
            if isinstance(part, list) and part and isinstance(part[0], str)
        ).strip()
        if translated:
            result.append(translated)
    return " ".join(result)


def translate_entry(entry: AppEntry) -> dict:
    """Traduce resumen y descripción y guarda el resultado en caché.

    Lanza una excepción si la red o el servicio fallan.
    """
    summary = _translate_text(entry.summary) if (entry.summary or "").strip() else ""
    paragraphs = html_to_paragraphs(entry.description or "")
    translated_paragraphs: list[str] = []
    for paragraph in paragraphs:
        translated = _translate_text(paragraph)
        if translated:
            translated_paragraphs.append(translated)
    description_html = "".join(
        f"<p>{html.escape(p)}</p>" for p in translated_paragraphs if p.strip()
    )
    data = {
        "hash": _source_hash(entry),
        "summary": summary,
        "description": description_html,
    }
    global _CACHE
    with _CACHE_LOCK:
        cache = _load_cache()
        cache[entry.key] = data
        _CACHE = cache
    _save_cache()
    return data
