from __future__ import annotations

from backend.src.actions.artifact_verification import (
    REDACTED_PREVIEW,
    build_artifact_verification_plan,
    collect_post_artifacts,
    collect_pre_artifacts,
    detect_output_marker,
    hash_file,
    safe_project_path,
    summarize_artifact_evidence,
    verify_artifacts,
)


def _contract(task_type: str) -> dict:
    return {"task_type": task_type, "task_text": "test", "touches": {}}


def test_file_hash_unchanged_produces_no_mutation_passed(tmp_path):
    (tmp_path / ".ayex").mkdir()
    state_db = tmp_path / ".ayex/state.db"
    state_db.write_text("state", encoding="utf-8")
    contract = _contract("project_state.suggest")
    plan = build_artifact_verification_plan(contract, project_root=tmp_path)

    pre = collect_pre_artifacts(plan)
    post = collect_post_artifacts(plan)
    out = verify_artifacts(pre, post, {"status": "ok"}, contract)

    assert hash_file(state_db)
    assert out["verification_status"] == "passed"
    assert any(item["type"] == "no_mutation_check" and item["passed"] is True for item in out["evidence"])


def test_file_hash_changed_produces_failed_no_mutation(tmp_path):
    (tmp_path / ".ayex").mkdir()
    state_db = tmp_path / ".ayex/state.db"
    state_db.write_text("before", encoding="utf-8")
    contract = _contract("project_state.update")
    plan = build_artifact_verification_plan(contract, project_root=tmp_path)

    pre = collect_pre_artifacts(plan)
    state_db.write_text("after", encoding="utf-8")
    post = collect_post_artifacts(plan)
    out = verify_artifacts(pre, post, {"status": "ok"}, contract)

    assert out["verification_status"] == "failed"
    assert any(item["type"] == "no_mutation_check" and item["passed"] is False for item in out["evidence"])


def test_missing_file_evidence_is_compact_and_non_crashing(tmp_path):
    contract = _contract("project_state.suggest")
    plan = build_artifact_verification_plan(contract, project_root=tmp_path)

    pre = collect_pre_artifacts(plan)
    post = collect_post_artifacts(plan)
    out = verify_artifacts(pre, post, {"status": "ok"}, contract)

    assert out["verification_status"] == "passed"
    assert any(item["type"] == "file_exists" and item["exists"] is False for item in out["evidence"])


def test_outside_project_and_secret_paths_are_rejected(tmp_path):
    assert safe_project_path("/etc/passwd", project_root=tmp_path) is False
    assert safe_project_path(".env", project_root=tmp_path) is False
    assert safe_project_path("config/API_KEY.txt", project_root=tmp_path) is False
    assert safe_project_path("docs/readme.md", project_root=tmp_path) is True


def test_output_marker_present_and_absent():
    assert detect_output_marker("ok proposed_payload ready", "proposed_payload") is True
    assert detect_output_marker("ok", "proposed_payload") is False


def test_evidence_summary_returns_count_and_types():
    summary = summarize_artifact_evidence(
        [
            {"type": "file_exists"},
            {"type": "file_hash"},
            {"type": "file_hash"},
        ]
    )

    assert summary["verification_evidence_count"] == 3
    assert summary["verification_evidence_types"] == ["file_exists", "file_hash"]


def test_redacted_preview_is_capped_and_sanitized(tmp_path):
    contract = _contract("test_command")
    plan = build_artifact_verification_plan(contract, project_root=tmp_path)

    pre = collect_pre_artifacts(plan)
    post = collect_post_artifacts(plan)
    out = verify_artifacts(pre, post, {"status": "ok", "output": "SECRET " + ("x" * 400), "exit_code": 0}, contract)

    preview = [item for item in out["evidence"] if item["type"] == "redacted_preview"][0]["preview"]
    assert preview == REDACTED_PREVIEW


def test_file_read_output_with_passed_text_does_not_emit_test_summary(tmp_path):
    contract = _contract("file_read")
    plan = build_artifact_verification_plan(contract, project_root=tmp_path)

    pre = collect_pre_artifacts(plan)
    post = collect_post_artifacts(plan)
    out = verify_artifacts(
        pre,
        post,
        {
            "status": "ok",
            "executor_operation": "file_read",
            "executor_status": "ok",
            "output": "historical note: 74 passed",
            "exit_code": None,
        },
        contract,
    )

    evidence_types = [item["type"] for item in out["evidence"]]
    assert "test_summary" not in evidence_types
    assert "command_exit" not in evidence_types
    assert "redacted_preview" in evidence_types


def test_pytest_output_emits_test_summary_and_command_exit(tmp_path):
    contract = _contract("test_command")
    plan = build_artifact_verification_plan(contract, project_root=tmp_path)

    pre = collect_pre_artifacts(plan)
    post = collect_post_artifacts(plan)
    out = verify_artifacts(
        pre,
        post,
        {
            "status": "ok",
            "executor_operation": "pytest",
            "executor_status": "ok",
            "output": "14 passed in 0.30s",
            "exit_code": 0,
        },
        contract,
    )

    assert any(item["type"] == "test_summary" and item["passed"] == 14 for item in out["evidence"])
    assert any(item["type"] == "command_exit" and item["exit_code"] == 0 for item in out["evidence"])


def test_py_compile_result_emits_compile_summary(tmp_path):
    contract = _contract("test_command")
    plan = build_artifact_verification_plan(contract, project_root=tmp_path)

    pre = collect_pre_artifacts(plan)
    post = collect_post_artifacts(plan)
    out = verify_artifacts(
        pre,
        post,
        {
            "status": "ok",
            "executor_operation": "py_compile",
            "executor_status": "ok",
            "output": "",
            "exit_code": 0,
        },
        contract,
    )

    assert any(item["type"] == "compile_summary" and item["exit_code"] == 0 for item in out["evidence"])
    assert any(item["type"] == "command_exit" and item["exit_code"] == 0 for item in out["evidence"])


def test_file_list_with_null_exit_code_does_not_emit_command_exit(tmp_path):
    contract = _contract("file_list")
    plan = build_artifact_verification_plan(contract, project_root=tmp_path)

    pre = collect_pre_artifacts(plan)
    post = collect_post_artifacts(plan)
    out = verify_artifacts(
        pre,
        post,
        {
            "status": "ok",
            "executor_operation": "file_list",
            "executor_status": "ok",
            "output": "docs/a.md",
            "exit_code": None,
        },
        contract,
    )

    assert "command_exit" not in [item["type"] for item in out["evidence"]]
