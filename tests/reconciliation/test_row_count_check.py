from homeward.reconciliation.checks.row_count_check import row_count_check


def rows(*ids):
    return [{"id": str(i)} for i in ids]


def test_equal_counts_pass():
    result = row_count_check("bookings", rows(1, 2, 3), rows(1, 2, 3), "id")
    assert result.passed
    assert result.difference == 0


def test_missing_row_fails():
    result = row_count_check("bookings", rows(1, 2, 3), rows(1, 2), "id")
    assert not result.passed
    assert result.difference == -1


def test_duplicate_row_fails():
    result = row_count_check("bookings", rows(1, 2, 3), rows(1, 2, 3, 3), "id")
    assert not result.passed
    assert result.difference == 1


def test_documented_exclusions_are_removed_from_legacy_count():
    result = row_count_check("bookings", rows(1, 2, 3), rows(1, 2), "id", excluded_keys={"3"})
    assert result.passed
    assert result.details["excluded_rows"] == 1
