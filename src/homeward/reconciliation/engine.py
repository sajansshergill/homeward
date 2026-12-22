"""Run every reconciliation check for each migrated domain.

Legacy side: the latest extraction in bronze, which is source-faithful.
Target side: the silver tables the business will use after cutover.

Documented exclusions, applied to the legacy side:
  * soft-deleted Oracle rows (is_deleted = 'Y');
  * rows that break a documented data-quality rule and are held in quarantine.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from homeward.common.audit import record
from homeward.common.logging import get_logger, get_run_id
from homeward.common.store import get_store
from homeward.config.settings import Settings, load_settings
from homeward.harmonization import code_translation as codes
from homeward.harmonization.harmonizer import Harmonizer
from homeward.ingestion.base_adapter import latest_snapshot
from homeward.ingestion.oracle_adapter import OracleAdapter
from homeward.ingestion.postgres_adapter import PostgresAdapter
from homeward.ingestion.sqlserver_adapter import SqlServerAdapter
from homeward.quality.validator import validate
from homeward.reconciliation.checks import common as c
from homeward.reconciliation.checks.common import CheckResult
from homeward.reconciliation.checks.financial_sum_check import financial_sum_check
from homeward.reconciliation.checks.hash_diff_check import fingerprint_check, hash_diff_check
from homeward.reconciliation.checks.key_completeness_check import key_completeness_check
from homeward.reconciliation.checks.row_count_check import row_count_check
from homeward.reconciliation.report import write_report
from homeward.reconciliation.signoff import update_signoff

LOG = get_logger("homeward.reconciliation")

DOMAINS = ("travelers", "bookings", "payments", "feedback")


@dataclass
class DomainData:
    domain: str
    key: str
    legacy: list[dict[str, Any]]
    target: list[dict[str, Any]]
    excluded: set[str]
    legacy_projection: Any
    target_projection: Any
    financial: dict[str, Any] | None = None
    fingerprints: list[dict[str, Any]] = field(default_factory=list)
    bronze_all: list[dict[str, Any]] = field(default_factory=list)
    extra_checks: list[CheckResult] = field(default_factory=list)


def _bronze(store: Any, table: str, key: str) -> list[dict[str, Any]]:
    return latest_snapshot(store.read("bronze", table), key)


def _rejected_keys(table: str, rows: list[dict[str, Any]], key: str) -> set[str]:
    return {c.key_text(r.get(key)) for r in validate(table, rows).rejected}


def _is_true(value: Any) -> bool:
    return value is True or str(value).lower() == "true"


class ReconciliationEngine:
    def __init__(self, settings: Settings | None = None, store: Any = None, run_id: str | None = None):
        self.settings = settings or load_settings()
        self.store = store or get_store(self.settings)
        self.run_id = run_id or get_run_id()
        self.h = Harmonizer(self.settings, self.store, self.run_id)

    # ------------------------------------------------------------------ inputs
    def travelers(self) -> DomainData:
        bronze = _bronze(self.store, "oracle_travelers", "traveler_id")
        active = [r for r in bronze if not codes.is_soft_deleted(r)]
        deleted = {c.key_text(r.get("traveler_id")) for r in bronze if codes.is_soft_deleted(r)}
        excluded = deleted | _rejected_keys("traveler", self.h.travelers(active, [], []), "traveler_id")
        target = [r for r in self.store.read("silver", "traveler")
                  if _is_true(r.get("is_current")) and not _is_true(r.get("is_deleted"))
                  and r.get("source_system") in (None, "oracle")]
        fingerprints = OracleAdapter(self.settings).fingerprints("travelers")
        return DomainData("travelers", "traveler_id", bronze, target, excluded,
                          c.legacy_traveler, c.target_traveler,
                          fingerprints=fingerprints, bronze_all=bronze)

    def bookings(self) -> DomainData:
        bronze = _bronze(self.store, "oracle_bookings", "booking_id")
        active = [r for r in bronze if not codes.is_soft_deleted(r)]
        deleted = {c.key_text(r.get("booking_id")) for r in bronze if codes.is_soft_deleted(r)}
        excluded = deleted | _rejected_keys("booking", self.h.bookings(active), "booking_id")
        target = [r for r in self.store.read("silver", "booking") if not _is_true(r.get("is_deleted"))]
        # Financial comparison uses every active legacy booking, including quarantined ones,
        # against silver plus quarantine, so money held in quarantine is still accounted for.
        return DomainData(
            "bookings", "booking_id", bronze, target, excluded, c.legacy_booking, c.target_booking,
            financial={"amount": "total_amount", "legacy_date": "booked_on", "target_date": "booked_on",
                       "control_totals": OracleAdapter(self.settings).control_totals("bookings"),
                       "legacy": active,
                       "target": target + [r for r in self.store.read("silver", "booking_quarantine")
                                           if not _is_true(r.get("is_deleted"))],
                       "excluded": deleted},
            fingerprints=OracleAdapter(self.settings).fingerprints("bookings"), bronze_all=bronze)

    def payments(self) -> DomainData:
        bronze = _bronze(self.store, "sqlserver_payments", "payment_id")
        booking_ids = {c.key_text(b.get("booking_id")) for b in _bronze(self.store, "oracle_bookings", "booking_id")}
        excluded = _rejected_keys("payment", self.h.payments(bronze, booking_ids), "payment_id")
        target = self.store.read("silver", "payment")
        adapter = SqlServerAdapter(self.settings)

        refunds_bronze = _bronze(self.store, "sqlserver_refunds", "refund_id")
        payment_ids = {c.key_text(p.get("payment_id")) for p in bronze}
        refund_excluded = _rejected_keys("refund", self.h.refunds(refunds_bronze, payment_ids), "refund_id")
        refunds_target = self.store.read("silver", "refund")
        extra = [
            key_completeness_check("payments", refunds_bronze, refunds_target, "refund_id", refund_excluded,
                                   check_name="refund_key_completeness"),
            hash_diff_check("payments", refunds_bronze, refunds_target, "refund_id", c.legacy_refund,
                            c.target_refund, refund_excluded, check_name="refund_hash_diff"),
            financial_sum_check("payments", refunds_bronze,
                                refunds_target + self.store.read("silver", "refund_quarantine"),
                                amount="amount", legacy_date="refunded_at", target_date="refunded_at_local",
                                key="refund_id", control_totals=adapter.control_totals("refunds"),
                                check_name="refund_financial_sum", control_rows=refunds_bronze),
        ]
        return DomainData(
            "payments", "payment_id", bronze, target, excluded, c.legacy_payment, c.target_payment,
            financial={"amount": "amount", "legacy_date": "paid_at", "target_date": "paid_at_local",
                       "control_totals": adapter.control_totals("payments"),
                       "legacy": bronze,
                       "target": target + self.store.read("silver", "payment_quarantine"),
                       "excluded": set()},
            fingerprints=adapter.fingerprints("payments"), bronze_all=bronze, extra_checks=extra)

    def feedback(self) -> DomainData:
        bronze = _bronze(self.store, "postgres_guest_surveys", "survey_id")
        intents = _bronze(self.store, "postgres_return_intent", "survey_id")
        excluded = _rejected_keys("feedback", self.h.feedback(bronze, intents), "survey_id")
        target = self.store.read("silver", "feedback")
        return DomainData("feedback", "survey_id", bronze, target, excluded, c.legacy_feedback, c.target_feedback,
                          fingerprints=PostgresAdapter(self.settings).fingerprints("guest_surveys"),
                          bronze_all=bronze)

    # ------------------------------------------------------------------ checks
    def check_domain(self, data: DomainData) -> list[CheckResult]:
        results = [
            row_count_check(data.domain, data.legacy, data.target, data.key, data.excluded),
            key_completeness_check(data.domain, data.legacy, data.target, data.key, data.excluded),
            hash_diff_check(data.domain, data.legacy, data.target, data.key, data.legacy_projection,
                            data.target_projection, data.excluded),
        ]
        if data.financial:
            f = data.financial
            target_rows = [dict(r) for r in f["target"]]
            if data.domain == "payments":
                for r in target_rows:
                    r.setdefault("paid_at_local", r.get("paid_at_local"))
            results.insert(1, financial_sum_check(
                data.domain, f["legacy"], target_rows, amount=f["amount"], legacy_date=f["legacy_date"],
                target_date=f["target_date"], key=data.key, excluded_keys=f["excluded"],
                       control_totals=f["control_totals"], control_rows=data.bronze_all))
        else:
            results.insert(1, CheckResult(
                check="financial_sum", domain=data.domain, status=c.PASS,
                details={"note": "domain has no monetary amounts"}))
        results.extend(data.extra_checks)
        fp = fingerprint_check(data.domain, data.fingerprints, data.bronze_all, data.key)
        if fp is not None:
            results.append(fp)
        return results

    def run(self, domains: list[str] | None = None, sample_size: int = 50) -> dict[str, Any]:
        domains = domains or list(DOMAINS)
        loaders = {
            "travelers": self.travelers,
            "bookings": self.bookings,
            "payments": self.payments,
            "feedback": self.feedback,
        }
        outcome: dict[str, Any] = {"run_id": self.run_id, "domains": {}}
        all_results: list[CheckResult] = []
        signoff_rows = []
        for domain in domains:
            update_signoff(self.store, domain, "RECONCILING", self.run_id)
            results = self.check_domain(loaders[domain]())
            all_results.extend(results)
            passed = all(r.passed for r in results)
            status = update_signoff(self.store, domain, "RECONCILED" if passed else "FAILED", self.run_id,
                                    checks={r.check: r.status for r in results})
            outcome["domains"][domain] = {
                "status": status["status"],
                "checks": {r.check: r.status for r in results},
            }
            signoff_rows.append(status)
            LOG.info("reconciliation.domain", domain=domain, status=status["status"],
                     checks={r.check: r.status for r in results})
        write_report(self.store, self.run_id, all_results, sample_size)
        outcome["passed"] = all(d["status"] == "RECONCILED" for d in outcome["domains"].values())
        record(self.settings, "reconciliation", "COMPLETED" if outcome["passed"] else "FAILED",
               self.run_id, store=self.store, domains=outcome["domains"])
        return outcome


def run_reconciliation(settings: Settings | None = None, store: Any = None, run_id: str | None = None,
                       domains: list[str] | None = None) -> dict[str, Any]:
    return ReconciliationEngine(settings, store, run_id).run(domains)
