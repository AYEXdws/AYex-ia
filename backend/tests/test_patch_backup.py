from __future__ import annotations

import json
from datetime import datetime, timezone

from backend.src.actions.patch_backup import (
    backup_directory_path,
    backup_file_path,
    backup_manifest_path,
    build_backup_manifest,
    generate_apply_id,
    hash_file,
    summarize_backup_manifest,
    validate_backup_manifest,
    write_backup_artifacts_for_test,
)


PATCH_ID = "patch_90d5125dca2f41edaa7d942717726251"
APPROVAL_ID = "appr_f26f28593bcf4a68820802629c5400e5"
BASE_SHA = "97553a86376a544d0cbced3c02ea5581bfae9666cb6632a4aa12a21edf354fb8"
AFTER_SHA = "02dc6ac2e01918b438261e0142683d51de73ac7657ea61099f5357b46ee36c38"


def _manifest(tmp_path):
    project = tmp_path / "project"
    target = project / "tmp_patch_test" / "sample.txt"
    target.parent.mkdir(parents=True)
    target.write_text("hello old\n", encoding="utf-8")
    apply_id = generate_apply_id(now=datetime(2026, 4, 30, 12, 0, 0, tzinfo=timezone.utc), suffix="abcdef12")
    backup_path = backup_file_path(patch_id=PATCH_ID, apply_id=apply_id, backup_root=tmp_path / "patch_backups")
    manifest_path = backup_manifest_path(patch_id=PATCH_ID, apply_id=apply_id, backup_root=tmp_path / "patch_backups")
    manifest = build_backup_manifest(
        apply_id=apply_id,
        patch_id=PATCH_ID,
        approval_id=APPROVAL_ID,
        target_path="tmp_patch_test/sample.txt",
        absolute_target_path=target,
        base_sha256=BASE_SHA,
        current_sha256=BASE_SHA,
        after_sha256_expected=AFTER_SHA,
        target_size_bytes=len(target.read_bytes()),
        target_mode="0644",
        backup_path=backup_path,
        backup_sha256=BASE_SHA,
        backup_size_bytes=len(target.read_bytes()),
    )
    return target, backup_path, manifest_path, manifest


def test_generate_apply_id_format_and_backup_paths():
    apply_id = generate_apply_id(now=datetime(2026, 4, 30, 12, 1, 2, tzinfo=timezone.utc), suffix="1234abcd")

    assert apply_id == "apply_20260430T120102Z_1234abcd"
    assert str(backup_directory_path(patch_id=PATCH_ID, apply_id=apply_id)) == f".ayex/patch_backups/{PATCH_ID}/{apply_id}"
    assert str(backup_file_path(patch_id=PATCH_ID, apply_id=apply_id)).endswith("/target.backup")
    assert str(backup_manifest_path(patch_id=PATCH_ID, apply_id=apply_id)).endswith("/backup_manifest.json")


def test_backup_manifest_shape_and_absolute_target_not_exposed(tmp_path):
    target, _backup_path, _manifest_path, manifest = _manifest(tmp_path)

    assert manifest["backup_manifest_version"] == "v0"
    assert manifest["patch_id"] == PATCH_ID
    assert manifest["approval_id"] == APPROVAL_ID
    assert manifest["target"]["path"] == "tmp_patch_test/sample.txt"
    assert manifest["target"]["absolute_path_sha256"]
    assert str(target.resolve()) not in json.dumps(manifest)
    assert manifest["target"]["base_sha256"] == BASE_SHA
    assert manifest["backup"]["sha256"] == BASE_SHA
    assert manifest["safety"]["project_root_confined"] is True
    assert manifest["safety"]["secret_path"] is False
    assert manifest["safety"]["symlink_safe"] is True
    assert manifest["safety"]["single_file"] is True


def test_backup_manifest_summary_excludes_content(tmp_path):
    _target, _backup_path, _manifest_path, manifest = _manifest(tmp_path)
    summary = summarize_backup_manifest(manifest)

    assert summary["patch_id"] == PATCH_ID
    assert summary["target_path"] == "tmp_patch_test/sample.txt"
    assert "hello old" not in json.dumps(summary)
    assert "absolute_path_sha256" not in summary


def test_backup_manifest_validation_passes_and_rejects_bad_fields(tmp_path):
    _target, _backup_path, _manifest_path, manifest = _manifest(tmp_path)

    assert validate_backup_manifest(manifest) == (True, "")

    missing = dict(manifest)
    missing["patch_id"] = ""
    ok, reason = validate_backup_manifest(missing)
    assert ok is False
    assert reason == "patch_id_invalid"

    mismatch = json.loads(json.dumps(manifest))
    mismatch["backup"]["sha256"] = AFTER_SHA
    ok, reason = validate_backup_manifest(mismatch)
    assert ok is False
    assert reason == "backup_hash_not_current_hash"


def test_test_only_backup_write_creates_backup_and_manifest_inside_temp_dir(tmp_path):
    target, backup_path, manifest_path, manifest = _manifest(tmp_path)

    out = write_backup_artifacts_for_test(source_path=target, manifest=manifest, manifest_path=manifest_path)

    assert out["backup_written"] is True
    assert out["manifest_written"] is True
    assert backup_path.exists()
    assert manifest_path.exists()
    assert hash_file(backup_path) == BASE_SHA
    assert json.loads(manifest_path.read_text(encoding="utf-8"))["patch_id"] == PATCH_ID
