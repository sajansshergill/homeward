from homeward.harmonization.code_translation import booking_status, is_soft_deleted, trip_type


def test_lowercase_status_codes_are_translated():
    assert booking_status("c") == "CONFIRMED"
    assert booking_status("C") == "CONFIRMED"
    assert booking_status("X") == "CANCELLED"
    assert booking_status(" d ") == "COMPLETED"
    assert booking_status("P") == "PENDING"


def test_unknown_status_has_no_translation():
    assert booking_status("Q") is None


def test_trip_types():
    assert trip_type("FP") == "FAMILY_PACKAGE"
    assert trip_type("GT") == "GROUP_TOUR"


def test_soft_delete_flag():
    assert is_soft_deleted({"is_deleted": "Y"})
    assert not is_soft_deleted({"is_deleted": "N"})
