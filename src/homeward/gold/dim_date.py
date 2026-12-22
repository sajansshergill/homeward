"""dim_date: one row per calendar day covering every date used by the facts."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Iterable

from homeward.gold.dim_trip import season


def build(dates: Iterable[Any], pad_days: int = 0) -> list[dict[str, Any]]:
    parsed = []
    for value in dates:
        if value in (None, ""):
            continue
        try:
            parsed.append(date.fromisoformat(str(value)[:10]))
        except ValueError:
            continue
    if not parsed:
        parsed = [date(2019, 1, 1)]
    start = min(parsed) - timedelta(days=pad_days)
    end = max(parsed) + timedelta(days=pad_days)
    rows = [{
        "date_key": -1, "full_date": None, "year": None, "quarter": None, "month": None,
        "month_name": "Unknown", "year_month": None, "day": None, "day_of_week": None,
        "day_name": "Unknown", "is_weekend": False, "season": None,
    }]
    current = start
    while current <= end:
        iso = current.isoformat()
        rows.append({
            "date_key": int(iso.replace("-", "")),
            "full_date": iso,
            "year": current.year,
            "quarter": (current.month - 1) // 3 + 1,
            "month": current.month,
            "month_name": current.strftime("%B"),
            "year_month": iso[:7],
            "day": current.day,
            "day_of_week": current.isoweekday(),
            "day_name": current.strftime("%A"),
            "is_weekend": current.isoweekday() >= 6,
            "season": season(iso),
        })
        current += timedelta(days=1)
    return rows
