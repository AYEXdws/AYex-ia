from __future__ import annotations

import base64
import json

import pytest

from backend.src.actions.patch_proposal import (
    MAX_PATCH_SIZE_BYTES,
    MAX_TARGET_SIZE_BYTES,
    PatchProposalError,
    apply_payload_sha256,
    build_patch_proposal,
    sha256_bytes,
    sha256_text,
    write_patch_proposal,
)
from scripts.create_patch_proposal import main


def test_dry_run_does_not_write_proposal_file(tmp_path):
    target = tmp_path / "docs/a.md"
    target.parent.mkdir()
    target.write_text("before\n", encoding="utf-8")
    proposal_dir = tmp_path / "proposals"

    code = main(
        [
            "--target",
            "docs/a.md",
            "--replacement-text",
            "after\n",
            "--project-root",
            str(tmp_path),
            "--proposal-dir",
            str(proposal_dir),
        ]
    )

    assert code == 0
    assert target.read_text(encoding="utf-8") == "before\n"
    assert not proposal_dir.exists()


def test_write_proposal_writes_file_but_does_not_modify_target(tmp_path):
    target = tmp_path / "docs/a.md"
    target.parent.mkdir()
    target.write_text("before\n", encoding="utf-8")
    proposal_dir = tmp_path / "proposals"

    code = main(
        [
            "--target",
            "docs/a.md",
            "--replacement-text",
            "after\n",
            "--project-root",
            str(tmp_path),
            "--proposal-dir",
            str(proposal_dir),
            "--write-proposal",
        ]
    )

    assert code == 0
    assert target.read_text(encoding="utf-8") == "before\n"
    files = list(proposal_dir.glob("patch_*.json"))
    assert len(files) == 1
    saved = json.loads(files[0].read_text(encoding="utf-8"))
    assert saved["status"] == "proposed"
    assert saved["apply_payload"]["apply_payload_version"] == "v0"


def test_hashes_computed_correctly_and_diff_generated(tmp_path):
    target = tmp_path / "src/app.py"
    target.parent.mkdir()
    target.write_text("x = 1\n", encoding="utf-8")

    proposal = build_patch_proposal(
        target="src/app.py",
        replacement_text="x = 2\n",
        project_root=tmp_path,
        patch_id="patch_test",
    )

    row = proposal["targets"][0]
    assert row["base_sha256"] == sha256_bytes(b"x = 1\n")
    assert row["after_sha256_expected"] == sha256_text("x = 2\n")
    assert proposal["patch"]["patch_sha256"]
    assert "-x = 1" in proposal["patch"]["diff"]
    assert "+x = 2" in proposal["patch"]["diff"]
    payload = proposal["apply_payload"]
    decoded = base64.b64decode(payload["after_content_b64"]).decode("utf-8")
    assert decoded == "x = 2\n"
    assert payload["target_path"] == "src/app.py"
    assert payload["base_sha256"] == row["base_sha256"]
    assert payload["after_sha256_expected"] == row["after_sha256_expected"]
    assert payload["after_size_bytes"] == len("x = 2\n".encode("utf-8"))
    assert payload["apply_payload_sha256"] == apply_payload_sha256(payload)


def test_patch_hash_stable_for_same_inputs(tmp_path):
    target = tmp_path / "src/app.py"
    target.parent.mkdir()
    target.write_text("x = 1\n", encoding="utf-8")

    left = build_patch_proposal(target="src/app.py", replacement_text="x = 2\n", project_root=tmp_path, patch_id="patch_same")
    right = build_patch_proposal(target="src/app.py", replacement_text="x = 2\n", project_root=tmp_path, patch_id="patch_same")

    assert left["patch"]["patch_sha256"] == right["patch"]["patch_sha256"]
    assert left["apply_payload"]["apply_payload_sha256"] == right["apply_payload"]["apply_payload_sha256"]


def test_apply_payload_hash_changes_with_after_content(tmp_path):
    target = tmp_path / "src/app.py"
    target.parent.mkdir()
    target.write_text("x = 1\n", encoding="utf-8")

    left = build_patch_proposal(target="src/app.py", replacement_text="x = 2\n", project_root=tmp_path, patch_id="patch_same")
    right = build_patch_proposal(target="src/app.py", replacement_text="x = 3\n", project_root=tmp_path, patch_id="patch_same")

    assert left["apply_payload"]["apply_payload_sha256"] != right["apply_payload"]["apply_payload_sha256"]


