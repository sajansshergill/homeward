"""dim_trip: one row per trip, with type, route and capacity."""

from __future__ import annotations

from typing import Any

from homeward.gold.common import surrogate_key


def season(start_date: str | None) -> str | None:
    if not start_date:
        return None
    month = int(str(start_date)[5:7])
    if month in (12, 1, 2):
        return "WINTER"
    if month in (3, 4, 5):
        return "SPRING"
    if month in (6, 7, 8):
        return "SUMMER"
    return "AUTUMN"


def build(trips: list[dict[str, Any]], stops: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    stop_counts: dict[str, int] = {}
    nights: dict[str, int] = {}
    for stop in stops or []:
        tid = str(stop.get("trip_id"))
        stop_counts[tid] = stop_counts.get(tid, 0) + 1
        nights[tid] = nights.get(tid, 0) + int(stop.get("nights") or 0)
    rows = []
    for t in trips:
        tid = str(t.get("trip_id"))
        origin, dest = t.get("origin_region"), t.get("destination_region")
        rows.append({
            "trip_sk": surrogate_key("trip", tid),
            "trip_id": tid,
            "trip_code": t.get("trip_code"),
            "trip_type": t.get("trip_type"),
            "title": t.get("title"),
            "origin_region": origin,
            "destination_region": dest,
            "route": f"{origin}-{dest}" if origin and dest else None,
            "destination_country": t.get("destination_country"),
            "start_date": t.get("start_date"),
            "end_date": t.get("end_date"),
            "season": season(t.get("start_date")),
            "capacity": t.get("capacity"),
            "base_price_usd": t.get("base_price_usd"),
            "stop_count": stop_counts.get(tid, 0),
            "nights": nights.get(tid, 0),
            "is_family_or_group": t.get("trip_type") in {"FAMILY_PACKAGE", "GROUP_TOUR"},
        })
    rows.append({
        "trip_sk": -1, "trip_id": None, "trip_code": None, "trip_type": "UNKNOWN", "title": "Unknown",
        "origin_region": None, "destination_region": None, "route": None, "destination_country": None,
        "start_date": None, "end_date": None, "season": None, "capacity": None, "base_price_usd": None,
        "stop_count": 0, "nights": 0, "is_family_or_group": False,
    })
    return rows
