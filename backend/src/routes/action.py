from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Request

from backend.src.actions.audit_log import append_action_audit_event, build_action_audit_event
from backend.src.actions.approval_store import (
    PatchBindingError,
    approval_metrics_from_validation,
    build_approval_contract_v1,
    build_patch_apply_approved_operation,
    build_patch_binding_from_proposal,
    create_pending_approval,
    load_patch_proposal_for_binding,
    mark_approval_used,
    validate_patch_binding_safety,
    validate_approval,
)
from backend.src.actions.boundary import (
    BLOCKED,
    CONFIRMATION_REQUIRED,
    ActionBoundaryDecision,
    classify_action_boundary,
)
from backend.src.actions.bounded_loop import is_bounded_loop_request, run_bounded_agent_loop
from backend.src.actions.execution_contract import build_agent_execution_contract, summarize_agent_execution_contract
from backend.src.actions.patch_apply import PATCH_APPLY_SCOPE, execute_patch_apply
from backend.src.actions.patch_approval import PATCH_APPROVAL_CREATE_SCOPE, parse_patch_approval_request, patch_binding_summary
from backend.src.actions.result_report import build_agent_result_report, summarize_agent_result_report
from backend.src.config.runtime_paths import RuntimePaths, resolve_runtime_paths
from backend.src.routes.deps import get_services
from backend.src.schemas import ActionRequest, ActionResponse
from backend.src.services.container import BackendServices
from backend.src.services.market_decision import build_decision_prompt_block, build_market_decision, enforce_decision_reply
from backend.src.services.proactive_briefing import build_proactive_briefing
from backend.src.services.query_context import build_explainability_trace, build_query_context, collect_tool_evidence
from backend.src.turns.orchestrator import TurnOrchestrator
from backend.src.turns.persistence import append_state_message, record_state_decision
from backend.src.turns.types import TurnInput, TurnResult
from backend.src.utils.logging import get_logger

router = APIRouter()
logger = get_logger(__name__)

ACTION_EXTERNAL_INTEL_ENABLED = False
_DEFAULT_ACTION_AUDIT_LOG_PATH = Path(".ayex/action_audit.jsonl")
_DEFAULT_ACTION_APPROVAL_LOG_PATH = Path(".ayex/action_approvals.jsonl")
_DEFAULT_PATCH_PROPOSAL_DIR = Path(".ayex/patch_proposals")
_DEFAULT_PATCH_BACKUP_ROOT = Path(".ayex/patch_backups")
_DEFAULT_PATCH_APPLY_EVENT_PATH = Path(".ayex/patch_apply_events.jsonl")
ACTION_AUDIT_LOG_PATH = _DEFAULT_ACTION_AUDIT_LOG_PATH
ACTION_APPROVAL_LOG_PATH = _DEFAULT_ACTION_APPROVAL_LOG_PATH
PATCH_PROPOSAL_DIR = _DEFAULT_PATCH_PROPOSAL_DIR
PATCH_APPLY_PROJECT_ROOT = Path(".")
PATCH_BACKUP_ROOT = _DEFAULT_PATCH_BACKUP_ROOT
PATCH_APPLY_EVENT_PATH = _DEFAULT_PATCH_APPLY_EVENT_PATH
V1_ACTION_EXECUTION_REASON = "action_execution_not_available"


def _explicit_path_or_configured(*, configured: Path, current: Path, default: Path) -> Path:
    current_path = Path(current)
    return configured if current_path == default else current_path


def _action_runtime_paths() -> RuntimePaths:
    paths = resolve_runtime_paths()
    return replace(
        paths,
        action_approval_log_path=_explicit_path_or_configured(
            configured=paths.action_approval_log_path,
            current=ACTION_APPROVAL_LOG_PATH,
            default=_DEFAULT_ACTION_APPROVAL_LOG_PATH,
        ),
        action_audit_log_path=_explicit_path_or_configured(
            configured=paths.action_audit_log_path,
            current=ACTION_AUDIT_LOG_PATH,
            default=_DEFAULT_ACTION_AUDIT_LOG_PATH,
        ),
        patch_proposal_dir=_explicit_path_or_configured(
            configured=paths.patch_proposal_dir,
            current=PATCH_PROPOSAL_DIR,
            default=_DEFAULT_PATCH_PROPOSAL_DIR,
        ),
        patch_backup_root=_explicit_path_or_configured(
            configured=paths.patch_backup_root,
            current=PATCH_BACKUP_ROOT,
            default=_DEFAULT_PATCH_BACKUP_ROOT,
        ),
        patch_apply_event_path=_explicit_path_or_configured(
            configured=paths.patch_apply_event_path,
            current=PATCH_APPLY_EVENT_PATH,
            default=_DEFAULT_PATCH_APPLY_EVENT_PATH,
        ),
    )


def _compact_raw(raw: dict) -> dict:
    if not raw:
        return {}
    if "error" in raw:
        return {"error": raw.get("error"), "mode": raw.get("mode")}
    compact = {
        "id": raw.get("id"),
        "model": raw.get("model"),
    }
    choices = raw.get("choices")
    if isinstance(choices, list) and choices:
        first = choices[0]
        if isinstance(first, dict):
            compact["finish_reason"] = first.get("finish_reason")
    return {k: v for k, v in compact.items() if v is not None}


