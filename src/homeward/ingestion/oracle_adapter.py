"""Oracle reservations core -> bronze (travelers, trips, itinerary stops, bookings)."""

from __future__ import annotations

from homeward.ingestion.base_adapter import ExtractorLandingAdapter


class OracleAdapter(ExtractorLandingAdapter):
    source = "oracle"

    #: Tables whose soft-deleted rows (is_deleted = 'Y') stay in bronze for audit
    #: and are excluded from silver and from reconciliation.
    soft_delete_tables = ("travelers", "bookings")
