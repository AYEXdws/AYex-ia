from __future__ import annotations


AGENT_RESULT_REPORT_VERSION = "v0"


def build_agent_result_report(
    *,
    status: str,
    source: str,
    ok: bool,
    boundary_metrics: dict,
    execution_contract: dict | None,
    audit_logged: bool = False,
    audit_event_id: str = "",
    tool: str = "",
    used_model: str = "",
    latency_ms=None,
) -> dict:
    contract = execution_contract if isinstance(execution_contract, dict) else {}
    outcome = _outcome(status=status, source=source, ok=ok, boundary_metrics=boundary_metrics, contract=contract)
    verification_status = _verification_status(outcome)
    touched = _touched(contract)
    remaining_risks = _remaining_risks(contract, outcome)
    return {
        "agent_result_report_version": AGENT_RESULT_REPORT_VERSION,
        "status": str(status or ""),
        "outcome": outcome,
        "task_type": str(contract.get("task_type") or boundary_metrics.get("task_type") or ""),
        "execution_mode": str(contract.get("execution_mode") or boundary_metrics.get("execution_mode") or ""),
        "boundary_decision": str(boundary_metrics.get("boundary_decision") or ""),
        "summary": _summary(outcome),
        "steps_planned": list(contract.get("intended_steps") or []),
        "steps_completed": _steps_completed(outcome),
        "touched": touched,
        "verification": {
            "verification_status": verification_status,
            "checks": _verification_checks(contract, outcome),
            "evidence": _verification_evidence(
                outcome=outcome,
                status=status,
                tool=tool,
                used_model=used_model,
                latency_ms=latency_ms,
                boundary_metrics=boundary_metrics,
            ),
        },
        "audit": {
            "audit_logged": bool(audit_logged),
            "audit_event_id": str(audit_event_id or ""),
        },
        "approval": {
            "required": bool(boundary_metrics.get("approval_required", contract.get("approval", {}).get("required", False))),
            "approval_id": str(boundary_metrics.get("approval_id") or ""),
            "validated": bool(boundary_metrics.get("approval_validated", False)),
            "status": str(boundary_metrics.get("approval_status") or ""),
            "failure_reason": str(boundary_metrics.get("approval_failure_reason") or ""),
            "purpose": str(boundary_metrics.get("approval_purpose") or ""),
            "approved_operation": str(boundary_metrics.get("approved_operation_operation") or ""),
            "approval_patch_id": str(boundary_metrics.get("approval_patch_id") or ""),
            "approval_patch_sha256": str(boundary_metrics.get("approval_patch_sha256") or ""),
            "approval_apply_payload_sha256": str(boundary_metrics.get("approval_apply_payload_sha256") or ""),
            "approval_patch_targets": list(boundary_metrics.get("approval_patch_targets") or []),
        },
        "remaining_risks": remaining_risks,
        "next_steps": _next_steps(outcome),
    }


def summarize_agent_result_report(report: dict) -> dict:
    remaining_risks = report.get("remaining_risks") if isinstance(report.get("remaining_risks"), list) else []
    verification = report.get("verification") if isinstance(report.get("verification"), dict) else {}
    return {
        "agent_result_report_version": report.get("agent_result_report_version", AGENT_RESULT_REPORT_VERSION),
        "result_outcome": report.get("outcome", ""),
        "verification_status": verification.get("verification_status", ""),
        "remaining_risk_count": len(remaining_risks),
    }


def _outcome(*, status: str, source: str, ok: bool, boundary_metrics: dict, contract: dict) -> str:
    boundary_decision = str(boundary_metrics.get("boundary_decision") or "")
    if status == "blocked" or boundary_decision == "blocked":
        return "blocked"
    if status == "requires_approval":
        return "approval_required"
    if status == "ok" and ok and boundary_metrics.get("already_applied"):
        return "already_applied"
    if status == "ok" and ok and boundary_metrics.get("patch_apply_preflight") and not boundary_metrics.get("patch_apply_executed"):
        return "preflight_passed"
    if boundary_metrics.get("manual_review_required"):
        return "manual_review_required"
    if status == "ok" and ok:
        return "executed"
    if source == "guard" or not str(contract.get("task_text") or "").strip():
        return "skipped"
    if status == "error":
        return "failed"
    return "failed"


def _verification_status(outcome: str) -> str:
    if outcome in {"executed", "preflight_passed", "already_applied"}:
        return "passed"
    if outcome == "manual_review_required":
        return "failed"
    if outcome == "approval_required":
        return "not_run"
    if outcome in {"blocked", "skipped"}:
        return "skipped"
    return "failed"