def _turn_input_from_action(payload: ActionRequest, request: Request, text: str) -> TurnInput:
    return TurnInput(
        mode="action",
        text=text,
        session_id=payload.session_id or "",
        user_id=str(getattr(request.state, "user_id", "default")),
        workspace=payload.workspace,
        model=payload.model,
        use_profile=payload.use_profile,
    )


def _action_response_from_turn(result: TurnResult) -> ActionResponse:
    return ActionResponse(
        status=result.status,
        source=result.source,
        reply=result.reply,
        session_id=result.session_id,
        metrics=result.metrics,
        raw=result.raw,
    )


def _guard_failure_action_response(*, turn: TurnInput, reason: str, usage: dict | None) -> ActionResponse:
    return _action_response_from_turn(
        TurnResult(
            status="error",
            source="guard",
            reply=reason,
            session_id=turn.session_id,
            metrics={"ok": False, "guard": True, "usage": usage or {}},
            raw={},
        )
    )


def _v1_action_execution_blocked(*, turn: TurnInput) -> ActionResponse:
    return _action_response_from_turn(
        TurnResult(
            status="blocked",
            source="action_policy",
            reply="Action execution is not available in V1.",
            session_id=turn.session_id,
            metrics={"ok": False, "reason": V1_ACTION_EXECUTION_REASON},
            raw={},
        )
    )


def _record_action_audit(
    *,
    user_id: str,
    session_id: str,
    text: str,
    approved: bool,
    boundary_metrics: dict,
    execution_contract: dict | None,
    approval_contract: dict | None = None,
    result: dict | None = None,
) -> dict:
    try:
        paths = _action_runtime_paths()
        event = build_action_audit_event(
            user_id=user_id,
            session_id=session_id,
            text=text,
            approved=approved,
            boundary_metrics=boundary_metrics,
            execution_contract=execution_contract,
            approval_contract=approval_contract,
            result=result,
        )
        append_action_audit_event(paths.action_audit_log_path, event)
        return {"audit_logged": True, "audit_event_id": event.get("event_id", "")}
    except Exception as exc:
        return {"audit_logged": False, "audit_log_error": str(exc)[:240]}


def _build_result_report_with_metrics(
    *,
    status: str,
    source: str,
    ok: bool,
    boundary_metrics: dict,
    execution_contract: dict | None,
    tool: str = "",
    used_model: str = "",
    latency_ms=None,
) -> tuple[dict, dict]:
    report = build_agent_result_report(
        status=status,
        source=source,
        ok=ok,
        boundary_metrics=boundary_metrics,
        execution_contract=execution_contract,
        audit_logged=bool(boundary_metrics.get("audit_logged", False)),
        audit_event_id=str(boundary_metrics.get("audit_event_id", "")),
        tool=tool,
        used_model=used_model,
        latency_ms=latency_ms,
    )
    return report, summarize_agent_result_report(report)


def _patch_approval_action_response(
    *,
    turn: TurnInput,
    user_id: str,
    text: str,
    approved: bool,
    boundary: ActionBoundaryDecision,
    boundary_metrics: dict,
    execution_contract: dict,
) -> ActionResponse:
    paths = _action_runtime_paths()
    parsed = parse_patch_approval_request(text)
    patch_id = parsed.patch_id
    base_patch_metrics = {
        "patch_approval_create": True,
        "patch_apply_executed": False,
        "patch_binding_validated": False,
        "approval_created": False,
        "proposal_loaded": False,
    }
    boundary_metrics = {**boundary_metrics, **base_patch_metrics}
    approval_contract: dict = {}
    patch_binding: dict = {}
    status = "ok"
    ok = True
    reply = "Patch apply approval created. No patch was applied."
    source = "patch_approval"

    try:
        if not parsed.matched:
            raise PatchBindingError(parsed.reason or "patch_approval_parse_failed")
        proposal = load_patch_proposal_for_binding(patch_id, paths.patch_proposal_dir)
        patch_binding = build_patch_binding_from_proposal(proposal)
        safety_ok, safety_reason = validate_patch_binding_safety(patch_binding)
        if not safety_ok:
            raise PatchBindingError(safety_reason)
        approval_record = create_pending_approval(
            paths.action_approval_log_path,
            text=text,
            user_id=user_id,
            session_id=turn.session_id,
            boundary=boundary,
            execution_contract=execution_contract,
            patch_binding=patch_binding,
            approval_purpose="patch.apply",
            approved_operation=build_patch_apply_approved_operation(patch_binding),
        )
        approval_contract = build_approval_contract_v1(approval_record, boundary)
        patch_metrics = patch_binding_summary(patch_binding)
        boundary_metrics = {
            **boundary_metrics,
            **approval_contract,
            **patch_metrics,
            "proposal_loaded": True,
            "patch_binding_validated": True,
            "approval_created": True,
            "patch_approval_failure_reason": "",
        }
    except Exception as exc:
        reason = str(exc) or exc.__class__.__name__
        unsafe = reason.startswith("patch_unsafe:")
        status = "blocked" if unsafe else "error"
        ok = False
        reply = (
            f"Patch apply approval was blocked: {reason}"
            if unsafe
            else f"Patch apply approval could not be created: {reason}"
        )
        boundary_metrics = {
            **boundary_metrics,
            "approval_contract_version": "v1",
            "approval_required": False,
            "approval_possible": False if unsafe else True,
            "approval_status": "",
            "approval_validated": False,
            "patch_approval_failure_reason": reason,
            "approval_patch_id": patch_id,
        }

    audit_metrics = _record_action_audit(
        user_id=user_id,
        session_id=turn.session_id,
        text=text,
        approved=approved,
        boundary_metrics=boundary_metrics,
        execution_contract=execution_contract,
        approval_contract=approval_contract,
        result={"status": status, "source": source, "ok": ok},
    )
    boundary_metrics = {**boundary_metrics, **audit_metrics}
    agent_result_report, report_metrics = _build_result_report_with_metrics(
        status=status,
        source=source,
        ok=ok,
        boundary_metrics=boundary_metrics,
        execution_contract=execution_contract,
    )
    boundary_metrics = {**boundary_metrics, **report_metrics}
    raw = {
        "approval_contract": approval_contract,
        "execution_contract": execution_contract,
        "agent_result_report": agent_result_report,
    }
    if patch_binding:
        raw["patch_binding"] = patch_binding
    return _action_response_from_turn(
        TurnResult(
            status=status,
            source=source,
            reply=reply,
            session_id=turn.session_id,
            metrics={"ok": ok, **boundary_metrics},
            raw=raw,
        )
    )


