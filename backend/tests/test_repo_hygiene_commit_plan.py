from __future__ import annotations

import json
import subprocess

from scripts import repo_hygiene_commit_plan as plan


def _item(
    path: str,
    *,
    status: str = "modified",
    area: str = "other",
    risk: str = "medium",
    suggested_group: str = "unknown_review",
    commit_candidate: bool = True,
    commit_warning: str = "",
) -> dict:
    return {
        "path": path,
        "git_status_raw": "??" if status == "untracked" else " M",
        "status": status,
        "area": area,
        "risk": risk,
        "suggested_group": suggested_group,
        "commit_candidate": commit_candidate,
        "commit_warning": commit_warning,
    }


def _inventory(items: list[dict]) -> dict:
    return {
        "ok": True,
        "read_only": True,
        "inventory_version": "v0",
        "changed_count": len(items),
        "summary": {},
        "items": items,
    }


def _groups(data: dict) -> dict[str, dict]:
    return {item["group_name"]: item for item in data["groups"]}


def _diff_check_result(stdout: str = "", returncode: int = 0):
    return subprocess.CompletedProcess(args=[], returncode=returncode, stdout=stdout, stderr="")


def _patch_clean_diff_check(monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda *_args, **_kwargs: _diff_check_result())


def test_groups_inventory_items_into_expected_groups():
    items = [
        _item("backend/src/actions/patch_apply.py", area="backend/src", risk="high"),
        _item("backend/tests/test_patch_apply.py", area="backend/tests"),
        _item("scripts/view_patch_apply_events.py", area="scripts"),
        _item("backend/src/actions/patch_recovery_events.py", area="backend/src", risk="high"),
        _item("backend/tests/test_patch_restore_cli.py", area="backend/tests"),
        _item("scripts/restore_patch_backup.py", area="scripts"),
        _item("scripts/operator_status.py", area="scripts"),
        _item("frontend/app.tsx", area="frontend"),
    ]

    data = plan.build_commit_plan(inventory_data=_inventory(items))
    groups = _groups(data)

    assert groups["patch_core_runtime"]["files"] == ["backend/src/actions/patch_apply.py"]
    assert groups["patch_core_tests"]["files"] == ["backend/tests/test_patch_apply.py"]
    assert groups["patch_tools_scripts"]["files"] == ["scripts/view_patch_apply_events.py"]
    assert groups["restore_runtime"]["files"] == ["backend/src/actions/patch_recovery_events.py"]
    assert groups["restore_tests"]["files"] == ["backend/tests/test_patch_restore_cli.py"]
    assert groups["restore_tools_scripts"]["files"] == ["scripts/restore_patch_backup.py"]
    assert groups["operator_runtime"]["files"] == ["scripts/operator_status.py"]
    assert groups["frontend"]["files"] == ["frontend/app.tsx"]


def test_ayex_goes_to_local_ayex_runtime_data():
    item = _item(
        ".ayex/patch_apply_events.jsonl",
        area="ayex",
        risk="special",
        suggested_group="local_ayex_runtime_data",
        commit_candidate=False,
        commit_warning="ayex_runtime_data_review_required",
    )

    group = _groups(plan.build_commit_plan(inventory_data=_inventory([item])))["local_ayex_runtime_data"]

    assert group["risk"] == "special"
    assert group["commit_candidate_count"] == 0
    assert "review_only_group" in group["warnings"]


def test_deleted_files_go_to_cleanup_review():
    item = _item(
        "docs/obsolete.md",
        status="deleted",
        area="docs",
        risk="low",
        commit_candidate=False,
        commit_warning="deleted_file_review_required",
    )

    group = _groups(plan.build_commit_plan(inventory_data=_inventory([item])))["cleanup_review"]

    assert group["files"] == ["docs/obsolete.md"]
    assert group["review_required_count"] == 1
    assert "contains_deleted_files" in group["warnings"]


def test_docs_checkpoints_and_repo_hygiene_docs_groups():
    checkpoint = _item("docs/operator-mode-v0-phase-0d-live-smoke-checkpoint.md", area="docs", risk="low")
    hygiene = _item("docs/repo-hygiene-v0-plan.md", area="docs", risk="low")

    groups = _groups(plan.build_commit_plan(inventory_data=_inventory([checkpoint, hygiene])))

    assert groups["docs_checkpoints"]["files"] == ["docs/operator-mode-v0-phase-0d-live-smoke-checkpoint.md"]
    assert groups["repo_hygiene_docs"]["files"] == ["docs/repo-hygiene-v0-plan.md"]


def test_operator_status_goes_to_operator_runtime():
    groups = _groups(plan.build_commit_plan(inventory_data=_inventory([_item("scripts/operator_status.py", area="scripts")])))

    assert groups["operator_runtime"]["files"] == ["scripts/operator_status.py"]


def test_repo_hygiene_inventory_goes_to_repo_hygiene_tools():
    groups = _groups(plan.build_commit_plan(inventory_data=_inventory([_item("scripts/repo_hygiene_inventory.py", area="scripts")])))

    assert groups["repo_hygiene_tools"]["files"] == ["scripts/repo_hygiene_inventory.py"]