def test_find_replace_requires_exact_single_match(tmp_path):
    target = tmp_path / "src/app.py"
    target.parent.mkdir()
    target.write_text("x\nx\n", encoding="utf-8")

    with pytest.raises(PatchProposalError, match="find_replace_requires_exact_single_match"):
        build_patch_proposal(target="src/app.py", find="x", replace="y", project_root=tmp_path)

    target.write_text("x\n", encoding="utf-8")
    proposal = build_patch_proposal(target="src/app.py", find="x", replace="y", project_root=tmp_path)
    assert proposal["targets"][0]["operation"] == "find_replace"
    assert "+y" in proposal["patch"]["diff"]
    assert base64.b64decode(proposal["apply_payload"]["after_content_b64"]).decode("utf-8") == "y\n"


def test_full_replacement_apply_payload_stores_final_after_content(tmp_path):
    target = tmp_path / "src/app.py"
    target.parent.mkdir()
    target.write_text("before\n", encoding="utf-8")

    proposal = build_patch_proposal(target="src/app.py", replacement_text="after\n", project_root=tmp_path)

    assert proposal["targets"][0]["operation"] == "replace_file"
    assert base64.b64decode(proposal["apply_payload"]["after_content_b64"]).decode("utf-8") == "after\n"


def test_rejects_missing_absolute_traversal_and_outside_targets(tmp_path):
    with pytest.raises(PatchProposalError, match="target_file_not_found"):
        build_patch_proposal(target="missing.txt", replacement_text="x", project_root=tmp_path)
    with pytest.raises(PatchProposalError, match="absolute_path_rejected"):
        build_patch_proposal(target="/etc/passwd", replacement_text="x", project_root=tmp_path)
    with pytest.raises(PatchProposalError, match="path_traversal_rejected"):
        build_patch_proposal(target="../outside.txt", replacement_text="x", project_root=tmp_path)


def test_rejects_secret_path(tmp_path):
    target = tmp_path / ".env"
    target.write_text("TOKEN=x\n", encoding="utf-8")

    with pytest.raises(PatchProposalError, match="secret_path_rejected"):
        build_patch_proposal(target=".env", replacement_text="TOKEN=y\n", project_root=tmp_path)


def test_rejects_binary_file(tmp_path):
    target = tmp_path / "data.bin"
    target.write_bytes(b"abc\x00def")

    with pytest.raises(PatchProposalError, match="binary_file_rejected"):
        build_patch_proposal(target="data.bin", replacement_text="x", project_root=tmp_path)


def test_rejects_symlink_escape(tmp_path):
    outside = tmp_path / "outside.txt"
    outside.write_text("x", encoding="utf-8")
    link = tmp_path / "link.txt"
    link.symlink_to(outside)

    with pytest.raises(PatchProposalError, match="symlink_target_rejected|outside_project_root_rejected"):
        build_patch_proposal(target="link.txt", replacement_text="y", project_root=tmp_path)


def test_rejects_target_over_size_cap(tmp_path):
    target = tmp_path / "big.txt"
    target.write_text("a" * (MAX_TARGET_SIZE_BYTES + 1), encoding="utf-8")

    with pytest.raises(PatchProposalError, match="target_size_over_limit"):
        build_patch_proposal(target="big.txt", replacement_text="small", project_root=tmp_path)


def test_rejects_patch_over_size_cap(tmp_path):
    target = tmp_path / "small.txt"
    target.write_text("a\n", encoding="utf-8")

    with pytest.raises(PatchProposalError, match="patch_size_over_limit"):
        build_patch_proposal(target="small.txt", replacement_text="b" * (MAX_PATCH_SIZE_BYTES + 100), project_root=tmp_path)


def test_proposal_json_does_not_contain_unrelated_raw_data(tmp_path):
    target = tmp_path / "a.txt"
    target.write_text("before\n", encoding="utf-8")
    proposal = build_patch_proposal(target="a.txt", replacement_text="after\n", project_root=tmp_path, reason="test")
    path = write_patch_proposal(proposal, tmp_path / "proposals")
    raw = path.read_text(encoding="utf-8")

    assert "approval_signature" not in raw
    assert "action_audit" not in raw
    assert "unrelated" not in raw
    assert "raw_prompt" not in raw


def test_output_compact_json_has_expected_fields(tmp_path, capsys):
    target = tmp_path / "a.txt"
    target.write_text("before\n", encoding="utf-8")

    code = main(
        [
            "--target",
            "a.txt",
            "--replacement-text",
            "after\n",
            "--project-root",
            str(tmp_path),
            "--proposal-dir",
            str(tmp_path / "proposals"),
        ]
    )
    out = json.loads(capsys.readouterr().out)

    assert code == 0
    assert out["ok"] is True
    assert out["dry_run"] is True
    assert out["would_write_proposal"] is True
    assert out["proposal_written"] is False
    assert out["patch_id"].startswith("patch_")
    assert out["base_sha256"]
    assert out["after_sha256_expected"]
    assert out["patch_sha256"]
    assert out["diff_preview"]
