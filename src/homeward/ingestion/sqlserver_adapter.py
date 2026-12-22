"""SQL Server loyalty and payments -> bronze (loyalty members, payments, refunds)."""

from __future__ import annotations

from homeward.ingestion.base_adapter import ExtractorLandingAdapter


class SqlServerAdapter(ExtractorLandingAdapter):
    source = "sqlserver"

    #: Timestamps in this system are stored in the database server's local time.
    server_timezone = "America/Chicago"
