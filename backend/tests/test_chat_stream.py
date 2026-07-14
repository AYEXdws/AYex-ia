from __future__ import annotations

import asyncio
import json
import threading
import time
from types import SimpleNamespace

import pytest
from starlette.requests import Request

import backend.src.routes.chat as chat_route
from backend.src.schemas import ChatRequest, ChatResponse


def _request(*, path: str = "/chat/stream", request_id: str = "") -> Request:
    headers = [(b"x-request-id", request_id.encode("ascii"))] if request_id else []
    return Request({"type": "http", "method": "POST", "path": path, "headers": headers})


@pytest.fixture(autouse=True)
def _clear_idempotency_registry():
    with chat_route._CHAT_IDEMPOTENCY_LOCK:
        chat_route._CHAT_IDEMPOTENCY.clear()
    yield
    with chat_route._CHAT_IDEMPOTENCY_LOCK:
        chat_route._CHAT_IDEMPOTENCY.clear()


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
    assert events[0]["mode"] == "buffered"
    assert events[1]["delta"].startswith("AYEX canonical")
    assert events[-1]["session_id"] == "session-1"
    assert events[-1]["metrics"]["latency_ms"] == 42
    assert events[-1]["metrics"]["transport_mode"] == "buffered"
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


def test_chat_stream_heartbeat_preserves_event_order(monkeypatch):
    async def slow_chat(payload, request, services):
        _ = (payload, request, services)
        await asyncio.sleep(0.03)
        return ChatResponse(reply="Tamamlanan buffered yanit.", session_id="session-heartbeat", metrics={})

    monkeypatch.setattr(chat_route, "chat", slow_chat)
    monkeypatch.setattr(chat_route, "CHAT_STREAM_HEARTBEAT_SEC", 0.005)
    monkeypatch.setattr(chat_route, "CHAT_STREAM_TIMEOUT_SEC", 0.2)

    async def run():
        response = await chat_route.chat_stream(ChatRequest(text="Bekle"), _request(), services=object())
        return await _events(response)

    events = asyncio.run(run())
    event_types = [event["type"] for event in events]

    assert event_types[0] == "status"
    assert event_types[-2:] == ["delta", "done"]
    assert all(event_type == "status" for event_type in event_types[:-2])
    assert any(event.get("heartbeat") is True for event in events)
    assert len([event for event in events if event["type"] == "delta"]) == 1


def test_chat_stream_timeout_is_bounded_and_emits_no_delta(monkeypatch):
    async def slow_chat(payload, request, services):
        _ = (payload, request, services)
        await asyncio.sleep(0.2)
        return ChatResponse(reply="Gec kalan yanit", session_id="late", metrics={})

    monkeypatch.setattr(chat_route, "chat", slow_chat)
    monkeypatch.setattr(chat_route, "CHAT_STREAM_HEARTBEAT_SEC", 0.005)
    monkeypatch.setattr(chat_route, "CHAT_STREAM_TIMEOUT_SEC", 0.015)

    async def run():
        response = await chat_route.chat_stream(ChatRequest(text="Timeout"), _request(), services=object())
        return await _events(response)

    events = asyncio.run(run())

    assert events[0]["type"] == "status"
    assert events[-1]["type"] == "error"
    assert events[-1]["status"] == "timeout"
    assert not any(event["type"] in {"delta", "done"} for event in events)


def test_chat_stream_disconnect_marks_request_cancelled(monkeypatch):
    class DisconnectingRequest:
        def __init__(self):
            self.state = SimpleNamespace(user_id="ayex")
            self.headers = {}
            self.url = SimpleNamespace(path="/chat/stream")
            self.calls = 0

        async def is_disconnected(self):
            self.calls += 1
            return self.calls >= 2

    async def slow_chat(payload, request, services):
        _ = (payload, request, services)
        await asyncio.sleep(0.2)
        return ChatResponse(reply="Yanit", session_id="disconnect", metrics={})

    request = DisconnectingRequest()
    monkeypatch.setattr(chat_route, "chat", slow_chat)
    monkeypatch.setattr(chat_route, "CHAT_STREAM_HEARTBEAT_SEC", 0.005)

    async def run():
        response = await chat_route.chat_stream(ChatRequest(text="Disconnect"), request, services=object())
        return await _events(response)

    events = asyncio.run(run())

    assert [event["type"] for event in events] == ["status"]
    assert chat_route._request_cancel_event(request).is_set() is True


