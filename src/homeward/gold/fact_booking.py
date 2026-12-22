"""fact_booking: one row per active booking."""

from __future__ import annotations

from typing import Any

from homeward.gold.common import UNKNOWN_KEY, date_key, is_true, surrogate_key


def party_category(party_size: Any, trip_type: str | None) -> str:
    size = int(party_size or 0)
    if trip_type == "GROUP_TOUR" or size >= 6:
        return "GROUP"
    if trip_type == "FAMILY_PACKAGE" or size >= 3:
        return "FAMILY"
    if size == 2:
        return "COUPLE"
    return "SOLO"


def build(bookings: list[dict[str, Any]], dim_trip: list[dict[str, Any]],
          traveler_sk: dict[str, int]) -> list[dict[str, Any]]:
    trips = {str(t["trip_id"]): t for t in dim_trip if t.get("trip_id") is not None}
    rows = []
    for b in bookings:
        if is_true(b.get("is_deleted")):
            continue
        trip = trips.get(str(b.get("trip_id")))
        rows.append({
            "booking_sk": surrogate_key("booking", b.get("booking_id")),
            "booking_id": b.get("booking_id"),
            "trip_sk": trip["trip_sk"] if trip else UNKNOWN_KEY,
            "traveler_sk": traveler_sk.get(str(b.get("traveler_key")), UNKNOWN_KEY),
            "booked_date_key": date_key(b.get("booked_date") or b.get("booked_on")),
            "trip_start_date_key": date_key(trip.get("start_date")) if trip else UNKNOWN_KEY,
            "status": b.get("status"),
            "party_size": int(b.get("party_size") or 0),
            "adults": int(b.get("adults") or 0),
            "children": int(b.get("children") or 0),
            "party_category": party_category(b.get("party_size"), trip.get("trip_type") if trip else None),
            "currency": b.get("currency"),
            "total_amount": b.get("total_amount"),
            "total_amount_usd": b.get("total_amount_usd"),
            "is_cancelled": b.get("status") == "CANCELLED",
            "is_completed": b.get("status") == "COMPLETED",
        })
    return rows