def _patch_apply_action_response(
    *,
    turn: TurnInput,
    user_id: str,
    text: str,
    approved: bool,
    approval_id: str,
    boundary_metrics: dict,
    execution_contract: dict,
) -> ActionResponse:
    paths = _action_runtime_paths()
    result = execute_patch_apply(
        text=text,
        approval_id=approval_id,
        approved=approved,
        user_id=user_id,
        session_id=turn.session_id,
        proposal_dir=paths.patch_proposal_dir,
        approval_path=paths.action_approval_log_path,
        project_root=PATCH_APPLY_PROJECT_ROOT,
        backup_root=paths.patch_backup_root,
        apply_event_path=paths.patch_apply_event_path,
    )
    boundary_metrics = {
        **boundary_metrics,
        **result.metrics,
        "approval_id": str(approval_id or ""),
        "approval_required": True,
        "approval_purpose": "patch.apply",
        "approved_operation_operation": "patch.apply",
        "approval_status": "used" if result.metrics.get("approval_marked_used") else ("pending" if result.metrics.get("approval_validated") else ""),
    }
    status = "ok" if result.ok else result.status
    ok = bool(result.ok)
    source = "patch_apply"
    reply = result.reply
    approval_contract = {
        "approval_contract_version": "v1",
        "approval_required": True,
        "approval_id": str(approval_id or ""),
        "approval_purpose": "patch.apply",
        "approved_operation_operation": "patch.apply",
        "approval_validated": bool(result.metrics.get("approval_validated", False)),
        "approval_status": boundary_metrics.get("approval_status", ""),
        "approval_failure_reason": "" if ok else result.reason,
    }
    audit_metrics = _record_action_audit(
        user_id=user_id,
        session_id=turn.session_id,
        text=text,
        approved=approved,
        boundary_metrics=boundary_metrics,
        execution_contract=execution_contract,
        approval_contract=approval_contract,
        result={"status": status, "source": source, "ok": ok},
    )
    boundary_metrics = {**boundary_metrics, **audit_metrics}
    agent_result_report, report_metrics = _build_result_report_with_metrics(
        status=status,
        source=source,
        ok=ok,
        boundary_metrics=boundary_metrics,
        execution_contract=execution_contract,
    )
    boundary_metrics = {**boundary_metrics, **report_metrics}
    raw = {
        "execution_contract": execution_contract,
        "agent_result_report": agent_result_report,
    }
    if result.patch_binding:
        raw["patch_binding"] = result.patch_binding
    if result.approved_operation:
        raw["approved_operation"] = result.approved_operation
    if result.backup_manifest_summary:
        raw["backup_manifest_summary"] = result.backup_manifest_summary
    if result.patch_apply_event_summary:
        raw["patch_apply_event_summary"] = result.patch_apply_event_summary
    return _action_response_from_turn(
        TurnResult(
            status=status,
            source=source,
            reply=reply,
            session_id=turn.session_id,
            metrics={"ok": ok, **boundary_metrics},
            raw=raw,
        )
    )
def _bounded_loop_metrics(loop_result: dict) -> dict:
    artifact_summary = loop_result.get("artifact_verification") if isinstance(loop_result.get("artifact_verification"), dict) else {}
    executor_summary = loop_result.get("executor") if isinstance(loop_result.get("executor"), dict) else {}
    return {
        "bounded_loop_version": loop_result.get("version", "v0"),
        "bounded_loop_enabled": True,
        "bounded_loop_steps_planned": len(loop_result.get("steps") or []),
        "bounded_loop_steps_completed": len([step for step in loop_result.get("steps") or [] if step.get("status") == "ok"]),
        "bounded_loop_status": loop_result.get("status", ""),
        "artifact_verification_version": artifact_summary.get("artifact_verification_version", ""),
        "verification_evidence_count": artifact_summary.get("verification_evidence_count", 0),
        "verification_evidence_types": artifact_summary.get("verification_evidence_types", []),
        "executor_version": executor_summary.get("executor_version", ""),
        "executor_operations": executor_summary.get("executor_operations", []),
        "executor_statuses": executor_summary.get("executor_statuses", []),
    }


