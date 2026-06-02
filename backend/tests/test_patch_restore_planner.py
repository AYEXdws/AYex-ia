from __future__ import annotations

import hashlib
import json

from scripts.plan_patch_restore import build_restore_plan
from scripts.plan_patch_restore import main
from scripts.plan_patch_restore import render_json
from scripts.plan_patch_restore import render_table


PATCH_ID = "patch_8b33f20fec954cbb8d6b2b538de088f9"
APPROVAL_ID = "appr_4ebfac31b0244cef9019e6d141cb63ff"
APPLY_ID = "apply_20260430T184738Z_96087ed7"
TARGET = "tmp_patch_test/sample.txt"
BASE_TEXT = "hello old\n"
AFTER_TEXT = "hello new\n"
BASE_SHA = hashlib.sha256(BASE_TEXT.encode("utf-8")).hexdigest()
AFTER_SHA = hashlib.sha256(AFTER_TEXT.encode("utf-8")).hexdigest()
PATCH_SHA = "f14880899c8dd7d17831a050a7074f910704890a07b37b0b82b64f91288ee9af"
PAYLOAD_SHA = "fdbc4fb78571c1d80fa0b83e2c72312b861c8f34ad361c558ca261d7ad78fe35"


def _backup_root(project_root):
    return project_root / ".ayex" / "patch_backups"


def _event_path(project_root):
    return project_root / ".ayex" / "patch_apply_events.jsonl"


def _manifest_path(project_root, patch_id=PATCH_ID, apply_id=APPLY_ID):
    return _backup_root(project_root) / patch_id / apply_id / "backup_manifest.json"


def _relative_manifest_path(patch_id=PATCH_ID, apply_id=APPLY_ID):
    return f".ayex/patch_backups/{patch_id}/{apply_id}/backup_manifest.json"


def _relative_backup_path(patch_id=PATCH_ID, apply_id=APPLY_ID):
    return f".ayex/patch_backups/{patch_id}/{apply_id}/target.backup"


