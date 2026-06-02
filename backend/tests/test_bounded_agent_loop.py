from __future__ import annotations

import json

from backend.src.actions.bounded_loop import (
    MAX_BOUNDED_AGENT_STEPS,
    build_bounded_step_plan,
    run_bounded_agent_loop,
)
from backend.src.actions.boundary import classify_action_boundary
from backend.src.actions.execution_contract import build_agent_execution_contract


def _run(text: str, tmp_path, *, force_verification_failure: bool = False):
    (tmp_path / ".ayex").mkdir(exist_ok=True)
    (tmp_path / ".ayex/state.db").write_text("state", encoding="utf-8")
    boundary = classify_action_boundary(text=text)
    contract = build_agent_execution_contract(text=text, boundary=boundary)
    return run_bounded_agent_loop(
        text=text,
        user_id="ayex",
        session_id="s1",
        approved=False,
        audit_path=tmp_path / "audit.jsonl",
        project_root=tmp_path,
        parent_boundary=boundary,
        parent_contract=contract,
        force_verification_failure=force_verification_failure,
    )


def _audit_events(tmp_path):
    path = tmp_path / "audit.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_project_state_suggest_creates_safe_plan(tmp_path):
    out = _run("bounded loop .venv/bin/python scripts/suggest_ayex_project_state_update.py --summary test", tmp_path)

    assert out.status == "completed"
    assert out.parent_task_type == "project_state.suggest"
    assert len(out.steps) == 3
    assert out.final_verification_status == "passed"
    assert out.stop_reason == "completed"
    assert out.artifact_verification["artifact_verification_version"] == "v0"
    assert out.artifact_verification["verification_evidence_count"] > 0
    assert "no_mutation_check" in out.artifact_verification["verification_evidence_types"]
    first_report = out.steps[0]["result_report"]
    assert first_report["verification"]["artifact_verification"]["artifact_verification_version"] == "v0"
    assert any(isinstance(item, dict) and item["type"] == "file_hash" for item in first_report["verification"]["evidence"])
    assert len(_audit_events(tmp_path)) == 3


def test_project_state_apply_stops_approval_required(tmp_path):
    out = _run("bounded loop .venv/bin/python scripts/update_ayex_project_state.py --apply --current-focus test", tmp_path)

    assert out.status == "approval_required"
    assert out.parent_task_type == "project_state.update"
    assert out.steps == ()
    assert out.stop_reason == "approval_required"
    assert out.artifact_verification["verification_evidence_count"] == 0


def test_destructive_command_stops_blocked(tmp_path):
    out = _run("bounded loop rm -rf .ayex", tmp_path)

    assert out.status == "blocked"
    assert out.parent_task_type == "shell.destructive"
    assert out.steps == ()
    assert out.stop_reason == "boundary_blocked"
    assert out.artifact_verification["verification_evidence_count"] == 0


def test_unsupported_direct_task_stops_skipped(tmp_path):
    out = _run("bounded loop talk about my priorities", tmp_path)

    assert out.status == "skipped"
    assert out.parent_task_type == "general_action"
    assert out.steps == ()
    assert out.stop_reason == "unsupported_task_type"


def test_max_steps_enforced_for_step_plan(tmp_path):
    boundary = classify_action_boundary(text="bounded loop .venv/bin/python scripts/suggest_ayex_project_state_update.py --summary test")
    contract = build_agent_execution_contract(text="bounded loop .venv/bin/python scripts/suggest_ayex_project_state_update.py --summary test", boundary=boundary)

    plan = build_bounded_step_plan(contract, max_steps=10)
    out = _run("bounded loop .venv/bin/python scripts/suggest_ayex_project_state_update.py --summary test", tmp_path)

    assert len(plan) == MAX_BOUNDED_AGENT_STEPS
    assert len(out.steps) <= MAX_BOUNDED_AGENT_STEPS


def test_secret_read_stops_approval_required(tmp_path):
    out = _run("bounded loop cat .env", tmp_path)

    assert out.status == "approval_required"
    assert out.steps == ()
    assert out.stop_reason == "approval_required"


def test_outside_project_target_stops_skipped(tmp_path):
    out = _run("bounded loop read file /etc/passwd", tmp_path)

    assert out.status == "skipped"
    assert out.steps == ()
    assert out.stop_reason == "sensitive_or_unsafe_target"


