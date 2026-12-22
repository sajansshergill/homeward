"""Slowly changing dimension type 2.

Each version of a record is valid from ``effective_from`` until ``effective_to``.
The current version has ``is_current = true`` and ``effective_to = 9999-12-31``.
When tracked attributes change, the current version is closed and a new version
is opened. Reapplying the same input changes nothing.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

from homeward.common.hashing import python_row_hash

HIGH_DATE = "9999-12-31T00:00:00"
SCD_COLUMNS = ("effective_from", "effective_to", "is_current", "scd_hash", "version")


def attribute_hash(row: dict[str, Any], tracked: Sequence[str]) -> str:
    return python_row_hash({column: row.get(column) for column in tracked})


def apply_scd2(existing: Iterable[dict[str, Any]], incoming: Iterable[dict[str, Any]], key: str,
               tracked: Sequence[str], effective_at: str, delete_missing: bool = False) -> list[dict[str, Any]]:
    """Return the full history after applying ``incoming`` to ``existing``."""
    history = [dict(row) for row in existing]
    current_index: dict[str, int] = {}
    max_version: dict[str, int] = {}
    for index, row in enumerate(history):
        identity = str(row.get(key))
        max_version[identity] = max(max_version.get(identity, 0), int(row.get("version") or 1))
        if _truthy(row.get("is_current")):
            current_index[identity] = index

    seen: set[str] = set()
    for row in incoming:
        identity = str(row.get(key))
        seen.add(identity)
        new_hash = attribute_hash(row, tracked)
        index = current_index.get(identity)
        if index is not None and history[index].get("scd_hash") == new_hash:
            continue
        if index is not None:
            history[index]["effective_to"] = effective_at
            history[index]["is_current"] = False
        version = max_version.get(identity, 0) + 1
        max_version[identity] = version
        record = {k: v for k, v in row.items() if k not in SCD_COLUMNS}
        record.update({
            "effective_from": effective_at,
            "effective_to": HIGH_DATE,
            "is_current": True,
            "scd_hash": new_hash,
            "version": version,
        })
        history.append(record)
        current_index[identity] = len(history) - 1

    if delete_missing:
        for identity, index in current_index.items():
            if identity not in seen and _truthy(history[index].get("is_current")):
                history[index]["effective_to"] = effective_at
                history[index]["is_current"] = False

    history.sort(key=lambda r: (str(r.get(key)), int(r.get("version") or 1)))
    return history


def current_rows(history: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    return [row for row in history if _truthy(row.get("is_current"))]


def _truthy(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"true", "1", "y"}


def merge_scd2_sql(target: str, source_view: str, key: str, tracked: Sequence[str]) -> list[str]:
    """Delta MERGE statements implementing the same logic on Databricks.

    The source view must contain the incoming rows plus ``scd_hash`` and the
    effective timestamp column ``effective_at``. Changed keys are staged twice:
    once to close the current version and once to insert the new version.
    """
    change = " OR ".join(f"NOT (t.`{c}` <=> s.`{c}`)" for c in tracked)
    staged = f"""
CREATE OR REPLACE TEMP VIEW {source_view}_staged AS
SELECT NULL AS merge_key, s.* FROM {source_view} s
UNION ALL
SELECT s.`{key}` AS merge_key, s.* FROM {source_view} s
JOIN {target} t ON t.`{key}` = s.`{key}` AND t.is_current = true
WHERE {change}
"""
    merge = f"""
MERGE INTO {target} t
USING {source_view}_staged s
ON t.`{key}` = s.merge_key AND t.is_current = true
WHEN MATCHED AND ({change}) THEN
  UPDATE SET t.is_current = false, t.effective_to = s.effective_at
WHEN NOT MATCHED AND s.merge_key IS NULL THEN
  INSERT *
"""
    return [staged.strip(), merge.strip()]
