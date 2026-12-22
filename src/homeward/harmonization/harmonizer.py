"""Build the silver layer from bronze.

Silver entities are canonical: keys are mapped across systems, codes are
translated, money is converted to USD, timestamps are in UTC, duplicates are
removed, travelers keep SCD Type 2 history, and rows that fail expectations go
to quarantine tables.
"""

from __future__ import annotations

import json
from typing import Any

from homeward.common.audit import now_iso, record
from homeward.common.hashing import python_row_hash
from homeward.common.logging import get_logger, get_run_id
from homeward.common.store import get_store
from homeward.config.settings import Settings, load_settings
from homeward.harmonization import code_translation as codes
from homeward.harmonization.currency import is_supported, money_text, normalize_currency, to_usd
from homeward.harmonization.dedup import latest_per_key
from homeward.harmonization.key_mapping import (
    build_key_map,
    member_key,
    normalize_email,
    parse_booking_ref,
    traveler_key,
)
from homeward.harmonization.scd2 import apply_scd2
from homeward.harmonization.timezones import date_text, to_utc_text
from homeward.ingestion.base_adapter import latest_snapshot
from homeward.ingestion.postgres_adapter import PostgresAdapter
from homeward.quality.quarantine import write_quarantine
from homeward.quality.validator import validate

LOG = get_logger("homeward.harmonization")

BRONZE = {
    "travelers": ("oracle_travelers", "traveler_id"),
    "trips": ("oracle_trips", "trip_id"),
    "itinerary_stops": ("oracle_itinerary_stops", "stop_id"),
    "bookings": ("oracle_bookings", "booking_id"),
    "loyalty_members": ("sqlserver_loyalty_members", "member_id"),
    "payments": ("sqlserver_payments", "payment_id"),
    "refunds": ("sqlserver_refunds", "refund_id"),
    "guest_surveys": ("postgres_guest_surveys", "survey_id"),
    "return_intent": ("postgres_return_intent", "survey_id"),
    "bus_holds": ("partner_bus_holds", "hold_id"),
    "hotel_confirmations": ("partner_hotel_confirmations", "confirmation_id"),
    "booking_events": ("partner_booking_events", "event_id"),
}

TRAVELER_TRACKED = (
    "first_name", "last_name", "email", "phone", "birth_date", "home_region",
    "loyalty_member_id", "loyalty_tier", "points_balance", "is_deleted",
)


def source_columns(row: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in row.items() if not k.startswith("_")}


def _id(value: Any) -> str | None:
    if value is None or value == "":
        return None
    text = str(value).strip()
    try:
        return str(int(text))
    except ValueError:
        return text


def _usd(amount: Any, currency: Any) -> str | None:
    if amount in (None, "") or not is_supported(currency):
        return None
    return money_text(to_usd(amount, currency))


