from __future__ import annotations

import json
import sqlite3

import pytest

from backend.src.memory.migration_inventory import build_legacy_memory_inventory
from backend.src.memory.sqlite_state import SQLiteStateStore
from scripts.inventory_legacy_memory import main


def _apply(store: SQLiteStateStore, review_item_id: str, content: str) -> dict:
    record, reason = store.apply_memory_record(
        review_item_id=review_item_id,
        memory_type="decision",
        content=content,
        confidence=0.8,
    )
    assert reason == ""
    assert record is not None
    return record


def test_values_free_inventory_reports_counts_without_mutation(tmp_path, capsys):
    state_path = tmp_path / "state.db"
    store = SQLiteStateStore(state_path)
    store.write_long_term_memory(category="legacy", content="LEGACY_SECRET_VALUE")
    _apply(store, "eligible-review", "ELIGIBLE_SECRET_VALUE")
    candidate = _apply(store, "candidate-review", "CANDIDATE_SECRET_VALUE")
    rolled_back = _apply(store, "rollback-review", "ROLLBACK_SECRET_VALUE")
    store.undo_memory_record(rolled_back["id"])
    with sqlite3.connect(state_path) as conn:
        conn.execute(
            "UPDATE memory_records SET review_status='candidate' WHERE id=?",
            (candidate["id"],),
        )

    seed_path = tmp_path / "seed.json"
    seed_path.write_text(
        json.dumps(
            {
                "identity_items": [
                    {"statement": "SEED_SECRET_ONE", "approval_status": "candidate"},
                    {"statement": "SEED_SECRET_TWO", "approval_status": "approved"},
                ],
                "preference_items": [{"statement": "SEED_SECRET_THREE"}],
                "behavioral_patterns": [
                    {"statement": "SEED_SECRET_FOUR", "approval_status": "unexpected_private_value"}
                ],
                "temporal_context": [],
                "projects": [{"name": "PRIVATE_PROJECT"}],
                "workspaces": [{"path": "/PRIVATE/WORKSPACE"}],
                "session_context": {"active_topic": "PRIVATE_SESSION"},
            }
        ),
        encoding="utf-8",
    )
    before = state_path.read_bytes()

    report = build_legacy_memory_inventory(state_db_path=state_path, seed_paths=[seed_path])

    assert state_path.read_bytes() == before
    assert report["mode"] == "dry_run"
    assert report["read_only"] is True
    assert report["database"]["status"] == "available"
    assert report["database"]["counts"] == {
        "legacy_rows_total": 4,
        "legacy_rows_linked": 3,
        "legacy_rows_orphaned": 1,
        "canonical_records_total": 3,
        "canonical_records_unlinked": 0,
        "canonical_active_applied": 1,
        "canonical_active_unapplied": 1,
        "canonical_rolled_back": 1,
        "canonical_other_lifecycle": 0,
        "prompt_eligible": 1,
    }
    assert report["seed_sources"]["status"] == "available"
    assert report["seed_sources"]["counts"] == {
        "persistent_items_total": 4,
        "approval_approved": 1,
        "approval_candidate": 1,
        "approval_rejected": 0,
        "approval_deprecated": 0,
        "approval_missing": 1,
        "approval_unknown": 1,
        "project_records_total": 1,
        "workspace_records_total": 1,
        "session_records_total": 1,
    }
    serialized = json.dumps(report)
    for secret in (
        "LEGACY_SECRET_VALUE",
        "ELIGIBLE_SECRET_VALUE",
        "CANDIDATE_SECRET_VALUE",
        "ROLLBACK_SECRET_VALUE",
        "SEED_SECRET_ONE",
        "unexpected_private_value",
        "PRIVATE_PROJECT",
        "/PRIVATE/WORKSPACE",
        "PRIVATE_SESSION",
    ):
        assert secret not in serialized

    assert main(["--state-db", str(state_path), "--seed", str(seed_path)]) == 0
    output = capsys.readouterr().out
    assert json.loads(output) == report
    assert "SECRET" not in output
    assert state_path.read_bytes() == before


def test_inventory_has_no_apply_mode_and_missing_inputs_fail_soft(tmp_path):
    missing = build_legacy_memory_inventory(
        state_db_path=tmp_path / "missing.db",
        seed_paths=[tmp_path / "missing-seed.json"],
    )

    assert missing["database"]["status"] == "missing"
    assert missing["seed_sources"]["status"] == "unavailable"
    assert missing["seed_sources"]["source_status_counts"]["missing"] == 1
    bounded = build_legacy_memory_inventory(
        state_db_path=tmp_path / "missing.db",
        seed_paths=[tmp_path / f"seed-{index}.json" for index in range(33)],
    )
    assert bounded["seed_sources"]["status"] == "source_limit_exceeded"
    with pytest.raises(SystemExit):
        main(["--apply", "--state-db", str(tmp_path / "missing.db")])
