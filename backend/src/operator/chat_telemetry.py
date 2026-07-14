from __future__ import annotations

from collections import deque
import json
import os
from pathlib import Path
from typing import Any


MAX_SESSION_FILES = 20
MAX_EVENTS = 200
SLOW_RESPONSE_MS = 2500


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
