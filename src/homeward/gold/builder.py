"""Build every gold table from silver. Writes are full rebuilds keyed by surrogate keys, so reruns are identical."""

from __future__ import annotations

from typing import Any

from homeward.common.audit import record
from homeward.common.logging import get_run_id
from homeward.common.store import get_store
from homeward.config.settings import Settings, load_settings
from homeward.gold import dim_date, dim_traveler, dim_trip, fact_booking, fact_feedback, fact_payment


def build_gold(settings: Settings | None = None, store: Any = None, run_id: str | None = None) -> dict[str, int]:
    settings = settings or load_settings()
    store = store or get_store(settings)
    run_id = run_id or get_run_id()
    silver = lambda name: store.read("silver", name)  # noqa: E731

    travelers = dim_traveler.build(silver("traveler"))
    trips = dim_trip.build(silver("trip"), silver("itinerary_stop"))
    bookings = fact_booking.build(silver("booking"), trips, dim_traveler.current_by_key(travelers))
    payments = fact_payment.build(silver("payment"), silver("refund"), bookings)
    feedback = fact_feedback.build(silver("feedback"), bookings)

    dates = [b.get("booked_date") or b.get("booked_on") for b in silver("booking")]
    dates += [t.get("start_date") for t in silver("trip")] + [t.get("end_date") for t in silver("trip")]
    dates += [p.get("paid_at_utc") for p in silver("payment")]
    dates += [r.get("refunded_at_utc") for r in silver("refund")]
    dates += [f.get("submitted_at_utc") for f in silver("feedback")]
    calendar = dim_date.build(dates)

    tables = {
        "dim_traveler": (travelers, ["traveler_sk"]),
        "dim_trip": (trips, ["trip_sk"]),
        "dim_date": (calendar, ["date_key"]),
        "fact_booking": (bookings, ["booking_sk"]),
        "fact_payment": (payments, ["payment_sk"]),
        "fact_feedback": (feedback, ["feedback_sk"]),
    }
    counts = {}
    for name, (rows, keys) in tables.items():
        ordered = sorted(rows, key=lambda r: tuple(str(r.get(k)) for k in keys))
        store.write("gold", name, ordered)
        counts[name] = len(ordered)
    record(settings, "gold", "COMPLETED", run_id, store=store, tables=counts)
    return counts