def _summary(outcome: str) -> str:
    if outcome == "blocked":
        return "Action was blocked by Tool / Action Boundary."
    if outcome == "approval_required":
        return "Action requires explicit approval before execution."
    if outcome == "executed":
        return "Action completed."
    if outcome == "preflight_passed":
        return "Patch apply preflight passed. No patch was applied."
    if outcome == "already_applied":
        return "Patch already appears applied. No patch was written."
    if outcome == "manual_review_required":
        return "Patch apply needs manual review after partial execution."
    if outcome == "skipped":
        return "Action was skipped before execution."
    return "Action failed or returned an error."


def _steps_completed(outcome: str) -> list[str]:
    if outcome == "blocked":
        return ["blocked_before_execution"]
    if outcome == "approval_required":
        return ["approval_contract_generated"]
    if outcome == "executed":
        return ["model_or_tool_execution_completed"]
    if outcome == "preflight_passed":
        return ["patch_apply_preflight_completed", "no_patch_applied"]
    if outcome == "already_applied":
        return ["patch_apply_detected_already_applied", "no_patch_written"]
    if outcome == "manual_review_required":
        return ["execution_attempted", "manual_review_required"]
    if outcome == "skipped":
        return ["skipped_before_execution"]
    return ["execution_attempted"]


def _touched(contract: dict) -> dict:
    touches = contract.get("touches") if isinstance(contract.get("touches"), dict) else {}
    return {
        "files": list(touches.get("files") or []),
        "state_domains": list(touches.get("state_domains") or []),
        "external_services": list(touches.get("external_services") or []),
        "devices": list(touches.get("devices") or []),
        "secrets": list(touches.get("secrets") or []),
    }


def _verification_checks(contract: dict, outcome: str) -> list[str]:
    if outcome in {"blocked", "approval_required", "executed", "preflight_passed", "already_applied", "manual_review_required"}:
        return list(contract.get("verification_plan") or [])
    if outcome == "skipped":
        return ["confirm_no_execution_occurred"]
    return ["action_returned_error"]


def _verification_evidence(*, outcome: str, status: str, tool: str, used_model: str, latency_ms, boundary_metrics: dict) -> list[str]:
    if outcome in {"executed", "preflight_passed", "already_applied", "manual_review_required"}:
        evidence = [f"result_status={status}"]
        if boundary_metrics.get("patch_approval_create"):
            if boundary_metrics.get("proposal_loaded"):
                evidence.append("proposal_loaded")
            if boundary_metrics.get("patch_binding_validated"):
                evidence.append("patch_binding_validated")
            if boundary_metrics.get("approval_created"):
                evidence.append("approval_created")
            evidence.append(f"patch_apply_executed={str(bool(boundary_metrics.get('patch_apply_executed', False))).lower()}")
        if boundary_metrics.get("patch_apply_preflight"):
            for key in (
                "proposal_loaded",
                "apply_payload_validated",
                "patch_binding_validated",
                "approval_validated",
                "target_read",
                "base_hash_matched",
                "after_payload_hash_validated",
                "backup_created",
                "backup_verified",
                "atomic_write_completed",
                "after_hash_verified",
                "approval_marked_used",
                "apply_event_appended",
            ):
                if boundary_metrics.get(key):
                    evidence.append(key)
            evidence.append(f"patch_apply_executed={str(bool(boundary_metrics.get('patch_apply_executed', False))).lower()}")
        if tool:
            evidence.append(f"tool={tool}")
        if used_model:
            evidence.append(f"used_model={used_model}")
        if latency_ms is not None:
            evidence.append(f"latency_ms={latency_ms}")
        return evidence
    return []


def _remaining_risks(contract: dict, outcome: str) -> list[str]:
    risks = list(contract.get("risk_notes") or [])
    if outcome == "failed":
        risks.append("result_needs_manual_review")
    if outcome == "skipped":
        risks.append("request_was_not_executed")
    seen = set()
    out = []
    for risk in risks:
        if risk not in seen:
            seen.add(risk)
            out.append(str(risk))
    return out


def _next_steps(outcome: str) -> list[str]:
    if outcome == "blocked":
        return ["Use a safer read-only or dry-run request."]
    if outcome == "approval_required":
        return ["Review the approval contract and repeat the exact request with approved=true if acceptable."]
    if outcome == "failed":
        return ["Review the error and decide whether to retry with a narrower request."]
    if outcome == "skipped":
        return ["Provide a non-empty allowed action request."]
    return []
