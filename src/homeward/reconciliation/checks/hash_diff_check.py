"""Hash diff check: per-key SHA-256 over canonical columns flags missing, extra and changed records."""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Callable
from typing import Any

from homeward.common.hashing import python_row_hash
from homeward.reconciliation.checks.common import FAIL, PASS, CheckResult, key_text


def hash_diff_check(domain: str, legacy: list[dict[str, Any]], target: list[dict[str, Any]], key: str,
                    legacy_projection: Callable[[dict[str, Any]], dict[str, Any]],
                    target_projection: Callable[[dict[str, Any]], dict[str, Any]],
                    excluded_keys: set[str] | None = None,
                    check_name: str = "hash_diff") -> CheckResult:
    excluded_keys = excluded_keys or set()

    legacy_hashes: dict[str, tuple[str, dict[str, Any]]] = {}
    for row in legacy:
        k = key_text(row.get(key))
        if k is None or k in excluded_keys:
            continue
        projected = legacy_projection(row)
        legacy_hashes[k] = (python_row_hash(projected), projected)

    target_hashes: dict[str, list[tuple[str, dict[str, Any]]]] = defaultdict(list)
    for row in target:
        k = key_text(row.get(key))
        projected = target_projection(row)
        target_hashes[k].append((python_row_hash(projected), projected))

    missing, extra, changed, duplicated = [], [], [], []
    for k, (legacy_hash, legacy_row) in legacy_hashes.items():
        if k not in target_hashes:
            missing.append({"key": k, "diff_type": "MISSING", "legacy_value": legacy_hash, "target_value": None,
                            "columns": None})
            continue
        versions = target_hashes[k]
        if len(versions) > 1:
            duplicated.append({"key": k, "diff_type": "DUPLICATE", "legacy_value": legacy_hash,
                               "target_value": ",".join(v[0] for v in versions), "columns": None})
        if all(v[0] != legacy_hash for v in versions):
            target_row = versions[0][1]
            columns = sorted(c for c in set(legacy_row) | set(target_row)
                             if str(legacy_row.get(c)) != str(target_row.get(c)))
            changed.append({
                "key": k,
                "diff_type": "CHANGED",
                "legacy_value": legacy_hash,
                "target_value": versions[0][0],
                "columns": ",".join(columns),
                "legacy_record": json.dumps({c: legacy_row.get(c) for c in columns}, sort_keys=True),
                "target_record": json.dumps({c: target_row.get(c) for c in columns}, sort_keys=True),
            })

    for k, versions in target_hashes.items():
        if k not in legacy_hashes:
            extra.append({"key": k, "diff_type": "EXTRA", "legacy_value": None,
                          "target_value": versions[0][0], "columns": None})

    diffs = missing + extra + changed + duplicated
    return CheckResult(
        check=check_name,
        domain=domain,
        status=PASS if not diffs else FAIL,
        legacy_value=len(legacy_hashes),
        target_value=sum(len(v) for v in target_hashes.values()),
        difference=len(diffs),
        details={
            "missing": len(missing),
            "extra": len(extra),
            "changed": len(changed),
            "duplicate": len(duplicated),
        },
        diffs=diffs,
    )


def fingerprint_check(domain: str, fingerprints: list[dict[str, Any]], bronze_rows: list[dict[str, Any]],
                      key: str) -> CheckResult | None:
    """Compare extractor fingerprints with hashes recomputed from bronze, proving ingestion kept every value."""
    if not fingerprints:
        return None
    expected = {key_text(f.get("key")): f.get("row_hash") for f in fingerprints}
    actual = {
        key_text(r.get(key)): python_row_hash({c: v for c, v in r.items() if not c.startswith("_")})
        for r in bronze_rows
    }
    diffs = []
    for k in sorted(set(expected) | set(actual), key=lambda v: (v is None, str(v))):
        if expected.get(k) != actual.get(k):
            kind = "MISSING" if k not in actual else "EXTRA" if k not in expected else "CHANGED"
            diffs.append({"key": k, "diff_type": kind, "legacy_value": expected.get(k),
                          "target_value": actual.get(k), "columns": None})
    return CheckResult(
        check="source_fingerprint",
        domain=domain,
        status=PASS if not diffs else FAIL,
        legacy_value=len(expected),
        target_value=len(actual),
        difference=len(diffs),
        details={"mismatched": len(diffs)},
        diffs=diffs,
    )
