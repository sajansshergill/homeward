"""Inject drift into the migrated data. The reconciliation gate must catch every scenario."""

import copy

import pytest

from homeward.common.store import LocalStore
from homeward.gold.builder import build_gold
from homeward.harmonization.harmonizer import build_silver
from homeward.ingestion.pipeline import ingest_bronze
from homeward.reconciliation.engine import run_reconciliation
from homeward.reconciliation.signoff import SignoffError, cutover_allowed, sign_off

RUN = "drift-test"


@pytest.fixture
def migrated(landed):
    store = LocalStore(landed)
    ingest_bronze(landed, store, RUN)
    build_silver(landed, store, RUN)
    build_gold(landed, store, RUN)
    return landed, store


def reconcile(settings, store):
    return run_reconciliation(settings, store, RUN)


def test_clean_migration_reconciles_every_domain(migrated):
    settings, store = migrated
    outcome = reconcile(settings, store)
    assert outcome["passed"], outcome
    assert {d: v["status"] for d, v in outcome["domains"].items()} == {
        "travelers": "RECONCILED", "bookings": "RECONCILED", "payments": "RECONCILED", "feedback": "RECONCILED"}


def _modify(store, table, fn):
    rows = copy.deepcopy(store.read("silver", table))
    store.write("silver", table, fn(rows))


def delete_booking(rows):
    return [r for r in rows if r["booking_id"] != "1"]


def duplicate_booking(rows):
    return rows + [dict(next(r for r in rows if r["booking_id"] == "2"))]


def alter_booking_amount(rows):
    for r in rows:
        if r["booking_id"] == "3":
            r["total_amount"] = "6849.33"
    return rows


def mis_currency_booking(rows):
    for r in rows:
        if r["booking_id"] == "3":
            r["currency"] = "USD"
    return rows


def alter_traveler_email(rows):
    for r in rows:
        if r["traveler_id"] == "1" and r["is_current"] in (True, "true"):
            r["email"] = "someone.else@example.com"
    return rows


def delete_traveler(rows):
    return [r for r in rows if r["traveler_id"] != "5"]


def alter_payment(rows):
    for r in rows:
        if r["payment_id"] == "4":
            r["currency"] = "GBP"
    return rows


def duplicate_payment(rows):
    return rows + [dict(rows[0])]


def delete_refund(rows):
    return []


def alter_feedback(rows):
    for r in rows:
        if r["survey_id"] == "1":
            r["rating"] = "1"
    return rows


def delete_feedback(rows):
    return [r for r in rows if r["survey_id"] != "2"]


SCENARIOS = [
    ("bookings", "booking", delete_booking, "deleted"),
    ("bookings", "booking", duplicate_booking, "duplicated"),
    ("bookings", "booking", alter_booking_amount, "altered"),
    ("bookings", "booking", mis_currency_booking, "mis-currencied"),
    ("travelers", "traveler", alter_traveler_email, "altered"),
    ("travelers", "traveler", delete_traveler, "deleted"),
    ("payments", "payment", alter_payment, "mis-currencied"),
    ("payments", "payment", duplicate_payment, "duplicated"),
    ("payments", "refund", delete_refund, "deleted"),
    ("feedback", "feedback", alter_feedback, "altered"),
    ("feedback", "feedback", delete_feedback, "deleted"),
]


@pytest.mark.parametrize("domain,table,drift,kind", SCENARIOS,
                         ids=[f"{d}-{k}-{fn.__name__}" for d, _, fn, k in SCENARIOS])
def test_injected_drift_is_caught(migrated, domain, table, drift, kind):
    settings, store = migrated
    _modify(store, table, drift)
    outcome = reconcile(settings, store)
    assert outcome["domains"][domain]["status"] == "FAILED", outcome["domains"][domain]
    assert not outcome["passed"]
    diffs = [d for d in store.read("recon", "recon_diffs") if d["domain"] == domain]
    assert diffs, "diff samples should be written for the failed domain"
    with pytest.raises(SignoffError):
        sign_off(store, domain, "Finance Lead")
    assert not cutover_allowed(store)


def test_every_drift_scenario_detected(migrated):
    settings, store = migrated
    baseline = {t: store.read("silver", t) for t in {s[1] for s in SCENARIOS}}
    detected = 0
    for domain, table, drift, _ in SCENARIOS:
        for name, rows in baseline.items():
            store.write("silver", name, copy.deepcopy(rows))
        _modify(store, table, drift)
        if reconcile(settings, store)["domains"][domain]["status"] == "FAILED":
            detected += 1
    assert detected == len(SCENARIOS)


def test_signoff_requires_named_approver_and_gates_cutover(migrated):
    settings, store = migrated
    reconcile(settings, store)
    with pytest.raises(SignoffError):
        sign_off(store, "bookings", "  ")
    assert not cutover_allowed(store)
    for domain in ("travelers", "bookings", "payments", "feedback"):
        sign_off(store, domain, "Finance Lead")
    assert cutover_allowed(store)


def test_ingestion_detects_tampered_landing_file(landed):
    from homeward.ingestion.base_adapter import ManifestMismatch

    part = next((landed.landing_dir / "raw" / "oracle" / "bookings").rglob("part-*.jsonl.gz"))
    import gzip

    with gzip.open(part, "at", encoding="utf-8") as fh:
        fh.write('{"booking_id":"999"}\n')
    with pytest.raises(ManifestMismatch):
        ingest_bronze(landed, LocalStore(landed), RUN)
