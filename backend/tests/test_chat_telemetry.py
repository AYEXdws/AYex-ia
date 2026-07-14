from __future__ import annotations

import json

from backend.src.operator.chat_telemetry import build_chat_performance_summary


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
