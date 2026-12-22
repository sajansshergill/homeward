from datetime import datetime, timezone

import pytest

from homeward.harmonization.timezones import date_text, parse_timestamp, to_utc, to_utc_text


def test_chicago_standard_time_to_utc():
    assert to_utc_text("2024-01-15 12:00:00", "America/Chicago") == "2024-01-15T18:00:00"


def test_chicago_daylight_time_to_utc():
    assert to_utc_text("2024-07-15T12:00:00", "America/Chicago") == "2024-07-15T17:00:00"


def test_offset_aware_values_keep_their_instant():
    assert to_utc_text("2024-06-11T12:00:00+02:00") == "2024-06-11T10:00:00"
    assert to_utc_text("2024-06-10T12:00:00Z") == "2024-06-10T12:00:00"


def test_naive_values_default_to_utc():
    assert to_utc("2024-03-01T10:00:00") == datetime(2024, 3, 1, 10, tzinfo=timezone.utc)


def test_sql_server_fractional_seconds():
    assert parse_timestamp("2024-01-15 12:00:00.1234567").microsecond == 123456


def test_date_text():
    assert date_text("2024-06-01T00:00:00") == "2024-06-01"
    assert date_text(None) is None


def test_invalid_timestamp():
    with pytest.raises(ValueError):
        parse_timestamp("not a date")
    assert to_utc_text(None) is None
