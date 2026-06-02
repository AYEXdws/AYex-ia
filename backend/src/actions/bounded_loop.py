from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from backend.src.actions.audit_log import append_action_audit_event, build_action_audit_event
from backend.src.actions.artifact_verification import (
    ARTIFACT_VERIFICATION_VERSION,
    build_artifact_verification_plan,
    collect_post_artifacts,
    collect_pre_artifacts,
    summarize_artifact_evidence,
    verify_artifacts,
)
from backend.src.actions.boundary import BLOCKED, CONFIRMATION_REQUIRED, ActionBoundaryDecision, classify_action_boundary
from backend.src.actions.bounded_executor import EXECUTOR_VERSION, parse_bounded_executor_request, run_bounded_executor
from backend.src.actions.execution_contract import build_agent_execution_contract
from backend.src.actions.result_report import build_agent_result_report


BOUNDED_LOOP_VERSION = "v0"
MAX_BOUNDED_AGENT_STEPS = 3
BOUNDED_LOOP_TRIGGERS = ("bounded loop", "bounded_loop")
SUPPORTED_DIRECT_TASK_TYPES = {
    "project_state.suggest",
    "project_state.update",
    "test_command",
    "file_read",
    "file_list",
    "planning",
}


@dataclass(frozen=True)
class BoundedAgentLoopResult:
    version: str
    status: str
    parent_task_type: str
    steps: tuple[dict, ...]
    final_verification_status: str
    stop_reason: str
    remaining_risks: tuple[str, ...]
    audit_event_ids: tuple[str, ...]
    artifact_verification: dict

    def as_dict(self) -> dict:
        executor_steps = [step.get("executor") for step in self.steps if step.get("executor")]
        return {
            "version": self.version,
            "status": self.status,
            "parent_task_type": self.parent_task_type,
            "steps": list(self.steps),
            "final_verification_status": self.final_verification_status,
            "stop_reason": self.stop_reason,
            "remaining_risks": list(self.remaining_risks),
            "audit_event_ids": list(self.audit_event_ids),
            "artifact_verification": self.artifact_verification,
            "executor": {
                "executor_version": EXECUTOR_VERSION,
                "executor_operations": [step.get("operation", "") for step in executor_steps],
                "executor_statuses": [step.get("status", "") for step in executor_steps],
            },
        }


def is_bounded_loop_request(text: str) -> bool:
    low = str(text or "").lower()
    return any(trigger in low for trigger in BOUNDED_LOOP_TRIGGERS)


