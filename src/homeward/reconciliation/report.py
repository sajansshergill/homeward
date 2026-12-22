"""Write reconciliation results to recon.recon_results and diff samples to recon.recon_diffs."""

from __future__ import annotations

from typing import Any

from homeward.common.audit import now_iso
from homeward.reconciliation.checks.common import CheckResult

SAMPLE_SIZE = 50


def write_report(store: Any, run_id: str, results: list[CheckResult], sample_size: int = SAMPLE_SIZE) -> dict[str, int]:
    checked_at = now_iso()
    result_rows = []
    diff_rows = []
    for result in results:
        row = result.as_row()
        row.update({"run_id": run_id, "checked_at": checked_at, "diff_count": len(result.diffs)})
        result_rows.append(row)
        for diff in result.diffs[:sample_size]:
            diff_rows.append({
                "run_id": run_id,
                "domain": result.domain,
                "check": result.check,
                "diff_type": diff.get("diff_type"),
                "key": None if diff.get("key") is None else str(diff.get("key")),
                "legacy_value": diff.get("legacy_value"),
                "target_value": diff.get("target_value"),
                "columns": diff.get("columns"),
                "legacy_record": diff.get("legacy_record"),
                "target_record": diff.get("target_record"),
                "checked_at": checked_at,
            })
    store.replace_where("recon", "recon_results", result_rows, "run_id", run_id)
    store.replace_where("recon", "recon_diffs", diff_rows, "run_id", run_id)
    return {"results": len(result_rows), "diff_samples": len(diff_rows)}


def latest_results(store: Any, domain: str | None = None) -> list[dict[str, Any]]:
    rows = store.read("recon", "recon_results")
    if not rows:
        return []
    latest = max(rows, key=lambda r: r.get("checked_at") or "")["run_id"]
    return [r for r in rows if r.get("run_id") == latest and (domain is None or r.get("domain") == domain)]
