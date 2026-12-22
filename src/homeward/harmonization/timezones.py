"""Timezone normalization to UTC.

SQL Server stored timestamps in the database server's local time
(America/Chicago). PostgreSQL timestamps carry an offset. Oracle dates have no
zone and are treated as UTC.
"""

from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

SQLSERVER_ZONE = "America/Chicago"
OUTPUT_FORMAT = "%Y-%m-%dT%H:%M:%S"

_FORMATS = (
    "%Y-%m-%dT%H:%M:%S.%f",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M:%S.%f",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%d",
)


def parse_timestamp(value: object) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value
    text = str(value).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        pass
    # SQL Server DATETIME2 can carry 7 fractional digits; Python accepts 6.
    if "." in text:
        head, _, tail = text.partition(".")
        digits = "".join(ch for ch in tail if ch.isdigit())[:6]
        suffix = tail[len("".join(ch for ch in tail if ch.isdigit())):]
        text = f"{head}.{digits}{suffix}" if digits else head + suffix
        try:
            return datetime.fromisoformat(text)
        except ValueError:
            pass
    for fmt in _FORMATS:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    raise ValueError(f"Unrecognized timestamp: {value!r}")


def to_utc(value: object, source_zone: str = "UTC") -> datetime | None:
    """Convert a timestamp to an aware UTC datetime.

    Naive values are interpreted in ``source_zone``. Values that carry an offset
    are converted from that offset.
    """
    parsed = parse_timestamp(value)
    if parsed is None:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=ZoneInfo(source_zone))
    return parsed.astimezone(timezone.utc)


def to_utc_text(value: object, source_zone: str = "UTC") -> str | None:
    converted = to_utc(value, source_zone)
    return converted.strftime(OUTPUT_FORMAT) if converted else None


def date_text(value: object) -> str | None:
    parsed = parse_timestamp(value)
    return parsed.date().isoformat() if parsed else None
