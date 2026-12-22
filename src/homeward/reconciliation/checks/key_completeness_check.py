"""Key completeness check: every legacy business key exists in the target, with no orphans either way."""

from __future__ import annotations

from collections import Counter
from typing import Any

from homeward.reconciliation.checks.common import FAIL, PASS, CheckResult, key_text


def key_completeness_check(domain: str, legacy: list[dict[str, Any]], target: list[dict[str, Any]], key: str,
                           excluded_keys: set[str] | None = None,
                           check_name: str = "key_completeness") -> CheckResult:
    excluded_keys = excluded_keys or set()
    legacy_keys = {key_text(r.get(key)) for r in legacy} - excluded_keys - {None}
    target_list = [key_text(r.get(key)) for r in target]
    target_keys = set(target_list) - {None}

    missing = sorted(legacy_keys - target_keys, key=_sort)
    extra = sorted(target_keys - legacy_keys, key=_sort)
    duplicates = sorted((k for k, n in Counter(target_list).items() if n > 1 and k is not None), key=_sort)
    null_keys = sum(1 for k in target_list if k is None)

    diffs = [{"key": k, "diff_type": "MISSING", "legacy_value": k, "target_value": None} for k in missing]
    diffs += [{"key": k, "diff_type": "EXTRA", "legacy_value": None, "target_value": k} for k in extra]
    diffs += [{"key": k, "diff_type": "DUPLICATE", "legacy_value": None, "target_value": k} for k in duplicates]

    ok = not missing and not extra and not duplicates and null_keys == 0
    return CheckResult(
        check=check_name,
        domain=domain,
        status=PASS if ok else FAIL,
        legacy_value=len(legacy_keys),
        target_value=len(target_keys),
        difference=len(missing) + len(extra) + len(duplicates) + null_keys,
        details={
            "missing_in_target": len(missing),
            "extra_in_target": len(extra),
            "duplicate_in_target": len(duplicates),
            "null_keys_in_target": null_keys,
        },
        diffs=diffs,
    )


def _sort(value: Any):
    text = str(value)
    return (0, int(text)) if text.isdigit() else (1, text)
