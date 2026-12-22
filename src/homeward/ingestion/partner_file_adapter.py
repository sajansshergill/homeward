"""Partner file drops (bus seat holds as CSV, hotel confirmations as JSON Lines) -> bronze.

On Databricks the files are picked up by Auto Loader from the landing volume.
Locally the same files are read directly. Both paths add the same metadata.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

from homeward.common.logging import get_run_id
from homeward.ingestion.base_adapter import SourceAdapter, read_csv, read_jsonl


class PartnerFileAdapter(SourceAdapter):
    source = "partner"

    file_tables = ("bus_holds", "hotel_confirmations")

    def files(self, table: str) -> list[Path]:
        directory = self.settings.landing_dir / self.tables[table]["landing"]
        if not directory.is_dir():
            return []
        fmt = self.tables[table].get("format", "json")
        pattern = "*.csv" if fmt == "csv" else "*.json*"
        return sorted(p for p in directory.glob(pattern) if p.is_file())

    def read(self, table: str) -> Iterator[dict[str, Any]]:
        fmt = self.tables[table].get("format", "json")
        run_id = get_run_id()
        for path in self.files(table):
            reader = read_csv if fmt == "csv" else read_jsonl
            relative = str(path.relative_to(self.settings.landing_dir))
            for row in reader(path):
                yield self.with_metadata(row, self.source, run_id, relative)

    def ingest(self, table: str | None = None) -> dict[str, int]:
        from homeward.common.store import get_store

        store = self.store or get_store(self.settings)
        names = [table] if table else list(self.file_tables)
        counts = {}
        for name in names:
            bronze = self.bronze_name(name)
            loaded_files = {r.get("_file_name") for r in store.read("bronze", bronze)}
            rows = [r for r in self.read(name) if r.get("_file_name") not in loaded_files]
            store.append("bronze", bronze, rows)
            counts[bronze] = len(rows)
        return counts

    def autoload(self, spark: Any, table: str, checkpoint: str | None = None):
        """Start an Auto Loader stream from the landing volume into the bronze Delta table."""
        spec = self.tables[table]
        fmt = "csv" if spec.get("format") == "csv" else "json"
        source_path = f"{self.settings.volume_root}/{spec['landing']}"
        checkpoint = checkpoint or f"{self.settings.volume_root}/_checkpoints/{spec['bronze_table']}"
        reader = (
            spark.readStream.format("cloudFiles")
            .option("cloudFiles.format", fmt)
            .option("cloudFiles.inferColumnTypes", "false")
            .option("cloudFiles.schemaLocation", checkpoint + "/schema")
        )
        if fmt == "csv":
            reader = reader.option("header", "true")
        from pyspark.sql import functions as F

        frame = (
            reader.load(source_path)
            .withColumn("_ingest_ts", F.date_format(F.current_timestamp(), "yyyy-MM-dd'T'HH:mm:ss'Z'"))
            .withColumn("_source_system", F.lit(self.source))
            .withColumn("_run_id", F.lit(get_run_id()))
            .withColumn("_file_name", F.col("_metadata.file_path"))
        )
        return (
            frame.writeStream.format("delta")
            .option("checkpointLocation", checkpoint)
            .option("mergeSchema", "true")
            .outputMode("append")
            .trigger(availableNow=True)
            .toTable(self.settings.table("bronze", spec["bronze_table"]))
        )
