from __future__ import annotations

import hashlib
import json
import subprocess

from scripts import operator_status
from scripts.operator_status import build_operator_status
from scripts.operator_status import main
from scripts.operator_status import render_json
from scripts.operator_status import render_table


REQUIRED_KEYS = {
    "ok",
    "read_only",
    "operator_mode_version",
    "generated_at",
    "project_status",
    "current_phase",
    "phase_filter",
    "since",
    "safety_state",
    "write_core_state",
    "recent_activity",
    "completed_milestones",
    "open_risks",
    "blocked_items",
    "next_recommended_actions",
    "confidence",
    "data_sources",
    "docs_summary",
    "git_summary",
    "integrity",
}


def _write_fixture_project(root):
    docs = root / "docs"
    docs.mkdir(parents=True)
    (docs / "operator-mode-v0-design.md").write_text("# Operator\n", encoding="utf-8")
    (docs / "patch-apply-v0-phase-3c3e-live-restore-aware-integrity-checkpoint.md").write_text("# Closed\n", encoding="utf-8")
    ayex = root / ".ayex"
    ayex.mkdir()
    (ayex / "patch_apply_events.jsonl").write_text(json.dumps({"event": "x"}) + "\n", encoding="utf-8")


def _git_result(stdout: str):
    return subprocess.CompletedProcess(args=[], returncode=0, stdout=stdout, stderr="")


def test_json_schema_contains_required_keys(tmp_path):
    _write_fixture_project(tmp_path)

    data = build_operator_status(project_root=tmp_path)

    assert REQUIRED_KEYS <= set(data)
    assert data["ok"] is True
    assert data["read_only"] is True
    assert data["operator_mode_version"] == "v0"
    assert data["integrity"] == {"checked": False, "status": "not_checked"}
    assert "checkpoint_count" in data["docs_summary"]
    assert "changed_count" in data["git_summary"]


def test_compact_output_contains_expected_headings(tmp_path):
    _write_fixture_project(tmp_path)

    table = render_table(build_operator_status(project_root=tmp_path))

    assert "AYEX-IA Operator Status" in table
    assert "Project status:" in table
    assert "Current phase:" in table
    assert "Safety state: read_only" in table
    assert "Write core:" in table
    assert "Git state:" in table
    assert "Changed files:" in table
    assert "Top areas:" in table
    assert "Latest checkpoint:" in table
    assert "Next actions:" in table


def test_output_does_not_include_absolute_project_root(tmp_path):
    _write_fixture_project(tmp_path)
    data = build_operator_status(project_root=tmp_path)

    rendered = render_json(data)
    table = render_table(data)

    assert str(tmp_path) not in rendered
    assert str(tmp_path) not in table


def test_detects_closed_core_when_checkpoint_exists(tmp_path):
    _write_fixture_project(tmp_path)

    data = build_operator_status(project_root=tmp_path)

    assert data["current_phase"] == "operator_mode_v0"
    assert data["write_core_state"] == "closed_core"
    assert "patch_apply_backup_restore_integrity_closed_core" in data["completed_milestones"]


def test_docs_summary_uses_relative_paths_and_classifies_docs(tmp_path):
    _write_fixture_project(tmp_path)
    (tmp_path / "docs" / "operator-mode-v0-phase-0c-live-smoke-checkpoint.md").write_text("# Smoke\n", encoding="utf-8")

    data = build_operator_status(project_root=tmp_path)
    docs_summary = data["docs_summary"]

    assert docs_summary["operator_design_present"] is True
    assert docs_summary["checkpoint_count"] == 3
    assert docs_summary["latest_checkpoint"].startswith("docs/")
    assert str(tmp_path) not in json.dumps(docs_summary)
    by_path = {item["path"]: item for item in docs_summary["recent_checkpoints"]}
    assert by_path["docs/operator-mode-v0-design.md"]["kind"] == "design"
    assert by_path["docs/operator-mode-v0-phase-0c-live-smoke-checkpoint.md"]["kind"] == "checkpoint"


def test_handles_missing_ayex_files(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "operator-mode-v0-design.md").write_text("# Operator\n", encoding="utf-8")

    data = build_operator_status(project_root=tmp_path)

    sources = {source["name"]: source for source in data["data_sources"]}
    assert sources["action_audit"]["available"] is False
    assert sources["patch_recovery_events"]["count"] == 0
    assert data["ok"] is True