def _bounded_loop_response_status(loop_status: str) -> str:
    if loop_status in {"completed", "skipped", "stopped"}:
        return "ok"
    if loop_status == "blocked":
        return "blocked"
    if loop_status == "approval_required":
        return "requires_approval"
    if loop_status == "failed":
        return "error"
    return "error"


def _boundary_action_response(
    *,
    turn: TurnInput,
    boundary: ActionBoundaryDecision,
    boundary_metrics: dict | None = None,
    execution_contract: dict | None = None,
    agent_result_report: dict | None = None,
    bounded_loop_result: dict | None = None,
) -> ActionResponse:
    status = "blocked" if boundary.decision == BLOCKED else "requires_approval"
    reply = (
        f"Bu islem engellendi: {boundary.reason}"
        if boundary.decision == BLOCKED
        else f"Bu islem onay gerektiriyor: {boundary.reason}"
    )
    raw = {}
    if execution_contract:
        raw["execution_contract"] = execution_contract
    if agent_result_report:
        raw["agent_result_report"] = agent_result_report
    if bounded_loop_result:
        raw["bounded_agent_loop"] = bounded_loop_result
    return _action_response_from_turn(
        TurnResult(
            status=status,
            source="action_boundary",
            reply=reply,
            session_id=turn.session_id,
            metrics={"ok": False, **dict(boundary_metrics or boundary.metrics())},
            raw=raw,
        )
    )


def _duplicate_action_response(
    *,
    services: BackendServices,
    session_id: str,
    text: str,
    dedup: dict,
    ai_source: str,
    boundary_metrics: dict | None = None,
    execution_contract: dict | None = None,
    agent_result_report: dict | None = None,
) -> ActionResponse:
    reply = str(dedup.get("text") or "").strip() or "Model yaniti alinamadi. Lutfen tekrar dene."
    prev_metrics = dedup.get("metrics") or {}
    prev_ok = bool(prev_metrics.get("ok", True))
    services.chat_store.append_message(session_id, role="user", text=text, source="user")
    services.chat_store.append_message(
        session_id,
        role="assistant",
        text=reply,
        source=ai_source,
        latency_ms=0,
        metrics={"cache_hit": True, "duplicate": True, "ok": prev_ok},
    )
    raw = {}
    if execution_contract:
        raw["execution_contract"] = execution_contract
    if agent_result_report:
        raw["agent_result_report"] = agent_result_report
    return _action_response_from_turn(
        TurnResult(
            status="ok" if prev_ok else "error",
            source=ai_source,
            reply=reply,
            session_id=session_id,
            metrics={
                "ok": prev_ok,
                "latency_ms": 0,
                "cache_hit": True,
                "token_budget": prev_metrics.get("token_budget"),
                "context_messages": prev_metrics.get("context_messages"),
                "memory_hits": prev_metrics.get("memory_hits", 0),
                "used_model": prev_metrics.get("used_model", ""),
                "model_locked": bool(prev_metrics.get("model_locked", False)),
                **dict(boundary_metrics or {}),
            },
            raw=raw,
        )
    )


@dataclass(frozen=True)
class _ActionResponseArtifacts:
    result: Any
    ai_source: str
    reply: str
    session_id: str
    query_ctx: Any
    tool_result: Any
    decision: dict
    proactive_brief: dict
    explainability: dict
    boundary_metrics: dict
    execution_contract: dict
    agent_result_report: dict


@dataclass(frozen=True)
class _ActionModelInput:
    decision_block: str
    combined_profile_context: str
    model_input: str


def _final_action_response(artifacts: _ActionResponseArtifacts) -> ActionResponse:
    raw = _compact_raw(artifacts.result.raw)
    raw["execution_contract"] = artifacts.execution_contract
    raw["agent_result_report"] = artifacts.agent_result_report
    return _action_response_from_turn(
        TurnResult(
            status="ok" if artifacts.result.ok else "error",
            source=artifacts.result.source or artifacts.ai_source,
            reply=artifacts.reply,
            session_id=artifacts.session_id,
            metrics={
                "ok": artifacts.result.ok,
                "latency_ms": artifacts.result.latency_ms,
                "cache_hit": artifacts.result.cache_hit,
                "token_budget": artifacts.result.token_budget,
                "context_messages": artifacts.result.context_messages,
                "memory_hits": artifacts.query_ctx.memory_hits,
                "used_model": artifacts.result.used_model or "",
                "model_locked": artifacts.result.model_locked,
                "response_style": artifacts.query_ctx.response_style,
                "intent": artifacts.query_ctx.intent_category,
                "response_mode": artifacts.query_ctx.response_mode,
                "tool": artifacts.tool_result.selected_tool,
                "decision": artifacts.decision,
                "proactive_brief": artifacts.proactive_brief,
                "explainability": artifacts.explainability,
                **artifacts.boundary_metrics,
            },
            raw=raw,
        )
    )