def test_patch_src_and_restore_src_are_split():
    items = [
        _item("backend/src/actions/patch_proposal.py", area="backend/src", risk="high"),
        _item("backend/src/actions/patch_backup.py", area="backend/src", risk="high"),
    ]

    groups = _groups(plan.build_commit_plan(inventory_data=_inventory(items)))

    assert groups["patch_core_runtime"]["files"] == ["backend/src/actions/patch_proposal.py"]
    assert groups["restore_runtime"]["files"] == ["backend/src/actions/patch_backup.py"]


def test_patch_tests_and_restore_tests_are_split():
    items = [
        _item("backend/tests/test_patch_proposal.py", area="backend/tests"),
        _item("backend/tests/test_patch_restore_planner.py", area="backend/tests"),
    ]

    groups = _groups(plan.build_commit_plan(inventory_data=_inventory(items)))

    assert groups["patch_core_tests"]["files"] == ["backend/tests/test_patch_proposal.py"]
    assert groups["restore_tests"]["files"] == ["backend/tests/test_patch_restore_planner.py"]


def test_group_filter_works():
    items = [
        _item("docs/a.md", area="docs", risk="low"),
        _item("scripts/operator_status.py", area="scripts"),
    ]

    data = plan.build_commit_plan(inventory_data=_inventory(items), group="operator_runtime")

    assert [item["group_name"] for item in data["groups"]] == ["operator_runtime"]


def test_limit_per_group_works():
    items = [_item(f"docs/checkpoint_{index}.md", area="docs", risk="low") for index in range(3)]

    group = _groups(plan.build_commit_plan(inventory_data=_inventory(items), limit_per_group=2))["docs_checkpoints"]

    assert len(group["files"]) == 2
    assert "files_truncated:1" in group["warnings"]


def test_json_excludes_absolute_paths_content_diffs_and_payloads(tmp_path):
    data = plan.build_commit_plan(inventory_data=_inventory([_item("docs/a.md", area="docs", risk="low")]))

    rendered = plan.render_json(data)

    assert str(tmp_path) not in rendered
    assert "@@" not in rendered
    assert "after_content_b64" not in rendered
    assert "hello old" not in rendered


def test_compact_output_excludes_absolute_paths_content_diffs_and_payloads(tmp_path):
    data = plan.build_commit_plan(inventory_data=_inventory([_item("scripts/repo_hygiene_commit_plan.py", area="scripts")]))

    rendered = plan.render_table(data)

    assert "Repo Hygiene Commit Plan" in rendered
    assert "repo_hygiene_tools" in rendered
    assert str(tmp_path) not in rendered
    assert "@@" not in rendered
    assert "after_content_b64" not in rendered
    assert "hello old" not in rendered


def test_read_only_true_and_diff_check_clean_has_no_repo_level_warning(monkeypatch):
    _patch_clean_diff_check(monkeypatch)

    data = plan.build_commit_plan(inventory_data=_inventory([]))

    assert data["read_only"] is True
    assert data["repo_level_warnings"] == []
    assert data["summary"]["repo_level_warning_count"] == 0


def test_diff_check_failure_adds_safe_warning(monkeypatch, tmp_path):
    absolute = tmp_path / "backend/tests/test_intel_route.py"
    stdout = f"{absolute}:184: new blank line at EOF\n+raw content should not be included\n@@ diff hunk"
    monkeypatch.setattr(subprocess, "run", lambda *_args, **_kwargs: _diff_check_result(stdout=stdout, returncode=2))

    data = plan.build_commit_plan(project_root=tmp_path, inventory_data=_inventory([]))
    rendered = plan.render_json(data) + plan.render_table(data)

    assert data["repo_level_warnings"] == ["repo_wide_diff_check_failed: test_intel_route.py:184"]
    assert data["summary"]["repo_level_warning_count"] == 1
    assert str(tmp_path) not in rendered
    assert "raw content should not be included" not in rendered
    assert "@@" not in rendered


def test_diff_check_unavailable_degrades_safely(monkeypatch):
    def fail_run(*_args, **_kwargs):
        raise OSError("git unavailable")

    monkeypatch.setattr(subprocess, "run", fail_run)

    data = plan.build_commit_plan(inventory_data=_inventory([]))

    assert data["repo_level_warnings"] == ["repo_wide_diff_check_unavailable"]
    assert data["summary"]["repo_level_warning_count"] == 1


def test_no_mutation_of_temp_repo_fixture(tmp_path):
    fixture = tmp_path / "file.txt"
    fixture.write_text("unchanged\n", encoding="utf-8")
    before = fixture.read_text(encoding="utf-8")

    plan.build_commit_plan(inventory_data=_inventory([_item("docs/a.md", area="docs", risk="low")]))

    assert fixture.read_text(encoding="utf-8") == before


def test_include_review_only_false_removes_review_groups():
    items = [
        _item("scratch.txt", commit_candidate=False, commit_warning="untracked_review_required"),
        _item(".ayex/action_audit.jsonl", area="ayex", risk="special", commit_candidate=False, commit_warning="ayex_runtime_data_review_required"),
    ]

    data = plan.build_commit_plan(inventory_data=_inventory(items), include_review_only=False)

    assert data["groups"] == []


def test_render_json_is_valid_json():
    data = plan.build_commit_plan(inventory_data=_inventory([_item("docs/a.md", area="docs", risk="low")]))

    assert json.loads(plan.render_json(data))["commit_plan_version"] == "v0"
