from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter
from fastapi import HTTPException

from backend.src.actions.approval_store import (
    append_approval_event,
    build_revoke_approval_event,
    load_approval_state,
    load_approval_states,
)
from backend.src.config.runtime_paths import RuntimePaths, resolve_runtime_paths
from backend.src.schemas import (
    ActionReviewDecisionRequest,
    ActionReviewDecisionResponse,
    ActionReviewApprovalItemResponse,
    ActionReviewAuditEventResponse,
    ActionReviewLowRiskProposalItemResponse,
    ActionReviewPatchProposalItemResponse,
    ActionsReviewResponse,
)

router = APIRouter()

PROJECT_ROOT = Path(__file__).resolve().parents[3]
AYEX_DIR = PROJECT_ROOT / ".ayex"
_DEFAULT_ACTION_APPROVAL_LOG_PATH = AYEX_DIR / "action_approvals.jsonl"
_DEFAULT_ACTION_AUDIT_LOG_PATH = AYEX_DIR / "action_audit.jsonl"
_DEFAULT_PATCH_PROPOSAL_DIR = AYEX_DIR / "patch_proposals"
_DEFAULT_PATCH_APPLY_EVENT_PATH = AYEX_DIR / "patch_apply_events.jsonl"
_DEFAULT_PATCH_RECOVERY_EVENT_PATH = AYEX_DIR / "patch_recovery_events.jsonl"
ACTION_APPROVAL_LOG_PATH = _DEFAULT_ACTION_APPROVAL_LOG_PATH
ACTION_AUDIT_LOG_PATH = _DEFAULT_ACTION_AUDIT_LOG_PATH
PATCH_PROPOSAL_DIR = _DEFAULT_PATCH_PROPOSAL_DIR
PATCH_APPLY_EVENT_PATH = _DEFAULT_PATCH_APPLY_EVENT_PATH
PATCH_RECOVERY_EVENT_PATH = _DEFAULT_PATCH_RECOVERY_EVENT_PATH
MAX_REVIEW_ITEMS = 10
MAX_TEXT_CHARS = 140


@router.get("/actions/review", response_model=ActionsReviewResponse)
def review_actions() -> ActionsReviewResponse:
    """Read-only, redacted review surface for action and patch state."""

    paths = _action_runtime_paths()
    approval_rows, _approval_corrupt, _approval_exists = _read_jsonl(paths.action_approval_log_path)
    audit_rows, _audit_corrupt, _audit_exists = _read_jsonl(paths.action_audit_log_path)
    apply_rows, _apply_corrupt, _apply_exists = _read_jsonl(paths.patch_apply_event_path)
    recovery_rows, _recovery_corrupt, _recovery_exists = _read_jsonl(paths.patch_recovery_event_path)
    proposal_rows, _proposal_corrupt, _proposal_exists = _read_patch_proposals(paths.patch_proposal_dir)
    low_risk_rows, low_risk_pending_count = _read_low_risk_proposals(paths.state_db_path)

    approvals = [_safe_approval_item(row, first=row) for row in load_approval_states(paths.action_approval_log_path)]
    approvals.sort(key=lambda item: _sort_key(item.created_at), reverse=True)
    pending_approvals = [item for item in approvals if item.status == "pending"]
    patch_proposals = [_safe_patch_proposal(record) for record in proposal_rows]
    patch_proposals.sort(key=lambda item: _sort_key(item.created_at), reverse=True)
    recent_audit = [_safe_audit_event(row) for row in audit_rows]
    recent_audit.sort(key=lambda item: _sort_key(item.created_at), reverse=True)
    low_risk_proposals = [_safe_low_risk_proposal(row) for row in low_risk_rows]

    return ActionsReviewResponse(
        ok=True,
        read_only=True,
        approvals_count=len(pending_approvals),
        audit_events_count=len(audit_rows),
        patch_proposals_count=len(proposal_rows),
        patch_apply_events_count=len(apply_rows),
        patch_recovery_events_count=len(recovery_rows),
        low_risk_proposals_count=low_risk_pending_count,
        approvals=approvals[:MAX_REVIEW_ITEMS],
        patch_proposals=patch_proposals[:MAX_REVIEW_ITEMS],
        low_risk_proposals=low_risk_proposals[:MAX_REVIEW_ITEMS],
        recent_audit_events=recent_audit[:MAX_REVIEW_ITEMS],
    )


@router.post("/actions/review/approvals/{approval_id}/reject", response_model=ActionReviewDecisionResponse)
def reject_action_approval(
    approval_id: str,
    payload: ActionReviewDecisionRequest | None = None,
) -> ActionReviewDecisionResponse:
    """Reject/revoke a pending approval without executing the underlying action."""

    approval_path = _action_runtime_paths().action_approval_log_path
    record = load_approval_state(approval_path, approval_id)
    if not record:
        raise HTTPException(status_code=404, detail="approval_not_found")
    previous_status = str(record.get("status") or "unknown")
    if previous_status != "pending":
        raise HTTPException(status_code=409, detail=f"approval_not_pending:{previous_status}")
    revoke = build_revoke_approval_event(record, reason=_redact_text((payload.reason if payload else "") or "operator_rejected"))
    append_approval_event(approval_path, revoke)
    safe = _safe_approval_item(revoke, first=record)
    return ActionReviewDecisionResponse(
        ok=True,
        read_only=False,
        id=safe.id,
        previous_status=previous_status,
        new_status=safe.status,
        redacted_summary=safe.redacted_summary,
        reason=safe.reason,
    )


