from __future__ import annotations

import hashlib
import json

from scripts.view_patch_apply_events import build_view_data as build_event_view
from scripts.view_patch_apply_events import render_json as render_event_json
from scripts.view_patch_apply_events import render_table as render_event_table
from scripts.view_patch_backups import build_view_data as build_backup_view
from scripts.view_patch_backups import render_json as render_backup_json
from scripts.view_patch_backups import render_table as render_backup_table


PATCH_ID = "patch_8b33f20fec954cbb8d6b2b538de088f9"
APPROVAL_ID = "appr_4ebfac31b0244cef9019e6d141cb63ff"
APPLY_ID = "apply_20260430T184738Z_96087ed7"
BASE_SHA = "97553a86376a544d0cbced3c02ea5581bfae9666cb6632a4aa12a21edf354fb8"
AFTER_SHA = "02dc6ac2e01918b438261e0142683d51de73ac7657ea61099f5357b46ee36c38"
PATCH_SHA = "f14880899c8dd7d17831a050a7074f910704890a07b37b0b82b64f91288ee9af"
PAYLOAD_SHA = "fdbc4fb78571c1d80fa0b83e2c72312b861c8f34ad361c558ca261d7ad78fe35"


def _manifest(**overrides):
    row = {
        "backup_manifest_version": "v0",
        "apply_id": APPLY_ID,
        "created_at": "2026-04-30T18:47:38Z",
        "patch_id": PATCH_ID,
        "approval_id": APPROVAL_ID,
        "target": {
            "path": "tmp_patch_test/sample.txt",
            "absolute_path_sha256": "a" * 64,
            "base_sha256": BASE_SHA,
            "current_sha256": BASE_SHA,
            "after_sha256_expected": AFTER_SHA,
            "size_bytes": 10,
            "mode": "0644",
        },
        "backup": {
            "path": f".ayex/patch_backups/{PATCH_ID}/{APPLY_ID}/target.backup",
            "sha256": BASE_SHA,
            "size_bytes": 10,
        },
        "safety": {
            "project_root_confined": True,
            "secret_path": False,
            "symlink_safe": True,
            "single_file": True,
        },
    }
    row.update(overrides)
    return row


def _event(**overrides):
    row = {
        "patch_apply_event_version": "v0",
        "apply_id": APPLY_ID,
        "ts": "2026-04-30T18:47:38Z",
        "status": "applied",
        "patch_id": PATCH_ID,
        "approval_id": APPROVAL_ID,
        "patch_sha256": PATCH_SHA,
        "apply_payload_sha256": PAYLOAD_SHA,
        "target": {
            "path": "tmp_patch_test/sample.txt",
            "base_sha256": BASE_SHA,
            "before_sha256": BASE_SHA,
            "after_sha256_expected": AFTER_SHA,
            "after_sha256_actual": AFTER_SHA,
        },
        "backup": {
            "manifest_path": "",
            "backup_path": f".ayex/patch_backups/{PATCH_ID}/{APPLY_ID}/target.backup",
            "backup_sha256": BASE_SHA,
        },
        "approval": {
            "marked_used": True,
        },
        "proposal_mutated": False,
        "dry_run": False,
    }
    row.update(overrides)
    return row


def _write_json(path, row):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(row, sort_keys=True), encoding="utf-8")


def _write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(row, sort_keys=True) for row in rows) + "\n", encoding="utf-8")


def _backup_manifest_path(root):
    return root / PATCH_ID / APPLY_ID / "backup_manifest.json"


def test_backup_viewer_lists_valid_manifest_and_excludes_content(tmp_path):
    root = tmp_path / "patch_backups"
    path = _backup_manifest_path(root)
    _write_json(path, _manifest(extra_content="hello old", after_content_b64="bad"))

    data = build_backup_view(backup_root=root)
    table = render_backup_table(data)
    rendered_json = render_backup_json(data)

    assert data["summary"]["backup_count"] == 1
    item = data["backups"][0]
    assert item["apply_id"] == APPLY_ID
    assert item["patch_id"] == PATCH_ID
    assert item["approval_id"] == APPROVAL_ID
    assert item["target_path"] == "tmp_patch_test/sample.txt"
    assert item["backup_sha256"] == BASE_SHA
    assert item["absolute_path_sha256"] == "a" * 64
    assert "hello old" not in table
    assert "hello old" not in rendered_json
    assert "after_content_b64" not in rendered_json


