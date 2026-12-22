from homeward.quality.expectations import expectations_for
from homeward.quality.quarantine import quarantine_rows
from homeward.quality.validator import validate


def test_bad_email_is_quarantined():
    result = validate("traveler", [
        {"traveler_id": "1", "email": "ann@example.com"},
        {"traveler_id": "2", "email": "ann.at.example.com"},
        {"traveler_id": "3", "email": None},
    ])
    assert [r["traveler_id"] for r in result.valid] == ["1", "3"]
    assert result.rejected[0]["_failed_rules"] == ["email_format"]


def test_booking_rules():
    base = {"booking_id": "1", "status": "CONFIRMED", "party_size": "2", "adults": "2", "children": "0",
            "currency": "USD", "total_amount": "10.00"}
    rows = [
        base,
        dict(base, booking_id="2", status=None),
        dict(base, booking_id="3", party_size="3"),
        dict(base, booking_id="4", currency="XXX"),
    ]
    result = validate("booking", rows)
    assert [r["booking_id"] for r in result.valid] == ["1"]
    assert result.failures_by_rule() == {"status_known": 1, "party_size_matches": 1, "currency_supported": 1}


def test_payment_rules():
    result = validate("payment", [
        {"payment_id": "1", "booking_id": "1", "booking_exists": True, "currency": "USD"},
        {"payment_id": "2", "booking_id": "90000001", "booking_exists": False, "currency": "USD"},
        {"payment_id": "3", "booking_id": "1", "booking_exists": True, "currency": "XXX"},
    ])
    assert [r["payment_id"] for r in result.valid] == ["1"]
    assert {r["payment_id"]: r["_failed_rules"] for r in result.rejected} == {
        "2": ["booking_ref_resolves"], "3": ["currency_supported"]}


def test_out_of_range_rating_is_quarantined():
    result = validate("feedback", [
        {"survey_id": "1", "booking_id": "1", "rating": "5"},
        {"survey_id": "2", "booking_id": "1", "rating": "7"},
        {"survey_id": "3", "booking_id": "1", "rating": None},
    ])
    assert [r["survey_id"] for r in result.valid] == ["1"]
    assert len(result.rejected) == 2


def test_quarantine_records_failed_rule_and_run():
    [row] = quarantine_rows("feedback", [{"survey_id": "2", "_failed_rules": ["rating_in_range"]}],
                            "survey_id", run_id="run-9")
    assert row["_failed_rule"] == "rating_in_range"
    assert row["_quarantine_key"] == "2"
    assert row["_run_id"] == "run-9"
    assert row["_quarantine_table"] == "feedback"


def test_every_silver_entity_has_rules():
    for table in ("traveler", "trip", "booking", "payment", "refund", "feedback"):
        assert expectations_for(table)
