from __future__ import annotations

import hashlib
import json

from scripts.check_patch_apply_integrity import build_integrity_data
from scripts.check_patch_apply_integrity import main
from scripts.check_patch_apply_integrity import render_json
from scripts.check_patch_apply_integrity import render_table


PATCH_ID = "patch_8b33f20fec954cbb8d6b2b538de088f9"
APPROVAL_ID = "appr_4ebfac31b0244cef9019e6d141cb63ff"
APPLY_ID = "apply_20260430T184738Z_96087ed7"
BASE_TEXT = "hello old\n"
AFTER_TEXT = "hello new\n"
BASE_SHA = hashlib.sha256(BASE_TEXT.encode("utf-8")).hexdigest()
AFTER_SHA = hashlib.sha256(AFTER_TEXT.encode("utf-8")).hexdigest()
PATCH_SHA = "f14880899c8dd7d17831a050a7074f910704890a07b37b0b82b64f91288ee9af"
PAYLOAD_SHA = "fdbc4fb78571c1d80fa0b83e2c72312b861c8f34ad361c558ca261d7ad78fe35"
TARGET = "tmp_patch_test/sample.txt"


def _manifest_path(project_root, patch_id=PATCH_ID, apply_id=APPLY_ID):
    return project_root / ".ayex" / "patch_backups" / patch_id / apply_id / "backup_manifest.json"


def _event_path(project_root):
    return project_root / ".ayex" / "patch_apply_events.jsonl"


def _recovery_event_path(project_root):
    return project_root / ".ayex" / "patch_recovery_events.jsonl"


def _backup_root(project_root):
    return project_root / ".ayex" / "patch_backups"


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