def _latest_approvals(rows: list[dict[str, Any]]) -> list[ActionReviewApprovalItemResponse]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        approval_id = str(row.get("approval_id") or "")
        if not approval_id:
            continue
        grouped.setdefault(approval_id, []).append(row)

    approvals = [_safe_approval_item(items[-1], first=items[0]) for items in grouped.values()]
    approvals.sort(key=lambda item: _sort_key(item.created_at), reverse=True)
    return approvals


def _safe_approval_item(row: dict[str, Any], *, first: dict[str, Any]) -> ActionReviewApprovalItemResponse:
    boundary = _dict(row.get("boundary"))
    request = _dict(row.get("request"))
    operation = _dict(row.get("approved_operation"))
    contract = _dict(row.get("execution_contract"))
    status = str(row.get("status") or "unknown")
    if status == "pending" and _is_expired(str(row.get("expires_at") or "")):
        status = "expired"
    action_type = (
        str(row.get("approval_purpose") or "")
        or str(operation.get("operation") or "")
        or str(boundary.get("scope") or "")
        or str(contract.get("task_type") or "")
        or "unknown"
    )
    return ActionReviewApprovalItemResponse(
        id=str(row.get("approval_id") or ""),
        created_at=str(row.get("created_at") or first.get("created_at") or ""),
        expires_at=str(row.get("expires_at") or ""),
        status=status,
        action_type=_redact_text(action_type, limit=80),
        risk_level=_risk(str(boundary.get("risk") or "")),
        redacted_summary=_redact_text(str(request.get("text_preview") or "Approval request summary redacted.")),
        reason=_redact_text(str(boundary.get("reason") or "approval_required"), limit=MAX_TEXT_CHARS),
    )


def _safe_patch_proposal(record: dict[str, Any]) -> ActionReviewPatchProposalItemResponse:
    targets = record.get("targets") if isinstance(record.get("targets"), list) else []
    safety = _dict(record.get("safety"))
    unsafe_reasons = _patch_unsafe_reasons(safety)
    files_count = int(safety.get("file_count") or len(targets) or 0)
    operation = _redact_text(str(_first(targets).get("operation") or record.get("operation") or "patch"), limit=80)
    status = str(record.get("status") or "unknown")
    summary = f"{status} patch proposal; {files_count} file; operation={operation}."
    reason = str(record.get("reason") or "")
    if unsafe_reasons:
        reason = ", ".join(unsafe_reasons)
    return ActionReviewPatchProposalItemResponse(
        id=str(record.get("patch_id") or ""),
        created_at=str(record.get("created_at") or ""),
        status=status,
        files_count=max(0, files_count),
        risk_level="critical" if unsafe_reasons else "warning",
        redacted_summary=_redact_text(summary),
        reason=_redact_text(reason or "patch_proposal_present", limit=MAX_TEXT_CHARS),
    )


def _safe_low_risk_proposal(record: dict[str, Any]) -> ActionReviewLowRiskProposalItemResponse:
    return ActionReviewLowRiskProposalItemResponse(
        id=str(record.get("id") or ""),
        created_at=str(record.get("created_at") or ""),
        status=_redact_text(str(record.get("status") or "unknown"), limit=40),
        operation=_redact_text(str(record.get("operation") or "unknown"), limit=80),
        target=_redact_text(str(record.get("target") or ""), limit=120),
        risk_level=_risk(str(record.get("risk_level") or "low")),
        redacted_summary=_redact_text(str(record.get("redacted_summary") or "Low-risk action proposal.")),
        reason="exact_approval_required",
    )


def _safe_audit_event(row: dict[str, Any]) -> ActionReviewAuditEventResponse:
    request = _dict(row.get("request"))
    boundary = _dict(row.get("boundary"))
    approval = _dict(row.get("approval"))
    result = _dict(row.get("result"))
    action_type = (
        str(approval.get("approved_operation") or "")
        or str(approval.get("approval_purpose") or "")
        or str(boundary.get("scope") or "")
        or "unknown"
    )
    event_type = str(boundary.get("decision") or result.get("source") or row.get("route") or "action_event")
    return ActionReviewAuditEventResponse(
        created_at=str(row.get("ts") or ""),
        event_type=_redact_text(event_type, limit=80),
        action_type=_redact_text(action_type, limit=80),
        status=str(result.get("status") or "unknown"),
        risk_level=_risk(str(boundary.get("risk") or "")),
        redacted_summary=_redact_text(str(request.get("text_preview") or "Action audit event summary redacted.")),
    )


