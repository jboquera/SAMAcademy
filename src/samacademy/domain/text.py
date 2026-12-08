"""Utilidades de texto compartidas por el dominio."""

from __future__ import annotations

import unicodedata


def fold(text: str | None) -> str:
    """Minúsculas, sin espacios extremos ni tildes: ``' Miércoles '`` -> ``'miercoles'``."""
    decomposed = unicodedata.normalize("NFKD", (text or "").strip().lower())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))
