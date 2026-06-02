from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest

from backend.src.actions.patch_apply_events import (
    append_patch_apply_event,
    build_patch_apply_event,
    patch_apply_event_path,
    read_recent_patch_apply_events,
    summarize_patch_apply_event,
)


PATCH_ID = "patch_90d5125dca2f41edaa7d942717726251"
APPROVAL_ID = "appr_f26f28593bcf4a68820802629c5400e5"
APPLY_ID = "apply_20260430T120102Z_1234abcd"
PATCH_SHA = "f14880899c8dd7d17831a050a7074f910704890a07b37b0b82b64f91288ee9af"
PAYLOAD_SHA = "fdbc4fb78571c1d80fa0b83e2c72312b861c8f34ad361c558ca261d7ad78fe35"
BASE_SHA = "97553a86376a544d0cbced3c02ea5581bfae9666cb6632a4aa12a21edf354fb8"
AFTER_SHA = "02dc6ac2e01918b438261e0142683d51de73ac7657ea61099f5357b46ee36c38"


def _event(status: str = "applied", **overrides):
    data = {
        "apply_id": APPLY_ID,
        "status": status,
        "patch_id": PATCH_ID,
        "approval_id": APPROVAL_ID,
        "patch_sha256": PATCH_SHA,
        "apply_payload_sha256": PAYLOAD_SHA,
        "target_path": "tmp_patch_test/sample.txt",
        "base_sha256": BASE_SHA,
        "before_sha256": BASE_SHA,
        "after_sha256_expected": AFTER_SHA,
        "after_sha256_actual": AFTER_SHA if status in {"applied", "already_applied"} else BASE_SHA,
        "backup_manifest_path": ".ayex/patch_backups/x/backup_manifest.json",
        "backup_path": ".ayex/patch_backups/x/target.backup",
        "backup_sha256": BASE_SHA,
        "approval_marked_used": status == "applied",
        "dry_run": False,
        "ts": datetime(2026, 4, 30, 12, 1, 2, tzinfo=timezone.utc),
    }
    data.update(overrides)
    return build_patch_apply_event(**data)


def test_patch_apply_event_path_and_shapes_for_allowed_statuses():
    assert str(patch_apply_event_path()) == ".ayex/patch_apply_events.jsonl"

    for status in ("applied", "already_applied", "failed", "manual_review_required"):
        event = _event(status)
        assert event["patch_apply_event_version"] == "v0"
        assert event["status"] == status
        assert event["proposal_mutated"] is False
        assert event["target"]["path"] == "tmp_patch_test/sample.txt"
        assert event["approval"]["marked_used"] is (status == "applied")


def test_patch_apply_event_summary_excludes_content_diff_and_payload():
    event = _event()
    summary = summarize_patch_apply_event(event)

    assert summary["patch_id"] == PATCH_ID
    assert summary["apply_payload_sha256"] == PAYLOAD_SHA
    assert summary["target_path"] == "tmp_patch_test/sample.txt"
    rendered = json.dumps(summary)
    assert "after_content_b64" not in rendered
    assert "diff" not in rendered
    assert "hello old" not in rendered


def test_patch_apply_event_rejects_invalid_status_missing_hash_and_mutated_proposal():
    with pytest.raises(ValueError, match="apply_event_status_invalid"):
        _event("unknown")
    with pytest.raises(ValueError, match="patch_sha256_invalid"):
        _event(patch_sha256="")
    with pytest.raises(ValueError, match="proposal_mutated_must_be_false"):
        _event(proposal_mutated=True)


def test_append_and_read_recent_patch_apply_events(tmp_path):
    path = tmp_path / "patch_apply_events.jsonl"
    first = _event("already_applied", apply_id="apply_20260430T120102Z_11111111", approval_marked_used=False)
    second = _event("applied", apply_id="apply_20260430T120103Z_22222222", approval_marked_used=True)

    append_patch_apply_event(path, first)
    append_patch_apply_event(path, second)
    events = read_recent_patch_apply_events(path, limit=2)

    assert path.exists()
    assert len(path.read_text(encoding="utf-8").splitlines()) == 2
    assert [event["apply_id"] for event in events] == ["apply_20260430T120103Z_22222222", "apply_20260430T120102Z_11111111"]