def run_bounded_agent_loop(
    *,
    text: str,
    user_id: str,
    session_id: str,
    approved: bool,
    audit_path: str | Path,
    project_root: str | Path = ".",
    parent_boundary: ActionBoundaryDecision | None = None,
    parent_contract: dict | None = None,
    force_verification_failure: bool = False,
) -> BoundedAgentLoopResult:
    boundary = parent_boundary or classify_action_boundary(text=text, approved=approved)
    contract = parent_contract or build_agent_execution_contract(text=text, boundary=boundary, approved=approved)
    parent_task_type = str(contract.get("task_type") or "")

    if boundary.decision == BLOCKED:
        return _stopped_result(parent_task_type=parent_task_type, status="blocked", stop_reason="boundary_blocked")
    if boundary.decision == CONFIRMATION_REQUIRED or contract.get("approval", {}).get("required"):
        return _stopped_result(parent_task_type=parent_task_type, status="approval_required", stop_reason="approval_required")
    if parent_task_type not in SUPPORTED_DIRECT_TASK_TYPES:
        return _stopped_result(parent_task_type=parent_task_type, status="skipped", stop_reason="unsupported_task_type")
    if _has_disallowed_target(contract, text):
        return _stopped_result(parent_task_type=parent_task_type, status="skipped", stop_reason="sensitive_or_unsafe_target")
    executor_request = parse_bounded_executor_request(text)
    if isinstance(executor_request, dict) and executor_request.get("status") == "blocked":
        return _stopped_result(parent_task_type=parent_task_type, status="blocked", stop_reason=str(executor_request.get("blocked_reason") or "executor_request_blocked"))

    planned_steps = build_bounded_step_plan(contract)
    if not planned_steps:
        return _stopped_result(parent_task_type=parent_task_type, status="skipped", stop_reason="no_steps_planned")

    steps: list[dict] = []
    audit_event_ids: list[str] = []
    remaining_risks: list[str] = []
    artifact_evidence: list[dict] = []
    stop_reason = ""
    status = "completed"
    final_verification_status = "passed"
    executor_has_run = False

    for index, planned in enumerate(planned_steps, start=1):
        step_text = f"{text}\n\nbounded_loop_step:{planned['name']}"
        step_boundary = classify_action_boundary(text=step_text, approved=approved)
        step_contract = build_agent_execution_contract(text=step_text, boundary=step_boundary, approved=approved)
        artifact_plan = build_artifact_verification_plan(step_contract, project_root=project_root)
        pre_artifacts = collect_pre_artifacts(artifact_plan)
        step_status = "ok"
        if step_boundary.decision == BLOCKED:
            step_status = "blocked"
        elif step_boundary.decision == CONFIRMATION_REQUIRED or step_contract.get("approval", {}).get("required"):
            step_status = "requires_approval"
        executor_result = None
        if index == 1 and executor_request and step_status == "ok":
            executor_result = run_bounded_executor(executor_request, project_root=project_root)
            executor_has_run = True
            if executor_result["status"] == "blocked":
                step_status = "blocked"
            elif executor_result["status"] == "error":
                step_status = "error"

        verified = verify_bounded_step_result(planned, step_status=step_status, force_failure=force_verification_failure)
        if not verified and step_status == "ok":
            step_status = "error"
        result_report = build_agent_result_report(
            status=step_status,
            source="bounded_agent_loop",
            ok=step_status == "ok",
            boundary_metrics={
                **step_boundary.metrics(),
                "audit_logged": False,
            },
            execution_contract=step_contract,
        )
        post_artifacts = collect_post_artifacts(artifact_plan)
        artifact_result = {"status": step_status}
        if executor_result:
            artifact_result = {
                "status": step_status,
                "executor_operation": executor_result.get("operation", ""),
                "executor_status": executor_result.get("status", ""),
                "output": "\n".join(
                    part
                    for part in (
                        executor_result.get("stdout_preview", ""),
                        executor_result.get("stderr_preview", ""),
                    )
                    if part
                ),
                "exit_code": executor_result.get("exit_code"),
            }
        artifact_verification = verify_artifacts(
            pre_artifacts,
            post_artifacts,
            artifact_result,
            step_contract,
        )
        executor_summary = _executor_summary(executor_result) if executor_result else {}
        if executor_summary:
            result_report["verification"]["evidence"].append({"type": "executor_summary", **executor_summary})
        if artifact_verification["evidence"]:
            result_report["verification"]["evidence"].extend(artifact_verification["evidence"])
            result_report["verification"]["checks"].extend(artifact_verification["checks"])
            result_report["verification"]["artifact_verification"] = artifact_verification["summary"]
            artifact_evidence.extend(artifact_verification["evidence"])
            if artifact_verification["verification_status"] == "failed":
                result_report["verification"]["verification_status"] = "failed"
                verified = False
                if step_status == "ok":
                    step_status = "error"
                    result_report["status"] = "error"
                    result_report["outcome"] = "failed"
                    result_report["summary"] = "Action failed or returned an error."
        audit_event_id = _append_step_audit(
            audit_path=audit_path,
            user_id=user_id,
            session_id=session_id,
            text=step_text,
            approved=approved,
            boundary=step_boundary,
            execution_contract=step_contract,
            result_report=result_report,
        )
        if audit_event_id:
            result_report["audit"]["audit_logged"] = True
            result_report["audit"]["audit_event_id"] = audit_event_id
            audit_event_ids.append(audit_event_id)

        step_record = {
            "index": index,
            "name": planned["name"],
            "status": step_status,
            "boundary": {
                "decision": step_boundary.decision,
                "scope": step_boundary.scope,
                "risk": step_boundary.risk,
                "reason": step_boundary.reason,
            },
            "execution_contract": step_contract,
            "result_report": result_report,
            "verification_status": "passed" if verified and step_status == "ok" else result_report["verification"]["verification_status"],
            "audit_event_id": audit_event_id,
        }
        if executor_summary:
            step_record["executor"] = executor_summary
        steps.append(step_record)
        remaining_risks.extend(result_report.get("remaining_risks") or [])

        if step_boundary.decision == BLOCKED:
            status = "blocked"
            final_verification_status = "skipped"
            stop_reason = "step_blocked"
            break
        if step_status == "blocked":
            status = "blocked"
            final_verification_status = "skipped"
            stop_reason = "executor_blocked"
            break
        if step_boundary.decision == CONFIRMATION_REQUIRED or step_status == "requires_approval":
            status = "approval_required"
            final_verification_status = "not_run"
            stop_reason = "step_requires_approval"
            break
        if step_status == "error" or not verified:
            status = "failed"
            final_verification_status = "failed"
            stop_reason = "verification_failed"
            break
        if index >= MAX_BOUNDED_AGENT_STEPS and index < len(planned_steps):
            status = "stopped"
            final_verification_status = "passed"
            stop_reason = "max_steps_reached"
            break
        if executor_request and executor_has_run and parent_task_type in {"test_command", "file_read", "file_list"}:
            stop_reason = "completed"
            break

    if not stop_reason:
        stop_reason = "completed"
    artifact_summary = summarize_artifact_evidence(artifact_evidence)
    return BoundedAgentLoopResult(
        version=BOUNDED_LOOP_VERSION,
        status=status,
        parent_task_type=parent_task_type,
        steps=tuple(steps),
        final_verification_status=final_verification_status,
        stop_reason=stop_reason,
        remaining_risks=tuple(_dedupe(remaining_risks)),
        audit_event_ids=tuple(audit_event_ids),
        artifact_verification=artifact_summary,
    )


