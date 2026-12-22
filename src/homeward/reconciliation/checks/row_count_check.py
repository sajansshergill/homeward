"""Row count check: legacy active rows equal target rows after documented exclusions."""

from __future__ import annotations

from typing import Any

from homeward.reconciliation.checks.common import FAIL, PASS, CheckResult, key_text


def row_count_check(domain: str, legacy: list[dict[str, Any]], target: list[dict[str, Any]], key: str,
                    excluded_keys: set[str] | None = None) -> CheckResult:
    excluded_keys = excluded_keys or set()
    legacy_keys = [key_text(r.get(key)) for r in legacy]
    expected = [k for k in legacy_keys if k not in excluded_keys]
    legacy_count = len(expected)
    target_count = len(target)
    difference = target_count - legacy_count
    return CheckResult(
        check="row_count",
        domain=domain,
        status=PASS if difference == 0 else FAIL,
        legacy_value=legacy_count,
        target_value=target_count,
        difference=difference,
        details={
            "legacy_rows_before_exclusions": len(legacy_keys),
            "excluded_rows": len(legacy_keys) - legacy_count,
            "exclusions": "soft-deleted rows and rows rejected by documented quality rules",
        },
    )
