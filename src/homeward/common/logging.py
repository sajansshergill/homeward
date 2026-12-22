"""Structured JSON logging with a run_id shared by the Java extractor and Python jobs."""

from __future__ import annotations

import json
import logging
import os
import sys
import uuid
from contextvars import ContextVar
from datetime import datetime, timezone
from typing import Any

_RUN_ID: ContextVar[str | None] = ContextVar("homeward_run_id", default=None)


def new_run_id(prefix: str = "run") -> str:
    return f"{prefix}-{datetime.now(timezone.utc):%Y%m%d%H%M%S}-{uuid.uuid4().hex[:8]}"


def set_run_id(run_id: str) -> str:
    _RUN_ID.set(run_id)
    return run_id


def get_run_id() -> str:
    current = _RUN_ID.get()
    if current:
        return current
    return os.environ.get("HOMEWARD_RUN_ID") or set_run_id(new_run_id())


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, timezone.utc).isoformat().replace("+00:00", "Z"),
            "level": record.levelname,
            "event": record.getMessage(),
            "run_id": get_run_id(),
            "logger": record.name,
        }
        fields = getattr(record, "fields", None)
        if isinstance(fields, dict):
            payload.update(fields)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


class StructuredLogger:
    """Writes one JSON object per event, like the extractor's StructuredLogger."""

    def __init__(self, name: str):
        self._logger = logging.getLogger(name)
        if not any(isinstance(h.formatter, JsonFormatter) for h in self._logger.handlers):
            handler = logging.StreamHandler(sys.stdout)
            handler.setFormatter(JsonFormatter())
            self._logger.addHandler(handler)
            self._logger.propagate = False
        self._logger.setLevel(os.environ.get("HOMEWARD_LOG_LEVEL", "INFO"))

    def info(self, event: str, **fields: Any) -> None:
        self._logger.info(event, extra={"fields": fields})

    def warn(self, event: str, **fields: Any) -> None:
        self._logger.warning(event, extra={"fields": fields})

    def error(self, event: str, exc: BaseException | None = None, **fields: Any) -> None:
        self._logger.error(event, extra={"fields": fields}, exc_info=exc)


def get_logger(name: str) -> StructuredLogger:
    return StructuredLogger(name)
