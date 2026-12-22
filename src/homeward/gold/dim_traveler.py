"""dim_traveler: one row per traveler version, carrying the SCD Type 2 validity from silver."""

from __future__ import annotations

from typing import Any

from homeward.gold.common import surrogate_key


def build(traveler_history: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for t in traveler_history:
        if t.get("source_system") not in (None, "oracle"):
            continue
        rows.append({
            "traveler_sk": surrogate_key("traveler", t.get("traveler_key"), t.get("version")),
            "traveler_key": t.get("traveler_key"),
            "traveler_id": t.get("traveler_id"),
            "full_name": t.get("full_name"),
            "first_name": t.get("first_name"),
            "last_name": t.get("last_name"),
            "email": t.get("email"),
            "birth_date": t.get("birth_date"),
            "home_region": t.get("home_region"),
            "home_region_name": t.get("home_region_name"),
            "loyalty_member_id": t.get("loyalty_member_id"),
            "loyalty_tier": t.get("loyalty_tier") or "NONE",
            "points_balance": t.get("points_balance"),
            "is_loyalty_member": t.get("loyalty_member_id") not in (None, ""),
            "is_deleted": t.get("is_deleted"),
            "effective_from": t.get("effective_from"),
            "effective_to": t.get("effective_to"),
            "is_current": t.get("is_current"),
            "version": t.get("version"),
        })
    rows.append({
        "traveler_sk": -1, "traveler_key": "UNKNOWN", "traveler_id": None, "full_name": "Unknown",
        "first_name": None, "last_name": None, "email": None, "birth_date": None, "home_region": None,
        "home_region_name": None, "loyalty_member_id": None, "loyalty_tier": "NONE", "points_balance": None,
        "is_loyalty_member": False, "is_deleted": False, "effective_from": "1900-01-01T00:00:00",
        "effective_to": "9999-12-31T00:00:00", "is_current": True, "version": 1,
    })
    return rows


def current_by_key(dim_rows: list[dict[str, Any]]) -> dict[str, int]:
    from homeward.gold.common import is_true

    return {str(r["traveler_key"]): r["traveler_sk"] for r in dim_rows if is_true(r.get("is_current"))}
