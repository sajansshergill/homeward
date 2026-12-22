"""Deterministic row hashing shared with the Java extractor.

The extractor hashes each canonical row into the fingerprint files. This module
computes exactly the same value: SHA-256 over ``col=value|col=value|...`` with
columns sorted by name and nulls written as U+2205.

Golden vectors in tests/unit/test_hashing.py match
extractor/src/test/java/com/homeward/extractor/RowHasher.java.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping
from datetime import date, datetime
from decimal import Decimal
from typing import Any

NULL_TOKEN = "\u2205"


def canonical_value(value: Any) -> str | None:
    """Render a Python value the way the extractor's ValueCanonicalizer renders it."""
    if value is None:
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, Decimal):
        if value == 0:
            return "0"
        text = format(value.normalize(), "f")
        return text
    if isinstance(value, float):
        return canonical_value(Decimal(str(value)))
    if isinstance(value, int):
        return str(value)
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%dT%H:%M:%S")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, (bytes, bytearray)):
        import base64

        return base64.b64encode(bytes(value)).decode("ascii")
    if isinstance(value, (dict, list)):
        return json.dumps(value, separators=(",", ":"), sort_keys=True)
    return str(value)


def canonicalize(row: Mapping[str, Any]) -> dict[str, str | None]:
    """Lower-case column names, sort them, and render values as canonical text."""
    return {str(column).lower(): canonical_value(row[column]) for column in sorted(row, key=lambda c: str(c).lower())}


def row_hash_input(canonical_row: Mapping[str, str | None]) -> str:
    parts = []
    for column in sorted(canonical_row):
        value = canonical_row[column]
        parts.append(f"{column}={NULL_TOKEN if value is None else value}")
    return "|".join(parts)


def python_row_hash(row: Mapping[str, Any], columns: Iterable[str] | None = None) -> str:
    """SHA-256 of a row. Values may be raw Python values or canonical strings."""
    if columns is not None:
        wanted = {c.lower() for c in columns}
        lowered = {str(k).lower(): v for k, v in row.items()}
        row = {c: lowered.get(c) for c in wanted}
    canonical = canonicalize(row)
    return hashlib.sha256(row_hash_input(canonical).encode("utf-8")).hexdigest()


def sha256_hex(data: bytes | str) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def spark_row_hash(df, columns: Iterable[str] | None = None, output: str = "row_hash"):
    """Add a row hash column to a Spark DataFrame using the same algorithm."""
    from pyspark.sql import functions as F

    cols = sorted(c.lower() for c in (columns if columns is not None else df.columns))
    available = {c.lower(): c for c in df.columns}
    pieces = []
    for i, column in enumerate(cols):
        if i:
            pieces.append(F.lit("|"))
        value = F.col(f"`{available[column]}`").cast("string") if column in available else F.lit(None).cast("string")
        pieces.append(F.concat(F.lit(f"{column}="), F.coalesce(value, F.lit(NULL_TOKEN))))
    return df.withColumn(output, F.sha2(F.concat(*pieces), 256))
