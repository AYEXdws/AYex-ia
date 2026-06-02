from __future__ import annotations

import re

from backend.src.actions.boundary import BLOCKED, CONFIRMATION_REQUIRED, DIRECT, ActionBoundaryDecision


AGENT_CONTRACT_VERSION = "v0"


def build_agent_execution_contract(text: str, boundary: ActionBoundaryDecision, approved: bool = False) -> dict:
    raw_text = str(text or "")
    low = _normalize(raw_text)
    task_type = _task_type(low, boundary)
    execution_mode = _execution_mode(boundary)
    touches = _touches(task_type=task_type, low=low, boundary=boundary)
    return {
        "agent_contract_version": AGENT_CONTRACT_VERSION,
        "task_text": raw_text,
        "task_type": task_type,
        "execution_mode": execution_mode,
        "boundary": {
            "decision": boundary.decision,
            "scope": boundary.scope,
            "risk": boundary.risk,
            "reason": boundary.reason,
        },
        "approval": _approval(boundary=boundary, approved=approved),
        "intended_steps": _intended_steps(task_type=task_type, execution_mode=execution_mode),
        "touches": touches,
        "allowed_tools": _allowed_tools(task_type=task_type, low=low),
        "verification_plan": _verification_plan(task_type=task_type, execution_mode=execution_mode),
        "rollback_or_recovery": _rollback_or_recovery(task_type=task_type, execution_mode=execution_mode),
        "result_report_requirements": (
            "status",
            "steps_run",
            "files_touched",
            "state_domains_touched",
            "verification_result",
            "remaining_risks",
        ),
        "risk_notes": _risk_notes(task_type=task_type, execution_mode=execution_mode, touches=touches),
    }


def summarize_agent_execution_contract(contract: dict) -> dict:
    touches = contract.get("touches") if isinstance(contract.get("touches"), dict) else {}
    return {
        "agent_contract_version": contract.get("agent_contract_version", AGENT_CONTRACT_VERSION),
        "execution_mode": contract.get("execution_mode", ""),
        "task_type": contract.get("task_type", ""),
        "touched_files": list(touches.get("files") or []),
        "state_domains_touched": list(touches.get("state_domains") or []),
    }


def _execution_mode(boundary: ActionBoundaryDecision) -> str:
    if boundary.decision == BLOCKED:
        return "blocked"
    if boundary.decision == CONFIRMATION_REQUIRED:
        return "approval_required"
    if boundary.decision == DIRECT:
        return "direct"
    return "proposal_only"


def _task_type(low: str, boundary: ActionBoundaryDecision) -> str:
    if boundary.scope == "project_state.suggest" or "suggest ayex project state update" in low:
        return "project_state.suggest"
    if boundary.scope == "project_state.update" or "update ayex project state" in low:
        return "project_state.update"
    if boundary.scope == "patch.approval_create":
        return "patch.approval_create"
    if boundary.scope == "patch.apply":
        return "patch.apply"
    if boundary.scope in {"filesystem.write", "shell.write_or_mutate"}:
        return "file_write"
    if boundary.scope == "filesystem.read":
        return "file_read"
    if boundary.scope == "filesystem.list":
        return "file_list"
    if boundary.scope == "device.control":
        return "device_action"
    if boundary.scope in {"social.post", "external.message"}:
        return "social_action"
    if boundary.scope == "financial.trade":
        return "financial_action"
    if boundary.scope in {"shell.destructive", "secrets.read"}:
        return boundary.scope
    if any(marker in low for marker in ("pytest", "py compile", "test command", "run tests")):
        return "test_command"
    if any(marker in low for marker in ("plan", "planning", "tasarla", "planla")):
        return "planning"
    if boundary.scope == "unknown.mutation":
        return "planning"
    return "general_action"


def _touches(*, task_type: str, low: str, boundary: ActionBoundaryDecision) -> dict:
    files: list[str] = []
    state_domains: list[str] = []
    external_services: list[str] = []
    devices: list[str] = []
    secrets: list[str] = []

    if task_type == "project_state.update":
        state_domains.append("project_state")
        if "--apply" in low or boundary.decision == CONFIRMATION_REQUIRED:
            files.append(".ayex/state.db")
    elif task_type == "project_state.suggest":
        state_domains.append("project_state")
    elif task_type == "patch.approval_create":
        files.append(".ayex/action_approvals.jsonl")
        state_domains.append("approval")
    elif task_type == "patch.apply":
        files.append("project_files")
        state_domains.append("approval")
    elif task_type == "file_write":
        files.append("project_files")
    elif task_type in {"file_read", "file_list"}:
        files.append("project_files")
    elif task_type == "test_command":
        files.append("project_files")
    elif task_type == "device_action":
        devices.append("device")
    elif task_type == "social_action":
        external_services.append("social_platform")
    elif task_type == "financial_action":
        external_services.append("financial_service")
    elif task_type == "secrets.read":
        secrets.append("local_secret_file")

    return {
        "files": tuple(files),
        "state_domains": tuple(state_domains),
        "external_services": tuple(external_services),
        "devices": tuple(devices),
        "secrets": tuple(secrets),
    }


def _approval(*, boundary: ActionBoundaryDecision, approved: bool) -> dict:
    required = boundary.decision == CONFIRMATION_REQUIRED
    out = {"required": required, "approved": bool(approved)}
    if required:
        out["method"] = "repeat_exact_request_with_approved_true"
    return out


