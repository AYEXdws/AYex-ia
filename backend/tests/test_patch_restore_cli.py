from __future__ import annotations

import hashlib
import json

from scripts.restore_patch_backup import main
from scripts.restore_patch_backup import render_json
from scripts.restore_patch_backup import render_table
from scripts.restore_patch_backup import run_restore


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


def _recovery_event_path(project_root):
    return project_root / ".ayex" / "patch_recovery_events.jsonl"


def _pre_restore_root(project_root):
    return project_root / ".ayex" / "patch_recovery_backups"


def _proposal_path(project_root):
    return project_root / ".ayex" / "patch_proposals" / f"{PATCH_ID}.json"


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
    _write_json(_proposal_path(project_root), {"patch_id": PATCH_ID, "status": "proposed"})


def _restore(project_root, **kwargs):
    return run_restore(
        patch_id=kwargs.pop("patch_id", PATCH_ID),
        apply_id=kwargs.pop("apply_id", APPLY_ID),
        project_root=project_root,
        backup_root=_backup_root(project_root),
        event_path=_event_path(project_root),
        recovery_event_path=_recovery_event_path(project_root),
        pre_restore_backup_root=_pre_restore_root(project_root),
        **kwargs,
    )


def _failed_names(data):
    return {issue.get("name") for issue in data.get("issues") or []}


def test_dry_run_safe_does_not_write_or_append_event(tmp_path):
    _write_clean_state(tmp_path)

    data = _restore(tmp_path)

    assert data["ok"] is True
    assert data["read_only"] is True
    assert data["dry_run"] is True
    assert data["plan"]["would_write_target"] is False
    assert data["plan"]["would_create_pre_restore_backup"] is False
    assert data["plan"]["would_append_recovery_event"] is False
    assert (tmp_path / TARGET).read_text(encoding="utf-8") == AFTER_TEXT
    assert not _recovery_event_path(tmp_path).exists()


def test_actual_restore_requires_apply_and_expected_current_hash(tmp_path):
    _write_clean_state(tmp_path)

    dry = _restore(tmp_path, expected_current_hash=AFTER_SHA)
    missing_hash = _restore(tmp_path, apply=True)

    assert dry["restored"] is False
    assert (tmp_path / TARGET).read_text(encoding="utf-8") == AFTER_TEXT
    assert "expected_current_hash_required" in _failed_names(missing_hash)
    assert (tmp_path / TARGET).read_text(encoding="utf-8") == AFTER_TEXT


def test_actual_restore_rejects_expected_current_hash_mismatch(tmp_path):
    _write_clean_state(tmp_path)

    data = _restore(tmp_path, apply=True, expected_current_hash=BASE_SHA)

    assert data["ok"] is False
    assert data["target_write_completed"] is False
    assert (tmp_path / TARGET).read_text(encoding="utf-8") == AFTER_TEXT


def test_actual_restore_writes_target_creates_pre_backup_and_recovery_event(tmp_path):
    _write_clean_state(tmp_path)
    event_hash = hashlib.sha256(_event_path(tmp_path).read_bytes()).hexdigest()
    manifest_hash = hashlib.sha256(_manifest_path(tmp_path).read_bytes()).hexdigest()
    proposal_hash = hashlib.sha256(_proposal_path(tmp_path).read_bytes()).hexdigest()

    data = _restore(tmp_path, apply=True, expected_current_hash=AFTER_SHA, reason="manual restore")

    assert data["ok"] is True
    assert data["read_only"] is False
    assert data["restored"] is True
    assert data["pre_restore_backup_created"] is True
    assert data["pre_restore_backup_verified"] is True
    assert data["target_write_completed"] is True
    assert data["restored_hash_verified"] is True
    assert data["recovery_event_appended"] is True
    assert (tmp_path / TARGET).read_text(encoding="utf-8") == BASE_TEXT
    pre_restore = tmp_path / data["recovery"]["pre_restore_backup_path"]
    assert pre_restore.read_text(encoding="utf-8") == AFTER_TEXT
    assert data["recovery"]["pre_restore_backup_sha256"] == AFTER_SHA
    assert data["recovery"]["restored_sha256"] == BASE_SHA

    events = [json.loads(line) for line in _recovery_event_path(tmp_path).read_text(encoding="utf-8").splitlines()]
    assert len(events) == 1
    assert events[0]["status"] == "restored"
    assert events[0]["dry_run"] is False
    assert events[0]["proposal_mutated"] is False
    assert events[0]["original_apply_event_mutated"] is False
    assert events[0]["operator_reason"] == "manual restore"
    assert hashlib.sha256(_event_path(tmp_path).read_bytes()).hexdigest() == event_hash
    assert hashlib.sha256(_manifest_path(tmp_path).read_bytes()).hexdigest() == manifest_hash
    assert hashlib.sha256(_proposal_path(tmp_path).read_bytes()).hexdigest() == proposal_hash


def test_recovery_event_and_outputs_exclude_content_diff_payload_and_absolute_paths(tmp_path):
    _write_clean_state(tmp_path)

    data = _restore(tmp_path, apply=True, expected_current_hash=AFTER_SHA)
    rendered_json = render_json(data)
    table = render_table(data)
    recovery_event = _recovery_event_path(tmp_path).read_text(encoding="utf-8")

    assert BASE_TEXT.strip() not in rendered_json
    assert AFTER_TEXT.strip() not in rendered_json
    assert "after_content_b64" not in rendered_json
    assert "diff" not in rendered_json
    assert str(tmp_path / TARGET) not in rendered_json
    assert BASE_TEXT.strip() not in table
    assert AFTER_TEXT.strip() not in table
    assert str(tmp_path / TARGET) not in table
    assert BASE_TEXT.strip() not in recovery_event
    assert AFTER_TEXT.strip() not in recovery_event
    assert "after_content_b64" not in recovery_event


