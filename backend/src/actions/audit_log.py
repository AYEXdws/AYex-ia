from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


AUDIT_VERSION = "v0"
REDACTED_PREVIEW = "[redacted sensitive action text]"
SENSITIVE_MARKERS: tuple[tuple[str, str], ...] = (
    (".env", "env_file"),
    ("secret", "secret_marker"),
    ("token", "token_marker"),
    ("api_key", "api_key_marker"),
    ("password", "password_marker"),
    ("private key", "private_key_marker"),
    ("authorization:", "authorization_header"),
    ("bearer", "bearer_token"),
    ("credentials", "credentials_marker"),
)


def redact_action_text_preview(text: str, max_chars: int = 300) -> dict:
    raw = str(text or "")
    low = raw.lower()
    reasons = tuple(reason for marker, reason in SENSITIVE_MARKERS if marker in low)
    if reasons:
        return {"text_preview": REDACTED_PREVIEW, "applied": True, "reasons": reasons}
    return {"text_preview": raw[:max_chars], "applied": False, "reasons": ()}


def summarize_execution_contract(contract: dict | None) -> dict:
    if not isinstance(contract, dict):
        return {
            "agent_contract_version": "",
            "execution_mode": "",
            "task_type": "",
            "touched_files": [],
            "state_domains_touched": [],
        }
    touches = contract.get("touches") if isinstance(contract.get("touches"), dict) else {}
    return {
        "agent_contract_version": str(contract.get("agent_contract_version") or ""),
        "execution_mode": str(contract.get("execution_mode") or ""),
        "task_type": str(contract.get("task_type") or ""),
        "touched_files": list(touches.get("files") or []),
        "state_domains_touched": list(touches.get("state_domains") or []),
    }


def build_action_audit_event(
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
    exact_text = str(text or "")
    redaction = redact_action_text_preview(exact_text)
    result_data = dict(result or {})
    approval_data = dict(approval_contract or {})
    contract_approval = execution_contract.get("approval", {}) if isinstance(execution_contract, dict) else {}
    event = {
        "audit_version": AUDIT_VERSION,
        "event_id": str(uuid.uuid4()),
        "ts": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "user_id": str(user_id or "default"),
        "session_id": str(session_id or ""),
        "route": "/action",
        "request": {
            "text_preview": redaction["text_preview"],
            "text_sha256": hashlib.sha256(exact_text.encode("utf-8")).hexdigest(),
            "approved": bool(approved),
        },
        "boundary": {
            "decision": str(boundary_metrics.get("boundary_decision") or ""),
            "scope": str(boundary_metrics.get("action_scope") or ""),
            "risk": str(boundary_metrics.get("action_risk") or ""),
            "requires_confirmation": bool(boundary_metrics.get("requires_confirmation", False)),
            "reason": str(boundary_metrics.get("boundary_reason") or ""),
            "blocked_reason": str(boundary_metrics.get("blocked_reason") or ""),
        },
        "approval": {
            "required": bool(approval_data.get("approval_required", contract_approval.get("required", False))),
            "approved": bool(approved),
            "method": str(approval_data.get("approval_method") or contract_approval.get("method", "")),
            "approval_purpose": str(approval_data.get("approval_purpose") or boundary_metrics.get("approval_purpose") or ""),
            "approved_operation": str(approval_data.get("approved_operation_operation") or boundary_metrics.get("approved_operation_operation") or ""),
            "approval_text_sha256": str(approval_data.get("approval_text_sha256") or boundary_metrics.get("approval_text_sha256") or ""),
            "approval_version": str(
                approval_data.get("approval_contract_version")
                or approval_data.get("approval_version")
                or boundary_metrics.get("approval_contract_version")
                or ""
            ),
            "approval_id": str(approval_data.get("approval_id") or boundary_metrics.get("approval_id") or ""),
            "approval_status": str(approval_data.get("approval_status") or boundary_metrics.get("approval_status") or ""),
            "approval_validated": bool(approval_data.get("approval_validated", boundary_metrics.get("approval_validated", False))),
            "approval_failure_reason": str(approval_data.get("approval_failure_reason") or boundary_metrics.get("approval_failure_reason") or ""),
        },
        "execution_contract": summarize_execution_contract(execution_contract),
        "result": {
            "status": str(result_data.get("status") or ""),
            "source": str(result_data.get("source") or ""),
            "ok": bool(result_data.get("ok", False)),
            "tool": str(result_data.get("tool") or ""),
            "used_model": str(result_data.get("used_model") or ""),
            "latency_ms": result_data.get("latency_ms"),
        },
        "redaction": {
            "applied": bool(redaction["applied"]),
            "reasons": list(redaction["reasons"]),
        },
    }
    patch_summary = _patch_summary(approval_data=approval_data, boundary_metrics=boundary_metrics)
    if patch_summary:
        event["patch"] = patch_summary
    return event


def append_action_audit_event(path: str | Path, event: dict) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(_jsonable(event), ensure_ascii=False, sort_keys=True) + "\n")


def _patch_summary(*, approval_data: dict, boundary_metrics: dict) -> dict:
    patch_id = str(approval_data.get("approval_patch_id") or boundary_metrics.get("approval_patch_id") or "")
    patch_sha = str(approval_data.get("approval_patch_sha256") or boundary_metrics.get("approval_patch_sha256") or "")
    apply_payload_sha = str(approval_data.get("approval_apply_payload_sha256") or boundary_metrics.get("approval_apply_payload_sha256") or "")
    targets = approval_data.get("approval_patch_targets") or boundary_metrics.get("approval_patch_targets") or []
    if not patch_id and not patch_sha and not apply_payload_sha and not targets:
        return {}
    return {
        "patch_id": patch_id,
        "patch_sha256": patch_sha,
        "apply_payload_sha256": apply_payload_sha,
        "targets": list(targets or []),
        "current_sha256": str(boundary_metrics.get("current_sha256") or ""),
        "base_sha256": str(boundary_metrics.get("base_sha256") or ""),
        "after_sha256_expected": str(boundary_metrics.get("after_sha256_expected") or ""),
        "dry_run": bool(boundary_metrics.get("patch_apply_dry_run", False)),
        "apply_id": str(boundary_metrics.get("apply_id") or ""),
        "backup_manifest_path": str(boundary_metrics.get("backup_manifest_path") or ""),
        "backup_created": bool(boundary_metrics.get("backup_created", False)),
        "backup_verified": bool(boundary_metrics.get("backup_verified", False)),
        "after_hash_verified": bool(boundary_metrics.get("after_hash_verified", False)),
        "approval_marked_used": bool(boundary_metrics.get("approval_marked_used", False)),
        "apply_event_appended": bool(boundary_metrics.get("apply_event_appended", False)),
    }


def _jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return value
