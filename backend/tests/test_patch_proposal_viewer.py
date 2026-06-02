from __future__ import annotations

import hashlib
import json

from scripts.view_patch_proposals import build_view_data, render_json, render_table


def _proposal(**overrides):
    row = {
        "patch_proposal_version": "v0",
        "patch_id": "patch_1",
        "created_at": "2026-04-29T10:00:00Z",
        "created_by": "create_patch_proposal_cli",
        "status": "proposed",
        "reason": "test",
        "targets": [
            {
                "path": "docs/a.md",
                "operation": "find_replace",
                "base_sha256": "b" * 64,
                "base_size": 10,
                "after_sha256_expected": "a" * 64,
                "after_size": 12,
            }
        ],
        "patch": {
            "format": "find_replace_diff",
            "patch_sha256": "p" * 64,
            "patch_size": 20,
            "diff": "--- a/docs/a.md\n+++ b/docs/a.md\n-old\n+new\n",
            "diff_truncated": False,
        },
        "apply_payload": {
            "apply_payload_version": "v0",
            "type": "full_file_after_content_b64",
            "encoding": "utf-8",
            "target_path": "docs/a.md",
            "base_sha256": "b" * 64,
            "after_sha256_expected": "a" * 64,
            "after_content_b64": "bmV3Cg==",
            "after_size_bytes": 4,
            "apply_payload_sha256": "h" * 64,
        },
        "safety": {
            "project_root_confined": True,
            "secret_path": False,
            "binary_file": False,
            "file_count": 1,
            "patch_size_ok": True,
            "target_size_ok": True,
            "symlink_safe": True,
        },
        "verification_plan": {
            "checks": ["base_hash_matches_before_apply"],
        },
    }
    row.update(overrides)
    return row


def _write(path, row):
    path.write_text(json.dumps(row, sort_keys=True), encoding="utf-8")


def test_missing_proposal_dir_returns_empty_summary(tmp_path):
    data = build_view_data(proposal_dir=tmp_path / "missing")

    assert data["ok"] is True
    assert data["proposal_dir_exists"] is False
    assert data["proposals"] == []
    assert data["summary"]["proposal_count"] == 0


def test_valid_proposal_summarized_correctly(tmp_path):
    proposal_dir = tmp_path / "proposals"
    proposal_dir.mkdir()
    _write(proposal_dir / "patch_1.json", _proposal())

    data = build_view_data(proposal_dir=proposal_dir)

    assert data["summary"]["proposal_count"] == 1
    item = data["proposals"][0]
    assert item["patch_id"] == "patch_1"
    assert item["target"] == "docs/a.md"
    assert item["operation"] == "find_replace"
    assert item["unsafe"] is False
    assert item["apply_ready"] is True
    assert item["apply_payload_type"] == "full_file_after_content_b64"
    assert item["apply_payload_sha256"] == "h" * 64
    assert item["apply_payload_after_size_bytes"] == 4


def test_corrupt_json_skipped_and_counted(tmp_path):
    proposal_dir = tmp_path / "proposals"
    proposal_dir.mkdir()
    _write(proposal_dir / "patch_1.json", _proposal())
    (proposal_dir / "bad.json").write_text("{bad", encoding="utf-8")

    data = build_view_data(proposal_dir=proposal_dir)

    assert data["summary"]["proposal_count"] == 1
    assert data["corrupt_proposal_count"] == 1


def test_filters_patch_id_target_status_and_since(tmp_path):
    proposal_dir = tmp_path / "proposals"
    proposal_dir.mkdir()
    _write(proposal_dir / "patch_1.json", _proposal())
    _write(
        proposal_dir / "patch_2.json",
        _proposal(
            patch_id="patch_2",
            created_at="2026-04-30T10:00:00Z",
            status="applied",
            targets=[{"path": "docs/b.md", "operation": "replace_file", "base_sha256": "1", "after_sha256_expected": "2"}],
        ),
    )

    assert [item["patch_id"] for item in build_view_data(proposal_dir=proposal_dir, patch_id="patch_1")["proposals"]] == ["patch_1"]
    assert [item["patch_id"] for item in build_view_data(proposal_dir=proposal_dir, target="docs/b.md")["proposals"]] == ["patch_2"]
    assert [item["patch_id"] for item in build_view_data(proposal_dir=proposal_dir, status="applied")["proposals"]] == ["patch_2"]
    assert [item["patch_id"] for item in build_view_data(proposal_dir=proposal_dir, since="2026-04-30T00:00:00Z")["proposals"]] == ["patch_2"]


