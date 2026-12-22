from homeward.harmonization.key_mapping import (
    UNMATCHED,
    build_key_map,
    normalize_email,
    parse_booking_ref,
    parse_traveler_ref,
)


def test_traveler_reference_formats():
    assert parse_traveler_ref("T-000123") == 123
    assert parse_traveler_ref("123") == 123
    assert parse_traveler_ref("TRV123") == 123
    assert parse_traveler_ref(" trv000123 ") == 123
    assert parse_traveler_ref(None) is None
    assert parse_traveler_ref("unknown") is None


def test_booking_reference_formats():
    assert parse_booking_ref("BK123") == 123
    assert parse_booking_ref("BK-000123") == 123
    assert parse_booking_ref(" bk123 ") == 123
    assert parse_booking_ref("123") == 123
    assert parse_booking_ref("XX") is None


def test_email_normalization():
    assert normalize_email("  Ann.Lee@GMAIL.COM ") == "ann.lee@gmail.com"
    assert normalize_email("   ") is None


def test_mapping_by_reference_email_and_unmatched(legacy_data):
    travelers = [{k.lower(): v for k, v in t.items()} for t in legacy_data["travelers"]]
    mapping = {m["member_id"]: m for m in build_key_map(travelers, legacy_data["loyalty_members"])}

    assert mapping["1"]["traveler_id"] == "1" and mapping["1"]["match_method"] == "ORACLE_REF"
    assert mapping["4"]["traveler_id"] == "2" and mapping["4"]["match_method"] == "ORACLE_REF"
    assert mapping["2"]["traveler_id"] == "5" and mapping["2"]["match_method"] == "EMAIL"
    assert mapping["3"]["traveler_id"] is None and mapping["3"]["match_method"] == UNMATCHED
    assert mapping["3"]["traveler_key"] == "M00000003"


def test_reference_to_missing_traveler_falls_back_to_email():
    travelers = [{"traveler_id": 1, "email": "a@example.com"}]
    members = [{"member_id": 9, "oracle_traveler_ref": "T-000999", "email": "A@example.com"}]
    [entry] = build_key_map(travelers, members)
    assert entry["traveler_id"] == "1"
    assert entry["match_method"] == "EMAIL"
