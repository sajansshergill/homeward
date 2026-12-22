"""Rejected rows go to <table>_quarantine with the failed rule names; the pipeline keeps running."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from homeward.common.audit import now_iso
from homeward.common.logging import get_run_id


def quarantine_rows(table: str, rejected: Iterable[dict[str, Any]], key: str, run_id: str | None = None) -> list[dict[str, Any]]:
    run_id = run_id or get_run_id()
    stamp = now_iso()
    out = []
    for row in rejected:
        rules = list(row.get("_failed_rules") or [])
        record = {k: v for k, v in row.items() if k != "_failed_rules"}
        record.update({
            "_quarantine_table": table,
            "_quarantine_key": None if row.get(key) is None else str(row.get(key)),
            "_failed_rules": rules,
            "_failed_rule": rules[0] if rules else None,
            "_quarantined_at": stamp,
            "_run_id": run_id,
        })
        out.append(record)
    return out


def write_quarantine(store: Any, table: str, rejected: Iterable[dict[str, Any]], key: str,
                     run_id: str | None = None) -> int:
    """Replace the quarantine contents for this table with the latest rejected rows."""
    rows = quarantine_rows(table, rejected, key, run_id)
    return store.write("silver", f"{table}_quarantine", rows)


def quarantined_keys(store: Any, table: str) -> set[str]:
    return {str(r.get("_quarantine_key")) for r in store.read("silver", f"{table}_quarantine")
            if r.get("_quarantine_key") is not None}
