from __future__ import annotations

from types import SimpleNamespace

from backend.src.memory.sqlite_state import SQLiteStateStore
from backend.src.services.session_repository import SessionRepository
from backend.src.turns.persistence import append_state_message
from backend.tests.conftest import make_settings


def test_canonical_session_repository_does_not_write_legacy_session_memory(tmp_path):
    settings = make_settings(tmp_path)
    state = SQLiteStateStore(settings.state_db_path)
    repository = SessionRepository(state_store=state)
    services = SimpleNamespace(state=state, chat_store=repository, sessions=repository)

    append_state_message(
        services,
        session_id="canonical-session",
        role="user",
        content="Canonical content",
        metadata={"source": "chat"},
    )

    assert state.list_session_memory(session_id="canonical-session") == []
