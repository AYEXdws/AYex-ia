from __future__ import annotations

import threading
import time
from contextlib import contextmanager
from typing import Callable, Iterator


STAGE_NAMES = ("intent", "context", "provider", "postprocess", "persistence")


class ProviderStreamCancelled(RuntimeError):
    pass


class ProviderStreamInterrupted(RuntimeError):
    pass


class ProviderStreamingUnavailable(RuntimeError):
    pass


class ProviderCancellation:
    """Thread-safe cancellation token that can close one active SDK stream."""

    def __init__(self) -> None:
        self._event = threading.Event()
        self._lock = threading.RLock()
        self._closer: Callable[[], object] | None = None

    def is_set(self) -> bool:
        return self._event.is_set()

    def register(self, closer: Callable[[], object] | None) -> None:
        should_close = False
        with self._lock:
            self._closer = closer if callable(closer) else None
            should_close = self._event.is_set() and self._closer is not None
        if should_close:
            self._close_registered()

    def clear(self) -> None:
        with self._lock:
            self._closer = None

    def cancel(self) -> None:
        self._event.set()
        self._close_registered()

    def _close_registered(self) -> None:
        with self._lock:
            closer = self._closer
            self._closer = None
        if closer is not None:
            try:
                closer()
            except Exception:
                pass


class ChatTurnTimings:
    """Accumulate metadata-only stage timings for one chat turn."""

    def __init__(self) -> None:
        self.started_at = time.perf_counter()
        self._lock = threading.RLock()
        self._stage_ms = {name: 0.0 for name in STAGE_NAMES}
        self._provider_started_at: float | None = None
        self._first_token_ms: int | None = None

    @contextmanager
    def measure(self, stage: str) -> Iterator[None]:
        if stage not in self._stage_ms:
            raise ValueError(f"unknown chat timing stage: {stage}")
        started_at = time.perf_counter()
        if stage == "provider":
            with self._lock:
                self._provider_started_at = started_at
        try:
            yield
        finally:
            elapsed_ms = max(0.0, (time.perf_counter() - started_at) * 1000)
            with self._lock:
                self._stage_ms[stage] += elapsed_ms

    def add_elapsed(self, stage: str, started_at: float) -> None:
        if stage not in self._stage_ms:
            raise ValueError(f"unknown chat timing stage: {stage}")
        elapsed_ms = max(0.0, (time.perf_counter() - started_at) * 1000)
        with self._lock:
            self._stage_ms[stage] += elapsed_ms

    def mark_first_token(self) -> None:
        now = time.perf_counter()
        with self._lock:
            if self._first_token_ms is not None or self._provider_started_at is None:
                return
            self._first_token_ms = max(0, int((now - self._provider_started_at) * 1000))

    def snapshot(self, *, turn_ms: int | None = None) -> dict[str, int | None]:
        total_ms = max(0, int((time.perf_counter() - self.started_at) * 1000))
        if turn_ms is not None:
            total_ms = max(total_ms, max(0, int(turn_ms)))
        with self._lock:
            stage_values = {f"{name}_ms": max(0, int(value)) for name, value in self._stage_ms.items()}
            first_token_ms = self._first_token_ms
        return {
            **stage_values,
            "first_token_ms": first_token_ms,
            "total_ms": total_ms,
            "turn_ms": total_ms,
        }