def _recovery_event(**overrides):
    row = {
        "recovery_event_version": "v0",
        "recovery_id": "recovery_20260430T190000Z_1234abcd",
        "ts": "2026-04-30T19:00:00Z",
        "status": "planned",
        "patch_id": PATCH_ID,
        "apply_id": APPLY_ID,
        "original_approval_id": APPROVAL_ID,
        "target_path": TARGET,
        "backup_manifest_path": _relative_manifest_path(),
        "backup_path": _relative_backup_path(),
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


def _check(project_root, **kwargs):
    return build_integrity_data(
        event_path=_event_path(project_root),
        backup_root=_backup_root(project_root),
        recovery_event_path=_recovery_event_path(project_root),
        project_root=project_root,
        **kwargs,
    )


def _codes(data):
    return {item["code"] for item in data["issues"]}


def test_clean_event_and_manifest_returns_ok_and_exit_zero(tmp_path, capsys):
    _write_clean_state(tmp_path)

    data = _check(tmp_path)
    exit_code = main(["--event-path", str(_event_path(tmp_path)), "--backup-root", str(_backup_root(tmp_path)), "--project-root", str(tmp_path)])

    assert data["ok"] is True
    assert data["summary"]["issue_count"] == 0
    assert exit_code == 0
    assert "OK: no integrity issues found" in capsys.readouterr().out


def test_missing_backup_manifest_is_critical_and_exit_one(tmp_path, capsys):
    _write_clean_state(tmp_path)
    _manifest_path(tmp_path).unlink()

    data = _check(tmp_path)
    exit_code = main(["--event-path", str(_event_path(tmp_path)), "--backup-root", str(_backup_root(tmp_path)), "--project-root", str(tmp_path), "--json"])

    assert data["ok"] is False
    assert "missing_backup_manifest" in _codes(data)
    assert data["summary"]["critical_count"] == 1
    assert exit_code == 1
    assert '"ok": false' in capsys.readouterr().out


def test_missing_backup_file_is_critical(tmp_path):
    _write_clean_state(tmp_path)
    (tmp_path / _relative_backup_path()).unlink()

    data = _check(tmp_path)

    assert "missing_backup_file" in _codes(data)
    assert data["summary"]["missing_backup_file_count"] == 1
    assert data["summary"]["critical_count"] == 1


def test_manifest_backup_file_hash_mismatch_is_critical(tmp_path):
    _write_clean_state(tmp_path)
    (tmp_path / _relative_backup_path()).write_text("different\n", encoding="utf-8")

    data = _check(tmp_path)

    assert "backup_file_hash_mismatch" in _codes(data)
    assert data["summary"]["critical_count"] == 1


def test_event_backup_sha_mismatch_manifest_is_critical(tmp_path):
    _write_clean_state(tmp_path)
    bad_event = _event(backup={"manifest_path": _relative_manifest_path(), "backup_path": _relative_backup_path(), "backup_sha256": "b" * 64})
    _write_jsonl(_event_path(tmp_path), [bad_event])

    data = _check(tmp_path)

    assert "backup_sha256_mismatch" in _codes(data)
    assert data["summary"]["critical_count"] == 1


def test_event_after_actual_not_expected_is_critical(tmp_path):
    _write_clean_state(tmp_path)
    bad_event = _event(target={"path": TARGET, "base_sha256": BASE_SHA, "before_sha256": BASE_SHA, "after_sha256_expected": AFTER_SHA, "after_sha256_actual": "c" * 64})
    _write_jsonl(_event_path(tmp_path), [bad_event])

    data = _check(tmp_path)

    assert "after_hash_mismatch" in _codes(data)
    assert data["summary"]["critical_count"] == 1


def test_event_before_hash_mismatch_with_manifest_is_critical(tmp_path):
    _write_clean_state(tmp_path)
    bad_event = _event(target={"path": TARGET, "base_sha256": BASE_SHA, "before_sha256": "d" * 64, "after_sha256_expected": AFTER_SHA, "after_sha256_actual": AFTER_SHA})
    _write_jsonl(_event_path(tmp_path), [bad_event])

    data = _check(tmp_path)

    assert "before_hash_manifest_mismatch" in _codes(data)
    assert data["summary"]["critical_count"] == 1


def test_applied_event_with_approval_not_marked_used_is_critical(tmp_path):
    _write_clean_state(tmp_path)
    _write_jsonl(_event_path(tmp_path), [_event(approval={"marked_used": False})])

    data = _check(tmp_path)

    assert "approval_not_marked_used" in _codes(data)
    assert data["summary"]["critical_count"] == 1


def test_proposal_mutated_and_dry_run_applied_are_warnings(tmp_path):
    _write_clean_state(tmp_path)
    _write_jsonl(_event_path(tmp_path), [_event(proposal_mutated=True, dry_run=True)])

    data = _check(tmp_path)

    assert "proposal_mutated" in _codes(data)
    assert "applied_event_marked_dry_run" in _codes(data)
    assert data["summary"]["warning_count"] == 2
    assert data["summary"]["critical_count"] == 0


def test_manual_review_and_failed_after_execution_are_critical(tmp_path):
    _write_clean_state(tmp_path)
    _write_jsonl(
        _event_path(tmp_path),
        [
            _event(status="manual_review_required"),
            _event(apply_id="apply_20260430T184739Z_11111111", status="failed", patch_apply_executed=True),
        ],
    )

    data = _check(tmp_path)

    assert "manual_review_required" in _codes(data)
    assert "failed_after_execution" in _codes(data)
    assert data["summary"]["manual_review_required_count"] == 1
    assert data["summary"]["critical_count"] == 2


def test_backup_manifest_without_event_is_warning(tmp_path):
    _write_clean_state(tmp_path)
    _write_json(
        _backup_root(tmp_path) / PATCH_ID / "apply_20260430T184739Z_11111111" / "backup_manifest.json",
        _manifest(apply_id="apply_20260430T184739Z_11111111"),
    )

    data = _check(tmp_path)

    assert "backup_manifest_without_event" in _codes(data)
    assert data["summary"]["warning_count"] == 1


def test_malformed_jsonl_and_manifest_are_handled(tmp_path):
    _write_clean_state(tmp_path)
    with _event_path(tmp_path).open("a", encoding="utf-8") as handle:
        handle.write("{bad\n")
    bad_manifest = _backup_root(tmp_path) / "bad" / "bad" / "backup_manifest.json"
    bad_manifest.parent.mkdir(parents=True)
    bad_manifest.write_text("{bad", encoding="utf-8")

    data = _check(tmp_path)

    assert "malformed_apply_event" in _codes(data)
    assert "malformed_backup_manifest" in _codes(data)
    assert data["summary"]["malformed_event_count"] == 1
    assert data["summary"]["malformed_manifest_count"] == 1


def test_include_current_target_checks_detects_hash_drift(tmp_path):
    _write_clean_state(tmp_path)
    (tmp_path / TARGET).write_text("drift\n", encoding="utf-8")

    data = _check(tmp_path, include_current_target_checks=True)

    assert data["checked"]["target_current_hash_checked_count"] == 1
    assert "target_hash_drift" in _codes(data)
    assert data["summary"]["target_hash_drift_count"] == 1
    assert data["target_states"][0]["state"] == "drift"


def test_restore_aware_current_target_matching_recovery_suppresses_drift(tmp_path):
    _write_clean_state(tmp_path)
    (tmp_path / TARGET).write_text(BASE_TEXT, encoding="utf-8")
    _write_jsonl(_recovery_event_path(tmp_path), [_recovery_event(status="restored", dry_run=False)])

    data = _check(tmp_path, include_current_target_checks=True)
    table = render_table(data)

    assert data["restore_aware"] is True
    assert data["ok"] is True
    assert "target_hash_drift" not in _codes(data)
    assert data["summary"]["target_hash_drift_count"] == 0
    assert data["summary"]["intentionally_restored_count"] == 1
    assert data["target_states"] == [
        {
            "patch_id": PATCH_ID,
            "apply_id": APPLY_ID,
            "target_path": TARGET,
            "state": "restored",
            "current_sha256": BASE_SHA,
            "expected_apply_after_sha256": AFTER_SHA,
            "expected_restored_sha256": BASE_SHA,
            "recovery_id": "recovery_20260430T190000Z_1234abcd",
        }
    ]
    assert "OK: no integrity issues found" in table
    assert "Restored targets: 1" in table


def test_clean_applied_state_still_reports_applied_target_state(tmp_path):
    _write_clean_state(tmp_path)

    data = _check(tmp_path, include_current_target_checks=True)

    assert data["ok"] is True
    assert data["summary"]["intentionally_restored_count"] == 0
    assert data["target_states"][0]["state"] == "applied"
    assert data["target_states"][0]["current_sha256"] == AFTER_SHA


def test_restored_event_with_hash_mismatch_does_not_suppress_drift(tmp_path):
    _write_clean_state(tmp_path)
    (tmp_path / TARGET).write_text(BASE_TEXT, encoding="utf-8")
    _write_jsonl(_recovery_event_path(tmp_path), [_recovery_event(status="restored", restored_sha256=AFTER_SHA, dry_run=False)])

    data = _check(tmp_path, include_current_target_checks=True)

    assert "target_hash_drift" in _codes(data)
    assert "recovery_restored_hash_mismatch" in _codes(data)
    assert data["summary"]["intentionally_restored_count"] == 0
    assert data["target_states"][0]["state"] == "drift"


def test_restored_event_with_dry_run_or_mutated_apply_does_not_suppress_drift(tmp_path):
    _write_clean_state(tmp_path)
    (tmp_path / TARGET).write_text(BASE_TEXT, encoding="utf-8")
    _write_jsonl(_recovery_event_path(tmp_path), [_recovery_event(status="restored", dry_run=True)])
    dry_run = _check(tmp_path, include_current_target_checks=True)
    _write_jsonl(_recovery_event_path(tmp_path), [_recovery_event(status="restored", dry_run=False, original_apply_event_mutated=True)])
    mutated = _check(tmp_path, include_current_target_checks=True)

    assert "target_hash_drift" in _codes(dry_run)
    assert "recovery_restored_marked_dry_run" in _codes(dry_run)
    assert dry_run["summary"]["intentionally_restored_count"] == 0
    assert "target_hash_drift" in _codes(mutated)
    assert "recovery_original_apply_event_mutated" in _codes(mutated)
    assert mutated["summary"]["intentionally_restored_count"] == 0


def test_failed_or_manual_review_recovery_does_not_suppress_drift(tmp_path):
    _write_clean_state(tmp_path)
    (tmp_path / TARGET).write_text(BASE_TEXT, encoding="utf-8")
    _write_jsonl(_recovery_event_path(tmp_path), [_recovery_event(status="failed")])
    failed = _check(tmp_path, include_current_target_checks=True)
    _write_jsonl(_recovery_event_path(tmp_path), [_recovery_event(status="manual_review_required")])
    manual = _check(tmp_path, include_current_target_checks=True)

    assert "target_hash_drift" in _codes(failed)
    assert "recovery_failed" in _codes(failed)
    assert "target_hash_drift" in _codes(manual)
    assert "recovery_manual_review_required" in _codes(manual)


def test_multiple_recovery_events_newest_valid_restored_wins(tmp_path):
    _write_clean_state(tmp_path)
    (tmp_path / TARGET).write_text(BASE_TEXT, encoding="utf-8")
    _write_jsonl(
        _recovery_event_path(tmp_path),
        [
            _recovery_event(status="planned", ts="2026-04-30T18:59:00Z"),
            _recovery_event(status="restored", dry_run=False, ts="2026-04-30T19:01:00Z", recovery_id="recovery_20260430T190100Z_22222222"),
        ],
    )

    data = _check(tmp_path, include_current_target_checks=True)

    assert data["ok"] is True
    assert data["summary"]["intentionally_restored_count"] == 1
    assert data["target_states"][0]["state"] == "restored"
    assert data["target_states"][0]["recovery_id"] == "recovery_20260430T190100Z_22222222"


def test_multiple_recovery_events_newest_failed_does_not_suppress_drift(tmp_path):
    _write_clean_state(tmp_path)
    (tmp_path / TARGET).write_text(BASE_TEXT, encoding="utf-8")
    _write_jsonl(
        _recovery_event_path(tmp_path),
        [
            _recovery_event(status="restored", dry_run=False, ts="2026-04-30T19:00:00Z"),
            _recovery_event(status="failed", ts="2026-04-30T19:01:00Z", recovery_id="recovery_20260430T190100Z_33333333"),
        ],
    )

    data = _check(tmp_path, include_current_target_checks=True)

    assert "target_hash_drift" in _codes(data)
    assert "recovery_failed" in _codes(data)
    assert data["summary"]["intentionally_restored_count"] == 0
    assert data["target_states"][0]["state"] == "drift"


def test_include_current_target_checks_detects_missing_target(tmp_path):
    _write_clean_state(tmp_path)
    (tmp_path / TARGET).unlink()

    data = _check(tmp_path, include_current_target_checks=True)

    assert "current_target_missing" in _codes(data)
    assert data["summary"]["critical_count"] == 1


def test_filters_by_patch_apply_approval_target_and_status(tmp_path):
    _write_clean_state(tmp_path)
    other_event = _event(
        apply_id="apply_20260430T184739Z_11111111",
        patch_id="patch_other",
        approval_id="appr_other",
        status="failed",
        target={"path": "docs/other.md"},
        backup={"manifest_path": "", "backup_path": "", "backup_sha256": ""},
    )
    _write_jsonl(_event_path(tmp_path), [_event(), other_event])

    assert _check(tmp_path, patch_id=PATCH_ID)["checked"]["event_count"] == 1
    assert _check(tmp_path, approval_id=APPROVAL_ID)["checked"]["event_count"] == 1
    assert _check(tmp_path, apply_id=APPLY_ID)["checked"]["event_count"] == 1
    assert _check(tmp_path, target=TARGET)["checked"]["event_count"] == 1
    assert _check(tmp_path, status="failed")["checked"]["event_count"] == 1
    assert _check(tmp_path, limit=1)["checked"]["event_count"] == 1


def test_json_and_table_exclude_content_diff_payload_and_absolute_path(tmp_path):
    _write_clean_state(tmp_path)
    _write_jsonl(_recovery_event_path(tmp_path), [_recovery_event(backup_path=str(tmp_path / "target.backup"))])
    data = _check(tmp_path)
    table = render_table(data)
    rendered = render_json(data)

    assert BASE_TEXT.strip() not in table
    assert AFTER_TEXT.strip() not in table
    assert "after_content_b64" not in table
    assert "diff" not in table
    assert str(tmp_path / TARGET) not in table
    assert BASE_TEXT.strip() not in rendered
    assert AFTER_TEXT.strip() not in rendered
    assert "after_content_b64" not in rendered
    assert str(tmp_path / TARGET) not in rendered
    assert str(tmp_path / "target.backup") not in rendered


def test_checker_does_not_mutate_files(tmp_path):
    _write_clean_state(tmp_path)
    event_hash = hashlib.sha256(_event_path(tmp_path).read_bytes()).hexdigest()
    manifest_hash = hashlib.sha256(_manifest_path(tmp_path).read_bytes()).hexdigest()
    backup_hash = hashlib.sha256((tmp_path / _relative_backup_path()).read_bytes()).hexdigest()

    _check(tmp_path, include_current_target_checks=True)

    assert hashlib.sha256(_event_path(tmp_path).read_bytes()).hexdigest() == event_hash
    assert hashlib.sha256(_manifest_path(tmp_path).read_bytes()).hexdigest() == manifest_hash
    assert hashlib.sha256((tmp_path / _relative_backup_path()).read_bytes()).hexdigest() == backup_hash


def test_integrity_checker_keeps_clean_state_ok_when_recovery_file_missing(tmp_path):
    _write_clean_state(tmp_path)

    data = _check(tmp_path)

    assert data["ok"] is True
    assert data["recovery_event_file_exists"] is False
    assert data["summary"]["recovery_event_count"] == 0
    assert data["summary"]["malformed_recovery_event_count"] == 0


def test_integrity_checker_includes_recovery_summary_counts(tmp_path):
    _write_clean_state(tmp_path)
    _write_jsonl(
        _recovery_event_path(tmp_path),
        [
            _recovery_event(status="planned"),
            _recovery_event(recovery_id="recovery_20260430T190001Z_22222222", status="failed"),
        ],
    )

    data = _check(tmp_path)

    assert data["checked"]["recovery_event_count"] == 2
    assert data["summary"]["recovery_event_count"] == 2
    assert data["summary"]["recovery_failed_count"] == 1
    assert data["summary"]["warning_count"] == 1
    assert "recovery_failed" in _codes(data)


def test_integrity_checker_flags_manual_review_recovery_event(tmp_path):
    _write_clean_state(tmp_path)
    _write_jsonl(_recovery_event_path(tmp_path), [_recovery_event(status="manual_review_required")])

    data = _check(tmp_path)

    assert "recovery_manual_review_required" in _codes(data)
    assert data["summary"]["recovery_manual_review_required_count"] == 1
    assert data["summary"]["critical_count"] == 1


def test_integrity_checker_flags_original_apply_event_mutated(tmp_path):
    _write_clean_state(tmp_path)
    _write_jsonl(_recovery_event_path(tmp_path), [_recovery_event(original_apply_event_mutated=True)])

    data = _check(tmp_path)

    assert "recovery_original_apply_event_mutated" in _codes(data)
    assert data["summary"]["critical_count"] == 1


def test_integrity_checker_flags_restored_hash_mismatch_and_dry_run_warning(tmp_path):
    _write_clean_state(tmp_path)
    _write_jsonl(_recovery_event_path(tmp_path), [_recovery_event(status="restored", restored_sha256=AFTER_SHA, dry_run=True)])

    data = _check(tmp_path)

    assert "recovery_restored_hash_mismatch" in _codes(data)
    assert "recovery_restored_marked_dry_run" in _codes(data)
    assert data["summary"]["critical_count"] == 1
    assert data["summary"]["warning_count"] == 1


def test_integrity_checker_flags_recovery_target_and_manifest_path_mismatch(tmp_path):
    _write_clean_state(tmp_path)
    _write_jsonl(
        _recovery_event_path(tmp_path),
        [
            _recovery_event(
                target_path="docs/other.md",
                backup_manifest_path=".ayex/patch_backups/other/other/backup_manifest.json",
            )
        ],
    )

    data = _check(tmp_path)

    assert "recovery_target_mismatch" in _codes(data)
    assert "recovery_manifest_target_mismatch" in _codes(data)
    assert "recovery_manifest_path_mismatch" in _codes(data)


def test_integrity_checker_handles_malformed_recovery_jsonl(tmp_path):
    _write_clean_state(tmp_path)
    _recovery_event_path(tmp_path).parent.mkdir(parents=True, exist_ok=True)
    _recovery_event_path(tmp_path).write_text(json.dumps(_recovery_event(), sort_keys=True) + "\n{bad\n", encoding="utf-8")

    data = _check(tmp_path)

    assert "malformed_recovery_event" in _codes(data)
    assert data["summary"]["malformed_recovery_event_count"] == 1