def test_chat_disconnect_stops_post_model_persistence(monkeypatch):
    class DisconnectingRequest:
        def __init__(self):
            self.state = SimpleNamespace(user_id="ayex")
            self.headers = {}
            self.url = SimpleNamespace(path="/chat/stream")
            self.calls = 0

        async def is_disconnected(self):
            self.calls += 1
            return self.calls >= 2

    persisted = []

    def cancellable_sync(payload, request, services):
        _ = (payload, services)
        time.sleep(0.03)
        chat_route._raise_if_chat_cancelled(request)
        persisted.append("assistant")
        return ChatResponse(reply="Yanit", session_id="disconnect-persist", metrics={})

    request = DisconnectingRequest()
    monkeypatch.setattr(chat_route, "_chat_sync", cancellable_sync)
    monkeypatch.setattr(chat_route, "CHAT_STREAM_HEARTBEAT_SEC", 0.005)

    async def run():
        response = await chat_route.chat_stream(ChatRequest(text="Disconnect persist"), request, services=object())
        events = await _events(response)
        await asyncio.sleep(0.05)
        return events

    events = asyncio.run(run())

    assert [event["type"] for event in events] == ["status"]
    assert persisted == []


def test_chat_request_id_is_single_execution_and_replay(monkeypatch):
    calls = 0
    calls_lock = threading.Lock()

    def fake_sync(payload, request, services):
        nonlocal calls
        _ = (payload, request, services)
        with calls_lock:
            calls += 1
        time.sleep(0.02)
        return ChatResponse(reply="Tek kalici yanit", session_id="session-idempotent", metrics={"message_id": "m1"})

    monkeypatch.setattr(chat_route, "_chat_sync", fake_sync)
    payload = ChatRequest(text="Ayni istek", session_id="session-idempotent")
    first_request = _request(path="/chat/stream", request_id="request-idempotent-001")
    second_request = _request(path="/chat", request_id="request-idempotent-001")
    first_request.state._ayex_stream_transport = True
    second_request.state._ayex_stream_transport = True

    async def run():
        return await asyncio.gather(
            chat_route.chat(payload, first_request, services=object()),
            chat_route.chat(payload, second_request, services=object()),
        )

    first, replay = asyncio.run(run())

    assert calls == 1
    assert first.reply == replay.reply == "Tek kalici yanit"
    assert first.metrics["idempotent_replay"] is False
    assert replay.metrics["idempotent_replay"] is True


def test_normal_chat_offloads_sync_work_and_keeps_total_turn_latency(monkeypatch):
    sync_finished = threading.Event()

    def slow_sync(payload, request, services):
        _ = (payload, request, services)
        time.sleep(0.04)
        sync_finished.set()
        return ChatResponse(
            reply="Threaded yanıt",
            session_id="session-threaded",
            metrics={"latency_ms": 17, "model": "test-model", "source": "model_direct"},
        )

    monkeypatch.setattr(chat_route, "_chat_sync", slow_sync)

    async def event_loop_probe():
        await asyncio.sleep(0.005)
        return not sync_finished.is_set()

    async def run():
        return await asyncio.gather(
            chat_route.chat(ChatRequest(text="Offload kontrolü"), _request(path="/chat"), services=object()),
            event_loop_probe(),
        )

    (response, event_loop_progressed) = asyncio.run(run())

    assert event_loop_progressed is True
    assert response.metrics["model_latency_ms"] == 17
    assert response.metrics["turn_latency_ms"] >= 30
