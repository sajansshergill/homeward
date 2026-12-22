"""End to end on local storage: landing -> bronze -> silver -> gold -> reconciliation -> sign-off."""

from homeward.common.store import LocalStore
from homeward.gold.builder import build_gold
from homeward.harmonization.harmonizer import build_silver
from homeward.ingestion.pipeline import ingest_bronze
from homeward.reconciliation.engine import run_reconciliation
from homeward.reconciliation.signoff import all_statuses, cutover_allowed, sign_off

RUN = "e2e-local"


def test_pipeline_end_to_end(landed):
    store = LocalStore(landed)

    bronze = ingest_bronze(landed, store, RUN)
    assert bronze["oracle_bookings"] == 6
    assert bronze["sqlserver_payments"] == 6
    assert bronze["partner_bus_holds"] == 3
    assert all("_ingest_ts" in r and "_source_system" in r and "_file_name" in r
               for r in store.read("bronze", "oracle_bookings"))

    # Re-running ingestion does not append the same files twice.
    assert sum(ingest_bronze(landed, store, RUN).values()) == 0

    silver = build_silver(landed, store, RUN)
    assert silver["booking"]["quarantined"] == 2          # unknown status and party size mismatch
    assert silver["payment"]["quarantined"] == 2          # orphan booking reference and unknown currency
    assert silver["feedback"]["quarantined"] == 1         # rating out of range
    assert silver["traveler"]["quarantined"] == 1         # malformed email

    bookings = {b["booking_id"]: b for b in store.read("silver", "booking")}
    assert bookings["2"]["status"] == "CANCELLED"
    assert bookings["3"]["total_amount_usd"] == "7397.27"
    travelers = {t["traveler_id"]: t for t in store.read("silver", "traveler") if t["is_current"]}
    assert travelers["1"]["email"] == "ann.lee1@gmail.com"
    assert travelers["1"]["loyalty_tier"] == "GOLD"
    assert travelers["5"]["loyalty_member_id"] == "2"
    payments = {p["payment_id"]: p for p in store.read("silver", "payment")}
    assert payments["2"]["booking_id"] == "1"
    assert payments["1"]["paid_at_utc"] == "2024-03-01T18:00:00"
    feedback = {f["survey_id"]: f for f in store.read("silver", "feedback")}
    assert {f["form_version"] for f in feedback.values()} == {"v1", "v2", "v3"}
    assert feedback["2"]["rating"] == "4"
    bus = {b["hold_id"]: b for b in store.read("silver", "partner_bus_hold")}
    assert bus["BH000001"]["status"] == "CONFIRMED"
    [event] = store.read("silver", "partner_booking_event")
    assert event["status"] == "CONFIRMED"

    # Silver is idempotent.
    build_silver(landed, store, RUN)
    assert len(store.read("silver", "booking")) == len(bookings)
    assert len([t for t in store.read("silver", "traveler") if t["is_current"]]) == len(travelers)

    gold = build_gold(landed, store, RUN)
    assert gold["fact_booking"] == 3                       # active, valid bookings
    assert gold["fact_payment"] == 4
    assert gold["fact_feedback"] == 3
    fact_bookings = store.read("gold", "fact_booking")
    assert all(b["trip_sk"] != -1 and b["traveler_sk"] != -1 for b in fact_bookings)
    assert {d["date_key"] for d in store.read("gold", "dim_date")} >= {b["booked_date_key"] for b in fact_bookings}

    outcome = run_reconciliation(landed, store, RUN)
    assert outcome["passed"], outcome
    results = store.read("recon", "recon_results")
    assert {r["check"] for r in results} >= {"row_count", "financial_sum", "key_completeness", "hash_diff"}
    assert all(r["status"] == "PASS" for r in results)

    assert not cutover_allowed(store)
    for row in all_statuses(store):
        sign_off(store, row["domain"], "Sajan Shergill")
    assert cutover_allowed(store)
    assert all(r["status"] == "SIGNED_OFF" for r in all_statuses(store))

    run_log = store.read("ops", "run_log")
    assert {r["stage"] for r in run_log} >= {"bronze", "silver", "gold", "reconciliation"}
    assert all(r["run_id"] == RUN for r in run_log)
