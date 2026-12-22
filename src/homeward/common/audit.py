"""Run audit log persisted to homeward.ops.run_log."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from homeward.common.logging import get_logger, get_run_id
from homeward.common.store import get_store
from homeward.config.settings import Settings

LOG = get_logger("homeward.audit")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def record(settings: Settings, stage: str, status: str, run_id: str | None = None,
           store: Any = None, **details: Any) -> dict[str, Any]:
    """Append one event to ops.run_log and emit it as a structured log line."""
    entry = {
        "run_id": run_id or get_run_id(),
        "stage": stage,
        "status": status,
        "env": settings.env,
        "logged_at": now_iso(),
        "details": json_safe(details),
    }
    (store or get_store(settings)).append("ops", "run_log", [entry])
    LOG.info("audit." + stage, status=status, **details)
    return entry


def json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(v) for v in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)
