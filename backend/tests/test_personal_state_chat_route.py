from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import pytest
from starlette.requests import Request

import backend.src.routes.chat as chat_route
from backend.src.memory.sqlite_state import SQLiteStateStore
from backend.src.personal_state.service import PersonalStateService
from backend.src.schemas import ChatRequest
from backend.src.services.session_repository import SessionRepository


class _AllowCostGuard:
    def check_and_track(self, text: str):
        _ = text
        return SimpleNamespace(ok=True, reason="", usage={})


class _NoModel:
    def __init__(self):
        self.calls = 0

    def run_action(self, *args, **kwargs):
        self.calls += 1
        raise AssertionError("personal state commands must not call a model")


class _FailingPersonalState:
    def __init__(self):
        self.create_calls = 0

    def create_proposal(self, payload):
        _ = payload
        self.create_calls += 1
        raise RuntimeError("private proposal failure detail")


class _ForbiddenPersonalState:
    def create_proposal(self, payload):
        _ = payload
        raise AssertionError("blocked command must not create a proposal")


@pytest.fixture(autouse=True)
def _clear_chat_idempotency_registry():
    with chat_route._CHAT_IDEMPOTENCY_LOCK:
        chat_route._CHAT_IDEMPOTENCY.clear()
    yield
    with chat_route._CHAT_IDEMPOTENCY_LOCK:
        chat_route._CHAT_IDEMPOTENCY.clear()


def _services(tmp_path, *, personal_state=None):
    state = SQLiteStateStore(tmp_path / "state.db")
    model = _NoModel()
    return SimpleNamespace(
        state=state,
        personal_state=personal_state or PersonalStateService(state),
        chat_store=SessionRepository(state),
        cost_guard=_AllowCostGuard(),
        model=model,
        settings=SimpleNamespace(
            memory_review_auto_enqueue_enabled=True,
            memory_review_queue_path=str(tmp_path / "memory-review.jsonl"),
        ),
    )


def _request(*, idempotency_key: str = "") -> Request:
    headers = []
    if idempotency_key:
        headers.append((b"x-idempotency-key", idempotency_key.encode("ascii")))
    request = Request({"type": "http", "method": "POST", "path": "/chat", "headers": headers})
    request.state.user_id = "ayex"
    request.state.request_id = "personal-state-chat-test"
    return request


@pytest.mark.parametrize(
    ("text", "item_type", "title"),
    (
        ("hedef oluştur: V1 kapsamını bitir", "goal", "V1 kapsamını bitir"),
        ("görev ekle: Test raporunu yaz", "task", "Test raporunu yaz"),
        ("rutin planla: Her akşam planı gözden geçir", "routine", "Her akşam planı gözden geçir"),
    ),
)
def test_chat_creates_pending_proposal_without_auto_apply_or_memory_enqueue(tmp_path, text, item_type, title):
    services = _services(tmp_path)

    out = asyncio.run(chat_route.chat(ChatRequest(text=text), _request(), services=services))

    proposals = services.personal_state.list_proposals()
    assert len(proposals) == 1
    assert proposals[0]["item_type"] == item_type
    assert proposals[0]["operation"] == "create"
    assert proposals[0]["status"] == "pending_review"
    assert proposals[0]["changes"] == {"title": title}
    assert proposals[0]["source"] == "chat"
    assert services.personal_state.list_items()["items"] == []
    assert services.model.calls == 0

    assert "teklifi oluşturdum" in out.reply
    assert "otomatik uygulanmıyor" in out.reply
    assert "Plan > İnceleme" in out.reply
    assert out.metrics["personal_state_proposal_id"] == proposals[0]["id"]
    assert out.metrics["personal_state_proposal_type"] == item_type
    assert out.metrics["personal_state_proposal_status"] == "pending_review"
    assert out.metrics["memory_candidate_extraction_used"] is False
    assert out.metrics["memory_review_enqueue_attempted"] is False
    assert out.metrics["memory_review_enqueue_suppressed_reason"] == "personal_state_command"
    assert not (tmp_path / "memory-review.jsonl").exists()

    metrics_blob = json.dumps(out.metrics, ensure_ascii=False)
    assert title not in metrics_blob
    assert "changes" not in metrics_blob


@pytest.mark.parametrize(
    "text",
    (
        "görev ekle: password=private-value",
        "hedef oluştur:",
        "rutin planla: nasıl kullanılır?",
    ),
)
def test_chat_blocks_ambiguous_or_sensitive_commands_without_model_or_proposal(tmp_path, text):
    services = _services(tmp_path, personal_state=_ForbiddenPersonalState())

    out = asyncio.run(chat_route.chat(ChatRequest(text=text), _request(), services=services))

    assert out.metrics["ok"] is False
    assert out.metrics["source"] == "personal_state_guard"
    assert "teklifi oluşturdum" not in out.reply
    assert "hiçbir değişiklik yapılmadı" in out.reply
    assert services.model.calls == 0
    assert out.metrics["memory_review_enqueue_attempted"] is False
    assert "personal_state_proposal_id" not in out.metrics
    assert "private-value" not in json.dumps(out.metrics, ensure_ascii=False)


def test_chat_proposal_creation_failure_fails_soft_without_claiming_success(tmp_path):
    personal_state = _FailingPersonalState()
    services = _services(tmp_path, personal_state=personal_state)

    out = asyncio.run(
        chat_route.chat(
            ChatRequest(text="görev ekle: Test raporunu yaz"),
            _request(),
            services=services,
        )
    )

    assert personal_state.create_calls == 1
    assert services.model.calls == 0
    assert out.metrics["ok"] is False
    assert out.metrics["source"] == "personal_state_proposal"
    assert "oluşturamadım" in out.reply
    assert "hiçbir değişiklik yapılmadı" in out.reply
    assert "teklifi oluşturdum" not in out.reply
    assert "personal_state_proposal_id" not in out.metrics
    assert "private proposal failure detail" not in json.dumps(out.metrics, ensure_ascii=False)


def test_same_request_key_reuses_persisted_chat_response_without_second_proposal(tmp_path):
    services = _services(tmp_path)
    services.chat_store.create_session(title="Personal state", session_id="personal-state-session")
    payload = ChatRequest(text="görev ekle: Test raporunu yaz", session_id="personal-state-session")

    first = asyncio.run(chat_route.chat(payload, _request(idempotency_key="personal-state-key-001"), services=services))
    with chat_route._CHAT_IDEMPOTENCY_LOCK:
        chat_route._CHAT_IDEMPOTENCY.clear()
    second = asyncio.run(chat_route.chat(payload, _request(idempotency_key="personal-state-key-001"), services=services))

    proposals = services.personal_state.list_proposals()
    assert len(proposals) == 1
    assert first.metrics["personal_state_proposal_id"] == proposals[0]["id"]
    assert second.metrics["personal_state_proposal_id"] == proposals[0]["id"]
    assert second.metrics["idempotent_replay"] is True
    assert services.personal_state.list_items()["items"] == []
    assert services.model.calls == 0


def test_stream_metric_filter_keeps_only_safe_proposal_metadata():
    safe = chat_route._safe_stream_metrics(
        {
            "personal_state_proposal_id": "psprop_123",
            "personal_state_proposal_type": "task",
            "personal_state_proposal_status": "pending_review",
            "changes": {"title": "private"},
            "raw_text": "private",
        }
    )

    assert safe == {
        "personal_state_proposal_id": "psprop_123",
        "personal_state_proposal_type": "task",
        "personal_state_proposal_status": "pending_review",
    }