def _build_action_model_input(
    *,
    text: str,
    decision: dict,
    query_ctx: Any,
    core_bundle: Any,
    proactive_brief: dict,
    tool_context: str,
    include_external_intel: bool,
) -> _ActionModelInput:
    decision_block = build_decision_prompt_block(decision)
    combined_profile_context = "\n\n".join(
        [
            part
            for part in (
                f"Yanit politikasi:\n{query_ctx.response_policy}",
                f"Calisma modu: {query_ctx.response_mode}",
                core_bundle.prompt_text if core_bundle and getattr(core_bundle, "prompt_text", "") else "",
                query_ctx.profile_context,
                f"Proaktif brief:\n{proactive_brief.get('summary')}"
                if include_external_intel and proactive_brief.get("summary")
                else "",
                f"Karar notu:\n{decision_block}" if decision.get("active") else "",
                f"Sorguya ilgili intel:\n{query_ctx.intel_context_text}"
                if include_external_intel and query_ctx.intel_context_text
                else "",
            )
            if str(part or "").strip()
        ]
    )
    model_input = text
    if decision.get("active"):
        model_input = f"Kullanici istegi: {text}\n\nKarar notu:\n{decision_block}"
    if tool_context:
        model_input = f"{model_input}\n\nTool kaniti:\n{tool_context}"
    return _ActionModelInput(
        decision_block=decision_block,
        combined_profile_context=combined_profile_context,
        model_input=model_input,
    )


