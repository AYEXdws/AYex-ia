from __future__ import annotations

import json
import subprocess

from scripts import repo_hygiene_inventory as inv


def _git_result(stdout: str, returncode: int = 0):
    return subprocess.CompletedProcess(args=[], returncode=returncode, stdout=stdout, stderr="")


def _patch_git(monkeypatch, status_stdout: str, diff_stdout: str = ""):
    calls = []

    def fake_run(args, **_kwargs):
        calls.append(args)
        if args[-1] == "--porcelain=v1":
            return _git_result(status_stdout)
        if args[-1] == "--name-status":
            return _git_result(diff_stdout)
        raise AssertionError(f"unexpected git command: {args}")

    monkeypatch.setattr(subprocess, "run", fake_run)
    return calls


def test_parses_porcelain_statuses():
    rows = [
        inv.classify_change(" M docs/a.md"),
        inv.classify_change("A  scripts/new.py"),
        inv.classify_change(" D backend/src/old.py"),
        inv.classify_change("R  backend/tests/old.py -> backend/tests/new.py"),
        inv.classify_change("?? frontend/app.tsx"),
        inv.classify_change("!! ignored.file"),
    ]

    assert [row["status"] for row in rows] == ["modified", "added", "deleted", "renamed", "untracked", "other"]
    assert rows[3]["path"] == "backend/tests/new.py"


def test_classifies_docs_checkpoints():
    row = inv.classify_change("?? docs/operator-mode-v0-phase-0d-live-smoke-checkpoint.md")

    assert row["area"] == "docs"
    assert row["risk"] == "low"
    assert row["suggested_group"] == "docs_checkpoints"
    assert row["commit_candidate"] is True
    assert row["commit_warning"] == "untracked_review_required"


def test_classifies_backend_src_patch_runtime_high_risk():
    row = inv.classify_change(" M backend/src/actions/patch_apply.py")

    assert row["area"] == "backend/src"
    assert row["risk"] == "high"
    assert row["suggested_group"] == "patch_core_runtime"
    assert row["commit_candidate"] is True


def test_classifies_backend_tests_patch_tests():
    row = inv.classify_change(" M backend/tests/test_patch_apply.py")

    assert row["area"] == "backend/tests"
    assert row["risk"] == "medium"
    assert row["suggested_group"] == "patch_core_tests"


def test_classifies_scripts_restore_and_operator():
    restore = inv.classify_change(" M scripts/restore_patch_backup.py")
    operator = inv.classify_change(" M scripts/operator_status.py")

    assert restore["area"] == "scripts"
    assert restore["risk"] == "medium"
    assert restore["suggested_group"] == "patch_tools_scripts"
    assert operator["suggested_group"] == "operator_runtime"


def test_classifies_ayex_as_special_non_candidate():
    row = inv.classify_change(" M .ayex/patch_apply_events.jsonl")

    assert row["area"] == "ayex"
    assert row["risk"] == "special"
    assert row["suggested_group"] == "local_ayex_runtime_data"
    assert row["commit_candidate"] is False
    assert "ayex_runtime_data_review_required" in row["commit_warning"]


def test_deleted_files_require_review():
    row = inv.classify_change(" D docs/obsolete.md")

    assert row["status"] == "deleted"
    assert row["commit_candidate"] is False
    assert "deleted_file_review_required" in row["commit_warning"]


def test_untracked_unknown_requires_review_but_known_patterns_can_be_candidates():
    unknown = inv.classify_change("?? scratch.local")
    known_test = inv.classify_change("?? backend/tests/test_repo_hygiene_inventory.py")

    assert unknown["commit_candidate"] is False
    assert unknown["commit_warning"] == "untracked_review_required"
    assert known_test["commit_candidate"] is True
    assert known_test["commit_warning"] == "untracked_review_required"


def test_secret_looking_path_is_non_candidate():
    row = inv.classify_change("?? docs/private-token-note.md")

    assert row["risk"] == "special"
    assert row["commit_candidate"] is False
    assert "secret_path_review_required" in row["commit_warning"]


