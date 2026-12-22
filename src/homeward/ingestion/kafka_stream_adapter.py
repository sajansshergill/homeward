"""Partner booking changes from Kafka (or Azure Event Hubs' Kafka endpoint) -> bronze.

Events can arrive late, out of order or more than once. Bronze keeps every delivery
exactly as received; silver keeps the latest event per booking.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

from homeward.common.logging import get_run_id
from homeward.harmonization.dedup import latest_per_key
from homeward.ingestion.base_adapter import SourceAdapter, read_jsonl


def parse_event(value: str | bytes | dict[str, Any]) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if isinstance(value, bytes):
        value = value.decode("utf-8")
    parsed = json.loads(value)
    if not isinstance(parsed, dict):
        raise ValueError("Partner booking event must be a JSON object")
    return parsed


def event_key(event: dict[str, Any]) -> str:
    """Stable identity of a booking change: the event id, or booking plus event time."""
    if event.get("event_id") not in (None, ""):
        return str(event["event_id"])
    return f"{event.get('booking_ref', '')}|{event.get('event_ts', '')}|{event.get('status', '')}"


class KafkaStreamAdapter(SourceAdapter):
    source = "partner"
    table = "booking_events"

    def read_messages(self, messages: Iterable[str | bytes | dict[str, Any]], file_name: str = "kafka") -> Iterator[dict[str, Any]]:
        run_id = get_run_id()
        for message in messages:
            event = parse_event(message)
            event.setdefault("event_id", event_key(event))
            yield self.with_metadata(event, self.source, run_id, file_name)

    def read(self, table: str = table) -> Iterator[dict[str, Any]]:
        """Read events captured to files under landing/partner/booking_events (local runs and replays)."""
        directory = self.settings.landing_dir / self.tables[table]["landing"]
        if not directory.is_dir():
            return
        for path in sorted(Path(directory).glob("*.json*")):
            relative = str(path.relative_to(self.settings.landing_dir))
            yield from self.read_messages(read_jsonl(path), relative)

    def ingest(self, table: str | None = None) -> dict[str, int]:
        from homeward.common.store import get_store

        store = self.store or get_store(self.settings)
        name = table or self.table
        bronze = self.bronze_name(name)
        loaded_files = {r.get("_file_name") for r in store.read("bronze", bronze)}
        rows = [r for r in self.read(name) if r.get("_file_name") not in loaded_files]
        store.append("bronze", bronze, rows)
        return {bronze: len(rows)}

    @staticmethod
    def current_state(events: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
        """Latest event per booking reference, regardless of arrival order."""
        return latest_per_key(events, key="booking_ref", order_by=("event_ts", "_ingest_ts"))

    def stream(self, spark: Any, checkpoint: str | None = None, starting_offsets: str = "earliest"):
        """Structured Streaming query from the Kafka topic into the bronze Delta table."""
        from pyspark.sql import functions as F

        spec = self.tables[self.table]
        topic = spec.get("topic", self.settings.kafka_topic)
        checkpoint = checkpoint or f"{self.settings.volume_root}/_checkpoints/{spec['bronze_table']}"
        raw = (
            spark.readStream.format("kafka")
            .option("kafka.bootstrap.servers", self.settings.kafka_bootstrap_servers)
            .option("subscribe", topic)
            .option("startingOffsets", starting_offsets)
            .option("failOnDataLoss", "false")
            .load()
        )
        frame = raw.select(
            F.col("key").cast("string").alias("kafka_key"),
            F.col("value").cast("string").alias("payload"),
            F.col("topic").alias("kafka_topic"),
            F.col("partition").cast("string").alias("kafka_partition"),
            F.col("offset").cast("string").alias("kafka_offset"),
            F.date_format(F.col("timestamp"), "yyyy-MM-dd'T'HH:mm:ss'Z'").alias("kafka_timestamp"),
            F.get_json_object(F.col("value").cast("string"), "$.event_id").alias("event_id"),
            F.get_json_object(F.col("value").cast("string"), "$.booking_ref").alias("booking_ref"),
            F.get_json_object(F.col("value").cast("string"), "$.status").alias("status"),
            F.get_json_object(F.col("value").cast("string"), "$.event_ts").alias("event_ts"),
            F.date_format(F.current_timestamp(), "yyyy-MM-dd'T'HH:mm:ss'Z'").alias("_ingest_ts"),
            F.lit(self.source).alias("_source_system"),
            F.lit(get_run_id()).alias("_run_id"),
            F.concat(F.lit("kafka:"), F.col("topic"), F.lit("/"), F.col("partition"), F.lit("/"), F.col("offset"))
            .alias("_file_name"),
        )
        return (
            frame.writeStream.format("delta")
            .option("checkpointLocation", checkpoint)
            .option("mergeSchema", "true")
            .outputMode("append")
            .toTable(self.settings.table("bronze", spec["bronze_table"]))
        )
