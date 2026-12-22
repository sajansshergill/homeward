"""Load every source into bronze."""

from __future__ import annotations

from typing import Any

from homeward.common.audit import record
from homeward.common.logging import get_run_id
from homeward.common.store import get_store
from homeward.config.settings import Settings, load_settings
from homeward.ingestion.kafka_stream_adapter import KafkaStreamAdapter
from homeward.ingestion.oracle_adapter import OracleAdapter
from homeward.ingestion.partner_file_adapter import PartnerFileAdapter
from homeward.ingestion.postgres_adapter import PostgresAdapter
from homeward.ingestion.sqlserver_adapter import SqlServerAdapter
from homeward.reconciliation.signoff import mark_extracted


def ingest_bronze(settings: Settings | None = None, store: Any = None, run_id: str | None = None) -> dict[str, int]:
    settings = settings or load_settings()
    store = store or get_store(settings)
    run_id = run_id or get_run_id()
    counts: dict[str, int] = {}
    for adapter_cls in (OracleAdapter, SqlServerAdapter, PostgresAdapter, PartnerFileAdapter, KafkaStreamAdapter):
        counts.update(adapter_cls(settings, store).ingest())
    mark_extracted(store, run_id=run_id)
    record(settings, "bronze", "COMPLETED", run_id, store=store, tables=counts)
    return counts
