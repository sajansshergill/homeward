"""Currency normalization to USD.

Rates are units of USD per one unit of the source currency, matching the rates
used to generate the synthetic legacy data.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

FX_TO_USD: dict[str, Decimal] = {
    "USD": Decimal("1"),
    "CAD": Decimal("0.73"),
    "EUR": Decimal("1.08"),
    "GBP": Decimal("1.27"),
    "MXN": Decimal("0.055"),
}

CENT = Decimal("0.01")


class UnknownCurrencyError(ValueError):
    pass


def normalize_currency(code: object) -> str | None:
    if code is None:
        return None
    text = str(code).strip().upper()
    return text or None


def is_supported(code: object) -> bool:
    return normalize_currency(code) in FX_TO_USD


def to_decimal(amount: object) -> Decimal | None:
    if amount is None or amount == "":
        return None
    if isinstance(amount, Decimal):
        return amount
    try:
        return Decimal(str(amount).strip())
    except InvalidOperation as exc:
        raise ValueError(f"Invalid amount: {amount!r}") from exc


def to_usd(amount: object, currency: object, rates: dict[str, Decimal] | None = None) -> Decimal | None:
    """Convert an amount to USD, rounded half-up to the cent."""
    value = to_decimal(amount)
    if value is None:
        return None
    code = normalize_currency(currency)
    table = rates or FX_TO_USD
    if code not in table:
        raise UnknownCurrencyError(f"Unsupported currency {currency!r}")
    return (value * Decimal(table[code])).quantize(CENT, rounding=ROUND_HALF_UP)


def money_text(amount: object) -> str | None:
    """Two-decimal text used for financial comparisons: 12.5 -> '12.50'."""
    value = to_decimal(amount)
    if value is None:
        return None
    return format(value.quantize(CENT, rounding=ROUND_HALF_UP), "f")