def test_git_failure_gracefully_adds_risk(tmp_path, monkeypatch):
    _write_fixture_project(tmp_path)

    def fail_run(*_args, **_kwargs):
        raise OSError("git missing")

    monkeypatch.setattr(subprocess, "run", fail_run)
    data = build_operator_status(project_root=tmp_path)

    assert "git_status_unavailable" in data["open_risks"]
    assert data["project_status"] == "warning"


def test_git_summary_status_counts_and_top_areas(tmp_path, monkeypatch):
    _write_fixture_project(tmp_path)
    stdout = "\n".join(
        [
            " M docs/a.md",
            "A  scripts/new.py",
            " D backend/src/old.py",
            "R  backend/tests/old.py -> backend/tests/new.py",
            "?? frontend/app.tsx",
            "!! ignored.file",
        ]
    )
    monkeypatch.setattr(subprocess, "run", lambda *_args, **_kwargs: _git_result(stdout))

    data = build_operator_status(project_root=tmp_path)
    git = data["git_summary"]

    assert git["available"] is True
    assert git["changed_count"] == 6
    assert git["working_tree_state"] == "dirty"
    assert git["status_counts"] == {
        "modified": 1,
        "added": 1,
        "deleted": 1,
        "renamed": 1,
        "untracked": 1,
        "other": 1,
    }
    areas = {item["area"]: item["count"] for item in git["top_areas"]}
    assert areas["docs"] == 1
    assert areas["scripts"] == 1
    assert areas["backend/src"] == 1
    assert areas["backend/tests"] == 1
    assert areas["frontend"] == 1
    assert areas["other"] == 1
    assert "Git working tree dirty: 6 changed file(s);" in [item["summary"] for item in data["recent_activity"] if item["type"] == "git"][0]


def test_large_working_tree_adds_warning_even_when_integrity_ok(tmp_path, monkeypatch):
    _write_fixture_project(tmp_path)
    stdout = "\n".join(f" M docs/file_{index}.md" for index in range(101))
    monkeypatch.setattr(subprocess, "run", lambda *_args, **_kwargs: _git_result(stdout))

    def fake_integrity(_root):
        return {
            "checked": True,
            "status": "ok",
            "restore_aware": True,
            "issue_count": 0,
            "critical_count": 0,
            "warning_count": 0,
            "target_hash_drift_count": 0,
            "intentionally_restored_count": 1,
            "target_state_counts": {"applied": 0, "restored": 1, "drift": 0, "unknown": 0},
        }

    monkeypatch.setattr(operator_status, "_run_integrity", fake_integrity)
    data = build_operator_status(project_root=tmp_path, include_integrity=True)

    assert data["git_summary"]["changed_count"] == 101
    assert "large_working_tree_change_set" in data["open_risks"]
    assert data["project_status"] == "warning"


def test_include_integrity_false_does_not_call_integrity(tmp_path, monkeypatch):
    _write_fixture_project(tmp_path)

    def fail_integrity(_root):
        raise AssertionError("integrity should not be called")

    monkeypatch.setattr(operator_status, "_run_integrity", fail_integrity)
    data = build_operator_status(project_root=tmp_path, include_integrity=False)

    assert data["integrity"]["checked"] is False
    assert data["integrity"]["status"] == "not_checked"


def test_include_integrity_true_summarizes_safely(tmp_path, monkeypatch):
    _write_fixture_project(tmp_path)

    def fake_integrity(_root):
        return {
            "checked": True,
            "status": "ok",
            "restore_aware": True,
            "issue_count": 0,
            "critical_count": 0,
            "warning_count": 0,
            "target_hash_drift_count": 0,
            "intentionally_restored_count": 1,
            "target_state_counts": {"applied": 0, "restored": 1, "drift": 0, "unknown": 0},
        }

    monkeypatch.setattr(operator_status, "_run_integrity", fake_integrity)
    monkeypatch.setattr(subprocess, "run", lambda *_args, **_kwargs: subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr=""))
    data = build_operator_status(project_root=tmp_path, include_integrity=True)
    table = render_table(data)

    assert data["integrity"]["checked"] is True
    assert data["integrity"]["status"] == "ok"
    assert data["integrity"]["restore_aware"] is True
    assert data["integrity"]["intentionally_restored_count"] == 1
    assert data["integrity"]["target_state_counts"]["restored"] == 1
    assert data["project_status"] == "stable"
    assert "restore_aware_integrity_verified" in data["completed_milestones"]
    assert "Integrity: ok" in table
    assert "Restored targets: 1" in table
    assert "Integrity issues: 0" in table


