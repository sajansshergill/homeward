"""Abstract source adapter and landing-zone readers shared by every ingestion path."""

from __future__ import annotations

import csv
import gzip
import hashlib
import json
from abc import ABC, abstractmethod
from collections.abc import Iterable, Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from homeward.common.logging import get_logger, get_run_id
from homeward.config.settings import Settings, project_root

LOG = get_logger("homeward.ingestion")

METADATA_COLUMNS = ("_ingest_ts", "_source_system", "_run_id", "_file_name")


def load_source_registry() -> dict[str, Any]:
    path = Path(__file__).resolve().parents[1] / "config" / "sources.yaml"
    if not path.exists():
        path = project_root() / "src" / "homeward" / "config" / "sources.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 16), b""):
            digest.update(block)
    return digest.hexdigest()


def read_jsonl(path: Path) -> Iterator[dict[str, Any]]:
    opener = gzip.open if path.name.endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                yield json.loads(line)


def read_csv(path: Path) -> Iterator[dict[str, Any]]:
    with path.open(newline="", encoding="utf-8") as fh:
        yield from csv.DictReader(fh)


class ManifestMismatch(RuntimeError):
    """A landed file does not match the checksum or row count in its manifest."""


class SourceAdapter(ABC):
    """Loads one source into bronze: raw, append-only and source-faithful."""

    source: str = ""

    def __init__(self, settings: Settings, store: Any = None):
        self.settings = settings
        self.store = store
        registry = load_source_registry()["sources"]
        self.spec = registry.get(self.source, {"tables": {}})

    @property
    def tables(self) -> dict[str, dict[str, Any]]:
        return self.spec["tables"]

    def bronze_name(self, table: str) -> str:
        return self.tables[table]["bronze_table"]

    @abstractmethod
    def read(self, table: str) -> Iterable[dict[str, Any]]:
        """Yield bronze rows, including ingestion metadata."""

    def ingest(self, table: str | None = None) -> dict[str, int]:
        """Append new rows to bronze. Rows from files already loaded are skipped."""
        from homeward.common.store import get_store

        store = self.store or get_store(self.settings)
        names = [table] if table else list(self.tables)
        counts: dict[str, int] = {}
        for name in names:
            bronze = self.bronze_name(name)
            loaded = {(r.get("_file_name"), r.get("_run_id")) for r in store.read("bronze", bronze)}
            rows = [r for r in self.read(name) if (r.get("_file_name"), r.get("_run_id")) not in loaded]
            store.append("bronze", bronze, rows)
            counts[bronze] = len(rows)
            LOG.info("ingestion.loaded", source=self.source, table=name, bronze_table=bronze, rows=len(rows))
        return counts

    @staticmethod
    def with_metadata(row: dict[str, Any], source_system: str, run_id: str, file_name: str,
                      ingest_ts: str | None = None) -> dict[str, Any]:
        out = {str(k).lower(): (None if v is None else v if isinstance(v, str) else _text(v))
               for k, v in row.items() if not str(k).startswith("_")}
        out["_ingest_ts"] = ingest_ts or datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
        out["_source_system"] = source_system
        out["_run_id"] = run_id
        out["_file_name"] = file_name
        return out


def _text(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (dict, list)):
        return json.dumps(value, separators=(",", ":"), ensure_ascii=False)
    return str(value)


