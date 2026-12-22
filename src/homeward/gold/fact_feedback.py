"""fact_feedback: one row per guest survey."""

from __future__ import annotations

from typing import Any

from homeward.gold.common import UNKNOWN_KEY, date_key, is_true, surrogate_key


def build(feedback: list[dict[str, Any]], fact_booking: list[dict[str, Any]]) -> list[dict[str, Any]]:
    bookings = {str(b["booking_id"]): b for b in fact_booking}
    rows = []
    for f in feedback:
        booking = bookings.get(str(f.get("booking_id")))
        rating = int(f["rating"]) if f.get("rating") not in (None, "") else None
        recommend = f.get("would_recommend")
        rows.append({
            "feedback_sk": surrogate_key("feedback", f.get("survey_id")),
            "survey_id": f.get("survey_id"),
            "booking_id": f.get("booking_id"),
            "booking_sk": booking["booking_sk"] if booking else UNKNOWN_KEY,
            "trip_sk": booking["trip_sk"] if booking else UNKNOWN_KEY,
            "traveler_sk": booking["traveler_sk"] if booking else UNKNOWN_KEY,
            "submitted_date_key": date_key(f.get("submitted_at_utc")),
            "form_version": f.get("form_version"),
            "rating": rating,
            "is_promoter": rating is not None and rating >= 4,
            "is_detractor": rating is not None and rating <= 2,
            "would_recommend": None if recommend is None else is_true(recommend),
            "intends_to_return": None if f.get("intends_to_return") is None else is_true(f.get("intends_to_return")),
            "comment": f.get("comment"),
        })
    return rows
