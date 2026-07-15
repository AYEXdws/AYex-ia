from __future__ import annotations

import json
from pathlib import Path

import pytest

import backend.src.routes.action as action_route
import backend.src.routes.actions_review as actions_review_route
import backend.src.routes.operator as operator_route
import backend.src.routes.operator_snapshot as snapshot_route
from backend.src.config.runtime_paths import resolve_runtime_paths


def test_custom_data_dir_isolates_operator_and_action_metadata(tmp_path, monkeypatch):
    fake_project = tmp_path / "project"
    repo_data = fake_project / ".ayex"
    isolated_data = tmp_path / "isolated" / "data"
    _seed_repo_action_metadata(repo_data)
    _configure_isolated_runtime(monkeypatch, isolated_data)

    monkeypatch.setattr(operator_route, "PROJECT_ROOT", fake_project)
    status = operator_route.operator_status()
    review = actions_review_route.review_actions()
    snapshot = snapshot_route.operator_snapshot()
    action_paths = action_route._action_runtime_paths()

    assert status.ayex_metadata_count == 0
    assert status.action_approval_count == 0
    assert status.action_audit_count == 0
    assert status.patch_proposal_count == 0
    assert status.patch_apply_event_count == 0
    assert status.patch_recovery_event_count == 0
    assert review.approvals_count == 0
    assert review.audit_events_count == 0
    assert review.patch_proposals_count == 0
    assert review.patch_apply_events_count == 0
    assert review.patch_recovery_events_count == 0
    assert snapshot.pending.approvals == 0
    assert snapshot.pending.patch_proposals == 0
    assert snapshot.pending.audit_events == 0
    assert snapshot.pending.patch_apply_events == 0
    assert snapshot.pending.patch_recovery_events == 0
    assert action_paths.action_approval_log_path == isolated_data / "action_approvals.jsonl"
    assert action_paths.action_audit_log_path == isolated_data / "action_audit.jsonl"
    assert action_paths.patch_proposal_dir == isolated_data / "patch_proposals"
    assert action_paths.patch_backup_root == isolated_data / "patch_backups"
    assert action_paths.patch_apply_event_path == isolated_data / "patch_apply_events.jsonl"


def test_explicit_action_path_overrides_remain_testable_with_configured_data_dir(tmp_path, monkeypatch):
    isolated_data = tmp_path / "isolated" / "data"
    explicit_data = tmp_path / "explicit"
    _configure_isolated_runtime(monkeypatch, isolated_data)

    monkeypatch.setattr(action_route, "ACTION_APPROVAL_LOG_PATH", explicit_data / "approvals.jsonl")
    monkeypatch.setattr(action_route, "PATCH_PROPOSAL_DIR", explicit_data / "proposals")
    monkeypatch.setattr(actions_review_route, "ACTION_APPROVAL_LOG_PATH", explicit_data / "approvals.jsonl")
    monkeypatch.setattr(actions_review_route, "PATCH_PROPOSAL_DIR", explicit_data / "proposals")

    action_paths = action_route._action_runtime_paths()
    review_paths = actions_review_route._action_runtime_paths()

    assert action_paths.action_approval_log_path == explicit_data / "approvals.jsonl"
    assert action_paths.patch_proposal_dir == explicit_data / "proposals"
    assert action_paths.action_audit_log_path == isolated_data / "action_audit.jsonl"
    assert review_paths.action_approval_log_path == explicit_data / "approvals.jsonl"
    assert review_paths.patch_proposal_dir == explicit_data / "proposals"
    assert review_paths.action_audit_log_path == isolated_data / "action_audit.jsonl"


def test_explicit_empty_data_dir_fails_closed(monkeypatch):
    monkeypatch.setenv("AYEX_DATA_DIR", "   ")

    with pytest.raises(ValueError, match="AYEX_DATA_DIR must not be empty"):
        resolve_runtime_paths()


def _configure_isolated_runtime(monkeypatch, data_dir: Path) -> None:
    data_dir.mkdir(parents=True)
    monkeypatch.setenv("AYEX_DATA_DIR", str(data_dir))
    monkeypatch.setenv("AYEX_STATE_DB_PATH", str(data_dir / "state.db"))
    monkeypatch.setenv("AYEX_PROFILE_PATH", str(data_dir / "profile.json"))
    monkeypatch.setenv("AYEX_CHAT_DIR", str(data_dir / "chats"))
    monkeypatch.setenv("AYEX_MEMORY_REVIEW_QUEUE_PATH", str(data_dir / "memory_review_queue.jsonl"))


def _seed_repo_action_metadata(repo_data: Path) -> None:
    repo_data.mkdir(parents=True)
    approvals = [
        {
            "approval_id": f"repo-approval-{index}",
            "status": "pending",
            "created_at": "2026-07-15T00:00:00Z",
            "expires_at": "2099-01-01T00:00:00Z",
        }
        for index in range(2)
    ]
    (repo_data / "action_approvals.jsonl").write_text(
        "".join(f"{json.dumps(item)}\n" for item in approvals),
        encoding="utf-8",
    )
    (repo_data / "action_audit.jsonl").write_text("{}\n", encoding="utf-8")
    (repo_data / "patch_apply_events.jsonl").write_text("{}\n", encoding="utf-8")
    (repo_data / "patch_recovery_events.jsonl").write_text("{}\n", encoding="utf-8")
    proposal_dir = repo_data / "patch_proposals"
    proposal_dir.mkdir()
    (proposal_dir / "repo-patch.json").write_text(
        json.dumps(
            {
                "patch_id": "repo-patch",
                "status": "pending",
                "created_at": "2026-07-15T00:00:00Z",
                "safety": {"file_count": 1},
                "targets": [{"operation": "update"}],
            }
        ),
        encoding="utf-8",
    )