def test_missing_backup_file_backup_hash_mismatch_and_target_drift_block(tmp_path):
    _write_clean_state(tmp_path)
    (tmp_path / _relative_backup_path()).unlink()
    missing = _restore(tmp_path, apply=True, expected_current_hash=AFTER_SHA)
    _write_clean_state(tmp_path)
    (tmp_path / _relative_backup_path()).write_text("changed\n", encoding="utf-8")
    bad_backup = _restore(tmp_path, apply=True, expected_current_hash=AFTER_SHA)
    _write_clean_state(tmp_path)
    (tmp_path / TARGET).write_text("drift\n", encoding="utf-8")
    drift = _restore(tmp_path, apply=True, expected_current_hash=AFTER_SHA)

    assert missing["target_write_completed"] is False
    assert bad_backup["target_write_completed"] is False
    assert drift["target_write_completed"] is False
    assert not _recovery_event_path(tmp_path).exists()


def test_secret_symlink_and_single_file_safety_flags_block(tmp_path):
    _write_clean_state(tmp_path)
    _write_json(_manifest_path(tmp_path), _manifest(safety={"project_root_confined": True, "secret_path": True, "symlink_safe": False, "single_file": False}))

    data = _restore(tmp_path, apply=True, expected_current_hash=AFTER_SHA)

    assert data["ok"] is False
    assert data["target_write_completed"] is False
    assert (tmp_path / TARGET).read_text(encoding="utf-8") == AFTER_TEXT


def test_binary_restore_rejected(tmp_path):
    _write_clean_state(tmp_path)
    backup = tmp_path / _relative_backup_path()
    backup.write_bytes(b"hello\x00old")
    backup_sha = hashlib.sha256(b"hello\x00old").hexdigest()
    _write_json(_manifest_path(tmp_path), _manifest(backup={"path": _relative_backup_path(), "sha256": backup_sha, "size_bytes": 9}))

    data = _restore(tmp_path, apply=True, expected_current_hash=AFTER_SHA)

    assert "binary_restore_rejected" in _failed_names(data)
    assert data["target_write_completed"] is False


def test_failed_pre_restore_backup_does_not_write(tmp_path):
    _write_clean_state(tmp_path)
    bad_root = tmp_path / "not_a_dir"
    bad_root.write_text("blocking file", encoding="utf-8")

    data = run_restore(
        patch_id=PATCH_ID,
        apply_id=APPLY_ID,
        expected_current_hash=AFTER_SHA,
        apply=True,
        project_root=tmp_path,
        backup_root=_backup_root(tmp_path),
        event_path=_event_path(tmp_path),
        recovery_event_path=_recovery_event_path(tmp_path),
        pre_restore_backup_root=bad_root,
    )

    assert "pre_restore_backup_failed" in _failed_names(data)
    assert data["target_write_completed"] is False
    assert (tmp_path / TARGET).read_text(encoding="utf-8") == AFTER_TEXT


def test_simulated_replace_failure_does_not_append_event_or_claim_success(tmp_path, monkeypatch):
    _write_clean_state(tmp_path)

    def fail_replace(_src, _dst):
        raise OSError("replace failed")

    monkeypatch.setattr("scripts.restore_patch_backup.os.replace", fail_replace)
    data = _restore(tmp_path, apply=True, expected_current_hash=AFTER_SHA)

    assert "atomic_restore_failed" in _failed_names(data)
    assert data["target_write_completed"] is False
    assert data["recovery_event_appended"] is False
    assert not _recovery_event_path(tmp_path).exists()
    assert (tmp_path / TARGET).read_text(encoding="utf-8") == AFTER_TEXT


def test_recovery_event_append_failure_after_write_requires_manual_review(tmp_path):
    _write_clean_state(tmp_path)
    bad_parent = tmp_path / "not_a_dir"
    bad_parent.write_text("blocking file", encoding="utf-8")

    data = run_restore(
        patch_id=PATCH_ID,
        apply_id=APPLY_ID,
        expected_current_hash=AFTER_SHA,
        apply=True,
        project_root=tmp_path,
        backup_root=_backup_root(tmp_path),
        event_path=_event_path(tmp_path),
        recovery_event_path=bad_parent / "patch_recovery_events.jsonl",
        pre_restore_backup_root=_pre_restore_root(tmp_path),
    )

    assert data["ok"] is False
    assert data["manual_review_required"] is True
    assert data["target_write_completed"] is True
    assert data["restored_hash_verified"] is True
    assert data["recovery_event_appended"] is False
    assert "recovery_event_append_failed" in _failed_names(data)
    assert (tmp_path / TARGET).read_text(encoding="utf-8") == BASE_TEXT


def test_cli_main_exit_codes_and_json(tmp_path, capsys):
    _write_clean_state(tmp_path)
    dry_code = main([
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
        "--recovery-event-path",
        str(_recovery_event_path(tmp_path)),
        "--json",
    ])
    assert dry_code == 0
    assert '"dry_run": true' in capsys.readouterr().out

    apply_code = main([
        "--patch-id",
        PATCH_ID,
        "--apply-id",
        APPLY_ID,
        "--expected-current-hash",
        AFTER_SHA,
        "--apply",
        "--project-root",
        str(tmp_path),
        "--backup-root",
        str(_backup_root(tmp_path)),
        "--event-path",
        str(_event_path(tmp_path)),
        "--recovery-event-path",
        str(_recovery_event_path(tmp_path)),
        "--pre-restore-backup-root",
        str(_pre_restore_root(tmp_path)),
    ])
    assert apply_code == 0
    assert "RESTORE OK" in capsys.readouterr().out
