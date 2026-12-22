"""fact_payment: one row per payment, with refunded amounts attached."""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import Any

from homeward.gold.common import UNKNOWN_KEY, date_key, surrogate_key


def build(payments: list[dict[str, Any]], refunds: list[dict[str, Any]],
          fact_booking: list[dict[str, Any]]) -> list[dict[str, Any]]:
    bookings = {str(b["booking_id"]): b for b in fact_booking}
    refunded: dict[str, Decimal] = defaultdict(Decimal)
    refunded_usd: dict[str, Decimal] = defaultdict(Decimal)
    for r in refunds:
        pid = str(r.get("payment_id"))
        refunded[pid] += Decimal(str(r.get("amount") or 0))
        refunded_usd[pid] += Decimal(str(r.get("amount_usd") or 0))

    rows = []
    for p in payments:
        pid = str(p.get("payment_id"))
        booking = bookings.get(str(p.get("booking_id")))
        rows.append({
            "payment_sk": surrogate_key("payment", pid),
            "payment_id": pid,
            "booking_id": p.get("booking_id"),
            "booking_sk": booking["booking_sk"] if booking else UNKNOWN_KEY,
            "trip_sk": booking["trip_sk"] if booking else UNKNOWN_KEY,
            "traveler_sk": booking["traveler_sk"] if booking else UNKNOWN_KEY,
            "paid_date_key": date_key(p.get("paid_at_utc")),
            "member_id": p.get("member_id"),
            "method": p.get("method"),
            "status": p.get("status"),
            "currency": p.get("currency"),
            "amount": p.get("amount"),
            "amount_usd": p.get("amount_usd"),
            "refunded_amount": format(refunded[pid].quantize(Decimal("0.01")), "f"),
            "refunded_amount_usd": format(refunded_usd[pid].quantize(Decimal("0.01")), "f"),
            "net_amount_usd": format(
                (Decimal(str(p.get("amount_usd") or 0)) - refunded_usd[pid]).quantize(Decimal("0.01")), "f"),
            "has_refund": pid in refunded,
            "booking_cancelled": bool(booking and booking.get("is_cancelled")),
        })
    return rows
