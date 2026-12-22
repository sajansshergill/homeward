"""Migration sign-off gate stored in recon.migration_signoff.

    PENDING -> EXTRACTED -> RECONCILING -> RECONCILED -> SIGNED_OFF
                                   \\-> FAILED

SIGNED_OFF requires every check to pass (status RECONCILED) and a named approver.
"""

from __future__ import annotations

from typing import Any

from homeward.common.audit import now_iso

PENDING = "PENDING"
EXTRACTED = "EXTRACTED"
RECONCILING = "RECONCILING"
RECONCILED = "RECONCILED"
SIGNED_OFF = "SIGNED_OFF"
FAILED = "FAILED"

STATES = (PENDING, EXTRACTED, RECONCILING, RECONCILED, SIGNED_OFF, FAILED)
DOMAINS = ("travelers", "bookings", "payments", "feedback")

ALLOWED = {
    PENDING: {EXTRACTED, RECONCILING, FAILED},
    EXTRACTED: {RECONCILING, EXTRACTED, FAILED},
    RECONCILING: {RECONCILED, FAILED, RECONCILING},
    RECONCILED: {SIGNED_OFF, RECONCILING, FAILED, RECONCILED},
    SIGNED_OFF: {RECONCILING, FAILED, SIGNED_OFF},
    FAILED: {RECONCILING, EXTRACTED, FAILED},
}


class SignoffError(RuntimeError):
    pass


def get_status(store: Any, domain: str) -> dict[str, Any]:
    for row in store.read("recon", "migration_signoff"):
        if row.get("domain") == domain:
            return row
    return {"domain": domain, "status": PENDING, "run_id": None, "approved_by": None,
            "approved_at": None, "updated_at": None, "checks": {}}


def all_statuses(store: Any, domains: tuple[str, ...] = DOMAINS) -> list[dict[str, Any]]:
    return [get_status(store, domain) for domain in domains]


def _save(store: Any, row: dict[str, Any]) -> dict[str, Any]:
    store.merge("recon", "migration_signoff", [row], ["domain"])
    return row


def update_signoff(store: Any, domain: str, status: str, run_id: str | None = None,
                   checks: dict[str, str] | None = None) -> dict[str, Any]:
    if status not in STATES:
        raise SignoffError(f"Unknown sign-off status {status!r}")
    if status == SIGNED_OFF:
        raise SignoffError("Use sign_off() with a named approver to mark a domain SIGNED_OFF")
    current = get_status(store, domain)
    if status not in ALLOWED[current["status"]] and current["status"] != status:
        raise SignoffError(f"Cannot move {domain} from {current['status']} to {status}")
    row = dict(current)
    row.update({
        "status": status,
        "run_id": run_id or current.get("run_id"),
        "updated_at": now_iso(),
        "checks": checks if checks is not None else current.get("checks", {}),
    })
    if status != SIGNED_OFF:
        # A new reconciliation invalidates an earlier approval.
        row["approved_by"] = None
        row["approved_at"] = None
    return _save(store, row)


def mark_extracted(store: Any, domains: tuple[str, ...] = DOMAINS, run_id: str | None = None) -> None:
    for domain in domains:
        current = get_status(store, domain)
        if current["status"] in (PENDING, FAILED, EXTRACTED):
            update_signoff(store, domain, EXTRACTED, run_id)


def sign_off(store: Any, domain: str, approver: str) -> dict[str, Any]:
    """Mark a reconciled domain SIGNED_OFF. Requires a named approver."""
    if not approver or not str(approver).strip():
        raise SignoffError("A named approver is required to sign off a domain")
    current = get_status(store, domain)
    if current["status"] != RECONCILED:
        raise SignoffError(f"{domain} is {current['status']}; only RECONCILED domains can be signed off")
    checks = current.get("checks") or {}
    failed = [name for name, status in checks.items() if status != "PASS"]
    if failed or not checks:
        raise SignoffError(f"{domain} has checks that did not pass: {failed or 'no checks recorded'}")
    row = dict(current)
    row.update({
        "status": SIGNED_OFF,
        "approved_by": str(approver).strip(),
        "approved_at": now_iso(),
        "updated_at": now_iso(),
    })
    return _save(store, row)


def unsigned_domains(store: Any, domains: tuple[str, ...] = DOMAINS) -> list[dict[str, Any]]:
    return [row for row in all_statuses(store, domains)
            if row["status"] != SIGNED_OFF or not row.get("approved_by")]


def cutover_allowed(store: Any, domains: tuple[str, ...] = DOMAINS) -> bool:
    return not unsigned_domains(store, domains)
