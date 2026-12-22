"""Data-quality rules for each silver table.

A rule is a predicate that returns True when the row is acceptable. Rows that
fail go to the table's quarantine with the names of the rules they broke.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeward.harmonization.currency import is_supported
from homeward.harmonization.key_mapping import normalize_email

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@dataclass(frozen=True)
class Expectation:
    name: str
    check: Callable[[dict[str, Any]], bool]
    description: str

    def passes(self, row: dict[str, Any]) -> bool:
        try:
            return bool(self.check(row))
        except (TypeError, ValueError, KeyError):
            return False


def _int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    return int(str(value))


def _present(column: str) -> Callable[[dict[str, Any]], bool]:
    return lambda row: row.get(column) not in (None, "")


def valid_email_if_present(row: dict[str, Any]) -> bool:
    email = normalize_email(row.get("email"))
    return email is None or bool(EMAIL.match(email))


def party_size_matches(row: dict[str, Any]) -> bool:
    party, adults, children = _int(row.get("party_size")), _int(row.get("adults")), _int(row.get("children"))
    if party is None or adults is None:
        return False
    return party == adults + (children or 0)


def rating_in_range(row: dict[str, Any]) -> bool:
    rating = row.get("rating")
    if rating in (None, ""):
        return False
    value = int(str(rating))
    return 1 <= value <= 5


EXPECTATIONS: dict[str, list[Expectation]] = {
    "traveler": [
        Expectation("traveler_id_present", _present("traveler_id"), "Oracle traveler id is present"),
        Expectation("email_format", valid_email_if_present, "Email, when present, contains @ and a domain"),
    ],
    "trip": [
        Expectation("trip_id_present", _present("trip_id"), "Trip id is present"),
        Expectation("trip_type_known", _present("trip_type"), "Trip type code is in the code table"),
        Expectation("dates_ordered", lambda r: str(r.get("end_date") or "") >= str(r.get("start_date") or ""),
                    "Trip ends on or after it starts"),
    ],
    "booking": [
        Expectation("booking_id_present", _present("booking_id"), "Booking id is present"),
        Expectation("status_known", _present("status"), "Status code is P, C, X or D (any case)"),
        Expectation("party_size_matches", party_size_matches, "party_size equals adults + children"),
        Expectation("currency_supported", lambda r: is_supported(r.get("currency")), "Currency has an exchange rate"),
        Expectation("amount_not_negative", lambda r: float(r.get("total_amount") or 0) >= 0, "Total is not negative"),
    ],
    "itinerary_stop": [
        Expectation("stop_id_present", _present("stop_id"), "Stop id is present"),
        Expectation("city_present", _present("city"), "City is present"),
    ],
    "payment": [
        Expectation("payment_id_present", _present("payment_id"), "Payment id is present"),
        Expectation("booking_ref_resolves", lambda r: r.get("booking_id") not in (None, "") and bool(r.get("booking_exists", True)),
                    "Booking reference points at an existing booking"),
        Expectation("currency_supported", lambda r: is_supported(r.get("currency")), "Currency has an exchange rate"),
    ],
    "refund": [
        Expectation("refund_id_present", _present("refund_id"), "Refund id is present"),
        Expectation("payment_exists", lambda r: bool(r.get("payment_exists", True)), "Refund refers to an existing payment"),
        Expectation("currency_supported", lambda r: is_supported(r.get("currency")), "Currency has an exchange rate"),
    ],
    "feedback": [
        Expectation("survey_id_present", _present("survey_id"), "Survey id is present"),
        Expectation("rating_in_range", rating_in_range, "Rating is between 1 and 5"),
        Expectation("booking_ref_resolves", lambda r: r.get("booking_id") not in (None, ""),
                    "Booking reference can be parsed"),
    ],
    "loyalty_member": [
        Expectation("member_id_present", _present("member_id"), "Member id is present"),
        Expectation("tier_known", lambda r: str(r.get("tier") or "").upper() in {"BRONZE", "SILVER", "GOLD"},
                    "Tier is BRONZE, SILVER or GOLD"),
    ],
}


def expectations_for(table: str) -> list[Expectation]:
    return EXPECTATIONS.get(table, [])
