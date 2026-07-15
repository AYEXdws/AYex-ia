from __future__ import annotations

import json

import pytest

from backend.src.memory.sqlite_state import SQLiteStateStore
from backend.src.services.chat_store import ChatStore
from backend.tests.conftest import make_settings
from scripts.migrate_chat_sessions import APPLY_CONFIRMATION, main


def test_default_dry_run_reports_counts_without_values_or_mutation(tmp_path, capsys):
    settings = make_settings(tmp_path)
    legacy = ChatStore(settings)
    session = legacy.create_session(title="PRIVATE_TITLE_DO_NOT_PRINT")
    legacy.append_message(
        session.id,
        role="user",
        text="SECRET_TOKEN_DO_NOT_PRINT",
        source="user",
    )
    state = SQLiteStateStore(settings.state_db_path)
    state.append_session_memory(
        session_id="STATE_PRIVATE_ID_DO_NOT_PRINT",
        role="user",
        content="STATE_SECRET_DO_NOT_PRINT",
    )

    paths = ["--state-db", settings.state_db_path, "--chat-dir", settings.chat_dir]
    result = main(paths)

    output = capsys.readouterr().out
    report = json.loads(output)
    assert result == 0
    assert report["mode"] == "dry-run"
    assert report["counts"]["legacy_chat_sessions"] == 1
    assert report["counts"]["legacy_chat_messages"] == 1
    assert report["counts"]["state_memory_sessions"] == 1
    assert report["counts"]["migration_candidate_sessions"] == 2
    assert report["issues"] == {}
    assert "PRIVATE_TITLE_DO_NOT_PRINT" not in output
    assert "SECRET_TOKEN_DO_NOT_PRINT" not in output
    assert "STATE_PRIVATE_ID_DO_NOT_PRINT" not in output
    assert "STATE_SECRET_DO_NOT_PRINT" not in output
    assert state.counts()["chat_sessions"] == 0
    assert state.counts()["chat_messages"] == 0

    assert main(["--dry-run", *paths]) == 0
    explicit_output = capsys.readouterr().out
    assert json.loads(explicit_output) == report
    assert "SECRET_TOKEN_DO_NOT_PRINT" not in explicit_output


def test_apply_requires_confirmation_and_backup_path(tmp_path, capsys):
    settings = make_settings(tmp_path)
    SQLiteStateStore(settings.state_db_path)

    with pytest.raises(SystemExit):
        main(
            [
                "--apply",
                "--state-db",
                settings.state_db_path,
                "--chat-dir",
                settings.chat_dir,
            ]
        )
    first_error = capsys.readouterr().err
    assert APPLY_CONFIRMATION in first_error

    with pytest.raises(SystemExit):
        main(
            [
                "--apply",
                "--confirm",
                APPLY_CONFIRMATION,
                "--state-db",
                settings.state_db_path,
                "--chat-dir",
                settings.chat_dir,
            ]
        )
    second_error = capsys.readouterr().err
    assert "--backup" in second_error