def _manifest(**overrides):
    row = {
        "backup_manifest_version": "v0",
        "apply_id": APPLY_ID,
        "created_at": "2026-04-30T18:47:38Z",
        "patch_id": PATCH_ID,
        "approval_id": APPROVAL_ID,
        "target": {
            "path": TARGET,
            "absolute_path_sha256": "a" * 64,
            "base_sha256": BASE_SHA,
            "current_sha256": BASE_SHA,
            "after_sha256_expected": AFTER_SHA,
            "size_bytes": len(BASE_TEXT.encode("utf-8")),
            "mode": "0644",
        },
        "backup": {
            "path": _relative_backup_path(),
            "sha256": BASE_SHA,
            "size_bytes": len(BASE_TEXT.encode("utf-8")),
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
            "path": TARGET,
            "base_sha256": BASE_SHA,
            "before_sha256": BASE_SHA,
            "after_sha256_expected": AFTER_SHA,
            "after_sha256_actual": AFTER_SHA,
        },
        "backup": {
            "manifest_path": _relative_manifest_path(),
            "backup_path": _relative_backup_path(),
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


def _write_clean_state(project_root):
    target = project_root / TARGET
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(AFTER_TEXT, encoding="utf-8")
    backup = project_root / _relative_backup_path()
    backup.parent.mkdir(parents=True, exist_ok=True)
    backup.write_text(BASE_TEXT, encoding="utf-8")
    _write_json(_manifest_path(project_root), _manifest())
    _write_jsonl(_event_path(project_root), [_event()])


def _plan(project_root, **kwargs):
    return build_restore_plan(
        patch_id=kwargs.pop("patch_id", PATCH_ID),
        apply_id=kwargs.pop("apply_id", APPLY_ID),
        project_root=project_root,
        backup_root=_backup_root(project_root),
        event_path=_event_path(project_root),
        **kwargs,
    )


def _failed_names(data):
    return {check["name"] for check in data["checks"] if not check["ok"]}


def test_clean_plan_returns_safe_and_exit_zero(tmp_path, capsys):
    _write_clean_state(tmp_path)

    data = _plan(tmp_path)
    exit_code = main([
        "--patch-id",
        PATCH_ID,
        "--apply-id",
        APPLY_ID,
        "--project-root",
        str(tmp_path),
        "--backup-root",
        str(_backup_root(tmp_path)),
        "--event-path",
        str(_event_path(tmp_path)),
    ])

    assert data["safe_to_restore"] is True
    assert data["ok"] is True
    assert data["plan"]["would_write_target"] is False
    assert data["plan"]["would_create_recovery_event"] is False
    assert data["plan"]["restore_to_sha256"] == BASE_SHA
    assert exit_code == 0
    assert "RESTORE PLAN OK" in capsys.readouterr().out


def test_manifest_path_input_works(tmp_path):
    _write_clean_state(tmp_path)

    data = build_restore_plan(
        manifest_path=_relative_manifest_path(),
        project_root=tmp_path,
        event_path=_event_path(tmp_path),
    )

    assert data["safe_to_restore"] is True
    assert data["plan"]["patch_id"] == PATCH_ID
    assert data["plan"]["apply_id"] == APPLY_ID


def test_expected_current_hash_match_passes_and_mismatch_blocks(tmp_path):
    _write_clean_state(tmp_path)

    good = _plan(tmp_path, expected_current_hash=AFTER_SHA)
    bad = _plan(tmp_path, expected_current_hash=BASE_SHA)

    assert good["safe_to_restore"] is True
    assert bad["safe_to_restore"] is False
    assert "expected_current_hash_matches" in _failed_names(bad)


def test_missing_manifest_blocks(tmp_path):
    _write_clean_state(tmp_path)
    _manifest_path(tmp_path).unlink()

    data = _plan(tmp_path)

    assert data["safe_to_restore"] is False
    assert "manifest_exists" in _failed_names(data)


def test_missing_backup_file_blocks(tmp_path):
    _write_clean_state(tmp_path)
    (tmp_path / _relative_backup_path()).unlink()

    data = _plan(tmp_path)

    assert data["safe_to_restore"] is False
    assert "backup_file_exists" in _failed_names(data)


def test_malformed_manifest_blocks(tmp_path):
    _write_clean_state(tmp_path)
    _manifest_path(tmp_path).write_text("{bad", encoding="utf-8")

    data = _plan(tmp_path)

    assert data["safe_to_restore"] is False
    assert "manifest_json_valid" in _failed_names(data)
    assert "manifest_exists" in _failed_names(data)


def test_backup_hash_mismatch_blocks(tmp_path):
    _write_clean_state(tmp_path)
    (tmp_path / _relative_backup_path()).write_text("changed\n", encoding="utf-8")

    data = _plan(tmp_path)

    assert data["safe_to_restore"] is False
    assert "backup_hash_matches_manifest" in _failed_names(data)


def test_target_missing_blocks(tmp_path):
    _write_clean_state(tmp_path)
    (tmp_path / TARGET).unlink()

    data = _plan(tmp_path)

    assert data["safe_to_restore"] is False
    assert "target_exists" in _failed_names(data)


def test_target_hash_drift_from_apply_event_after_hash_blocks(tmp_path):
    _write_clean_state(tmp_path)
    (tmp_path / TARGET).write_text("drift\n", encoding="utf-8")

    data = _plan(tmp_path)

    assert data["safe_to_restore"] is False
    assert "current_hash_matches_apply_event_after" in _failed_names(data)


def test_apply_event_missing_or_not_applied_blocks(tmp_path):
    _write_clean_state(tmp_path)
    _event_path(tmp_path).unlink()
    missing = _plan(tmp_path)
    _write_jsonl(_event_path(tmp_path), [_event(status="failed")])
    failed = _plan(tmp_path)

    assert "apply_event_file_read" in _failed_names(missing)
    assert "apply_event_exists" in _failed_names(missing)
    assert "apply_event_status_applied" in _failed_names(failed)


def test_apply_event_manifest_path_mismatch_blocks(tmp_path):
    _write_clean_state(tmp_path)
    _write_jsonl(_event_path(tmp_path), [_event(backup={"manifest_path": ".ayex/patch_backups/other/other/backup_manifest.json", "backup_path": _relative_backup_path(), "backup_sha256": BASE_SHA})])

    data = _plan(tmp_path)

    assert data["safe_to_restore"] is False
    assert "apply_event_manifest_path_matches" in _failed_names(data)


def test_safety_flags_block(tmp_path):
    _write_clean_state(tmp_path)
    _write_json(
        _manifest_path(tmp_path),
        _manifest(safety={"project_root_confined": True, "secret_path": True, "symlink_safe": False, "single_file": False}),
    )

    data = _plan(tmp_path)

    assert "secret_path" in _failed_names(data)
    assert "symlink_safe" in _failed_names(data)
    assert "single_file" in _failed_names(data)


def test_json_and_compact_output_exclude_content_diff_payload_and_absolute_paths(tmp_path):
    _write_clean_state(tmp_path)
    data = _plan(tmp_path, reason="manual test")
    rendered_json = render_json(data)
    table = render_table(data)

    assert BASE_TEXT.strip() not in rendered_json
    assert AFTER_TEXT.strip() not in rendered_json
    assert "after_content_b64" not in rendered_json
    assert "diff" not in rendered_json
    assert str(tmp_path / TARGET) not in rendered_json
    assert BASE_TEXT.strip() not in table
    assert AFTER_TEXT.strip() not in table
    assert "after_content_b64" not in table
    assert str(tmp_path / TARGET) not in table


def test_planner_does_not_mutate_files(tmp_path):
    _write_clean_state(tmp_path)
    event_hash = hashlib.sha256(_event_path(tmp_path).read_bytes()).hexdigest()
    manifest_hash = hashlib.sha256(_manifest_path(tmp_path).read_bytes()).hexdigest()
    backup_hash = hashlib.sha256((tmp_path / _relative_backup_path()).read_bytes()).hexdigest()
    target_hash = hashlib.sha256((tmp_path / TARGET).read_bytes()).hexdigest()

    _plan(tmp_path)

    assert hashlib.sha256(_event_path(tmp_path).read_bytes()).hexdigest() == event_hash
    assert hashlib.sha256(_manifest_path(tmp_path).read_bytes()).hexdigest() == manifest_hash
    assert hashlib.sha256((tmp_path / _relative_backup_path()).read_bytes()).hexdigest() == backup_hash
    assert hashlib.sha256((tmp_path / TARGET).read_bytes()).hexdigest() == target_hash


def test_json_exit_code_one_when_blocked(tmp_path, capsys):
    _write_clean_state(tmp_path)
    (tmp_path / TARGET).unlink()

    exit_code = main([
        "--patch-id",
        PATCH_ID,
        "--apply-id",
        APPLY_ID,
        "--project-root",
        str(tmp_path),
        "--backup-root",
        str(_backup_root(tmp_path)),
        "--event-path",
        str(_event_path(tmp_path)),
        "--json",
    ])

    assert exit_code == 1
    assert '"safe_to_restore": false' in capsys.readouterr().out
