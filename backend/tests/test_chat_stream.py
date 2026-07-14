from __future__ import annotations

import asyncio
import json

from starlette.requests import Request

import backend.src.routes.chat as chat_route
from backend.src.schemas import ChatRequest, ChatResponse


def _request() -> Request:
    return Request({"type": "http", "method": "POST", "path": "/chat/stream", "headers": []})


async def _events(response) -> list[dict]:
    output = []
    async for chunk in response.body_iterator:
        raw = chunk.decode("utf-8") if isinstance(chunk, bytes) else str(chunk)
        output.extend(json.loads(line) for line in raw.splitlines() if line.strip())
    return output


def test_chat_stream_emits_status_delta_and_safe_done(monkeypatch):
    async def fake_chat(payload, request, services):
        _ = (payload, request, services)
        return ChatResponse(
            reply="AYEX canonical project state uzerinden cevap veriyor.",
            session_id="session-1",
            metrics={
                "message_id": "message-1",
                "model": "test-model",
                "latency_ms": 42,
                "source": "model_direct",
                "response_mode": "project_work",
                "private_payload": "must-not-stream",
                "explainability": {"raw": "must-not-stream"},
            },
        )

    monkeypatch.setattr(chat_route, "chat", fake_chat)
    async def run():
        response = await chat_route.chat_stream(ChatRequest(text="Durum ne?"), _request(), services=object())
        return await _events(response)

    events = asyncio.run(run())

    assert [event["type"] for event in events] == ["status", "delta", "done"]
    assert events[0]["status"] == "processing"
    assert events[1]["delta"].startswith("AYEX canonical")
    assert events[-1]["session_id"] == "session-1"
    assert events[-1]["metrics"]["latency_ms"] == 42
    assert "private_payload" not in events[-1]["metrics"]
    assert "explainability" not in events[-1]["metrics"]


def test_chat_stream_fails_soft_without_exposing_exception(monkeypatch):
    async def failing_chat(payload, request, services):
        _ = (payload, request, services)
        raise RuntimeError("private failure detail")

    monkeypatch.setattr(chat_route, "chat", failing_chat)
    async def run():
        response = await chat_route.chat_stream(
            ChatRequest(text="Durum ne?", session_id="session-2"),
            _request(),
            services=object(),
        )
        return await _events(response)

    events = asyncio.run(run())

    assert [event["type"] for event in events] == ["status", "error"]
    assert events[-1]["session_id"] == "session-2"
    assert "private failure detail" not in events[-1]["error"]