def test_backup_viewer_filters_patch_approval_apply_and_target(tmp_path):
    root = tmp_path / "patch_backups"
    _write_json(_backup_manifest_path(root), _manifest())
    _write_json(
        root / "patch_other" / "apply_20260430T184739Z_11111111" / "backup_manifest.json",
        _manifest(patch_id="patch_other", approval_id="appr_other", apply_id="apply_20260430T184739Z_11111111", target={"path": "docs/other.md"}),
    )

    assert [item["patch_id"] for item in build_backup_view(backup_root=root, patch_id=PATCH_ID)["backups"]] == [PATCH_ID]
    assert [item["approval_id"] for item in build_backup_view(backup_root=root, approval_id=APPROVAL_ID)["backups"]] == [APPROVAL_ID]
    assert [item["apply_id"] for item in build_backup_view(backup_root=root, apply_id=APPLY_ID)["backups"]] == [APPLY_ID]
    assert [item["target_path"] for item in build_backup_view(backup_root=root, target="tmp_patch_test/sample.txt")["backups"]] == ["tmp_patch_test/sample.txt"]


def test_backup_viewer_handles_malformed_manifest_and_does_not_mutate(tmp_path):
    root = tmp_path / "patch_backups"
    path = _backup_manifest_path(root)
    _write_json(path, _manifest())
    bad = root / "bad" / "bad" / "backup_manifest.json"
    bad.parent.mkdir(parents=True)
    bad.write_text("{bad", encoding="utf-8")
    before = hashlib.sha256(path.read_bytes()).hexdigest()

    data = build_backup_view(backup_root=root, show_manifest=True)
    after = hashlib.sha256(path.read_bytes()).hexdigest()

    assert data["summary"]["backup_count"] == 1
    assert data["summary"]["malformed_manifest_count"] == 1
    assert data["backups"][0]["manifest"]["target"]["path"] == "tmp_patch_test/sample.txt"
    assert before == after


def test_event_viewer_lists_filters_limits_and_excludes_content(tmp_path):
    event_path = tmp_path / "patch_apply_events.jsonl"
    _write_jsonl(
        event_path,
        [
            _event(extra_content="hello new", after_content_b64="bad"),
            _event(
                apply_id="apply_20260430T184739Z_11111111",
                patch_id="patch_other",
                approval_id="appr_other",
                status="failed",
                target={"path": "docs/other.md"},
            ),
        ],
    )

    data = build_event_view(event_path=event_path)
    table = render_event_table(data)
    rendered_json = render_event_json(data)

    assert data["summary"]["event_count"] == 2
    assert data["summary"]["applied_count"] == 1
    assert data["summary"]["failed_count"] == 1
    assert "hello new" not in table
    assert "hello new" not in rendered_json
    assert "after_content_b64" not in rendered_json
    assert [item["patch_id"] for item in build_event_view(event_path=event_path, patch_id=PATCH_ID)["events"]] == [PATCH_ID]
    assert [item["approval_id"] for item in build_event_view(event_path=event_path, approval_id=APPROVAL_ID)["events"]] == [APPROVAL_ID]
    assert [item["apply_id"] for item in build_event_view(event_path=event_path, apply_id=APPLY_ID)["events"]] == [APPLY_ID]
    assert [item["target_path"] for item in build_event_view(event_path=event_path, target="tmp_patch_test/sample.txt")["events"]] == ["tmp_patch_test/sample.txt"]
    assert [item["status"] for item in build_event_view(event_path=event_path, status="failed")["events"]] == ["failed"]
    assert len(build_event_view(event_path=event_path, limit=1)["events"]) == 1


def test_event_viewer_correlates_present_and_missing_backup_manifests(tmp_path):
    backup_root = tmp_path / "patch_backups"
    manifest_path = _backup_manifest_path(backup_root)
    _write_json(manifest_path, _manifest())
    event_path = tmp_path / "patch_apply_events.jsonl"
    _write_jsonl(
        event_path,
        [
            _event(backup={"manifest_path": str(manifest_path), "backup_path": "target.backup", "backup_sha256": BASE_SHA}),
            _event(
                apply_id="apply_20260430T184739Z_11111111",
                backup={"manifest_path": str(tmp_path / "missing.json"), "backup_path": "missing.backup", "backup_sha256": BASE_SHA},
            ),
        ],
    )

    data = build_event_view(event_path=event_path, correlate_backups=True, limit=10)

    by_apply = {item["apply_id"]: item for item in data["events"]}
    assert by_apply[APPLY_ID]["backup_manifest_exists"] is True
    assert by_apply["apply_20260430T184739Z_11111111"]["backup_manifest_exists"] is False
    assert data["summary"]["missing_backup_manifest_count"] == 1


def test_event_viewer_handles_malformed_jsonl_and_does_not_mutate(tmp_path):
    event_path = tmp_path / "patch_apply_events.jsonl"
    event_path.write_text(json.dumps(_event(), sort_keys=True) + "\n{bad\n", encoding="utf-8")
    before = hashlib.sha256(event_path.read_bytes()).hexdigest()

    data = build_event_view(event_path=event_path)
    after = hashlib.sha256(event_path.read_bytes()).hexdigest()

    assert data["summary"]["event_count"] == 1
    assert data["summary"]["malformed_event_count"] == 1
    assert before == after
