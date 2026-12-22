"""Exponential backoff retries for transient failures.

Mirrors the Java BackoffRetryPolicy: 1s, 2s, 4s ... capped at 30s, five attempts.
"""

from __future__ import annotations

import functools
import time
from collections.abc import Callable
from typing import Any, TypeVar

from homeward.common.logging import get_logger

MAX_ATTEMPTS = 5
INITIAL_INTERVAL = 1.0
MULTIPLIER = 2.0
MAX_INTERVAL = 30.0

T = TypeVar("T")
LOG = get_logger("homeward.retry")


def backoff_delays(max_attempts: int = MAX_ATTEMPTS, initial: float = INITIAL_INTERVAL,
                   multiplier: float = MULTIPLIER, cap: float = MAX_INTERVAL) -> list[float]:
    delays = []
    delay = initial
    for _ in range(max(0, max_attempts - 1)):
        delays.append(min(delay, cap))
        delay *= multiplier
    return delays


def retry(exceptions: tuple[type[BaseException], ...] = (Exception,), max_attempts: int = MAX_ATTEMPTS,
          initial: float = INITIAL_INTERVAL, multiplier: float = MULTIPLIER, cap: float = MAX_INTERVAL,
          sleep: Callable[[float], None] = time.sleep) -> Callable[[Callable[..., T]], Callable[..., T]]:
    """Retry the wrapped function when it raises one of ``exceptions``."""

    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        delays = backoff_delays(max_attempts, initial, multiplier, cap)

        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> T:
            for attempt in range(1, max_attempts + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as exc:
                    if attempt >= max_attempts:
                        raise
                    delay = delays[attempt - 1]
                    LOG.warn("retry.scheduled", function=func.__name__, attempt=attempt,
                             delay_seconds=delay, error=str(exc))
                    sleep(delay)
            raise RuntimeError("unreachable")

        return wrapper

    return decorator


def call_with_retry(func: Callable[..., T], *args: Any, **kwargs: Any) -> T:
    options = {k: kwargs.pop(k) for k in ("exceptions", "max_attempts", "sleep") if k in kwargs}
    return retry(**options)(func)(*args, **kwargs)
