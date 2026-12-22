"""Legacy code tables translated to canonical values."""

from __future__ import annotations

BOOKING_STATUS = {
    "P": "PENDING",
    "C": "CONFIRMED",
    "X": "CANCELLED",
    "D": "COMPLETED",
}

TRIP_TYPE = {
    "RT": "ROAD_TRIP",
    "FP": "FAMILY_PACKAGE",
    "GT": "GROUP_TOUR",
    "SO": "SOLO_ESCAPE",
}

REGION = {
    "NE": ("Northeast", "US"),
    "SE": ("Southeast", "US"),
    "MW": ("Midwest", "US"),
    "SW": ("Southwest", "US"),
    "WC": ("West Coast", "US"),
    "MT": ("Mountain", "US"),
    "ON": ("Ontario", "CA"),
    "BC": ("British Columbia", "CA"),
}

PAYMENT_METHOD = {
    "CARD": "CARD",
    "ACH": "BANK_TRANSFER",
    "PAYPAL": "PAYPAL",
    "GIFT": "GIFT_CARD",
}

LOYALTY_TIER = {"BRONZE": "BRONZE", "SILVER": "SILVER", "GOLD": "GOLD"}


def normalize_code(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip().upper()
    return text or None


def booking_status(value: object) -> str | None:
    """'c' and 'C' both become CONFIRMED. Unknown codes return None."""
    return BOOKING_STATUS.get(normalize_code(value) or "")


def trip_type(value: object) -> str | None:
    return TRIP_TYPE.get(normalize_code(value) or "")


def region_name(value: object) -> str | None:
    entry = REGION.get(normalize_code(value) or "")
    return entry[0] if entry else None


def region_country(value: object) -> str | None:
    entry = REGION.get(normalize_code(value) or "")
    return entry[1] if entry else None


def payment_method(value: object) -> str | None:
    code = normalize_code(value)
    if code is None:
        return None
    return PAYMENT_METHOD.get(code, code)


def yes_no(value: object) -> bool | None:
    code = normalize_code(value)
    if code is None:
        return None
    if code in {"Y", "YES", "TRUE", "1"}:
        return True
    if code in {"N", "NO", "FALSE", "0"}:
        return False
    return None


def is_soft_deleted(row: dict) -> bool:
    return yes_no(row.get("is_deleted")) is True