class Harmonizer:
    def __init__(self, settings: Settings | None = None, store: Any = None, run_id: str | None = None):
        self.settings = settings or load_settings()
        self.store = store or get_store(self.settings)
        self.run_id = run_id or get_run_id()
        self.effective_at = now_iso().replace("Z", "")

    def bronze(self, name: str) -> list[dict[str, Any]]:
        table, key = BRONZE[name]
        rows = self.store.read("bronze", table)
        if name in {"bus_holds", "hotel_confirmations", "booking_events"}:
            return rows
        return latest_snapshot(rows, key)

    # ------------------------------------------------------------------ entities
    def trips(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        out = []
        for row in latest_per_key(rows, "trip_id"):
            currency = normalize_currency(row.get("currency"))
            out.append({
                "trip_id": _id(row.get("trip_id")),
                "trip_code": row.get("trip_code"),
                "trip_type_code": codes.normalize_code(row.get("trip_type")),
                "trip_type": codes.trip_type(row.get("trip_type")),
                "title": row.get("title"),
                "origin_region": codes.normalize_code(row.get("origin_region")),
                "origin_region_name": codes.region_name(row.get("origin_region")),
                "destination_region": codes.normalize_code(row.get("destination_region")),
                "destination_region_name": codes.region_name(row.get("destination_region")),
                "destination_country": codes.region_country(row.get("destination_region")),
                "start_date": date_text(row.get("start_date")),
                "end_date": date_text(row.get("end_date")),
                "capacity": _id(row.get("capacity")),
                "base_price": money_text(row.get("base_price")),
                "currency": currency,
                "base_price_usd": _usd(row.get("base_price"), currency),
                "_source_row_hash": python_row_hash(source_columns(row)),
            })
        return out

    def itinerary_stops(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [{
            "stop_id": _id(r.get("stop_id")),
            "trip_id": _id(r.get("trip_id")),
            "stop_seq": _id(r.get("stop_seq")),
            "city": r.get("city"),
            "nights": _id(r.get("nights")),
            "_source_row_hash": python_row_hash(source_columns(r)),
        } for r in latest_per_key(rows, "stop_id")]

    def travelers(self, rows: list[dict[str, Any]], members: list[dict[str, Any]],
                  key_map: list[dict[str, Any]]) -> list[dict[str, Any]]:
        member_by_id = {_id(m.get("member_id")): m for m in members}
        linked: dict[str, dict[str, Any]] = {}
        for entry in key_map:
            if entry["traveler_id"] is not None and entry["match_method"] in {"ORACLE_REF", "EMAIL"}:
                linked[entry["traveler_id"]] = entry

        out = []
        for row in latest_per_key(rows, "traveler_id", order_by=("updated_on",)):
            tid = _id(row.get("traveler_id"))
            link = linked.get(tid)
            member = member_by_id.get(link["member_id"]) if link else None
            first = (row.get("first_name") or "").strip() or None
            last = (row.get("last_name") or "").strip() or None
            out.append({
                "traveler_key": traveler_key(tid),
                "traveler_id": tid,
                "source_system": "oracle",
                "first_name": first,
                "last_name": last,
                "full_name": " ".join(p for p in (first, last) if p) or None,
                "email": normalize_email(row.get("email")),
                "phone": _phone(row.get("phone")),
                "birth_date": date_text(row.get("birth_date")),
                "home_region": codes.normalize_code(row.get("home_region")),
                "home_region_name": codes.region_name(row.get("home_region")),
                "loyalty_member_id": link["member_id"] if link else None,
                "loyalty_match_method": link["match_method"] if link else None,
                "loyalty_tier": codes.normalize_code(member.get("tier")) if member else None,
                "points_balance": _id(member.get("points_balance")) if member else None,
                "created_on": date_text(row.get("created_on")),
                "updated_on": to_utc_text(row.get("updated_on")),
                "is_deleted": codes.is_soft_deleted(row),
                "_source_row_hash": python_row_hash(source_columns(row)),
            })

        # Loyalty members that could not be tied to an Oracle traveler remain visible.
        for entry in key_map:
            if entry["match_method"] in {"ORACLE_REF", "EMAIL"}:
                continue
            member = member_by_id.get(entry["member_id"], {})
            full_name = (member.get("full_name") or "").strip() or None
            parts = full_name.split(" ", 1) if full_name else []
            out.append({
                "traveler_key": member_key(entry["member_id"]),
                "traveler_id": None,
                "source_system": "sqlserver",
                "first_name": parts[0] if parts else None,
                "last_name": parts[1] if len(parts) > 1 else None,
                "full_name": full_name,
                "email": normalize_email(member.get("email")),
                "phone": None,
                "birth_date": None,
                "home_region": None,
                "home_region_name": None,
                "loyalty_member_id": entry["member_id"],
                "loyalty_match_method": entry["match_method"],
                "loyalty_tier": codes.normalize_code(member.get("tier")),
                "points_balance": _id(member.get("points_balance")),
                "created_on": date_text(member.get("enrolled_at")),
                "updated_on": to_utc_text(member.get("enrolled_at"), "America/Chicago"),
                "is_deleted": False,
                "_source_row_hash": python_row_hash(source_columns(member)) if member else None,
            })
        return out

    def bookings(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        out = []
        for row in latest_per_key(rows, "booking_id", order_by=("updated_on",)):
            currency = normalize_currency(row.get("currency"))
            traveler = _id(row.get("lead_traveler_id"))
            out.append({
                "booking_id": _id(row.get("booking_id")),
                "trip_id": _id(row.get("trip_id")),
                "lead_traveler_id": traveler,
                "traveler_key": traveler_key(traveler) if traveler else None,
                "party_size": _id(row.get("party_size")),
                "adults": _id(row.get("adults")),
                "children": _id(row.get("children")),
                "status_code": codes.normalize_code(row.get("status_code")),
                "status": codes.booking_status(row.get("status_code")),
                "booked_on": to_utc_text(row.get("booked_on")),
                "booked_date": date_text(row.get("booked_on")),
                "total_amount": money_text(row.get("total_amount")),
                "currency": currency,
                "total_amount_usd": _usd(row.get("total_amount"), currency),
                "is_deleted": codes.is_soft_deleted(row),
                "updated_on": to_utc_text(row.get("updated_on")),
                "_source_row_hash": python_row_hash(source_columns(row)),
            })
        return out

    def payments(self, rows: list[dict[str, Any]], booking_ids: set[str]) -> list[dict[str, Any]]:
        out = []
        for row in latest_per_key(rows, "payment_id"):
            booking = parse_booking_ref(row.get("booking_ref"))
            booking_id = None if booking is None else str(booking)
            currency = normalize_currency(row.get("currency"))
            out.append({
                "payment_id": _id(row.get("payment_id")),
                "booking_ref": row.get("booking_ref"),
                "booking_id": booking_id,
                "booking_exists": booking_id in booking_ids if booking_id else False,
                "member_id": _id(row.get("member_id")),
                "amount": money_text(row.get("amount")),
                "currency": currency,
                "amount_usd": _usd(row.get("amount"), currency),
                "paid_at_local": to_utc_text(row.get("paid_at")),
                "paid_at_utc": to_utc_text(row.get("paid_at"), "America/Chicago"),
                "method": codes.payment_method(row.get("method")),
                "status": codes.normalize_code(row.get("status")),
                "_source_row_hash": python_row_hash(source_columns(row)),
            })
        return out

    def refunds(self, rows: list[dict[str, Any]], payment_ids: set[str]) -> list[dict[str, Any]]:
        out = []
        for row in latest_per_key(rows, "refund_id"):
            currency = normalize_currency(row.get("currency"))
            payment_id = _id(row.get("payment_id"))
            out.append({
                "refund_id": _id(row.get("refund_id")),
                "payment_id": payment_id,
                "payment_exists": payment_id in payment_ids,
                "amount": money_text(row.get("amount")),
                "currency": currency,
                "amount_usd": _usd(row.get("amount"), currency),
                "refunded_at_local": to_utc_text(row.get("refunded_at")),
                "refunded_at_utc": to_utc_text(row.get("refunded_at"), "America/Chicago"),
                "reason": codes.normalize_code(row.get("reason")),
                "_source_row_hash": python_row_hash(source_columns(row)),
            })
        return out

    def feedback(self, surveys: list[dict[str, Any]], intents: list[dict[str, Any]]) -> list[dict[str, Any]]:
        intent_by_survey = {_id(i.get("survey_id")): i for i in intents}
        out = []
        for row in latest_per_key(surveys, "survey_id"):
            response = PostgresAdapter.parse_response(row.get("response"))
            if "rating" in response:
                version, rating, comment = "v1", response.get("rating"), response.get("comment")
            elif "overall_score" in response:
                version, rating, comment = "v2", response.get("overall_score"), response.get("comments")
            elif "score" in response:
                version, rating, comment = "v3", response.get("score"), response.get("feedback")
            else:
                version, rating, comment = "unknown", None, None
            recommend = response.get("would_recommend")
            booking = parse_booking_ref(row.get("booking_ref"))
            sid = _id(row.get("survey_id"))
            intent = intent_by_survey.get(sid)
            out.append({
                "survey_id": sid,
                "booking_ref": row.get("booking_ref"),
                "booking_id": None if booking is None else str(booking),
                "email": normalize_email(row.get("email")),
                "submitted_at_utc": to_utc_text(row.get("submitted_at")),
                "form_version": version,
                "rating": None if rating in (None, "") else _id(rating),
                "comment": comment,
                "would_recommend": None if recommend is None else codes.yes_no(recommend),
                "intends_to_return": None if intent is None else codes.yes_no(intent.get("intends_to_return")),
                "next_trip_interest": None if intent is None else intent.get("next_trip_interest"),
                "response_json": json.dumps(response, sort_keys=True, separators=(",", ":")),
                "_source_row_hash": python_row_hash(source_columns(row)),
            })
        return out

    def partner(self, bus: list[dict[str, Any]], hotels: list[dict[str, Any]],
                events: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
        bus_rows = [{
            "hold_id": r.get("hold_id"),
            "partner": r.get("partner"),
            "trip_code": r.get("trip_code"),
            "seats": _id(r.get("seats")),
            "status": codes.normalize_code(r.get("status")),
            "event_ts_utc": to_utc_text(r.get("event_ts")),
        } for r in latest_per_key(bus, "hold_id", order_by=("event_ts", "_ingest_ts"))]
        hotel_rows = []
        for r in latest_per_key(hotels, "confirmation_id", order_by=("event_ts", "_ingest_ts")):
            booking = parse_booking_ref(r.get("booking_ref"))
            hotel_rows.append({
                "confirmation_id": r.get("confirmation_id"),
                "partner": r.get("partner"),
                "booking_ref": r.get("booking_ref"),
                "booking_id": None if booking is None else str(booking),
                "hotel_name": r.get("hotel_name"),
                "nights": _id(r.get("nights")),
                "status": codes.normalize_code(r.get("status")),
                "event_ts_utc": to_utc_text(r.get("event_ts")),
            })
        event_rows = []
        for r in latest_per_key(events, "booking_ref", order_by=("event_ts", "_ingest_ts")):
            booking = parse_booking_ref(r.get("booking_ref"))
            event_rows.append({
                "event_id": r.get("event_id"),
                "booking_ref": r.get("booking_ref"),
                "booking_id": None if booking is None else str(booking),
                "status": codes.normalize_code(r.get("status")),
                "event_ts_utc": to_utc_text(r.get("event_ts")),
            })
        return {
            "partner_bus_hold": bus_rows,
            "partner_hotel_confirmation": hotel_rows,
            "partner_booking_event": event_rows,
        }

    # ------------------------------------------------------------------ orchestration
    def _publish(self, table: str, rows: list[dict[str, Any]], key: str, summary: dict[str, Any],
                 rules_table: str | None = None) -> list[dict[str, Any]]:
        result = validate(rules_table or table, rows)
        self.store.write("silver", table, result.valid)
        quarantined = write_quarantine(self.store, table, result.rejected, key, self.run_id)
        summary[table] = {
            "valid": len(result.valid),
            "quarantined": quarantined,
            "failures_by_rule": result.failures_by_rule(),
        }
        return result.valid

    def run(self) -> dict[str, Any]:
        summary: dict[str, Any] = {}
        bronze = {name: self.bronze(name) for name in BRONZE}

        key_map = build_key_map(bronze["travelers"], bronze["loyalty_members"])
        self.store.write("silver", "traveler_key_map", key_map)

        self._publish("trip", self.trips(bronze["trips"]), "trip_id", summary)
        self._publish("itinerary_stop", self.itinerary_stops(bronze["itinerary_stops"]), "stop_id", summary)

        travelers = self.travelers(bronze["travelers"], bronze["loyalty_members"], key_map)
        oracle_travelers = [t for t in travelers if t["source_system"] == "oracle"]
        loyalty_only = [t for t in travelers if t["source_system"] != "oracle"]
        traveler_result = validate("traveler", oracle_travelers)
        valid_travelers = traveler_result.valid
        traveler_quarantined = write_quarantine(
            self.store, "traveler", traveler_result.rejected, "traveler_id", self.run_id)
        self.store.write("silver", "loyalty_only_traveler", loyalty_only)

        history = apply_scd2(
            self.store.read("silver", "traveler"),
            valid_travelers,
            key="traveler_key",
            tracked=TRAVELER_TRACKED,
            effective_at=self.effective_at,
            delete_missing=True,
        )
        self.store.write("silver", "traveler", history)
        summary["traveler"] = {
            "valid": len(valid_travelers),
            "quarantined": traveler_quarantined,
            "failures_by_rule": traveler_result.failures_by_rule(),
            "history_rows": len(history),
            "current_rows": sum(1 for r in history if r.get("is_current") in (True, "true")),
            "loyalty_only": len(loyalty_only),
        }

        bookings = self._publish("booking", self.bookings(bronze["bookings"]), "booking_id", summary)
        booking_ids = {_id(b.get("booking_id")) for b in bronze["bookings"]}

        payments_all = self.payments(bronze["payments"], booking_ids)
        self._publish("payment", payments_all, "payment_id", summary)
        payment_ids = {_id(p.get("payment_id")) for p in bronze["payments"]}
        self._publish("refund", self.refunds(bronze["refunds"], payment_ids), "refund_id", summary)

        self._publish("feedback", self.feedback(bronze["guest_surveys"], bronze["return_intent"]),
                      "survey_id", summary)

        members = [{
            "member_id": _id(m.get("member_id")),
            "oracle_traveler_ref": m.get("oracle_traveler_ref"),
            "email": normalize_email(m.get("email")),
            "full_name": m.get("full_name"),
            "tier": codes.normalize_code(m.get("tier")),
            "points_balance": _id(m.get("points_balance")),
            "enrolled_at_utc": to_utc_text(m.get("enrolled_at"), "America/Chicago"),
            "home_tz": m.get("home_tz"),
        } for m in latest_per_key(bronze["loyalty_members"], "member_id")]
        self._publish("loyalty_member", members, "member_id", summary)

        for table, rows in self.partner(bronze["bus_holds"], bronze["hotel_confirmations"],
                                        bronze["booking_events"]).items():
            self.store.write("silver", table, rows)
            summary[table] = {"valid": len(rows), "quarantined": 0}

        summary["booking_rows_published"] = len(bookings)
        record(self.settings, "silver", "COMPLETED", self.run_id, store=self.store, tables=summary)
        LOG.info("silver.completed", tables=len(summary))
        return summary


def _phone(value: Any) -> str | None:
    if value is None:
        return None
    digits = "".join(ch for ch in str(value) if ch.isdigit())
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    if len(digits) == 10:
        return f"+1{digits}"
    return str(value).strip() or None


def build_silver(settings: Settings | None = None, store: Any = None, run_id: str | None = None) -> dict[str, Any]:
    return Harmonizer(settings, store, run_id).run()
