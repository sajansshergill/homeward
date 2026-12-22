"""Shared fixtures: local settings, synthetic landing files and a local SparkSession."""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import sys
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from homeward.common.hashing import python_row_hash  # noqa: E402
from homeward.config.settings import Settings  # noqa: E402


@pytest.fixture
def settings(tmp_path, monkeypatch) -> Settings:
    monkeypatch.setenv("HOMEWARD_USE_UNITY_CATALOG", "false")
    return Settings(
        env="test",
        catalog="homeward_test",
        landing_dir=tmp_path / "landing",
        warehouse_dir=tmp_path / "warehouse",
        use_unity_catalog=False,
        run_id="test-run",
    )


def _text(value):
    if value is None:
        return None
    if isinstance(value, Decimal):
        if value == 0:
            return "0"
        return format(value.normalize(), "f")
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def write_extraction(landing: Path, source: str, table: str, key: str, rows: list[dict],
                     run_id: str = "run-001", chunk_size: int = 4, control_totals: list[dict] | None = None) -> None:
    """Write landing files exactly as the Java extractor does: data, fingerprints and manifest."""
    table = table.lower()
    data_dir = landing / "raw" / source / table / f"run_id={run_id}"
    fp_dir = landing / "fingerprints" / source / table / f"run_id={run_id}"
    manifest_dir = landing / "manifests" / source / table
    for d in (data_dir, fp_dir, manifest_dir):
        d.mkdir(parents=True, exist_ok=True)

    canonical = [{k.lower(): _text(v) for k, v in sorted(r.items(), key=lambda kv: kv[0].lower())} for r in rows]
    files, fps = [], []
    for index in range(0, max(len(canonical), 1), chunk_size):
        chunk = canonical[index:index + chunk_size]
        if not chunk and index:
            break
        n = index // chunk_size
        part = data_dir / f"part-{n:05d}.jsonl.gz"
        fp = fp_dir / f"fp-{n:05d}.jsonl.gz"
        with gzip.open(part, "wt", encoding="utf-8") as fh:
            for row in chunk:
                fh.write(json.dumps(row) + "\n")
        with gzip.open(fp, "wt", encoding="utf-8") as fh:
            for row in chunk:
                fh.write(json.dumps({"key": row.get(key.lower()), "row_hash": python_row_hash(row)}) + "\n")
        for path, target in ((part, files), (fp, fps)):
            target.append({
                "file": path.name,
                "row_count": len(chunk),
                "size_bytes": path.stat().st_size,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            })
        if not chunk:
            break

    manifest = {
        "run_id": run_id,
        "source": source,
        "table": table,
        "key_column": key.lower(),
        "status": "COMPLETED",
        "row_count": len(canonical),
        "source_row_count": len(canonical),
        "started_at": "2026-12-01T00:00:00Z",
        "completed_at": "2026-12-01T00:05:00Z",
        "files": files,
        "fingerprints": fps,
        "control_totals": control_totals or [],
    }
    (manifest_dir / f"{run_id}.json").write_text(json.dumps(manifest, indent=2))


def control_totals(rows: list[dict], amount: str, date: str, currency: str = "currency") -> list[dict]:
    groups: dict[str, list] = {}
    for r in rows:
        r = {k.lower(): v for k, v in r.items()}
        grp = f"{str(r[currency]).strip().upper()}|{str(r[date])[:7]}"
        groups.setdefault(grp, []).append(Decimal(str(r[amount])))
    return [{"grp": g, "metric": amount, "val": _text(sum(v, Decimal(0))), "cnt": len(v)}
            for g, v in sorted(groups.items())]