def test_filters_by_area_and_status(monkeypatch, tmp_path):
    _patch_git(
        monkeypatch,
        "\n".join(
            [
                " M docs/a.md",
                " M scripts/a.py",
                "?? docs/new.md",
            ]
        ),
    )

    data = inv.build_inventory(project_root=tmp_path, area="docs", status="modified")

    assert data["ok"] is True
    assert data["changed_count"] == 1
    assert data["items"][0]["path"] == "docs/a.md"


def test_limit_works(monkeypatch, tmp_path):
    _patch_git(monkeypatch, "\n".join([" M docs/a.md", " M docs/b.md", " M docs/c.md"]))

    data = inv.build_inventory(project_root=tmp_path, limit=2)

    assert data["changed_count"] == 3
    assert len(data["items"]) == 2


def test_json_excludes_absolute_paths(monkeypatch, tmp_path):
    _patch_git(monkeypatch, " M docs/a.md")

    rendered = inv.render_json(inv.build_inventory(project_root=tmp_path))

    assert str(tmp_path) not in rendered
    assert "docs/a.md" in rendered


def test_compact_output_excludes_absolute_paths(monkeypatch, tmp_path):
    _patch_git(monkeypatch, " M scripts/repo_hygiene_inventory.py")

    rendered = inv.render_table(inv.build_inventory(project_root=tmp_path))

    assert "Repo Hygiene Inventory" in rendered
    assert "Changed files: 1" in rendered
    assert str(tmp_path) not in rendered
    assert "scripts/repo_hygiene_inventory.py" in rendered


def test_no_file_content_diff_or_payload_leakage(monkeypatch, tmp_path):
    _patch_git(monkeypatch, " M docs/a.md")

    rendered = inv.render_json(inv.build_inventory(project_root=tmp_path)) + inv.render_table(inv.build_inventory(project_root=tmp_path))

    assert "after_content_b64" not in rendered
    assert "@@" not in rendered
    assert "hello old" not in rendered


def test_git_failure_handled_gracefully(monkeypatch, tmp_path):
    def fail_run(*_args, **_kwargs):
        raise OSError("git missing")

    monkeypatch.setattr(subprocess, "run", fail_run)

    data = inv.build_inventory(project_root=tmp_path)
    rendered = inv.render_table(data)

    assert data["ok"] is False
    assert data["read_only"] is True
    assert data["git_error"] == "git_status_unavailable"
    assert "Git status unavailable" in rendered


def test_summary_counts_and_diff_name_status_metadata(monkeypatch, tmp_path):
    calls = _patch_git(
        monkeypatch,
        "\n".join(
            [
                " M docs/a.md",
                " D backend/src/old.py",
                "?? backend/tests/test_new.py",
            ]
        ),
        "M\tdocs/a.md\nD\tbackend/src/old.py\n",
    )

    data = inv.build_inventory(project_root=tmp_path)
    summary = data["summary"]

    assert data["changed_count"] == 3
    assert data["diff_name_status_available"] is True
    assert data["diff_name_status_count"] == 2
    assert summary["by_status"]["modified"] == 1
    assert summary["by_status"]["deleted"] == 1
    assert summary["by_status"]["untracked"] == 1
    assert summary["by_area"]["docs"] == 1
    assert summary["by_area"]["backend/src"] == 1
    assert summary["by_area"]["backend/tests"] == 1
    assert any(call[-1] == "--name-status" for call in calls)


def test_no_mutation_of_temp_repo_fixture(monkeypatch, tmp_path):
    fixture = tmp_path / "tracked.txt"
    fixture.write_text("unchanged\n", encoding="utf-8")
    before = fixture.read_text(encoding="utf-8")
    _patch_git(monkeypatch, " M tracked.txt")

    inv.build_inventory(project_root=tmp_path)

    assert fixture.read_text(encoding="utf-8") == before