@router.post("/action", response_model=ActionResponse)
def action(payload: ActionRequest, request: Request, services: BackendServices = Depends(get_services)) -> ActionResponse:
    user_id = str(getattr(request.state, "user_id", "default"))
    ai_source = "model_direct"
    text = (payload.text or "").strip()
    approved = bool(getattr(payload, "approved", False))
    turn = _turn_input_from_action(payload, request, text)
    paths = _action_runtime_paths()
    if bool(getattr(getattr(services, "settings", None), "web_mvp_only", False)):
        return _v1_action_execution_blocked(turn=turn)
    if not text:
        boundary = classify_action_boundary(text=text, approved=approved)
        execution_contract = build_agent_execution_contract(text=text, boundary=boundary, approved=approved)
        boundary_metrics = {
            **boundary.metrics(),
            **summarize_agent_execution_contract(execution_contract),
            "action_external_intel_enabled": ACTION_EXTERNAL_INTEL_ENABLED,
        }
        audit_metrics = _record_action_audit(
            user_id=user_id,
            session_id=turn.session_id,
            text=text,
            approved=approved,
            boundary_metrics=boundary_metrics,
            execution_contract=execution_contract,
            result={"status": "error", "source": ai_source, "ok": False},
        )
        boundary_metrics = {**boundary_metrics, **audit_metrics}
        agent_result_report, report_metrics = _build_result_report_with_metrics(
            status="error",
            source=ai_source,
            ok=False,
            boundary_metrics=boundary_metrics,
            execution_contract=execution_contract,
        )
        boundary_metrics = {**boundary_metrics, **report_metrics}
        return _action_response_from_turn(
            TurnResult(
                status="error",
                source=ai_source,
                reply="Bos mesaj gonderilemez.",
                session_id=turn.session_id,
                metrics={"ok": False, **boundary_metrics},
                raw={"execution_contract": execution_contract, "agent_result_report": agent_result_report},
            )
        )

    guard = services.cost_guard.check_and_track(text)
    if not guard.ok:
        boundary = classify_action_boundary(text=text, approved=approved)
        execution_contract = build_agent_execution_contract(text=text, boundary=boundary, approved=approved)
        boundary_metrics = {
            **boundary.metrics(),
            **summarize_agent_execution_contract(execution_contract),
            "action_external_intel_enabled": ACTION_EXTERNAL_INTEL_ENABLED,
        }
        audit_metrics = _record_action_audit(
            user_id=user_id,
            session_id=turn.session_id,
            text=text,
            approved=approved,
            boundary_metrics=boundary_metrics,
            execution_contract=execution_contract,
            result={"status": "error", "source": "guard", "ok": False},
        )
        response = _guard_failure_action_response(turn=turn, reason=guard.reason, usage=guard.usage)
        response.metrics.update(boundary_metrics)
        response.metrics.update(audit_metrics)
        agent_result_report, report_metrics = _build_result_report_with_metrics(
            status="error",
            source="guard",
            ok=False,
            boundary_metrics=response.metrics,
            execution_contract=execution_contract,
        )
        response.metrics.update(report_metrics)
        response.raw["execution_contract"] = execution_contract
        response.raw["agent_result_report"] = agent_result_report
        return response

    boundary = classify_action_boundary(text=text, approved=approved)
    execution_contract = build_agent_execution_contract(text=text, boundary=boundary, approved=approved)
    contract_metrics = summarize_agent_execution_contract(execution_contract)
    bounded_loop_requested = is_bounded_loop_request(text)
    boundary_metrics = {
        **boundary.metrics(),
        **contract_metrics,
        "action_external_intel_enabled": ACTION_EXTERNAL_INTEL_ENABLED,
    }
    approval_id = str(getattr(payload, "approval_id", "") or "").strip()
    if boundary.scope == PATCH_APPROVAL_CREATE_SCOPE and boundary.decision != BLOCKED:
        return _patch_approval_action_response(
            turn=turn,
            user_id=user_id,
            text=text,
            approved=approved,
            boundary=boundary,
            boundary_metrics=boundary_metrics,
            execution_contract=execution_contract,
        )
    if boundary.scope == PATCH_APPLY_SCOPE and boundary.decision != BLOCKED:
        return _patch_apply_action_response(
            turn=turn,
            user_id=user_id,
            text=text,
            approved=approved,
            approval_id=approval_id,
            boundary_metrics=boundary_metrics,
            execution_contract=execution_contract,
        )
    if boundary.decision == BLOCKED:
        boundary_metrics = {
            **boundary_metrics,
            "approval_contract_version": "v1",
            "approval_required": False,
            "approval_possible": False,
        }
        audit_metrics = _record_action_audit(
            user_id=user_id,
            session_id=turn.session_id,
            text=text,
            approved=approved,
            boundary_metrics=boundary_metrics,
            execution_contract=execution_contract,
            result={"status": "blocked", "source": "action_boundary", "ok": False},
        )
        boundary_metrics = {**boundary_metrics, **audit_metrics}
        agent_result_report, report_metrics = _build_result_report_with_metrics(
            status="blocked",
            source="action_boundary",
            ok=False,
            boundary_metrics=boundary_metrics,
            execution_contract=execution_contract,
        )
        boundary_metrics = {**boundary_metrics, **report_metrics}
        bounded_loop_result = None
        if bounded_loop_requested:
            bounded_loop_result = run_bounded_agent_loop(
                text=text,
                user_id=user_id,
                session_id=turn.session_id,
                approved=approved,
                audit_path=paths.action_audit_log_path,
                parent_boundary=boundary,
                parent_contract=execution_contract,
            ).as_dict()
            boundary_metrics = {**boundary_metrics, **_bounded_loop_metrics(bounded_loop_result)}
        return _boundary_action_response(
            turn=turn,
            boundary=boundary,
            boundary_metrics=boundary_metrics,
            execution_contract=execution_contract,
            agent_result_report=agent_result_report,
            bounded_loop_result=bounded_loop_result,
        )
    if boundary.decision == CONFIRMATION_REQUIRED:
        if approval_id:
            validation = validate_approval(
                paths.action_approval_log_path,
                approval_id=approval_id,
                text=text,
                user_id=user_id,
                session_id=turn.session_id,
                boundary=boundary,
                execution_contract=execution_contract,
            )
            if validation.get("ok"):
                used_record = mark_approval_used(paths.action_approval_log_path, validation["record"])
                approved = True
                execution_contract = build_agent_execution_contract(text=text, boundary=boundary, approved=True)
                contract_metrics = summarize_agent_execution_contract(execution_contract)
                boundary_metrics = {
                    **boundary.metrics(),
                    **contract_metrics,
                    "action_external_intel_enabled": ACTION_EXTERNAL_INTEL_ENABLED,
                    **approval_metrics_from_validation({"ok": True, "record": used_record}),
                    "approval_status": "used",
                }
            else:
                failure_contract = {
                    "approval_contract_version": "v1",
                    "approval_required": True,
                    "approval_method": "resubmit_exact_request_with_approval_id",
                    "approval_id": approval_id,
                    "approval_validated": False,
                    "approval_status": str(validation.get("record", {}).get("status") or ""),
                    "approval_failure_reason": str(validation.get("reason") or "approval_invalid"),
                }
                boundary_metrics = {**boundary_metrics, **failure_contract}
                audit_metrics = _record_action_audit(
                    user_id=user_id,
                    session_id=turn.session_id,
                    text=text,
                    approved=approved,
                    boundary_metrics=boundary_metrics,
                    execution_contract=execution_contract,
                    approval_contract=failure_contract,
                    result={"status": "requires_approval", "source": "action_boundary", "ok": False},
                )
                boundary_metrics = {**boundary_metrics, **audit_metrics}
                agent_result_report, report_metrics = _build_result_report_with_metrics(
                    status="requires_approval",
                    source="action_boundary",
                    ok=False,
                    boundary_metrics=boundary_metrics,
                    execution_contract=execution_contract,
                )
                boundary_metrics = {**boundary_metrics, **report_metrics}
                return _boundary_action_response(
                    turn=turn,
                    boundary=boundary,
                    boundary_metrics=boundary_metrics,
                    execution_contract=execution_contract,
                    agent_result_report=agent_result_report,
                )
        elif approved:
            boundary_metrics = {**boundary_metrics, "approval_mode": "legacy_approved_true"}
        else:
            try:
                approval_record = create_pending_approval(
                    paths.action_approval_log_path,
                    text=text,
                    user_id=user_id,
                    session_id=turn.session_id,
                    boundary=boundary,
                    execution_contract=execution_contract,
                )
                approval_contract = build_approval_contract_v1(approval_record, boundary)
            except Exception as exc:
                approval_contract = {
                    "approval_contract_version": "v1",
                    "approval_required": True,
                    "approval_method": "resubmit_exact_request_with_approval_id",
                    "approval_id": "",
                    "approval_validated": False,
                    "approval_status": "",
                    "approval_failure_reason": f"approval_store_error:{str(exc)[:160]}",
                }
            boundary_metrics = {**boundary_metrics, **approval_contract}
            audit_metrics = _record_action_audit(
                user_id=user_id,
                session_id=turn.session_id,
                text=text,
                approved=approved,
                boundary_metrics=boundary_metrics,
                execution_contract=execution_contract,
                approval_contract=approval_contract,
                result={"status": "requires_approval", "source": "action_boundary", "ok": False},
            )
            boundary_metrics = {**boundary_metrics, **audit_metrics}
            agent_result_report, report_metrics = _build_result_report_with_metrics(
                status="requires_approval",
                source="action_boundary",
                ok=False,
                boundary_metrics=boundary_metrics,
                execution_contract=execution_contract,
            )
            boundary_metrics = {**boundary_metrics, **report_metrics}
            bounded_loop_result = None
            if bounded_loop_requested:
                bounded_loop_result = run_bounded_agent_loop(
                    text=text,
                    user_id=user_id,
                    session_id=turn.session_id,
                    approved=approved,
                    audit_path=paths.action_audit_log_path,
                    parent_boundary=boundary,
                    parent_contract=execution_contract,
                ).as_dict()
                boundary_metrics = {**boundary_metrics, **_bounded_loop_metrics(bounded_loop_result)}
            return _boundary_action_response(
                turn=turn,
                boundary=boundary,
                boundary_metrics=boundary_metrics,
                execution_contract=execution_contract,
                agent_result_report=agent_result_report,
                bounded_loop_result=bounded_loop_result,
            )

    if bounded_loop_requested:
        bounded_loop_result = run_bounded_agent_loop(
            text=text,
            user_id=user_id,
            session_id=turn.session_id,
            approved=approved,
            audit_path=paths.action_audit_log_path,
            parent_boundary=boundary,
            parent_contract=execution_contract,
        ).as_dict()
        boundary_metrics = {**boundary_metrics, **_bounded_loop_metrics(bounded_loop_result)}
        response_status = _bounded_loop_response_status(str(bounded_loop_result.get("status") or ""))
        audit_metrics = _record_action_audit(
            user_id=user_id,
            session_id=turn.session_id,
            text=text,
            approved=approved,
            boundary_metrics=boundary_metrics,
            execution_contract=execution_contract,
            result={"status": response_status, "source": "bounded_agent_loop", "ok": response_status == "ok"},
        )
        boundary_metrics = {**boundary_metrics, **audit_metrics}
        agent_result_report, report_metrics = _build_result_report_with_metrics(
            status=response_status,
            source="bounded_agent_loop",
            ok=response_status == "ok",
            boundary_metrics=boundary_metrics,
            execution_contract=execution_contract,
        )
        boundary_metrics = {**boundary_metrics, **report_metrics}
        return ActionResponse(
            status=response_status,
            source="bounded_agent_loop",
            reply=f"Bounded loop {bounded_loop_result['status']}: {bounded_loop_result['stop_reason']}",
            session_id=turn.session_id,
            metrics={"ok": response_status == "ok", **boundary_metrics},
            raw={
                "execution_contract": execution_contract,
                "agent_result_report": agent_result_report,
                "bounded_agent_loop": bounded_loop_result,
            },
        )

    session = services.chat_store.ensure_session(payload.session_id, title_hint=text)
    append_state_message(services, session_id=session.id, role="user", content=text, metadata={"source": "action"})
    dedup = services.chat_store.recent_assistant_for_duplicate(
        session.id,
        user_text=text,
        max_age_sec=services.settings.model_cache_ttl_sec,
    )
    if dedup is not None:
        prev_metrics = dedup.get("metrics") or {}
        prev_ok = bool(prev_metrics.get("ok", True))
        audit_metrics = _record_action_audit(
            user_id=user_id,
            session_id=session.id,
            text=text,
            approved=approved,
            boundary_metrics=boundary_metrics,
            execution_contract=execution_contract,
            result={
                "status": "ok" if prev_ok else "error",
                "source": ai_source,
                "ok": prev_ok,
                "used_model": prev_metrics.get("used_model", ""),
                "latency_ms": 0,
            },
        )
        boundary_metrics = {**boundary_metrics, **audit_metrics}
        agent_result_report, report_metrics = _build_result_report_with_metrics(
            status="ok" if prev_ok else "error",
            source=ai_source,
            ok=prev_ok,
            boundary_metrics=boundary_metrics,
            execution_contract=execution_contract,
            used_model=prev_metrics.get("used_model", ""),
            latency_ms=0,
        )
        boundary_metrics = {**boundary_metrics, **report_metrics}
        return _duplicate_action_response(
            services=services,
            session_id=session.id,
            text=text,
            dedup=dedup,
            ai_source=ai_source,
            boundary_metrics=boundary_metrics,
            execution_contract=execution_contract,
            agent_result_report=agent_result_report,
        )

    history = services.chat_store.model_context(session.id, turns=services.settings.model_context_turns)
    query_ctx = build_query_context(
        services,
        text=text,
        session_id=session.id,
        user_id=user_id,
        use_profile=payload.use_profile,
        max_intel_events=max(4, int(getattr(services.settings, "intel_prompt_max_events", 6) or 6)),
        include_intel=ACTION_EXTERNAL_INTEL_ENABLED,
    )
    latest_events = []
    if ACTION_EXTERNAL_INTEL_ENABLED:
        try:
            latest_events = list(getattr(services.intel, "get_latest_events")(limit=8) or [])
        except Exception:
            latest_events = []
    proactive_brief = build_proactive_briefing(services.intel, user_id=user_id, limit=6) if ACTION_EXTERNAL_INTEL_ENABLED else {}
    market_decision = build_market_decision(
        text=text,
        intel_context=query_ctx.intel_context,
        latest_events=latest_events,
        profile_data=query_ctx.profile_data,
    ).as_dict()
    core_bundle = None
    core_context_builder = getattr(services, "core_context", None)
    if core_context_builder:
        try:
            core_bundle = core_context_builder.build(query=text, session_id=session.id)
        except Exception:
            core_bundle = None
    decision_engine = getattr(services, "decision_engine", None)
    decision = market_decision
    if decision_engine and core_bundle is not None:
        try:
            decision = decision_engine.build(
                text=text,
                response_mode=query_ctx.response_mode,
                core_context=core_bundle,
                market_decision=market_decision,
                intent_category=query_ctx.intent_category,
            )
        except Exception:
            decision = market_decision
    if query_ctx.memory_hits > 0:
        logger.info("MEMORY_USED route=action hits=%s", query_ctx.memory_hits)

    tool_result = collect_tool_evidence(services, intent_category=query_ctx.intent_category, text=text)
    tool_context = tool_result.text
    if tool_result.has_data:
        services.long_memory.append_event(
            event_type=f"tool:{tool_result.selected_tool or query_ctx.intent_category}",
            payload={"query": text, "evidence": tool_context[:3000]},
            source="tool_router",
            user_id=user_id,
        )

    model_input_bundle = _build_action_model_input(
        text=text,
        decision=decision,
        query_ctx=query_ctx,
        core_bundle=core_bundle,
        proactive_brief=proactive_brief,
        tool_context=tool_context,
        include_external_intel=ACTION_EXTERNAL_INTEL_ENABLED,
    )

    result = TurnOrchestrator().run_action_model(
        services=services,
        text=text,
        workspace=payload.workspace,
        model=payload.model,
        history=history,
        intent_category=query_ctx.intent_category,
        response_mode=query_ctx.response_mode,
        merged_memory=query_ctx.merged_memory,
        response_style=query_ctx.response_style,
        model_input=model_input_bundle.model_input,
        profile_context=model_input_bundle.combined_profile_context,
    )

    reply = result.text if result.text else "Model yaniti alinamadi. Lutfen tekrar dene."
    reply = enforce_decision_reply(decision=decision, reply=reply, strict=query_ctx.response_mode == "decision")
    explainability = build_explainability_trace(
        query_ctx=query_ctx,
        proactive_brief=proactive_brief,
        decision=decision,
        route="agent_task" if query_ctx.intent_category == "agent_task" else "action",
        model=str(getattr(result, "used_model", "") or payload.model or ""),
        tool=tool_result.selected_tool,
    )
    if not ACTION_EXTERNAL_INTEL_ENABLED:
        explainability = {**explainability, "intel": [], "briefing": ""}

    audit_metrics = _record_action_audit(
        user_id=user_id,
        session_id=session.id,
        text=text,
        approved=approved,
        boundary_metrics=boundary_metrics,
        execution_contract=execution_contract,
        result={
            "status": "ok" if result.ok else "error",
            "source": result.source or ai_source,
            "ok": result.ok,
            "tool": tool_result.selected_tool,
            "used_model": result.used_model or "",
            "latency_ms": result.latency_ms,
        },
    )
    boundary_metrics = {**boundary_metrics, **audit_metrics}
    agent_result_report, report_metrics = _build_result_report_with_metrics(
        status="ok" if result.ok else "error",
        source=result.source or ai_source,
        ok=bool(result.ok),
        boundary_metrics=boundary_metrics,
        execution_contract=execution_contract,
        tool=tool_result.selected_tool,
        used_model=result.used_model or "",
        latency_ms=result.latency_ms,
    )
    boundary_metrics = {**boundary_metrics, **report_metrics}

    services.chat_store.append_message(session.id, role="user", text=text, source="user")
    assistant_message = services.chat_store.append_message(
        session.id,
        role="assistant",
        text=reply,
        source=result.source or ai_source,
        latency_ms=result.latency_ms,
        metrics={
            "cache_hit": result.cache_hit,
            "token_budget": result.token_budget,
            "context_messages": result.context_messages,
            "ok": result.ok,
            "memory_hits": query_ctx.memory_hits,
            "used_model": result.used_model or "",
            "model_locked": result.model_locked,
            "response_style": query_ctx.response_style,
            "intent": query_ctx.intent_category,
            "response_mode": query_ctx.response_mode,
            "tool": tool_result.selected_tool,
            "decision": decision,
            "proactive_brief": proactive_brief,
            "explainability": explainability,
            **boundary_metrics,
        },
    )
    append_state_message(
        services,
        session_id=session.id,
        role="assistant",
        content=reply,
        response_mode=query_ctx.response_mode,
        metadata={"source": result.source or ai_source, "message_id": assistant_message.get("id", "")},
    )
    record_state_decision(
        services,
        session_id=session.id,
        session_title=getattr(session, "title", "Oturum"),
        message_id=str(assistant_message.get("id", "") or ""),
        decision=decision,
        source="action",
    )
    services.long_memory.sync_profile(query_ctx.profile_data, user_id=user_id)
    services.long_memory.append_conversation(
        session_id=session.id,
        user_text=text,
        assistant_text=reply,
        intent=query_ctx.intent_category,
        style=query_ctx.response_style,
        user_id=user_id,
    )

    return _final_action_response(
        _ActionResponseArtifacts(
            result=result,
            ai_source=ai_source,
            reply=reply,
            session_id=session.id,
            query_ctx=query_ctx,
            tool_result=tool_result,
            decision=decision,
            proactive_brief=proactive_brief,
            explainability=explainability,
            boundary_metrics=boundary_metrics,
            execution_contract=execution_contract,
            agent_result_report=agent_result_report,
        )
    )