def test_json_output_includes_expected_summary(tmp_path):
    proposal_dir = tmp_path / "proposals"
    proposal_dir.mkdir()
    _write(proposal_dir / "patch_1.json", _proposal())

    data = json.loads(render_json(build_view_data(proposal_dir=proposal_dir)))

    assert data["ok"] is True
    assert data["summary"]["proposal_count"] == 1
    assert data["summary"]["proposed_count"] == 1
    assert data["summary"]["apply_ready_count"] == 1


def test_table_output_excludes_raw_full_json(tmp_path):
    proposal_dir = tmp_path / "proposals"
    proposal_dir.mkdir()
    _write(proposal_dir / "patch_1.json", _proposal())

    table = render_table(build_view_data(proposal_dir=proposal_dir))

    assert "Patch proposals are proposal-only" in table
    assert "APPLY" in table
    assert '"patch_proposal_version"' not in table
    assert "docs/a.md" in table


def test_diff_preview_capped_by_default_and_show_diff_longer(tmp_path):
    proposal_dir = tmp_path / "proposals"
    proposal_dir.mkdir()
    long_diff = "x" * 3000
    _write(proposal_dir / "patch_1.json", _proposal(patch={"patch_sha256": "p" * 64, "patch_size": 3000, "diff": long_diff, "diff_truncated": False}))

    default = build_view_data(proposal_dir=proposal_dir)["proposals"][0]
    shown = build_view_data(proposal_dir=proposal_dir, show_diff=True)["proposals"][0]

    assert len(default["diff_preview"]) == 1000
    assert default["diff_truncated"] is True
    assert len(shown["diff_preview"]) == 3000
    assert shown["diff_truncated"] is False


def test_show_diff_still_capped(tmp_path):
    proposal_dir = tmp_path / "proposals"
    proposal_dir.mkdir()
    long_diff = "x" * 5000
    _write(proposal_dir / "patch_1.json", _proposal(patch={"patch_sha256": "p" * 64, "patch_size": 5000, "diff": long_diff, "diff_truncated": False}))

    shown = build_view_data(proposal_dir=proposal_dir, show_diff=True)["proposals"][0]

    assert len(shown["diff_preview"]) == 4000
    assert shown["diff_truncated"] is True


def test_unsafe_proposal_marked_with_reasons(tmp_path):
    proposal_dir = tmp_path / "proposals"
    proposal_dir.mkdir()
    _write(
        proposal_dir / "patch_1.json",
        _proposal(
            safety={
                "project_root_confined": False,
                "secret_path": True,
                "binary_file": True,
                "file_count": 2,
                "patch_size_ok": False,
                "target_size_ok": False,
                "symlink_safe": False,
            }
        ),
    )

    item = build_view_data(proposal_dir=proposal_dir)["proposals"][0]

    assert item["unsafe"] is True
    assert "project_root_confined_false" in item["unsafe_reasons"]
    assert "file_count_not_one" in item["unsafe_reasons"]
    assert "symlink_not_safe" in item["unsafe_reasons"]


def test_old_proposal_without_apply_payload_is_not_apply_ready(tmp_path):
    proposal_dir = tmp_path / "proposals"
    proposal_dir.mkdir()
    old = _proposal()
    old.pop("apply_payload")
    _write(proposal_dir / "patch_1.json", old)

    data = build_view_data(proposal_dir=proposal_dir)
    item = data["proposals"][0]

    assert item["apply_ready"] is False
    assert item["apply_payload_sha256"] == ""
    assert data["summary"]["apply_ready_count"] == 0
    assert data["summary"]["not_apply_ready_count"] == 1


def test_viewer_does_not_mutate_proposal_files(tmp_path):
    proposal_dir = tmp_path / "proposals"
    proposal_dir.mkdir()
    path = proposal_dir / "patch_1.json"
    _write(path, _proposal())
    before = hashlib.sha256(path.read_bytes()).hexdigest()

    _ = build_view_data(proposal_dir=proposal_dir)
    _ = render_table(build_view_data(proposal_dir=proposal_dir))
    after = hashlib.sha256(path.read_bytes()).hexdigest()

    assert before == after
