from __future__ import annotations

import hashlib
import json

from scripts.view_patch_recovery_events import build_view_data
from scripts.view_patch_recovery_events import render_json
from scripts.view_patch_recovery_events import render_table


PATCH_ID = "patch_8b33f20fec954cbb8d6b2b538de088f9"
APPLY_ID = "apply_20260430T184738Z_96087ed7"
RECOVERY_ID = "recovery_20260430T190000Z_1234abcd"
BASE_SHA = "97553a86376a544d0cbced3c02ea5581bfae9666cb6632a4aa12a21edf354fb8"
AFTER_SHA = "02dc6ac2e01918b438261e0142683d51de73ac7657ea61099f5357b46ee36c38"


def _event(**overrides):
    row = {
        "recovery_event_version": "v0",
        "recovery_id": RECOVERY_ID,
        "ts": "2026-04-30T19:00:00Z",
        "status": "planned",
        "patch_id": PATCH_ID,
        "apply_id": APPLY_ID,
        "original_approval_id": "appr_4ebfac31b0244cef9019e6d141cb63ff",
        "target_path": "tmp_patch_test/sample.txt",
        "backup_manifest_path": ".ayex/patch_backups/x/backup_manifest.json",
        "backup_path": ".ayex/patch_backups/x/target.backup",
        "backup_sha256": BASE_SHA,
        "expected_current_hash": AFTER_SHA,
        "before_restore_sha256": AFTER_SHA,
        "restored_sha256": BASE_SHA,
        "pre_restore_backup_path": ".ayex/patch_recovery_backups/x/pre_restore.backup",
        "pre_restore_backup_sha256": AFTER_SHA,
        "restored_from_apply_event_status": "applied",
        "operator_reason": "manual test",
        "dry_run": True,
        "project_root_confined": True,
        "symlink_safe": True,
        "secret_path": False,
        "single_file": True,
        "error_code": "",
        "error_message": "",
        "proposal_mutated": False,
        "original_apply_event_mutated": False,
    }
    row.update(overrides)
    return row


def _write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(row, sort_keys=True) for row in rows) + "\n", encoding="utf-8")


def test_recovery_viewer_missing_file_returns_empty_summary(tmp_path):
    data = build_view_data(event_path=tmp_path / "missing.jsonl")

    assert data["ok"] is True
    assert data["read_only"] is True
    assert data["event_file_exists"] is False
    assert data["summary"]["event_count"] == 0


def test_recovery_viewer_lists_events_and_excludes_content(tmp_path):
    event_path = tmp_path / "patch_recovery_events.jsonl"
    _write_jsonl(event_path, [_event(extra_content="hello old", after_content_b64="bad", diff="bad", backup_path=str(tmp_path / "target.backup"))])

    data = build_view_data(event_path=event_path)
    table = render_table(data)
    rendered_json = render_json(data)

    assert data["summary"]["event_count"] == 1
    assert data["summary"]["planned_count"] == 1
    assert data["events"][0]["recovery_id"] == RECOVERY_ID
    assert "hello old" not in table
    assert "after_content_b64" not in table
    assert "diff" not in rendered_json
    assert str(tmp_path / "target.backup") not in rendered_json
    assert data["events"][0]["backup_path"] == "[absolute_path_redacted]"


def test_recovery_viewer_filters_and_limits(tmp_path):
    event_path = tmp_path / "patch_recovery_events.jsonl"
    other = _event(
        recovery_id="recovery_20260430T190001Z_22222222",
        patch_id="patch_other",
        apply_id="apply_other",
        status="failed",
        target_path="docs/other.md",
    )
    _write_jsonl(event_path, [_event(), other])

    assert [item["patch_id"] for item in build_view_data(event_path=event_path, patch_id=PATCH_ID)["events"]] == [PATCH_ID]
    assert [item["apply_id"] for item in build_view_data(event_path=event_path, apply_id=APPLY_ID)["events"]] == [APPLY_ID]
    assert [item["recovery_id"] for item in build_view_data(event_path=event_path, recovery_id=RECOVERY_ID)["events"]] == [RECOVERY_ID]
    assert [item["status"] for item in build_view_data(event_path=event_path, status="failed")["events"]] == ["failed"]
    assert [item["target_path"] for item in build_view_data(event_path=event_path, target="tmp_patch_test/sample.txt")["events"]] == ["tmp_patch_test/sample.txt"]
    assert len(build_view_data(event_path=event_path, limit=1)["events"]) == 1


def test_recovery_viewer_handles_malformed_jsonl_and_does_not_mutate(tmp_path):
    event_path = tmp_path / "patch_recovery_events.jsonl"
    event_path.write_text(json.dumps(_event(), sort_keys=True) + "\n{bad\n", encoding="utf-8")
    before = hashlib.sha256(event_path.read_bytes()).hexdigest()

    data = build_view_data(event_path=event_path)
    after = hashlib.sha256(event_path.read_bytes()).hexdigest()

    assert data["summary"]["event_count"] == 1
    assert data["summary"]["malformed_event_count"] == 1
    assert before == after
