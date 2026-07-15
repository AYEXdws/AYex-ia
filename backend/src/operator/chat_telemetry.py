from __future__ import annotations

from collections import deque
import json
import os
from pathlib import Path
import threading
from typing import Any


MAX_SESSION_FILES = 20
MAX_EVENTS = 200
SLOW_RESPONSE_MS = 2500
MIN_ROUTING_SAMPLES = 3
MAX_ROUTING_LATENCY_MS = 120_000
_RUNTIME_LATENCIES: deque[int] = deque(maxlen=MAX_EVENTS)
_RUNTIME_LATENCY_LOCK = threading.RLock()


def build_chat_performance_summary(chat_dir: str | Path | None = None) -> dict[str, Any]:
    """Return aggregate assistant latency metadata without exposing message content."""

    root = _chat_root(chat_dir)
    session_dir = root / "sessions"
    if not session_dir.exists():
        return _empty_summary("chat_metadata_unavailable")

    try:
        files = sorted(
            (path for path in session_dir.glob("*.jsonl") if path.is_file()),
            key=lambda path: path.stat().st_mtime,
            reverse=True,
        )[:MAX_SESSION_FILES]
    except OSError:
        return _empty_summary("chat_metadata_unavailable")

    samples: list[int] = []
    local_count = 0
    model_count = 0
    latest_response_at = ""
    for path in files:
        for event in _tail_events(path):
            if str(event.get("role") or "").strip().lower() != "assistant":
                continue
            metrics = event.get("metrics") if isinstance(event.get("metrics"), dict) else {}
            latency = _positive_int(event.get("provider_ms"))
            if latency is None:
                latency = _positive_int(metrics.get("provider_ms"))
            if latency is None:
                latency = _positive_int(event.get("latency_ms"))
            if latency is not None:
                samples.append(latency)
            source = str(event.get("source") or "").strip().lower()
            if source == "local_fast":
                local_count += 1
            elif source:
                model_count += 1
            timestamp = str(event.get("ts") or "").strip()
            if timestamp > latest_response_at:
                latest_response_at = timestamp
            if len(samples) >= MAX_EVENTS:
                break
        if len(samples) >= MAX_EVENTS:
            break

    if not samples:
        return {
            **_empty_summary("no_latency_samples"),
            "local_response_count": local_count,
            "model_response_count": model_count,
            "latest_response_at": latest_response_at,
        }

    ordered = sorted(samples)
    return {
        "sample_count": len(ordered),
        "average_latency_ms": round(sum(ordered) / len(ordered)),
        "p50_latency_ms": _percentile(ordered, 0.50),
        "p95_latency_ms": _percentile(ordered, 0.95),
        "slow_response_count": sum(1 for value in ordered if value > SLOW_RESPONSE_MS),
        "local_response_count": local_count,
        "model_response_count": model_count,
        "latest_response_at": latest_response_at,
        "status": "measured",
    }


def build_latency_routing_signal(chat_dir: str | Path | None = None) -> dict[str, Any]:
    """Return a small metadata-only signal suitable for deterministic routing."""

    if chat_dir is None:
        with _RUNTIME_LATENCY_LOCK:
            samples = list(_RUNTIME_LATENCIES)
        ordered = sorted(samples)
        p95_latency_ms = _percentile(ordered, 0.95) if ordered else 0
        return _routing_signal(sample_count=len(ordered), p95_latency_ms=p95_latency_ms)

    summary = build_chat_performance_summary(chat_dir)
    return _routing_signal(
        sample_count=int(summary.get("sample_count") or 0),
        p95_latency_ms=int(summary.get("p95_latency_ms") or 0),
    )


def record_chat_latency(latency_ms: Any, source: str = "") -> None:
    """Record bounded model latency metadata without retaining chat content."""

    if str(source or "").strip().lower() == "local_fast":
        return
    parsed = _positive_int(latency_ms)
    if parsed is None:
        return
    with _RUNTIME_LATENCY_LOCK:
        _RUNTIME_LATENCIES.append(min(MAX_ROUTING_LATENCY_MS, parsed))


def _routing_signal(*, sample_count: int, p95_latency_ms: int) -> dict[str, Any]:
    bounded_count = max(0, min(MAX_EVENTS, int(sample_count or 0)))
    bounded_p95 = max(0, min(MAX_ROUTING_LATENCY_MS, int(p95_latency_ms or 0)))
    available = bounded_count >= MIN_ROUTING_SAMPLES
    return {
        "available": bool(available),
        "sample_count": bounded_count,
        "p95_latency_ms": bounded_p95 if available else 0,
        "budget_ms": SLOW_RESPONSE_MS,
        "pressure": bool(available and bounded_p95 > SLOW_RESPONSE_MS),
    }


def _chat_root(chat_dir: str | Path | None) -> Path:
    if chat_dir is not None:
        return Path(chat_dir).expanduser().resolve()
    data_dir = Path(os.environ.get("AYEX_DATA_DIR", ".ayex")).expanduser()
    return Path(os.environ.get("AYEX_CHAT_DIR") or str(data_dir / "chats")).expanduser().resolve()


def _tail_events(path: Path) -> list[dict[str, Any]]:
    lines: deque[str] = deque(maxlen=MAX_EVENTS)
    try:
        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                lines.append(line)
    except OSError:
        return []
    events = []
    for line in lines:
        try:
            value = json.loads(line)
        except (json.JSONDecodeError, TypeError):
            continue
        if isinstance(value, dict):
            events.append(value)
    return events


def _positive_int(value: Any) -> int | None:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed >= 0 else None


def _percentile(values: list[int], percentile: float) -> int:
    index = max(0, min(len(values) - 1, round((len(values) - 1) * percentile)))
    return int(values[index])


def _empty_summary(status: str) -> dict[str, Any]:
    return {
        "sample_count": 0,
        "average_latency_ms": 0,
        "p50_latency_ms": 0,
        "p95_latency_ms": 0,
        "slow_response_count": 0,
        "local_response_count": 0,
        "model_response_count": 0,
        "latest_response_at": "",
        "status": status,
    }
