"""Deduplication by business key, keeping the most recent version of each record."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from typing import Any


def _order_value(row: dict[str, Any], order_by: Sequence[str]) -> tuple:
    return tuple("" if row.get(column) is None else str(row.get(column)) for column in order_by)


def latest_per_key(rows: Iterable[dict[str, Any]], key: str | Sequence[str],
                   order_by: Sequence[str] = ("updated_on",),
                   key_fn: Callable[[dict[str, Any]], Any] | None = None) -> list[dict[str, Any]]:
    """Return one row per key: the row with the greatest ordering value.

    Ties keep the row that appears later in the input.
    """
    keys = (key,) if isinstance(key, str) else tuple(key)
    best: dict[Any, tuple[tuple, int, dict[str, Any]]] = {}
    for position, row in enumerate(rows):
        identity = key_fn(row) if key_fn else tuple(None if row.get(k) is None else str(row.get(k)) for k in keys)
        candidate = (_order_value(row, order_by), position, row)
        current = best.get(identity)
        if current is None or candidate[:2] >= current[:2]:
            best[identity] = candidate
    return [item[2] for item in sorted(best.values(), key=lambda item: item[1])]


def duplicate_keys(rows: Iterable[dict[str, Any]], key: str | Sequence[str]) -> dict[Any, int]:
    """Keys that occur more than once, with their occurrence counts."""
    keys = (key,) if isinstance(key, str) else tuple(key)
    counts: dict[Any, int] = {}
    for row in rows:
        identity = tuple(None if row.get(k) is None else str(row.get(k)) for k in keys)
        if len(identity) == 1:
            identity = identity[0]
        counts[identity] = counts.get(identity, 0) + 1
    return {k: n for k, n in counts.items() if n > 1}


def drop_exact_duplicates(rows: Iterable[dict[str, Any]], ignore: Sequence[str] = ()) -> list[dict[str, Any]]:
    seen: set[tuple] = set()
    out = []
    for row in rows:
        signature = tuple(sorted((k, str(v)) for k, v in row.items() if k not in ignore))
        if signature in seen:
            continue
        seen.add(signature)
        out.append(row)
    return out