class ExtractorLandingAdapter(SourceAdapter):
    """Reads the gzipped JSON Lines files and manifests written by the Java extractor."""

    verify_manifests = True

    def manifests(self, table: str) -> list[tuple[Path, dict[str, Any]]]:
        directory = self.settings.landing_dir / "manifests" / self.source / table
        found = []
        if directory.is_dir():
            for path in sorted(directory.glob("*.json")):
                found.append((path, json.loads(path.read_text(encoding="utf-8"))))
        found.sort(key=lambda item: (item[1].get("completed_at") or "", item[0].name))
        return found

    def latest_completed_run(self, table: str) -> str | None:
        completed = [m for _, m in self.manifests(table) if m.get("status") == "COMPLETED"]
        if completed:
            return completed[-1]["run_id"]
        data_root = self.settings.landing_dir / self.tables[table]["landing"]
        runs = sorted(p for p in data_root.glob("run_id=*") if p.is_dir()) if data_root.is_dir() else []
        return runs[-1].name.split("=", 1)[1] if runs else None

    def verify(self, table: str, run_id: str) -> dict[str, Any] | None:
        manifest = next((m for _, m in self.manifests(table) if m.get("run_id") == run_id), None)
        if manifest is None:
            return None
        if manifest.get("status") != "COMPLETED":
            raise ManifestMismatch(f"{self.source}.{table} run {run_id} has status {manifest.get('status')}")
        data_dir = self.settings.landing_dir / self.tables[table]["landing"] / f"run_id={run_id}"
        total = 0
        for entry in manifest.get("files", []):
            path = data_dir / entry["file"]
            if not path.exists():
                raise ManifestMismatch(f"Missing landed file {path}")
            actual = sha256_file(path)
            if actual != entry.get("sha256"):
                raise ManifestMismatch(f"Checksum mismatch for {path}: manifest {entry.get('sha256')}, file {actual}")
            lines = sum(1 for _ in read_jsonl(path))
            if lines != int(entry.get("row_count", lines)):
                raise ManifestMismatch(f"Row count mismatch for {path}: manifest {entry.get('row_count')}, file {lines}")
            total += lines
        if total != int(manifest.get("row_count", total)):
            raise ManifestMismatch(f"Manifest row count {manifest.get('row_count')} differs from files ({total})")
        source_count = manifest.get("source_row_count")
        if source_count is not None and int(source_count) != total:
            raise ManifestMismatch(
                f"{self.source}.{table}: extracted {total} rows but the source reported {source_count}")
        return manifest

    def runs(self, table: str) -> list[str]:
        data_root = self.settings.landing_dir / self.tables[table]["landing"]
        if not data_root.is_dir():
            return []
        return sorted(p.name.split("=", 1)[1] for p in data_root.glob("run_id=*") if p.is_dir())

    def read(self, table: str) -> Iterator[dict[str, Any]]:
        landing = self.settings.landing_dir / self.tables[table]["landing"]
        completed = {m["run_id"]: m for _, m in self.manifests(table)}
        for run_id in self.runs(table):
            manifest = completed.get(run_id)
            if manifest is not None and manifest.get("status") != "COMPLETED":
                LOG.warn("ingestion.skip_incomplete_run", source=self.source, table=table, extraction_run=run_id)
                continue
            if self.verify_manifests and manifest is not None:
                self.verify(table, run_id)
            run_dir = landing / f"run_id={run_id}"
            ingest_ts = (manifest or {}).get("completed_at")
            for path in sorted(run_dir.glob("part-*.jsonl.gz")):
                relative = str(path.relative_to(self.settings.landing_dir))
                for row in read_jsonl(path):
                    yield self.with_metadata(row, self.source, run_id, relative, ingest_ts)

    def fingerprints(self, table: str, run_id: str | None = None) -> list[dict[str, Any]]:
        run_id = run_id or self.latest_completed_run(table)
        if run_id is None:
            return []
        directory = self.settings.landing_dir / "fingerprints" / self.source / table / f"run_id={run_id}"
        rows: list[dict[str, Any]] = []
        if directory.is_dir():
            for path in sorted(directory.glob("fp-*.jsonl.gz")):
                rows.extend(read_jsonl(path))
        return rows

    def control_totals(self, table: str, run_id: str | None = None) -> list[dict[str, Any]]:
        run_id = run_id or self.latest_completed_run(table)
        manifest = next((m for _, m in self.manifests(table) if m.get("run_id") == run_id), None)
        return list((manifest or {}).get("control_totals") or [])


def latest_snapshot(rows: Iterable[dict[str, Any]], key: str, run_order: list[str] | None = None) -> list[dict[str, Any]]:
    """Keep one row per key from the most recent extraction run present in bronze."""
    rows = list(rows)
    if not rows:
        return []
    if run_order:
        rank = {run: i for i, run in enumerate(run_order)}
        latest = max((r.get("_run_id") for r in rows), key=lambda run: rank.get(run, -1))
    else:
        latest = max(rows, key=lambda r: (r.get("_ingest_ts") or "", r.get("_run_id") or ""))["_run_id"]
    snapshot: dict[str, dict[str, Any]] = {}
    for row in rows:
        if row.get("_run_id") == latest:
            snapshot[str(row.get(key))] = row
    return list(snapshot.values())


def pipeline_run_id() -> str:
    return get_run_id()
