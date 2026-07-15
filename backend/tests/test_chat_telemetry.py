from __future__ import annotations

import json

import backend.src.operator.chat_telemetry as chat_telemetry
from backend.src.operator.chat_telemetry import (
    build_chat_performance_summary,
    build_latency_routing_signal,
    record_chat_latency,
)


def test_chat_performance_summary_uses_metadata_only(tmp_path):
    session_dir = tmp_path / "sessions"
    session_dir.mkdir()
    rows = [
        {
            "role": "assistant",
            "text": "private message one",
            "source": "local_fast",
            "latency_ms": 120,
            "ts": "2026-07-14T10:00:00",
        },
        {
            "role": "assistant",
            "text": "private message two",
            "source": "model_direct",
            "latency_ms": 3100,
            "ts": "2026-07-14T10:01:00",
        },
        {"role": "user", "text": "private user message", "source": "user", "ts": "2026-07-14T10:00:30"},
    ]
    (session_dir / "session.jsonl").write_text(
        "\n".join(json.dumps(row) for row in rows) + "\n",
        encoding="utf-8",
    )

    out = build_chat_performance_summary(tmp_path)

    assert out["sample_count"] == 2
    assert out["average_latency_ms"] == 1610
    assert out["p50_latency_ms"] in {120, 3100}
    assert out["slow_response_count"] == 1
    assert out["local_response_count"] == 1
    assert out["model_response_count"] == 1
    assert "private" not in str(out)


def test_chat_performance_summary_fails_soft_when_missing(tmp_path):
    out = build_chat_performance_summary(tmp_path / "missing")

    assert out["sample_count"] == 0
    assert out["status"] == "chat_metadata_unavailable"


def test_latency_routing_signal_is_bounded_and_metadata_only(tmp_path):
    session_dir = tmp_path / "sessions"
    session_dir.mkdir()
    rows = [
        {"role": "assistant", "text": "private-a", "latency_ms": 1000, "source": "model_direct"},
        {"role": "assistant", "text": "private-b", "latency_ms": 3500, "source": "model_direct"},
        {"role": "assistant", "text": "private-c", "latency_ms": 4200, "source": "model_direct"},
    ]
    (session_dir / "session.jsonl").write_text(
        "\n".join(json.dumps(row) for row in rows) + "\n",
        encoding="utf-8",
    )

    out = build_latency_routing_signal(tmp_path)

    assert set(out) == {"available", "sample_count", "p95_latency_ms", "budget_ms", "pressure"}
    assert out["available"] is True
    assert out["sample_count"] == 3
    assert out["pressure"] is True
    assert "private" not in str(out)


def test_latency_routing_signal_requires_enough_samples(tmp_path):
    session_dir = tmp_path / "sessions"
    session_dir.mkdir()
    (session_dir / "session.jsonl").write_text(
        json.dumps({"role": "assistant", "latency_ms": 8000, "source": "model_direct"}) + "\n",
        encoding="utf-8",
    )

    out = build_latency_routing_signal(tmp_path)

    assert out["available"] is False
    assert out["p95_latency_ms"] == 0
    assert out["pressure"] is False


def test_latency_routing_uses_provider_stage_instead_of_total_turn(tmp_path):
    session_dir = tmp_path / "sessions"
    session_dir.mkdir()
    rows = [
        {
            "role": "assistant",
            "source": "model_direct",
            "latency_ms": 9000,
            "metrics": {"provider_ms": provider_ms, "turn_ms": 9000},
        }
        for provider_ms in (300, 400, 500)
    ]
    (session_dir / "session.jsonl").write_text(
        "\n".join(json.dumps(row) for row in rows) + "\n",
        encoding="utf-8",
    )

    out = build_latency_routing_signal(tmp_path)

    assert out["available"] is True
    assert out["p95_latency_ms"] == 500
    assert out["pressure"] is False


def test_runtime_latency_signal_uses_bounded_metadata_without_files():
    with chat_telemetry._RUNTIME_LATENCY_LOCK:
        chat_telemetry._RUNTIME_LATENCIES.clear()
    try:
        record_chat_latency(900, "model_direct")
        record_chat_latency(3200, "model_direct")
        record_chat_latency(4100, "model_direct")
        record_chat_latency(80, "local_fast")

        out = build_latency_routing_signal()

        assert out["available"] is True
        assert out["sample_count"] == 3
        assert out["pressure"] is True
    finally:
        with chat_telemetry._RUNTIME_LATENCY_LOCK:
            chat_telemetry._RUNTIME_LATENCIES.clear()
