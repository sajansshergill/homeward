"""Table storage for the local lakehouse and for Unity Catalog.

Locally, every table is a JSON Lines file under the warehouse directory, which
keeps the pipeline runnable without a cluster. On Databricks, tables are Delta
tables in Unity Catalog and writes use MERGE so reruns are idempotent.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

from homeward.config.settings import Settings, load_settings


def _default(value: Any) -> Any:
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


class LocalStore:
    def __init__(self, settings: Settings):
        self.settings = settings

    def file(self, schema: str, name: str) -> Path:
        return self.settings.path(schema, name) / "data.jsonl"

    def exists(self, schema: str, name: str) -> bool:
        return self.file(schema, name).exists()

    def read(self, schema: str, name: str) -> list[dict[str, Any]]:
        path = self.file(schema, name)
        if not path.exists():
            return []
        rows = []
        with path.open(encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))
        return rows

    def write(self, schema: str, name: str, rows: Iterable[dict[str, Any]]) -> int:
        path = self.file(schema, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".jsonl.tmp")
        count = 0
        with tmp.open("w", encoding="utf-8") as fh:
            for row in rows:
                fh.write(json.dumps(row, default=_default, sort_keys=True))
                fh.write("\n")
                count += 1
        os.replace(tmp, path)
        return count

    def append(self, schema: str, name: str, rows: Iterable[dict[str, Any]]) -> int:
        path = self.file(schema, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        count = 0
        with path.open("a", encoding="utf-8") as fh:
            for row in rows:
                fh.write(json.dumps(row, default=_default, sort_keys=True))
                fh.write("\n")
                count += 1
        return count

    def merge(self, schema: str, name: str, rows: Iterable[dict[str, Any]], keys: Sequence[str]) -> int:
        """Upsert rows by business key. Existing rows with the same key are replaced."""
        incoming = list(rows)
        current = {tuple(str(r.get(k)) for k in keys): r for r in self.read(schema, name)}
        for row in incoming:
            current[tuple(str(row.get(k)) for k in keys)] = row
        ordered = sorted(current.values(), key=lambda r: tuple(str(r.get(k)) for k in keys))
        self.write(schema, name, ordered)
        return len(incoming)

    def replace_where(self, schema: str, name: str, rows: Iterable[dict[str, Any]],
                      column: str, value: Any) -> int:
        """Replace the rows whose ``column`` equals ``value`` and keep the others."""
        kept = [r for r in self.read(schema, name) if str(r.get(column)) != str(value)]
        incoming = list(rows)
        self.write(schema, name, kept + incoming)
        return len(incoming)


class DeltaStore:
    """Unity Catalog Delta tables, used when running on Databricks."""

    def __init__(self, settings: Settings, spark: Any):
        self.settings = settings
        self.spark = spark

    def _name(self, schema: str, name: str) -> str:
        return self.settings.table(schema, name)

    def exists(self, schema: str, name: str) -> bool:
        return self.spark.catalog.tableExists(self._name(schema, name))

    def read(self, schema: str, name: str) -> list[dict[str, Any]]:
        if not self.exists(schema, name):
            return []
        return [row.asDict(recursive=True) for row in self.spark.table(self._name(schema, name)).collect()]

    def _frame(self, rows: list[dict[str, Any]]):
        columns = sorted({key for row in rows for key in row})
        normalized = []
        for row in rows:
            normalized.append({c: None if row.get(c) is None else (
                row[c] if isinstance(row[c], (str, int, float, bool)) else json.dumps(row[c], default=_default)
                if isinstance(row[c], (dict, list)) else _default(row[c])) for c in columns})
        if not normalized:
            return None
        # Infer types from JSON so integers and decimals stay numeric where possible.
        return self.spark.read.json(self.spark.sparkContext.parallelize(
            [json.dumps(r, default=_default) for r in normalized]))

    def write(self, schema: str, name: str, rows: Iterable[dict[str, Any]]) -> int:
        rows = list(rows)
        frame = self._frame(rows)
        target = self._name(schema, name)
        if frame is None:
            if self.exists(schema, name):
                self.spark.sql(f"DELETE FROM {target}")
            return 0
        frame.write.format("delta").mode("overwrite").option("overwriteSchema", "true").saveAsTable(target)
        return len(rows)

    def append(self, schema: str, name: str, rows: Iterable[dict[str, Any]]) -> int:
        rows = list(rows)
        frame = self._frame(rows)
        if frame is None:
            return 0
        frame.write.format("delta").mode("append").option("mergeSchema", "true").saveAsTable(self._name(schema, name))
        return len(rows)

    def merge(self, schema: str, name: str, rows: Iterable[dict[str, Any]], keys: Sequence[str]) -> int:
        rows = list(rows)
        target = self._name(schema, name)
        if not self.exists(schema, name):
            return self.write(schema, name, rows)
        frame = self._frame(rows)
        if frame is None:
            return 0
        frame.createOrReplaceTempView("_homeward_merge_source")
        condition = " AND ".join(f"t.`{k}` <=> s.`{k}`" for k in keys)
        self.spark.sql(
            f"MERGE INTO {target} t USING _homeward_merge_source s ON {condition} "
            "WHEN MATCHED THEN UPDATE SET * WHEN NOT MATCHED THEN INSERT *"
        )
        return len(rows)

    def replace_where(self, schema: str, name: str, rows: Iterable[dict[str, Any]],
                      column: str, value: Any) -> int:
        if self.exists(schema, name):
            escaped = str(value).replace("'", "''")
            self.spark.sql(f"DELETE FROM {self._name(schema, name)} WHERE `{column}` = '{escaped}'")
        return self.append(schema, name, rows)


def get_store(settings: Settings | None = None, spark: Any = None):
    settings = settings or load_settings()
    if settings.use_unity_catalog:
        if spark is None:
            from homeward.common.spark import get_spark

            spark = get_spark()
        return DeltaStore(settings, spark)
    return LocalStore(settings)