def _read_jsonl(path: str | Path) -> tuple[list[dict[str, Any]], int, bool]:
    target = Path(path)
    if not target.exists():
        return [], 0, False
    rows: list[dict[str, Any]] = []
    corrupt = 0
    try:
        lines = target.read_text(encoding="utf-8").splitlines()
    except OSError:
        return [], 1, True
    for line in lines:
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            corrupt += 1
            continue
        if isinstance(item, dict):
            rows.append(item)
        else:
            corrupt += 1
    return rows, corrupt, True


def _read_patch_proposals(path: str | Path) -> tuple[list[dict[str, Any]], int, bool]:
    root = Path(path)
    if not root.exists():
        return [], 0, False
    rows: list[dict[str, Any]] = []
    corrupt = 0
    for proposal_path in sorted(root.glob("*.json")):
        try:
            item = json.loads(proposal_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            corrupt += 1
            continue
        if isinstance(item, dict):
            rows.append(item)
        else:
            corrupt += 1
    return rows, corrupt, True


def _read_low_risk_proposals(db_path: str | Path) -> tuple[list[dict[str, Any]], int]:
    db_path = Path(db_path)
    if not db_path.exists():
        return [], 0
    try:
        conn = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT id, operation, status, risk_level, target, redacted_summary, created_at
            FROM low_risk_action_proposals
            ORDER BY updated_at DESC
            LIMIT ?
            """,
            (MAX_REVIEW_ITEMS,),
        ).fetchall()
        pending_count = conn.execute(
            """
            SELECT COUNT(*)
            FROM low_risk_action_proposals
            WHERE status IN ('pending_approval', 'approval_pending', 'executing', 'undo_pending')
            """
        ).fetchone()[0]
        return [dict(row) for row in rows], max(0, int(pending_count or 0))
    except sqlite3.Error:
        return [], 0
    finally:
        if "conn" in locals():
            conn.close()


def _action_runtime_paths() -> RuntimePaths:
    paths = resolve_runtime_paths(default_data_dir=AYEX_DIR)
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
        patch_apply_event_path=_explicit_path_or_configured(
            configured=paths.patch_apply_event_path,
            current=PATCH_APPLY_EVENT_PATH,
            default=_DEFAULT_PATCH_APPLY_EVENT_PATH,
        ),
        patch_recovery_event_path=_explicit_path_or_configured(
            configured=paths.patch_recovery_event_path,
            current=PATCH_RECOVERY_EVENT_PATH,
            default=_DEFAULT_PATCH_RECOVERY_EVENT_PATH,
        ),
    )


def _explicit_path_or_configured(*, configured: Path, current: Path, default: Path) -> Path:
    current_path = Path(current)
    return configured if current_path == default else current_path


def _patch_unsafe_reasons(safety: dict[str, Any]) -> list[str]:
    reasons: list[str] = []
    if safety.get("project_root_confined") is False:
        reasons.append("project_root_confined_false")
    if safety.get("secret_path") is True:
        reasons.append("secret_path_true")
    if safety.get("binary_file") is True:
        reasons.append("binary_file_true")
    if safety.get("file_count") not in (1, "1"):
        reasons.append("file_count_not_one")
    if safety.get("patch_size_ok") is False:
        reasons.append("patch_size_not_ok")
    if safety.get("target_size_ok") is False:
        reasons.append("target_size_not_ok")
    if safety.get("symlink_safe") is False:
        reasons.append("symlink_not_safe")
    return reasons


def _redact_text(value: str, *, limit: int = MAX_TEXT_CHARS) -> str:
    text = " ".join(str(value or "").split())
    if not text:
        return ""
    replacements = (
        (r"(?i)(authorization:\s*bearer\s+)[^\s]+", r"\1[redacted]"),
        (r"(?i)\b(bearer)\s+[a-z0-9._~+/=-]{12,}", r"\1 [redacted]"),
        (r"(?i)\b(api[_-]?key|apikey|token|password|secret|credential)\s*[:=]\s*[^\s,;]+", r"\1=[redacted]"),
        (r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b", "[email]"),
        (r"https?://[^\s]+", "[url]"),
        (r"(?<!\w)(?:/|~/)[^\s]+", "[path]"),
        (r"\b[A-Za-z0-9_-]{24,}\b", "[redacted]"),
    )
    for pattern, replacement in replacements:
        text = re.sub(pattern, replacement, text)
    text = text.replace(".env", "[env_file]")
    if len(text) <= limit:
        return text
    return f"{text[: limit - 1]}…"


def _risk(value: str) -> str:
    risk = str(value or "").strip().lower()
    if risk in {"low", "medium", "high", "critical", "warning"}:
        return risk
    return "unknown"


def _is_expired(value: str) -> bool:
    if not value:
        return False
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")) <= datetime.now(timezone.utc)
    except ValueError:
        return False


def _sort_key(value: str) -> str:
    return str(value or "")


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _first(value: Any) -> dict[str, Any]:
    if isinstance(value, list) and value and isinstance(value[0], dict):
        return value[0]
    return {}
