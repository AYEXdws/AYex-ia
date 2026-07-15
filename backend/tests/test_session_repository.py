from __future__ import annotations

import sqlite3

from backend.src.memory.sqlite_state import SQLiteStateStore
from backend.src.services.chat_store import ChatStore
from backend.src.services.session_repository import SessionRepository
from backend.tests.conftest import make_settings


def test_canonical_create_continue_and_idempotent_append(tmp_path):
    settings = make_settings(tmp_path)
    state = SQLiteStateStore(settings.state_db_path)
    repository = SessionRepository(state_store=state)

    created = repository.create_session()
    continued = repository.ensure_session(created.id, title_hint="ignored title")
    first = repository.append_message(
        continued.id,
        role="user",
        text="Canonical question for this session",
        source="user",
        turn_id="turn-1",
        turn_status="pending",
        idempotency_key="request-1",
    )
    duplicate = repository.append_message(
        continued.id,
        role="user",
        text="This duplicate payload must not be stored",
        source="user",
        turn_id="turn-1",
        turn_status="pending",
        idempotency_key="request-1",
    )
    repository.append_message(
        continued.id,
        role="assistant",
        text="Canonical answer",
        turn_id="turn-1",
        turn_status="completed",
    )

    assert continued.id == created.id
    assert duplicate["id"] == first["id"]
    assert [row["text"] for row in repository.messages(created.id)] == [
        "Canonical question for this session",
        "Canonical answer",
    ]
    listed = repository.list_sessions()
    assert listed[0]["id"] == created.id
    assert listed[0]["title"] == "Canonical question for this session"
    assert listed[0]["turn_count"] == 1

    conn = sqlite3.connect(settings.state_db_path)
    try:
        session_row = conn.execute(
            "SELECT current_turn_id, turn_status, last_idempotency_key FROM chat_sessions WHERE id = ?",
            (created.id,),
        ).fetchone()
        message_count = conn.execute("SELECT COUNT(*) FROM chat_messages").fetchone()[0]
    finally:
        conn.close()
    assert session_row == ("turn-1", "completed", "request-1")
    assert message_count == 2


def test_state_only_session_id_is_preserved_when_listed_and_continued(tmp_path):
    settings = make_settings(tmp_path)
    state = SQLiteStateStore(settings.state_db_path)
    state.append_session_memory(session_id="state-only", role="user", content="Legacy state question")
    state.append_session_memory(session_id="state-only", role="assistant", content="Legacy state answer")
    repository = SessionRepository(state_store=state)

    assert [row["id"] for row in repository.list_sessions()] == ["state-only"]
    continued = repository.ensure_session("state-only", title_hint="continue")
    repository.append_message(continued.id, role="user", text="Canonical continuation", source="user")

    assert continued.id == "state-only"
    assert [row["text"] for row in repository.messages("state-only")] == [
        "Legacy state question",
        "Legacy state answer",
        "Canonical continuation",
    ]
    assert [row["id"] for row in repository.list_sessions()].count("state-only") == 1


def test_runtime_state_mirrors_do_not_duplicate_canonical_messages(tmp_path):
    settings = make_settings(tmp_path)
    state = SQLiteStateStore(settings.state_db_path)
    repository = SessionRepository(state_store=state)
    session = repository.create_session(title="Mirror test")

    canonical_user = repository.append_message(session.id, role="user", text="Hazır mısın?", source="user")
    state.append_session_memory(
        session_id=session.id,
        role="user",
        content="Hazır mısın?",
        metadata={"source": "chat"},
    )
    canonical_assistant = repository.append_message(
        session.id,
        role="assistant",
        text="Hazırım.",
        source="openai_direct",
    )
    state.append_session_memory(
        session_id=session.id,
        role="assistant",
        content="Hazırım.",
        metadata={"source": "openai_direct", "message_id": canonical_assistant["id"]},
    )

    messages = repository.messages(session.id)

    assert [row["id"] for row in messages] == [canonical_user["id"], canonical_assistant["id"]]
    assert [row["text"] for row in messages] == ["Hazır mısın?", "Hazırım."]


def test_soft_delete_tombstone_prevents_legacy_resurrection(tmp_path):
    settings = make_settings(tmp_path)
    legacy = ChatStore(settings)
    legacy_session = legacy.create_session(title="Legacy session")
    legacy.append_message(legacy_session.id, role="user", text="Legacy payload", source="user")
    state = SQLiteStateStore(settings.state_db_path)
    repository = SessionRepository(state_store=state, compatibility_source=legacy)

    assert repository.delete_session(legacy_session.id) is True
    assert repository.get_session(legacy_session.id) is None
    assert repository.messages(legacy_session.id) == []
    assert legacy_session.id not in {row["id"] for row in repository.list_sessions()}

    replacement = repository.ensure_session(legacy_session.id, title_hint="new session")
    assert replacement.id != legacy_session.id
    assert legacy_session.id not in {row["id"] for row in repository.list_sessions()}
    tombstone = state.get_chat_session(legacy_session.id, include_deleted=True)
    assert tombstone is not None
    assert tombstone["deleted_at"]


def test_session_summary_round_trip_and_update(tmp_path):
    settings = make_settings(tmp_path)
    repository = SessionRepository(SQLiteStateStore(settings.state_db_path))
    session = repository.create_session(title="Summary test")

    first = repository.upsert_summary(
        session.id,
        "First summary",
        through_message_id="m1",
        message_count=2,
        metadata={"source": "test"},
    )
    second = repository.upsert_summary(
        session.id,
        "Updated summary",
        through_message_id="m3",
        message_count=4,
        summary_version=2,
    )

    assert first["summary_text"] == "First summary"
    assert second["summary_text"] == "Updated summary"
    assert repository.get_summary(session.id)["through_message_id"] == "m3"
    assert repository.summary(session.id)["summary_version"] == 2


def test_compatibility_listing_is_read_only_and_canonical_takes_precedence(tmp_path):
    settings = make_settings(tmp_path)
    legacy = ChatStore(settings)
    legacy_session = legacy.create_session(title="Legacy title")
    state = SQLiteStateStore(settings.state_db_path)
    repository = SessionRepository(state_store=state, compatibility_source=legacy)

    listed = repository.list_sessions()
    assert listed == [
        {
            "id": legacy_session.id,
            "title": "Legacy title",
            "created_at": legacy_session.created_at,
            "updated_at": legacy_session.updated_at,
            "last_preview": "",
            "turn_count": 0,
        }
    ]
    assert state.counts()["chat_sessions"] == 0

    repository.create_session(title="Canonical title", session_id=legacy_session.id)
    assert repository.list_sessions()[0]["title"] == "Canonical title"
