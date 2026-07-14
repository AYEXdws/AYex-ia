from __future__ import annotations

from types import SimpleNamespace

from backend.src.routes.history import decision_feedback, list_sessions, session_messages
from backend.src.schemas import DecisionFeedbackRequest
from backend.src.services.decision_history import build_recent_decisions


class _FakeChatStore:
    def __init__(self):
        self.updated = None

    def update_message_metrics(self, session_id: str, message_id: str, metrics_patch: dict):
        self.updated = {
            "id": message_id,
            "session_id": session_id,
            "metrics": dict(metrics_patch or {}),
        }
        return self.updated


def test_decision_feedback_route_updates_message_metrics():
    chat_store = _FakeChatStore()
    services = SimpleNamespace(chat_store=chat_store)

    payload = DecisionFeedbackRequest(outcome_status="dogru", note="Beklenen yone gitti.")
    out = decision_feedback("sess-1", "msg-1", payload, services=services)

    assert out["status"] == "ok"
    assert out["updated"] is True
    assert chat_store.updated is not None
    assert chat_store.updated["metrics"]["decision_feedback"]["outcome_status"] == "dogru"


def test_decision_history_prefers_manual_feedback_over_inferred_outcome():
    class _Store:
        def list_sessions(self, limit: int = 18):
            return [{"id": "sess-1", "title": "Karar", "updated_at": "2026-03-24T10:00:00"}]

        def messages(self, session_id: str, limit: int = 80):
            return [
                {
                    "id": "msg-1",
                    "session_id": session_id,
                    "ts": "2026-03-24T09:00:00",
                    "role": "assistant",
                    "text": "Ahmet, su an en mantikli secenek SOL.",
                    "metrics": {
                        "response_mode": "decision",
                        "source": "model_direct",
                        "decision_feedback": {"outcome_status": "yanlis", "note": "Momentum bozuldu."},
                        "explainability": {
                            "response_mode": "decision",
                            "decision": "Ahmet, su an en mantikli secenek SOL.",
                            "decision_asset": "SOL",
                            "decision_stance": "conviction",
                        },
                    },
                }
            ]

    history = build_recent_decisions(
        _Store(),
        latest_events=[],
        profile_data={},
        limit=4,
    )

    assert history
    assert history[0]["outcome_status"] == "yanlis"
    assert history[0]["outcome_note"] == "Momentum bozuldu."


def test_session_messages_falls_back_to_state_memory_when_chat_file_is_empty():
    class _Store:
        def get_session(self, session_id):
            assert session_id == "sess-state"
            return {
                "id": "sess-state",
                "title": "Yeni Sohbet",
                "created_at": "2026-06-03T10:00:00",
                "updated_at": "2026-06-03T10:01:00",
                "last_preview": "",
                "turn_count": 0,
            }

        def messages(self, session_id, limit=200):
            _ = (session_id, limit)
            return []

    class _State:
        def list_session_memory(self, *, session_id, limit=200):
            assert session_id == "sess-state"
            _ = limit
            return [
                {
                    "id": "m2",
                    "session_id": session_id,
                    "role": "assistant",
                    "content": "State cevabi.",
                    "response_mode": "normal",
                    "metadata": {"source": "chat"},
                    "created_at": "2026-06-03T10:01:00",
                },
                {
                    "id": "m1",
                    "session_id": session_id,
                    "role": "user",
                    "content": "State sorusu.",
                    "response_mode": "",
                    "metadata": {"source": "chat"},
                    "created_at": "2026-06-03T10:00:00",
                },
            ]

        def list_session_memory_summaries(self, *, limit=200):
            _ = limit
            return [
                {
                    "session_id": "sess-state",
                    "created_at": "2026-06-03T10:00:00",
                    "updated_at": "2026-06-03T10:01:00",
                    "message_count": 2,
                }
            ]

    out = session_messages("sess-state", services=SimpleNamespace(chat_store=_Store(), state=_State()))

    assert out.session is not None
    assert out.messages[0].role == "user"
    assert out.messages[0].text == "State sorusu."
    assert out.messages[1].text == "State cevabi."
    assert out.messages[1].metrics["state_fallback"] is True


def test_list_sessions_includes_state_only_sessions():
    class _Store:
        def list_sessions(self, limit=30):
            _ = limit
            return []

    class _State:
        def list_session_memory_summaries(self, *, limit=30):
            _ = limit
            return [
                {
                    "session_id": "sess-state",
                    "created_at": "2026-06-03T10:00:00",
                    "updated_at": "2026-06-03T10:01:00",
                    "message_count": 4,
                }
            ]

    out = list_sessions(services=SimpleNamespace(chat_store=_Store(), state=_State()))

    assert len(out.sessions) == 1
    assert out.sessions[0].id == "sess-state"
    assert out.sessions[0].title == "Kurtarılmış oturum"
    assert out.sessions[0].turn_count == 2
