from decimal import Decimal

import pytest

from homeward.harmonization.currency import (
    UnknownCurrencyError,
    is_supported,
    money_text,
    normalize_currency,
    to_usd,
)


@pytest.mark.parametrize("amount,currency,expected", [
    ("100.00", "USD", "100.00"),
    ("100.00", "CAD", "73.00"),
    ("100.00", "EUR", "108.00"),
    ("100.00", "GBP", "127.00"),
    ("100.00", "MXN", "5.50"),
    ("10.01", "cad", "7.31"),
])
def test_conversion_to_usd(amount, currency, expected):
    assert to_usd(Decimal(amount), currency) == Decimal(expected)


def test_rounding_is_half_up():
    assert to_usd(Decimal("0.05"), "MXN") == Decimal("0.00")
    assert to_usd(Decimal("12.345"), "USD") == Decimal("12.35")


def test_unknown_currency_is_rejected():
    assert not is_supported("XXX")
    with pytest.raises(UnknownCurrencyError):
        to_usd(10, "XXX")


def test_currency_codes_are_normalized():
    assert normalize_currency(" usd ") == "USD"
    assert normalize_currency(None) is None


def test_money_text_has_two_decimals():
    assert money_text("12.5") == "12.50"
    assert money_text(None) is None


def test_null_amount_stays_null():
    assert to_usd(None, "USD") is None