def build_bounded_step_plan(contract: dict, max_steps: int = MAX_BOUNDED_AGENT_STEPS) -> tuple[dict, ...]:
    task_type = str(contract.get("task_type") or "")
    if task_type == "project_state.suggest":
        steps = (
            {"name": "validate_project_state_suggestion_is_dry_run"},
            {"name": "prepare_reviewable_project_state_suggestion"},
            {"name": "report_no_state_mutation"},
        )
    elif task_type == "project_state.update":
        steps = (
            {"name": "validate_project_state_update_is_dry_run"},
            {"name": "prepare_update_dry_run_summary"},
            {"name": "report_no_state_mutation"},
        )
    elif task_type == "test_command":
        steps = (
            {"name": "validate_test_command_is_allowed"},
            {"name": "prepare_test_command_execution_plan"},
            {"name": "report_test_command_verification_requirements"},
        )
    elif task_type in {"file_read", "file_list"}:
        steps = (
            {"name": "validate_project_scoped_read"},
            {"name": "prepare_read_only_result_plan"},
            {"name": "report_no_mutation"},
        )
    elif task_type == "planning":
        steps = (
            {"name": "produce_plan_only"},
            {"name": "report_no_mutation"},
        )
    else:
        return ()
    return tuple(steps[: min(max_steps, MAX_BOUNDED_AGENT_STEPS)])


def verify_bounded_step_result(step: dict, *, step_status: str, force_failure: bool = False) -> bool:
    if force_failure:
        return False
    if step_status != "ok":
        return False
    name = str(step.get("name") or "")
    return bool(name)


def _append_step_audit(
    *,
    audit_path: str | Path,
    user_id: str,
    session_id: str,
    text: str,
    approved: bool,
    boundary: ActionBoundaryDecision,
    execution_contract: dict,
    result_report: dict,
) -> str:
    try:
        event = build_action_audit_event(
            user_id=user_id,
            session_id=session_id,
            text=text,
            approved=approved,
            boundary_metrics=boundary.metrics(),
            execution_contract=execution_contract,
            result={
                "status": result_report["status"],
                "source": "bounded_agent_loop",
                "ok": result_report["outcome"] == "executed",
            },
        )
        append_action_audit_event(audit_path, event)
        return str(event.get("event_id") or "")
    except Exception:
        return ""


def _has_disallowed_target(contract: dict, text: str) -> bool:
    touches = contract.get("touches") if isinstance(contract.get("touches"), dict) else {}
    low = str(text or "").lower()
    outside_project_markers = ("/etc/", "/var/", "/usr/", "/bin/", "/sbin/", "/private/", ".ssh", ".aws")
    mentions_outside_project = any(low.startswith(marker) or f" {marker}" in low for marker in outside_project_markers)
    return bool(
        touches.get("secrets")
        or touches.get("devices")
        or touches.get("external_services")
        or mentions_outside_project
    )


def _executor_summary(executor_result: dict | None) -> dict:
    if not executor_result:
        return {}
    return {
        "executor_version": executor_result.get("executor_version", EXECUTOR_VERSION),
        "operation": executor_result.get("operation", ""),
        "status": executor_result.get("status", ""),
        "target": executor_result.get("target", ""),
        "exit_code": executor_result.get("exit_code"),
        "duration_ms": executor_result.get("duration_ms", 0),
        "stdout_preview": executor_result.get("stdout_preview", ""),
        "stderr_preview": executor_result.get("stderr_preview", ""),
        "output_truncated": bool(executor_result.get("output_truncated", False)),
        "artifacts": dict(executor_result.get("artifacts") or {}),
        "blocked_reason": executor_result.get("blocked_reason", ""),
    }


def _stopped_result(*, parent_task_type: str, status: str, stop_reason: str) -> BoundedAgentLoopResult:
    final_verification_status = "skipped"
    if status == "approval_required":
        final_verification_status = "not_run"
    if status == "failed":
        final_verification_status = "failed"
    return BoundedAgentLoopResult(
        version=BOUNDED_LOOP_VERSION,
        status=status,
        parent_task_type=parent_task_type,
        steps=(),
        final_verification_status=final_verification_status,
        stop_reason=stop_reason,
        remaining_risks=(),
        audit_event_ids=(),
        artifact_verification={
            "artifact_verification_version": ARTIFACT_VERIFICATION_VERSION,
            "verification_evidence_count": 0,
            "verification_evidence_types": [],
        },
    )


def _dedupe(items: list[str]) -> list[str]:
    seen = set()
    out = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out