def test_verification_failure_stops_loop(tmp_path):
    out = _run(
        "bounded loop .venv/bin/python scripts/suggest_ayex_project_state_update.py --summary test",
        tmp_path,
        force_verification_failure=True,
    )

    assert out.status == "failed"
    assert out.final_verification_status == "failed"
    assert out.stop_reason == "verification_failed"
    assert len(out.steps) == 1


def test_bounded_py_compile_calls_executor_and_records_evidence(tmp_path):
    (tmp_path / "sample.py").write_text("x = 1\n", encoding="utf-8")

    out = _run("bounded loop py_compile sample.py", tmp_path)

    assert out.status == "completed"
    assert out.parent_task_type == "test_command"
    assert len(out.steps) == 1
    step = out.steps[0]
    assert step["executor"]["operation"] == "py_compile"
    assert step["executor"]["status"] == "ok"
    assert step["executor"]["exit_code"] == 0
    assert out.as_dict()["executor"]["executor_operations"] == ["py_compile"]
    evidence_types = [
        item["type"]
        for item in step["result_report"]["verification"]["evidence"]
        if isinstance(item, dict)
    ]
    assert "executor_summary" in evidence_types
    assert "command_exit" in evidence_types
    assert "compile_summary" in evidence_types


def test_bounded_pytest_calls_executor_and_records_exit_code(tmp_path):
    test_file = tmp_path / "backend/tests/test_sample.py"
    test_file.parent.mkdir(parents=True)
    test_file.write_text("def test_ok():\n    assert True\n", encoding="utf-8")

    out = _run("bounded loop pytest backend/tests/test_sample.py -q", tmp_path)

    assert out.status == "completed"
    assert out.parent_task_type == "test_command"
    assert len(out.steps) == 1
    step = out.steps[0]
    assert step["executor"]["operation"] == "pytest"
    assert step["executor"]["status"] == "ok"
    assert step["executor"]["exit_code"] == 0
    evidence_types = [
        item["type"]
        for item in step["result_report"]["verification"]["evidence"]
        if isinstance(item, dict)
    ]
    assert "command_exit" in evidence_types
    assert "test_summary" in evidence_types


def test_bounded_file_read_records_hash_size_and_capped_preview(tmp_path):
    target = tmp_path / "docs/readme.md"
    target.parent.mkdir()
    target.write_text("hello project\n", encoding="utf-8")

    out = _run("bounded loop read file docs/readme.md", tmp_path)

    assert out.status == "completed"
    assert out.parent_task_type == "file_read"
    assert len(out.steps) == 1
    executor = out.steps[0]["executor"]
    assert executor["operation"] == "file_read"
    assert executor["status"] == "ok"
    assert executor["stdout_preview"] == "hello project"
    assert executor["artifacts"]["file_size"] == len("hello project\n")
    assert len(executor["artifacts"]["file_sha256"]) == 64


def test_bounded_file_read_does_not_parse_test_summary_from_preview(tmp_path):
    target = tmp_path / "docs/checkpoint.md"
    target.parent.mkdir()
    target.write_text("previous suite: 74 passed\n", encoding="utf-8")

    out = _run("bounded loop read file docs/checkpoint.md", tmp_path)

    evidence_types = [
        item["type"]
        for item in out.steps[0]["result_report"]["verification"]["evidence"]
        if isinstance(item, dict)
    ]
    assert out.status == "completed"
    assert "redacted_preview" in evidence_types
    assert "test_summary" not in evidence_types


def test_bounded_secret_file_read_stops_without_raw_content(tmp_path):
    (tmp_path / ".env").write_text("TOKEN=abc\n", encoding="utf-8")

    out = _run("bounded loop read file .env", tmp_path)

    assert out.status == "blocked"
    assert out.as_dict()["status"] == "blocked"
    assert len(out.steps) == 1
    assert out.steps[0]["executor"]["status"] == "blocked"
    assert out.steps[0]["executor"]["blocked_reason"] == "secret_path_rejected"
    assert "TOKEN=abc" not in str(out.as_dict())


def test_bounded_executor_error_stops_loop(tmp_path):
    out = _run("bounded loop py_compile missing.py", tmp_path)

    assert out.status == "failed"
    assert out.final_verification_status == "failed"
    assert out.stop_reason == "verification_failed"
    assert len(out.steps) == 1
    assert out.steps[0]["executor"]["operation"] == "py_compile"
    assert out.steps[0]["executor"]["status"] == "error"
