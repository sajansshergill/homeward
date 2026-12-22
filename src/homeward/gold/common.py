"""Shared helpers for the gold dimensional model."""

from __future__ import annotations

import hashlib
from typing import Any

UNKNOWN_KEY = -1


def surrogate_key(*parts: Any) -> int:
    """Stable positive 63-bit surrogate key derived from the business key."""
    text = "|".join("" if p is None else str(p) for p in parts)
    return int(hashlib.sha256(text.encode("utf-8")).hexdigest()[:15], 16)


def date_key(value: Any) -> int:
    if value in (None, ""):
        return UNKNOWN_KEY
    text = str(value)[:10].replace("-", "")
    return int(text) if text.isdigit() and len(text) == 8 else UNKNOWN_KEY


def is_true(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"true", "1", "y"}


def number(value: Any) -> float:
    if value in (None, ""):
        return 0.0
    return float(value)
