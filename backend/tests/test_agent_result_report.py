from __future__ import annotations

from backend.src.actions.boundary import classify_action_boundary
from backend.src.actions.execution_contract import build_agent_execution_contract, summarize_agent_execution_contract
from backend.src.actions.result_report import build_agent_result_report, summarize_agent_result_report


def _report(text: str, *, status: str, source: str, ok: bool, audit_logged: bool = True):
    boundary = classify_action_boundary(text=text)
    contract = build_agent_execution_contract(text=text, boundary=boundary)
    boundary_metrics = {
        **boundary.metrics(),
        **summarize_agent_execution_contract(contract),
        "audit_logged": audit_logged,
    }
    return build_agent_result_report(
        status=status,
        source=source,
        ok=ok,
        boundary_metrics=boundary_metrics,
        execution_contract=contract,
        audit_logged=audit_logged,
        tool="tool",
        used_model="model",
        latency_ms=3,
    )


def test_blocked_report_has_blocked_outcome_and_skipped_verification():
    out = _report("rm -rf .ayex", status="blocked", source="action_boundary", ok=False)

    assert out["agent_result_report_version"] == "v0"
    assert out["outcome"] == "blocked"
    assert out["verification"]["verification_status"] == "skipped"
    assert out["steps_completed"] == ["blocked_before_execution"]
    assert out["summary"] == "Action was blocked by Tool / Action Boundary."
    assert "Use a safer read-only or dry-run request." in out["next_steps"]


def test_requires_approval_report_has_not_run_verification():
    out = _report(
        ".venv/bin/python scripts/update_ayex_project_state.py --apply --current-focus test",
        status="requires_approval",
        source="action_boundary",
        ok=False,
    )

    assert out["outcome"] == "approval_required"
    assert out["verification"]["verification_status"] == "not_run"
    assert out["steps_completed"] == ["approval_contract_generated"]
    assert "approved=true" in out["next_steps"][0]


def test_direct_ok_report_has_executed_outcome_and_passed_verification():
    out = _report("normal action", status="ok", source="model_direct", ok=True)

    assert out["outcome"] == "executed"
    assert out["verification"]["verification_status"] == "passed"
    assert out["steps_completed"] == ["model_or_tool_execution_completed"]
    assert "result_status=ok" in out["verification"]["evidence"]
    assert "tool=tool" in out["verification"]["evidence"]


def test_error_report_has_failed_outcome_and_manual_review_risk():
    out = _report("normal action", status="error", source="model_direct", ok=False)

    assert out["outcome"] == "failed"
    assert out["verification"]["verification_status"] == "failed"
    assert out["steps_completed"] == ["execution_attempted"]
    assert "result_needs_manual_review" in out["remaining_risks"]


def test_report_includes_touched_files_and_state_domains_from_contract():
    out = _report(
        ".venv/bin/python scripts/update_ayex_project_state.py --apply --current-focus test",
        status="requires_approval",
        source="action_boundary",
        ok=False,
    )

    assert out["touched"]["files"] == [".ayex/state.db"]
    assert out["touched"]["state_domains"] == ["project_state"]
    summary = summarize_agent_result_report(out)
    assert summary["agent_result_report_version"] == "v0"
    assert summary["result_outcome"] == "approval_required"
    assert summary["verification_status"] == "not_run"
    assert summary["remaining_risk_count"] == len(out["remaining_risks"])


def test_report_does_not_include_raw_model_prompt_or_tool_evidence():
    out = _report("normal action", status="ok", source="model_direct", ok=True)
    rendered = str(out)

    assert "Tool kaniti" not in rendered
    assert "raw model prompt" not in rendered
    assert "EXPLICIT TOOL EVIDENCE" not in rendered
