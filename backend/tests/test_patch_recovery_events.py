from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest

from backend.src.actions.patch_recovery_events import (
    append_patch_recovery_event,
    build_patch_recovery_event,
    patch_recovery_event_path,
    read_recent_patch_recovery_events,
    summarize_patch_recovery_event,
    validate_patch_recovery_event,
)


PATCH_ID = "patch_8b33f20fec954cbb8d6b2b538de088f9"
APPROVAL_ID = "appr_4ebfac31b0244cef9019e6d141cb63ff"
APPLY_ID = "apply_20260430T184738Z_96087ed7"
RECOVERY_ID = "recovery_20260430T190000Z_1234abcd"
BASE_SHA = "97553a86376a544d0cbced3c02ea5581bfae9666cb6632a4aa12a21edf354fb8"
AFTER_SHA = "02dc6ac2e01918b438261e0142683d51de73ac7657ea61099f5357b46ee36c38"


def _event(status="planned", **overrides):
    data = {
        "recovery_id": RECOVERY_ID,
        "status": status,
        "patch_id": PATCH_ID,
        "apply_id": APPLY_ID,
        "original_approval_id": APPROVAL_ID,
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
        "ts": datetime(2026, 4, 30, 19, 0, 0, tzinfo=timezone.utc),
    }
    data.update(overrides)
    return build_patch_recovery_event(**data)


def test_recovery_event_path_and_shapes_for_allowed_statuses():
    assert str(patch_recovery_event_path()) == ".ayex/patch_recovery_events.jsonl"

    for status in ("planned", "restored", "failed", "manual_review_required"):
        event = _event(status)
        assert event["recovery_event_version"] == "v0"
        assert event["status"] == status
        assert event["proposal_mutated"] is False
        assert event["original_apply_event_mutated"] is False
        assert event["target_path"] == "tmp_patch_test/sample.txt"
        validate_patch_recovery_event(event)


def test_recovery_event_summary_excludes_content_diff_payload_and_absolute_path():
    event = _event()
    event.update({"extra_content": "hello old", "after_content_b64": "bad", "diff": "bad", "target_path": "/tmp/secret"})
    summary = summarize_patch_recovery_event(event)
    rendered = json.dumps(summary)

    assert summary["patch_id"] == PATCH_ID
    assert summary["recovery_id"] == RECOVERY_ID
    assert "hello old" not in rendered
    assert "after_content_b64" not in rendered
    assert "diff" not in rendered
    assert "/tmp/secret" not in rendered
    assert summary["target_path"] == "[absolute_path_redacted]"


def test_recovery_event_rejects_invalid_status_missing_hash_and_mutated_sources():
    with pytest.raises(ValueError, match="recovery_event_status_invalid"):
        _event("unknown")
    with pytest.raises(ValueError, match="backup_sha256_invalid"):
        _event(backup_sha256="")
    with pytest.raises(ValueError, match="proposal_mutated_must_be_false"):
        _event(proposal_mutated=True)
    with pytest.raises(ValueError, match="original_apply_event_mutated_must_be_false"):
        _event(original_apply_event_mutated=True)


def test_append_and_read_recent_patch_recovery_events(tmp_path):
    path = tmp_path / "patch_recovery_events.jsonl"
    first = _event("planned", recovery_id="recovery_20260430T190000Z_11111111")
    second = _event("restored", recovery_id="recovery_20260430T190001Z_22222222", dry_run=False)

    append_patch_recovery_event(path, first)
    append_patch_recovery_event(path, second)
    events = read_recent_patch_recovery_events(path, limit=2)

    assert len(path.read_text(encoding="utf-8").splitlines()) == 2
    assert [event["recovery_id"] for event in events] == [
        "recovery_20260430T190001Z_22222222",
        "recovery_20260430T190000Z_11111111",
    ]
