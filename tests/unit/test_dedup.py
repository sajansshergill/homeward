from homeward.harmonization.dedup import drop_exact_duplicates, duplicate_keys, latest_per_key


def test_keeps_latest_version_per_key():
    rows = [
        {"hold_id": "BH1", "status": "HELD", "event_ts": "2026-11-01T10:00:00Z"},
        {"hold_id": "BH1", "status": "CONFIRMED", "event_ts": "2026-11-01T12:00:00Z"},
        {"hold_id": "BH2", "status": "HELD", "event_ts": "2026-11-01T11:00:00Z"},
    ]
    result = {r["hold_id"]: r["status"] for r in latest_per_key(rows, "hold_id", order_by=("event_ts",))}
    assert result == {"BH1": "CONFIRMED", "BH2": "HELD"}


def test_out_of_order_delivery_does_not_override_newer_event():
    rows = [
        {"booking_ref": "BK1", "status": "CONFIRMED", "event_ts": "2026-11-02T10:00:00Z"},
        {"booking_ref": "BK1", "status": "HELD", "event_ts": "2026-11-01T10:00:00Z"},
    ]
    [row] = latest_per_key(rows, "booking_ref", order_by=("event_ts",))
    assert row["status"] == "CONFIRMED"


def test_composite_key():
    rows = [
        {"trip_id": 1, "stop_seq": 1, "city": "A", "v": 1},
        {"trip_id": 1, "stop_seq": 1, "city": "B", "v": 2},
        {"trip_id": 1, "stop_seq": 2, "city": "C", "v": 1},
    ]
    result = latest_per_key(rows, ["trip_id", "stop_seq"], order_by=("v",))
    assert sorted(r["city"] for r in result) == ["B", "C"]


def test_duplicate_keys_are_reported():
    rows = [{"id": 1}, {"id": 1}, {"id": 2}]
    assert duplicate_keys(rows, "id") == {"1": 2}


def test_exact_duplicates_removed_ignoring_metadata():
    rows = [{"id": 1, "_file_name": "a"}, {"id": 1, "_file_name": "b"}, {"id": 2, "_file_name": "a"}]
    assert len(drop_exact_duplicates(rows, ignore=("_file_name",))) == 2