def sample_legacy() -> dict[str, list[dict]]:
    travelers = [
        {"TRAVELER_ID": 1, "FIRST_NAME": "Ann", "LAST_NAME": "Lee", "EMAIL": "  Ann.Lee1@GMAIL.COM ",
         "PHONE": "(212) 555-0101", "BIRTH_DATE": "1980-04-02T00:00:00", "HOME_REGION": "NE",
         "CREATED_ON": "2015-01-01T00:00:00", "UPDATED_ON": "2020-01-01T00:00:00", "IS_DELETED": "N"},
        {"TRAVELER_ID": 2, "FIRST_NAME": "Ben", "LAST_NAME": "Ortiz", "EMAIL": None,
         "PHONE": "312-555-0102", "BIRTH_DATE": "1975-09-12T00:00:00", "HOME_REGION": "MW",
         "CREATED_ON": "2016-01-01T00:00:00", "UPDATED_ON": "2021-01-01T00:00:00", "IS_DELETED": "N"},
        {"TRAVELER_ID": 3, "FIRST_NAME": "Cy", "LAST_NAME": "Ng", "EMAIL": "cy.ng3.at.gmail.com",
         "PHONE": "415.555.0103", "BIRTH_DATE": "1990-01-20T00:00:00", "HOME_REGION": "WC",
         "CREATED_ON": "2017-01-01T00:00:00", "UPDATED_ON": "2021-06-01T00:00:00", "IS_DELETED": "N"},
        {"TRAVELER_ID": 4, "FIRST_NAME": "Dee", "LAST_NAME": "Ray", "EMAIL": "dee.ray4@yahoo.com",
         "PHONE": "4155550104", "BIRTH_DATE": "1988-11-02T00:00:00", "HOME_REGION": "ON",
         "CREATED_ON": "2018-01-01T00:00:00", "UPDATED_ON": "2022-01-01T00:00:00", "IS_DELETED": "Y"},
        {"TRAVELER_ID": 5, "FIRST_NAME": "Eli", "LAST_NAME": "Fox", "EMAIL": "eli.fox5@icloud.com",
         "PHONE": "+14155550105", "BIRTH_DATE": "1992-03-03T00:00:00", "HOME_REGION": "SE",
         "CREATED_ON": "2019-01-01T00:00:00", "UPDATED_ON": "2022-05-01T00:00:00", "IS_DELETED": "N"},
    ]
    trips = [
        {"TRIP_ID": 1, "TRIP_CODE": "FP-2024-00001", "TRIP_TYPE": "FP", "TITLE": "Savannah Family Getaway",
         "ORIGIN_REGION": "NE", "DESTINATION_REGION": "SE", "START_DATE": "2024-06-01T00:00:00",
         "END_DATE": "2024-06-06T00:00:00", "CAPACITY": 20, "BASE_PRICE": Decimal("500.00"), "CURRENCY": "USD"},
        {"TRIP_ID": 2, "TRIP_CODE": "GT-2024-00002", "TRIP_TYPE": "GT", "TITLE": "Toronto Group Tour",
         "ORIGIN_REGION": "ON", "DESTINATION_REGION": "ON", "START_DATE": "2024-07-10T00:00:00",
         "END_DATE": "2024-07-15T00:00:00", "CAPACITY": 40, "BASE_PRICE": Decimal("800.00"), "CURRENCY": "CAD"},
    ]
    stops = [
        {"STOP_ID": 1, "TRIP_ID": 1, "STOP_SEQ": 1, "CITY": "Savannah", "NIGHTS": 3},
        {"STOP_ID": 2, "TRIP_ID": 1, "STOP_SEQ": 2, "CITY": "Charleston", "NIGHTS": 2},
        {"STOP_ID": 3, "TRIP_ID": 2, "STOP_SEQ": 1, "CITY": "Toronto", "NIGHTS": 5},
    ]
    bookings = [
        {"BOOKING_ID": 1, "TRIP_ID": 1, "LEAD_TRAVELER_ID": 1, "PARTY_SIZE": 4, "ADULTS": 2, "CHILDREN": 2,
         "STATUS_CODE": "D", "BOOKED_ON": "2024-03-01T10:00:00", "TOTAL_AMOUNT": Decimal("1500.00"),
         "CURRENCY": "USD", "IS_DELETED": "N", "UPDATED_ON": "2024-03-02T00:00:00"},
        {"BOOKING_ID": 2, "TRIP_ID": 1, "LEAD_TRAVELER_ID": 2, "PARTY_SIZE": 2, "ADULTS": 2, "CHILDREN": 0,
         "STATUS_CODE": "x", "BOOKED_ON": "2024-03-05T11:00:00", "TOTAL_AMOUNT": Decimal("1000.00"),
         "CURRENCY": "USD", "IS_DELETED": "N", "UPDATED_ON": "2024-03-06T00:00:00"},
        {"BOOKING_ID": 3, "TRIP_ID": 2, "LEAD_TRAVELER_ID": 5, "PARTY_SIZE": 7, "ADULTS": 7, "CHILDREN": 0,
         "STATUS_CODE": "c", "BOOKED_ON": "2024-04-01T09:00:00", "TOTAL_AMOUNT": Decimal("6849.32"),
         "CURRENCY": "EUR", "IS_DELETED": "N", "UPDATED_ON": "2024-04-02T00:00:00"},
        {"BOOKING_ID": 4, "TRIP_ID": 2, "LEAD_TRAVELER_ID": 1, "PARTY_SIZE": 3, "ADULTS": 2, "CHILDREN": 0,
         "STATUS_CODE": "C", "BOOKED_ON": "2024-04-03T09:00:00", "TOTAL_AMOUNT": Decimal("1600.00"),
         "CURRENCY": "CAD", "IS_DELETED": "N", "UPDATED_ON": "2024-04-04T00:00:00"},
        {"BOOKING_ID": 5, "TRIP_ID": 1, "LEAD_TRAVELER_ID": 2, "PARTY_SIZE": 1, "ADULTS": 1, "CHILDREN": 0,
         "STATUS_CODE": "Q", "BOOKED_ON": "2024-05-01T09:00:00", "TOTAL_AMOUNT": Decimal("500.00"),
         "CURRENCY": "USD", "IS_DELETED": "N", "UPDATED_ON": "2024-05-02T00:00:00"},
        {"BOOKING_ID": 6, "TRIP_ID": 1, "LEAD_TRAVELER_ID": 5, "PARTY_SIZE": 2, "ADULTS": 2, "CHILDREN": 0,
         "STATUS_CODE": "C", "BOOKED_ON": "2024-05-03T09:00:00", "TOTAL_AMOUNT": Decimal("1000.00"),
         "CURRENCY": "USD", "IS_DELETED": "Y", "UPDATED_ON": "2024-05-04T00:00:00"},
    ]
    members = [
        {"member_id": 1, "oracle_traveler_ref": "T-000001", "email": "ann.lee1@gmail.com", "full_name": "Ann Lee",
         "tier": "GOLD", "points_balance": 25000, "enrolled_at": "2016-05-01 09:00:00", "home_tz": "America/New_York"},
        {"member_id": 2, "oracle_traveler_ref": None, "email": "eli.fox5@icloud.com", "full_name": "Eli Fox",
         "tier": "SILVER", "points_balance": 6000, "enrolled_at": "2019-05-01 09:00:00", "home_tz": "America/New_York"},
        {"member_id": 3, "oracle_traveler_ref": None, "email": "zed@oldmail.net", "full_name": "Zed Old",
         "tier": "BRONZE", "points_balance": 10, "enrolled_at": "2020-05-01 09:00:00", "home_tz": "America/Chicago"},
        {"member_id": 4, "oracle_traveler_ref": "TRV2", "email": None, "full_name": "Ben Ortiz",
         "tier": "BRONZE", "points_balance": 100, "enrolled_at": "2020-06-01 09:00:00", "home_tz": "America/Chicago"},
    ]
    payments = [
        {"payment_id": 1, "booking_ref": "BK1", "member_id": 1, "amount": Decimal("450.00"), "currency": "USD",
         "paid_at": "2024-03-01 12:00:00", "method": "CARD", "status": "SETTLED"},
        {"payment_id": 2, "booking_ref": "BK-0000001", "member_id": 1, "amount": Decimal("1050.00"), "currency": "USD",
         "paid_at": "2024-03-31 12:00:00", "method": "CARD", "status": "SETTLED"},
        {"payment_id": 3, "booking_ref": " bk2 ", "member_id": 4, "amount": Decimal("1000.00"), "currency": "USD",
         "paid_at": "2024-03-05 12:00:00", "method": "ACH", "status": "SETTLED"},
        {"payment_id": 4, "booking_ref": "BK3", "member_id": 2, "amount": Decimal("6849.32"), "currency": "EUR",
         "paid_at": "2024-04-01 12:00:00", "method": "PAYPAL", "status": "SETTLED"},
        {"payment_id": 5, "booking_ref": "BK90000004", "member_id": None, "amount": Decimal("1600.00"),
         "currency": "CAD", "paid_at": "2024-04-03 12:00:00", "method": "CARD", "status": "SETTLED"},
        {"payment_id": 6, "booking_ref": "BK4", "member_id": 1, "amount": Decimal("1600.00"), "currency": "XXX",
         "paid_at": "2024-04-03 13:00:00", "method": "GIFT", "status": "SETTLED"},
    ]
    refunds = [
        {"refund_id": 1, "payment_id": 3, "amount": Decimal("800.00"), "currency": "USD",
         "refunded_at": "2024-03-10 12:00:00", "reason": "CUSTOMER_CANCEL"},
    ]
    surveys = [
        {"survey_id": 1, "booking_ref": "BK1", "email": "ann.lee1@gmail.com", "submitted_at": "2024-06-10T12:00:00Z",
         "response": json.dumps({"rating": 5, "comment": "Lovely trip"})},
        {"survey_id": 2, "booking_ref": "BK-0000001", "email": "ann.lee1@gmail.com",
         "submitted_at": "2024-06-11T12:00:00+00:00",
         "response": json.dumps({"overall_score": "4", "comments": "Good"})},
        {"survey_id": 3, "booking_ref": "bk1", "email": None, "submitted_at": "2024-06-12T12:00:00Z",
         "response": json.dumps({"score": 3, "feedback": "Fine", "would_recommend": False})},
        {"survey_id": 4, "booking_ref": "BK1", "email": None, "submitted_at": "2024-06-13T12:00:00Z",
         "response": json.dumps({"rating": 7, "comment": "Out of range"})},
    ]
    intents = [
        {"survey_id": 1, "intends_to_return": True, "next_trip_interest": "Group Tour"},
        {"survey_id": 2, "intends_to_return": False, "next_trip_interest": None},
    ]
    return {
        "travelers": travelers, "trips": trips, "itinerary_stops": stops, "bookings": bookings,
        "loyalty_members": members, "payments": payments, "refunds": refunds,
        "guest_surveys": surveys, "return_intent": intents,
    }


