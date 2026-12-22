"""Financial sum check: amounts match to the cent, per month and per currency."""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import Any

from homeward.harmonization.currency import normalize_currency, to_decimal
from homeward.reconciliation.checks.common import FAIL, PASS, CheckResult, key_text

TOLERANCE = Decimal("0.00")


def group_sums(rows: list[dict[str, Any]], amount: str, currency: str, date: str, key: str,
               excluded_keys: set[str] | None = None) -> dict[str, tuple[Decimal, int]]:
    excluded_keys = excluded_keys or set()
    sums: dict[str, Decimal] = defaultdict(Decimal)
    counts: dict[str, int] = defaultdict(int)
    for row in rows:
        if key_text(row.get(key)) in excluded_keys:
            continue
        month = str(row.get(date) or "")[:7] or "unknown"
        group = f"{normalize_currency(row.get(currency)) or 'NULL'}|{month}"
        sums[group] += to_decimal(row.get(amount)) or Decimal(0)
        counts[group] += 1
    return {group: (sums[group].quantize(Decimal("0.01")), counts[group]) for group in sums}


def financial_sum_check(domain: str, legacy: list[dict[str, Any]], target: list[dict[str, Any]], *,
                        amount: str, currency: str = "currency", legacy_date: str, target_date: str,
                        key: str, excluded_keys: set[str] | None = None,
                        control_totals: list[dict[str, Any]] | None = None,
                        check_name: str = "financial_sum",
                        control_rows: list[dict[str, Any]] | None = None) -> CheckResult:
    legacy_groups = group_sums(legacy, amount, currency, legacy_date, key, excluded_keys)
    target_groups = group_sums(target, amount, currency, target_date, key)

    diffs = []
    for group in sorted(set(legacy_groups) | set(target_groups)):
        legacy_sum, legacy_count = legacy_groups.get(group, (Decimal("0.00"), 0))
        target_sum, target_count = target_groups.get(group, (Decimal("0.00"), 0))
        if abs(legacy_sum - target_sum) > TOLERANCE or legacy_count != target_count:
            diffs.append({
                "key": group,
                "diff_type": "SUM_MISMATCH",
                "legacy_value": f"{legacy_sum} ({legacy_count} rows)",
                "target_value": f"{target_sum} ({target_count} rows)",
            })

    control_mismatches = []
    if control_totals:
        # Control totals are computed at the source over every row, including rows
        # that reconciliation excludes, so compare them with the unexcluded legacy sums.
        all_legacy = group_sums(control_rows if control_rows is not None else legacy,
                                amount, currency, legacy_date, key)
        for total in control_totals:
            if total.get("metric") not in (None, amount):
                continue
            group = str(total.get("grp"))
            expected = (to_decimal(total.get("val")) or Decimal(0)).quantize(Decimal("0.01"))
            actual, count = all_legacy.get(group, (Decimal("0.00"), 0))
            if expected != actual or int(total.get("cnt", count)) != count:
                control_mismatches.append({
                    "key": group,
                    "diff_type": "CONTROL_TOTAL_MISMATCH",
                    "legacy_value": f"{expected} ({total.get('cnt')} rows)",
                    "target_value": f"{actual} ({count} rows)",
                })

    legacy_total = sum((v[0] for v in legacy_groups.values()), Decimal("0.00"))
    target_total = sum((v[0] for v in target_groups.values()), Decimal("0.00"))
    all_diffs = diffs + control_mismatches
    return CheckResult(
        check=check_name,
        domain=domain,
        status=PASS if not all_diffs else FAIL,
        legacy_value=legacy_total,
        target_value=target_total,
        difference=(target_total - legacy_total).quantize(Decimal("0.01")),
        details={
            "groups_compared": len(set(legacy_groups) | set(target_groups)),
            "groups_mismatched": len(diffs),
            "control_total_mismatches": len(control_mismatches),
            "grouping": "currency and month",
        },
        diffs=all_diffs,
    )
