"""Types and normalization shared by reconciliation checks."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from homeward.harmonization import code_translation as codes
from homeward.harmonization.currency import money_text, normalize_currency
from homeward.harmonization.key_mapping import normalize_email, parse_booking_ref
from homeward.harmonization.timezones import date_text, to_utc_text

PASS = "PASS"
FAIL = "FAIL"


@dataclass
class CheckResult:
    check: str
    domain: str
    status: str
    legacy_value: Any = None
    target_value: Any = None
    difference: Any = None
    details: dict[str, Any] = field(default_factory=dict)
    diffs: list[dict[str, Any]] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return self.status == PASS

    def as_row(self) -> dict[str, Any]:
        return {
            "check": self.check,
            "domain": self.domain,
            "status": self.status,
            "legacy_value": None if self.legacy_value is None else str(self.legacy_value),
            "target_value": None if self.target_value is None else str(self.target_value),
            "difference": None if self.difference is None else str(self.difference),
            "details": self.details,
        }


def key_text(value: Any) -> str | None:
    if value is None or value == "":
        return None
    text = str(value).strip()
    try:
        return str(int(text))
    except ValueError:
        return text


def text(value: Any) -> str | None:
    if value is None:
        return None
    value = str(value).strip()
    return value or None


def phone(value: Any) -> str | None:
    if value is None:
        return None
    digits = "".join(ch for ch in str(value) if ch.isdigit())
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    return digits or None


def flag(value: Any) -> str:
    if isinstance(value, bool):
        return "Y" if value else "N"
    return "Y" if codes.yes_no(value) else "N"


# ---------------------------------------------------------------------------
# Comparable projections. The legacy function reads bronze (source-faithful)
# columns; the target function reads silver columns. Both produce the same
# canonical dictionary when the migration preserved the record.
# ---------------------------------------------------------------------------

def legacy_traveler(r: dict[str, Any]) -> dict[str, Any]:
    return {
        "traveler_id": key_text(r.get("traveler_id")),
        "first_name": text(r.get("first_name")),
        "last_name": text(r.get("last_name")),
        "email": normalize_email(r.get("email")),
        "phone": phone(r.get("phone")),
        "birth_date": date_text(r.get("birth_date")),
        "home_region": codes.normalize_code(r.get("home_region")),
        "is_deleted": flag(r.get("is_deleted")),
    }


def target_traveler(r: dict[str, Any]) -> dict[str, Any]:
    return {
        "traveler_id": key_text(r.get("traveler_id")),
        "first_name": text(r.get("first_name")),
        "last_name": text(r.get("last_name")),
        "email": normalize_email(r.get("email")),
        "phone": phone(r.get("phone")),
        "birth_date": date_text(r.get("birth_date")),
        "home_region": codes.normalize_code(r.get("home_region")),
        "is_deleted": flag(r.get("is_deleted")),
    }


def legacy_booking(r: dict[str, Any]) -> dict[str, Any]:
    return {
        "booking_id": key_text(r.get("booking_id")),
        "trip_id": key_text(r.get("trip_id")),
        "lead_traveler_id": key_text(r.get("lead_traveler_id")),
        "party_size": key_text(r.get("party_size")),
        "adults": key_text(r.get("adults")),
        "children": key_text(r.get("children")),
        "status_code": codes.normalize_code(r.get("status_code")),
        "booked_on": date_text(r.get("booked_on")),
        "total_amount": money_text(r.get("total_amount")),
        "currency": normalize_currency(r.get("currency")),
        "is_deleted": flag(r.get("is_deleted")),
    }


def target_booking(r: dict[str, Any]) -> dict[str, Any]:
    return {
        "booking_id": key_text(r.get("booking_id")),
        "trip_id": key_text(r.get("trip_id")),
        "lead_traveler_id": key_text(r.get("lead_traveler_id")),
        "party_size": key_text(r.get("party_size")),
        "adults": key_text(r.get("adults")),
        "children": key_text(r.get("children")),
        "status_code": codes.normalize_code(r.get("status_code")),
        "booked_on": date_text(r.get("booked_on")),
        "total_amount": money_text(r.get("total_amount")),
        "currency": normalize_currency(r.get("currency")),
        "is_deleted": flag(r.get("is_deleted")),
    }


def _booking_ref(value: Any) -> str | None:
    parsed = parse_booking_ref(value)
    return None if parsed is None else str(parsed)


def legacy_payment(r: dict[str, Any]) -> dict[str, Any]:
    return {
        "payment_id": key_text(r.get("payment_id")),
        "booking_id": _booking_ref(r.get("booking_ref")),
        "member_id": key_text(r.get("member_id")),
        "amount": money_text(r.get("amount")),
        "currency": normalize_currency(r.get("currency")),
        "paid_at": to_utc_text(r.get("paid_at")),
        "method": codes.normalize_code(r.get("method")),
        "status": codes.normalize_code(r.get("status")),
    }


def target_payment(r: dict[str, Any]) -> dict[str, Any]:
    return {
        "payment_id": key_text(r.get("payment_id")),
        "booking_id": key_text(r.get("booking_id")),
        "member_id": key_text(r.get("member_id")),
        "amount": money_text(r.get("amount")),
        "currency": normalize_currency(r.get("currency")),
        "paid_at": to_utc_text(r.get("paid_at_local")),
        "method": {"BANK_TRANSFER": "ACH", "GIFT_CARD": "GIFT"}.get(str(r.get("method")), codes.normalize_code(r.get("method"))),
        "status": codes.normalize_code(r.get("status")),
    }


def legacy_refund(r: dict[str, Any]) -> dict[str, Any]:
    return {
        "refund_id": key_text(r.get("refund_id")),
        "payment_id": key_text(r.get("payment_id")),
        "amount": money_text(r.get("amount")),
        "currency": normalize_currency(r.get("currency")),
        "refunded_at": to_utc_text(r.get("refunded_at")),
        "reason": codes.normalize_code(r.get("reason")),
    }


def target_refund(r: dict[str, Any]) -> dict[str, Any]:
    # refunded_at_utc is shifted from America/Chicago; convert back to local wall time.
    from datetime import datetime
    from zoneinfo import ZoneInfo

    local = None
    if r.get("refunded_at_utc"):
        utc = datetime.fromisoformat(str(r["refunded_at_utc"])).replace(tzinfo=ZoneInfo("UTC"))
        local = utc.astimezone(ZoneInfo("America/Chicago")).strftime("%Y-%m-%dT%H:%M:%S")
    return {
        "refund_id": key_text(r.get("refund_id")),
        "payment_id": key_text(r.get("payment_id")),
        "amount": money_text(r.get("amount")),
        "currency": normalize_currency(r.get("currency")),
        "refunded_at": local,
        "reason": codes.normalize_code(r.get("reason")),
    }


def _response(r: dict[str, Any]) -> tuple[str | None, str | None, str | None]:
    from homeward.ingestion.postgres_adapter import PostgresAdapter

    response = PostgresAdapter.parse_response(r.get("response"))
    if "rating" in response:
        return key_text(response.get("rating")), text(response.get("comment")), None
    if "overall_score" in response:
        return key_text(response.get("overall_score")), text(response.get("comments")), None
    if "score" in response:
        recommend = response.get("would_recommend")
        return key_text(response.get("score")), text(response.get("feedback")), None if recommend is None else flag(recommend)
    return None, None, None


def legacy_feedback(r: dict[str, Any]) -> dict[str, Any]:
    rating, comment, recommend = _response(r)
    return {
        "survey_id": key_text(r.get("survey_id")),
        "booking_id": _booking_ref(r.get("booking_ref")),
        "email": normalize_email(r.get("email")),
        "submitted_at": to_utc_text(r.get("submitted_at")),
        "rating": rating,
        "comment": comment,
        "would_recommend": recommend,
    }


def target_feedback(r: dict[str, Any]) -> dict[str, Any]:
    recommend = r.get("would_recommend")
    return {
        "survey_id": key_text(r.get("survey_id")),
        "booking_id": key_text(r.get("booking_id")),
        "email": normalize_email(r.get("email")),
        "submitted_at": to_utc_text(r.get("submitted_at_utc")),
        "rating": key_text(r.get("rating")),
        "comment": text(r.get("comment")),
        "would_recommend": None if recommend is None else flag(recommend),
    }