@pytest.fixture
def legacy_data() -> dict[str, list[dict]]:
    return sample_legacy()


@pytest.fixture
def landed(settings, legacy_data) -> Settings:
    """Populate the landing zone with a complete synthetic extraction and partner files."""
    landing = settings.landing_dir
    d = legacy_data
    write_extraction(landing, "oracle", "travelers", "traveler_id", d["travelers"])
    write_extraction(landing, "oracle", "trips", "trip_id", d["trips"])
    write_extraction(landing, "oracle", "itinerary_stops", "stop_id", d["itinerary_stops"])
    write_extraction(landing, "oracle", "bookings", "booking_id", d["bookings"],
                     control_totals=control_totals(d["bookings"], "total_amount", "booked_on"))
    write_extraction(landing, "sqlserver", "loyalty_members", "member_id", d["loyalty_members"])
    write_extraction(landing, "sqlserver", "payments", "payment_id", d["payments"],
                     control_totals=control_totals(d["payments"], "amount", "paid_at"))
    write_extraction(landing, "sqlserver", "refunds", "refund_id", d["refunds"],
                     control_totals=control_totals(d["refunds"], "amount", "refunded_at"))
    write_extraction(landing, "postgres", "guest_surveys", "survey_id", d["guest_surveys"])
    write_extraction(landing, "postgres", "return_intent", "survey_id", d["return_intent"])

    bus = landing / "partner" / "bus_holds"
    bus.mkdir(parents=True)
    (bus / "bus_holds.csv").write_text(
        "hold_id,partner,trip_code,seats,status,event_ts\n"
        "BH000001,GreyRoad,FP-2024-00001,2,HELD,2026-11-01T10:00:00Z\n"
        "BH000002,MapleCoach,GT-2024-00002,4,HELD,2026-11-01T11:00:00Z\n"
        "BH000001,GreyRoad,FP-2024-00001,2,CONFIRMED,2026-11-01T12:00:00Z\n")
    hotels = landing / "partner" / "hotel_confirmations"
    hotels.mkdir(parents=True)
    (hotels / "hotel.json").write_text(
        json.dumps({"confirmation_id": "HC000001", "partner": "StayWell", "booking_ref": "BK1",
                    "hotel_name": "Pine Lodge", "nights": 2, "status": "CONFIRMED",
                    "event_ts": "2026-11-01T10:00:00Z"}) + "\n")
    events = landing / "partner" / "booking_events"
    events.mkdir(parents=True)
    (events / "events.json").write_text("\n".join(json.dumps(e) for e in [
        {"event_id": "E2", "booking_ref": "BK1", "status": "CONFIRMED", "event_ts": "2026-11-02T10:00:00Z"},
        {"event_id": "E1", "booking_ref": "BK1", "status": "HELD", "event_ts": "2026-11-01T10:00:00Z"},
        {"event_id": "E2", "booking_ref": "BK1", "status": "CONFIRMED", "event_ts": "2026-11-02T10:00:00Z"},
    ]) + "\n")
    return settings


@pytest.fixture(scope="session")
def spark():
    """Local SparkSession. Tests that need it are skipped when Spark cannot start."""
    pytest.importorskip("pyspark")
    os.environ.setdefault("SPARK_LOCAL_IP", "127.0.0.1")
    os.environ["PYSPARK_PYTHON"] = sys.executable
    os.environ["PYSPARK_DRIVER_PYTHON"] = sys.executable
    try:
        from homeward.common.spark import get_spark

        session = get_spark("homeward-tests", delta=False)
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"Spark is not available: {exc}")
    yield session
    session.stop()