def test_include_integrity_checker_failure_degrades_to_warning(tmp_path, monkeypatch):
    _write_fixture_project(tmp_path)

    def fake_integrity(_root):
        return {
            "checked": False,
            "status": "failed",
            "restore_aware": False,
            "issue_count": 0,
            "critical_count": 0,
            "warning_count": 0,
            "target_hash_drift_count": 0,
            "intentionally_restored_count": 0,
            "target_state_counts": {"applied": 0, "restored": 0, "drift": 0, "unknown": 0},
        }

    monkeypatch.setattr(operator_status, "_run_integrity", fake_integrity)
    data = build_operator_status(project_root=tmp_path, include_integrity=True)

    assert data["project_status"] == "warning"
    assert data["integrity"]["status"] == "failed"
    assert "integrity_failed" in data["open_risks"]


def test_include_integrity_critical_sets_project_status_critical(tmp_path, monkeypatch):
    _write_fixture_project(tmp_path)

    def fake_integrity(_root):
        return {
            "checked": True,
            "status": "critical",
            "restore_aware": True,
            "issue_count": 1,
            "critical_count": 1,
            "warning_count": 0,
            "target_hash_drift_count": 1,
            "intentionally_restored_count": 0,
            "target_state_counts": {"applied": 0, "restored": 0, "drift": 1, "unknown": 0},
        }

    monkeypatch.setattr(operator_status, "_run_integrity", fake_integrity)
    data = build_operator_status(project_root=tmp_path, include_integrity=True)

    assert data["project_status"] == "critical"
    assert "integrity_critical" in data["open_risks"]


def test_integrity_output_has_no_raw_stdout_or_sensitive_content(tmp_path, monkeypatch):
    _write_fixture_project(tmp_path)

    def fake_integrity(_root):
        return {
            "checked": True,
            "status": "warning",
            "restore_aware": True,
            "issue_count": 1,
            "critical_count": 0,
            "warning_count": 1,
            "target_hash_drift_count": 0,
            "intentionally_restored_count": 0,
            "target_state_counts": {"applied": 1, "restored": 0, "drift": 0, "unknown": 0},
        }

    monkeypatch.setattr(operator_status, "_run_integrity", fake_integrity)
    data = build_operator_status(project_root=tmp_path, include_integrity=True)
    rendered = render_json(data)
    table = render_table(data)

    assert "stdout" not in rendered
    assert "stderr" not in rendered
    assert "after_content_b64" not in rendered
    assert "diff" not in rendered
    assert "hello old" not in rendered
    assert str(tmp_path) not in rendered
    assert "stdout" not in table
    assert str(tmp_path) not in table


def test_phase_since_and_main_json(tmp_path, capsys):
    _write_fixture_project(tmp_path)

    exit_code = main(["--project-root", str(tmp_path), "--phase", "patch-core", "--since", "3d", "--json"])
    out = json.loads(capsys.readouterr().out)

    assert exit_code == 0
    assert out["phase_filter"] == "patch-core"
    assert out["current_phase"] == "patch-core"
    assert out["since"] == "3d"


def test_operator_status_does_not_mutate_fixture_files(tmp_path):
    _write_fixture_project(tmp_path)
    checkpoint = tmp_path / "docs" / "operator-mode-v0-design.md"
    event_file = tmp_path / ".ayex" / "patch_apply_events.jsonl"
    checkpoint_hash = hashlib.sha256(checkpoint.read_bytes()).hexdigest()
    event_hash = hashlib.sha256(event_file.read_bytes()).hexdigest()

    build_operator_status(project_root=tmp_path, include_integrity=False)

    assert hashlib.sha256(checkpoint.read_bytes()).hexdigest() == checkpoint_hash
    assert hashlib.sha256(event_file.read_bytes()).hexdigest() == event_hash
