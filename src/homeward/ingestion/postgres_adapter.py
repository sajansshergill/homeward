"""PostgreSQL guest feedback -> bronze (guest surveys with JSONB responses, return intent)."""

from __future__ import annotations

import json
from typing import Any

from homeward.ingestion.base_adapter import ExtractorLandingAdapter


class PostgresAdapter(ExtractorLandingAdapter):
    source = "postgres"

    @staticmethod
    def parse_response(value: Any) -> dict[str, Any]:
        """The JSONB response arrives as text; return it as a dictionary."""
        if value is None or value == "":
            return {}
        if isinstance(value, dict):
            return value
        try:
            parsed = json.loads(value)
        except (TypeError, ValueError):
            return {}
        return parsed if isinstance(parsed, dict) else {}