def _allowed_tools(*, task_type: str, low: str) -> tuple[str, ...]:
    if task_type == "project_state.suggest":
        return ("scripts/suggest_ayex_project_state_update.py",)
    if task_type == "project_state.update":
        return ("scripts/update_ayex_project_state.py",)
    if task_type == "patch.approval_create":
        return ("approval_store",)
    if task_type == "patch.apply":
        return ("patch_apply", "patch_backup", "patch_apply_events")
    if task_type == "test_command":
        if "py compile" in low:
            return ("python -m py_compile",)
        return ("pytest",)
    if task_type in {"file_read", "file_list", "file_write"}:
        return ("filesystem",)
    if task_type == "planning":
        return ("model",)
    return ()


def _intended_steps(*, task_type: str, execution_mode: str) -> tuple[str, ...]:
    if execution_mode == "blocked":
        return ("do_not_execute_blocked_action", "report_block_reason")
    if task_type == "project_state.suggest":
        return ("read_explicit_summary_or_checkpoint_input", "generate_reviewable_project_state_payload", "return_dry_run_and_apply_commands")
    if task_type == "project_state.update":
        return ("review_exact_update_request", "create_backup_before_apply_if_writing", "run_project_state_update_utility", "verify_ayex_project_row")
    if task_type == "patch.approval_create":
        return ("load_patch_proposal", "validate_patch_binding", "create_pending_patch_bound_approval", "do_not_apply_patch")
    if task_type == "patch.apply":
        return ("load_patch_proposal", "validate_apply_payload", "validate_patch_bound_approval", "verify_base_hash", "create_backup", "atomic_write_target", "verify_after_hash", "mark_approval_used", "append_apply_event")
    if task_type == "test_command":
        return ("run_requested_test_or_compile_command", "capture_exit_status", "report_failures_or_success")
    if task_type == "file_write":
        return ("review_target_files", "apply_requested_file_change_after_approval", "verify_changed_files")
    if task_type in {"file_read", "file_list"}:
        return ("read_or_list_requested_project_files", "return_relevant_result")
    if task_type == "planning":
        return ("produce_plan_or_proposal_only", "do_not_mutate_state_without_separate_approval")
    return ("handle_single_bounded_action", "report_result")


def _verification_plan(*, task_type: str, execution_mode: str) -> tuple[str, ...]:
    if execution_mode == "blocked":
        return ("confirm_no_execution_occurred",)
    if task_type == "project_state.update":
        return ("confirm_exactly_one_AYEX-IA_project_row", "confirm_requested_fields_after_update")
    if task_type == "patch.approval_create":
        return ("confirm_patch_proposal_loaded", "confirm_patch_binding_validated", "confirm_approval_created", "confirm_patch_not_applied")
    if task_type == "patch.apply":
        return ("confirm_patch_proposal_loaded", "confirm_apply_payload_validated", "confirm_approval_validated", "confirm_base_hash_matched", "confirm_backup_verified", "confirm_after_hash_verified", "confirm_approval_marked_used", "confirm_apply_event_appended")
    if task_type == "project_state.suggest":
        return ("confirm_output_contains_proposed_payload", "confirm_no_state_mutation")
    if task_type == "test_command":
        return ("check_command_exit_code", "summarize_test_output")
    if task_type == "file_write":
        return ("inspect_diff_or_written_file", "run_relevant_checks_when_available")
    if task_type in {"file_read", "file_list"}:
        return ("confirm_requested_path_or_listing_was_read_only",)
    if task_type == "planning":
        return ("confirm_plan_has_no_side_effects",)
    return ("confirm_action_completed_or_report_blocker",)


def _rollback_or_recovery(*, task_type: str, execution_mode: str) -> tuple[str, ...]:
    if execution_mode == "blocked":
        return ("no_rollback_needed_because_action_did_not_run",)
    if task_type == "project_state.update":
        return ("restore_timestamped_state_db_backup_if_update_is_wrong",)
    if task_type == "patch.approval_create":
        return ("revoke_pending_approval_if_created_in_error",)
    if task_type == "patch.apply":
        return ("no_recovery_needed_because_phase_2_does_not_write",)
    if task_type == "file_write":
        return ("use_diff_or_backup_to_revert_incorrect_file_change",)
    if task_type == "test_command":
        return ("no_persistent_change_expected",)
    return ("report_failure_without_retrying_autonomously",)


def _risk_notes(*, task_type: str, execution_mode: str, touches: dict) -> tuple[str, ...]:
    notes: list[str] = []
    if execution_mode == "approval_required":
        notes.append("requires_explicit_human_approval_before_execution")
    if execution_mode == "blocked":
        notes.append("blocked_actions_must_not_be_executed_or_approved")
    if touches.get("files"):
        notes.append("file_or_state_paths_must_be_verified_before_execution")
    if task_type in {"device_action", "social_action", "financial_action"}:
        notes.append("future_integration_requires_dedicated_safety_policy")
    if not notes:
        notes.append("single_bounded_action_no_autonomous_continuation")
    return tuple(notes)


def _normalize(text: str) -> str:
    out = str(text or "").lower().strip()
    repl = {
        "ı": "i",
        "ğ": "g",
        "ü": "u",
        "ş": "s",
        "ö": "o",
        "ç": "c",
    }
    for src, dst in repl.items():
        out = out.replace(src, dst)
    out = out.replace("_", " ")
    out = re.sub(r"[^a-z0-9./~-]+", " ", out)
    return " ".join(out.split())
