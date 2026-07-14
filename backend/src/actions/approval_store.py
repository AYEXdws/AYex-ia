from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import tempfile
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

import fcntl

from backend.src.actions.audit_log import redact_action_text_preview
from backend.src.actions.boundary import ActionBoundaryDecision
from backend.src.actions.execution_contract import summarize_agent_execution_contract
from backend.src.actions.patch_proposal import APPLY_PAYLOAD_TYPE, APPLY_PAYLOAD_VERSION, apply_payload_sha256


APPROVAL_VERSION = "v1"
DEFAULT_APPROVAL_TTL_SECONDS = 15 * 60
PATCH_BINDING_VERSION = "v0"
PATCH_APPLY_PURPOSE = "patch.apply"
DEFAULT_PATCH_PROPOSAL_DIR = Path(".ayex/patch_proposals")


class PatchBindingError(ValueError):
    pass


class ApprovalStoreError(RuntimeError):
    pass


class ApprovalStoreCorruptError(ApprovalStoreError):
    pass


class ApprovalTransitionError(ApprovalStoreError):
    pass


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def text_sha256(text: str) -> str:
    return hashlib.sha256(str(text or "").encode("utf-8")).hexdigest()


def approval_signature(payload: dict, secret: str | None = None) -> str:
    encoded = json.dumps(_signature_payload(payload), ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    key = secret if secret is not None else os.getenv("AYEX_APPROVAL_SECRET", "")
    if key:
        return hmac.new(key.encode("utf-8"), encoded, hashlib.sha256).hexdigest()
    return hashlib.sha256(encoded).hexdigest()


def build_approval_record(
    *,
    text: str,
    user_id: str,
    session_id: str,
    boundary: ActionBoundaryDecision,
    execution_contract: dict,
    now: datetime | None = None,
    ttl_seconds: int = DEFAULT_APPROVAL_TTL_SECONDS,
    approval_id: str | None = None,
    patch_binding: dict | None = None,
    approval_purpose: str = "",
    approved_operation: dict | None = None,
) -> dict:
    created_at = now or utc_now()
    expires_at = created_at + timedelta(seconds=ttl_seconds)
    redaction = redact_action_text_preview(text)
    record = {
        "approval_version": APPROVAL_VERSION,
        "approval_id": approval_id or f"appr_{uuid.uuid4().hex}",
        "event": "created",
        "status": "pending",
        "created_at": _iso(created_at),
        "expires_at": _iso(expires_at),
        "used_at": "",
        "user_id": str(user_id or "default"),
        "session_id": str(session_id or ""),
        "route": "/action",
        "request": {
            "text_sha256": text_sha256(text),
            "text_preview": redaction["text_preview"],
        },
        "boundary": {
            "decision": "confirmation_required",
            "scope": boundary.scope,
            "risk": boundary.risk,
            "reason": boundary.reason,
        },
        "execution_contract": summarize_agent_execution_contract(execution_contract),
        "approval_signature": "",
        "single_use": True,
        "redaction": {
            "applied": bool(redaction["applied"]),
            "reasons": list(redaction["reasons"]),
        },
    }
    if patch_binding:
        normalized_binding = _normalize_patch_binding(patch_binding)
        ok, reason = validate_patch_binding_safety(normalized_binding)
        if not ok:
            raise PatchBindingError(reason)
        record["patch_binding"] = normalized_binding
    if approval_purpose:
        record["approval_purpose"] = str(approval_purpose)
    if approved_operation:
        record["approved_operation"] = _normalize_approved_operation(approved_operation)
    record["approval_signature"] = approval_signature(record)
    return record


def build_approval_contract_v1(record: dict, boundary: ActionBoundaryDecision) -> dict:
    contract = record.get("execution_contract") if isinstance(record.get("execution_contract"), dict) else {}
    out = {
        "approval_contract_version": APPROVAL_VERSION,
        "approval_required": True,
        "approval_method": "resubmit_exact_request_with_approval_id",
        "approval_id": str(record.get("approval_id") or ""),
        "approval_text_sha256": str(record.get("request", {}).get("text_sha256") or ""),
        "approval_scope": boundary.scope,
        "approval_risk": boundary.risk,
        "approval_reason": boundary.reason,
        "approval_expires_at": str(record.get("expires_at") or ""),
        "approval_single_use": True,
        "approval_warning": "Bu islem dosya/state degistirebilir veya yan etki olusturabilir; onaylamadan once kapsam ve metni kontrol et.",
        "approval_touched_files": list(contract.get("touched_files") or []),
        "approval_state_domains_touched": list(contract.get("state_domains_touched") or []),
        "approval_status": str(record.get("status") or "pending"),
        "approval_validated": False,
    }
    if record.get("approval_purpose"):
        out["approval_purpose"] = str(record.get("approval_purpose") or "")
    if isinstance(record.get("approved_operation"), dict):
        operation = _normalize_approved_operation(record["approved_operation"])
        out["approved_operation"] = operation
        out["approved_operation_operation"] = operation["operation"]
    if isinstance(record.get("patch_binding"), dict):
        binding = _normalize_patch_binding(record["patch_binding"])
        out.update(
            {
                "patch_binding_version": binding["patch_binding_version"],
                "approval_patch_id": binding["patch_id"],
                "approval_patch_sha256": binding["patch_sha256"],
                "approval_apply_payload_sha256": binding["apply_payload_sha256"],
                "approval_patch_targets": [target["path"] for target in binding["targets"]],
            }
        )
    return out


def append_approval_event(path: str | Path, event: dict) -> None:
    target = Path(path)
    with _approval_store_lock(target):
        events = _read_events_unlocked(target, strict=True)
        _validate_event_transition(events, event)
        _append_approval_event_unlocked(target, event)


def create_pending_approval(
    path: str | Path,
    *,
    text: str,
    user_id: str,
    session_id: str,
    boundary: ActionBoundaryDecision,
    execution_contract: dict,
    now: datetime | None = None,
    ttl_seconds: int = DEFAULT_APPROVAL_TTL_SECONDS,
    patch_binding: dict | None = None,
    approval_purpose: str = "",
    approved_operation: dict | None = None,
) -> dict:
    record = build_approval_record(
        text=text,
        user_id=user_id,
        session_id=session_id,
        boundary=boundary,
        execution_contract=execution_contract,
        now=now,
        ttl_seconds=ttl_seconds,
        patch_binding=patch_binding,
        approval_purpose=approval_purpose,
        approved_operation=approved_operation,
    )
    append_approval_event(path, record)
    return record


def load_approval_state(path: str | Path, approval_id: str) -> dict | None:
    latest: dict | None = None
    for event in _read_events(path):
        if str(event.get("approval_id") or "") == str(approval_id or ""):
            latest = event
    return latest


def load_approval_states(path: str | Path) -> list[dict]:
    """Return the latest event for each approval without exposing log history."""

    latest: dict[str, dict] = {}
    for event in _read_events(path):
        approval_id = str(event.get("approval_id") or "").strip()
        if approval_id:
            latest[approval_id] = event
    return list(latest.values())


def count_pending_approvals(path: str | Path, *, now: datetime | None = None) -> int:
    current_time = now or utc_now()
    return sum(
        1
        for record in load_approval_states(path)
        if str(record.get("status") or "") == "pending" and not approval_is_expired(record, now=current_time)
    )


def validate_approval(
    path: str | Path,
    *,
    approval_id: str,
    text: str,
    user_id: str,
    session_id: str,
    boundary: ActionBoundaryDecision,
    execution_contract: dict,
    now: datetime | None = None,
    expected_patch_binding: dict | None = None,
) -> dict:
    try:
        record = _load_approval_state_strict(path, approval_id)
    except ApprovalStoreCorruptError:
        return _validation(False, "approval_store_corrupt", approval_id=approval_id)
    if not record:
        return _validation(False, "approval_not_found", approval_id=approval_id)
    if record.get("status") != "pending":
        return _validation(False, f"approval_not_pending:{record.get('status')}", record=record)
    try:
        expired = approval_is_expired(record, now=now)
    except (TypeError, ValueError):
        return _validation(False, "approval_expiry_invalid", record=record)
    if expired:
        return _validation(False, "approval_expired", record=record)
    if str(record.get("user_id") or "") != str(user_id or "default"):
        return _validation(False, "approval_user_mismatch", record=record)
    if str(record.get("session_id") or "") != str(session_id or ""):
        return _validation(False, "approval_session_mismatch", record=record)
    request = record.get("request") if isinstance(record.get("request"), dict) else {}
    if str(request.get("text_sha256") or "") != text_sha256(text):
        return _validation(False, "approval_text_hash_mismatch", record=record)
    boundary_data = record.get("boundary") if isinstance(record.get("boundary"), dict) else {}
    if boundary_data != {
        "decision": "confirmation_required",
        "scope": boundary.scope,
        "risk": boundary.risk,
        "reason": boundary.reason,
    }:
        return _validation(False, "approval_boundary_mismatch", record=record)
    contract_summary = summarize_agent_execution_contract(execution_contract)
    if (record.get("execution_contract") if isinstance(record.get("execution_contract"), dict) else {}) != contract_summary:
        return _validation(False, "approval_execution_contract_mismatch", record=record)
    ok, reason = compare_patch_bindings(
        expected_patch_binding,
        record.get("patch_binding") if isinstance(record.get("patch_binding"), dict) else None,
    )
    if not ok:
        return _validation(False, reason, record=record)
    if not hmac.compare_digest(str(record.get("approval_signature") or ""), approval_signature(record)):
        return _validation(False, "approval_signature_mismatch", record=record)
    return _validation(True, "", record=record)


def mark_approval_used(path: str | Path, record: dict, *, now: datetime | None = None) -> dict:
    target = Path(path)
    with _approval_store_lock(target):
        events = _read_events_unlocked(target, strict=True)
        current = _latest_event(events, str(record.get("approval_id") or ""))
        _validate_pending_transition_source(current, record, now=now)
        event = {
            **current,
            "event": "used",
            "status": "used",
            "used_at": _iso(now or utc_now()),
        }
        event["approval_signature"] = approval_signature(event)
        _append_approval_event_unlocked(target, event)
        return event


def approval_is_expired(record: dict, now: datetime | None = None) -> bool:
    expires_at = str(record.get("expires_at") or "")
    if not expires_at:
        return True
    return _parse_time(expires_at) <= (now or utc_now())


def build_revoke_approval_event(record: dict, reason: str = "manual_local_revoke", now: datetime | None = None) -> dict:
    revoked_at = now or utc_now()
    contract = record.get("execution_contract") if isinstance(record.get("execution_contract"), dict) else {}
    event = {
        "approval_version": APPROVAL_VERSION,
        "approval_id": str(record.get("approval_id") or ""),
        "event": "revoked",
        "status": "revoked",
        "created_at": str(record.get("created_at") or ""),
        "expires_at": str(record.get("expires_at") or ""),
        "used_at": "",
        "revoked_at": _iso(revoked_at),
        "revoked_by": "manual_local_cli",
        "revoke_reason": str(reason or "manual_local_revoke"),
        "user_id": str(record.get("user_id") or "default"),
        "session_id": str(record.get("session_id") or ""),
        "route": "/action",
        "request": dict(record.get("request") or {}),
        "boundary": dict(record.get("boundary") or {}),
        "execution_contract": {
            "agent_contract_version": str(contract.get("agent_contract_version") or ""),
            "task_type": str(contract.get("task_type") or ""),
            "execution_mode": str(contract.get("execution_mode") or ""),
            "touched_files": list(contract.get("touched_files") or []),
            "state_domains_touched": list(contract.get("state_domains_touched") or []),
        },
        "single_use": True,
        "redaction": dict(record.get("redaction") or {}),
        "approval_signature": "",
    }
    if isinstance(record.get("patch_binding"), dict):
        event["patch_binding"] = _normalize_patch_binding(record["patch_binding"])
    if record.get("approval_purpose"):
        event["approval_purpose"] = str(record.get("approval_purpose") or "")
    if isinstance(record.get("approved_operation"), dict):
        event["approved_operation"] = _normalize_approved_operation(record["approved_operation"])
    event["approval_signature"] = approval_signature(event)
    return event


def load_patch_proposal_for_binding(patch_id: str, proposal_dir: str | Path = DEFAULT_PATCH_PROPOSAL_DIR) -> dict:
    pid = str(patch_id or "")
    if not pid:
        raise PatchBindingError("patch_id_required")
    path = Path(proposal_dir) / f"{pid}.json"
    if not path.exists():
        raise PatchBindingError("patch_proposal_not_found")
    try:
        proposal = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise PatchBindingError("patch_proposal_corrupt") from exc
    if not isinstance(proposal, dict):
        raise PatchBindingError("patch_proposal_invalid")
    if str(proposal.get("patch_id") or "") != pid:
        raise PatchBindingError("patch_id_mismatch")
    return proposal


def build_patch_binding_from_proposal(proposal: dict) -> dict:
    if not isinstance(proposal, dict):
        raise PatchBindingError("patch_proposal_invalid")
    if str(proposal.get("patch_proposal_version") or "") != "v0":
        raise PatchBindingError("patch_proposal_version_unsupported")
    if str(proposal.get("status") or "") != "proposed":
        raise PatchBindingError("patch_proposal_status_not_proposed")
    patch_id = str(proposal.get("patch_id") or "")
    if not patch_id:
        raise PatchBindingError("patch_id_missing")
    patch = proposal.get("patch") if isinstance(proposal.get("patch"), dict) else {}
    patch_sha = str(patch.get("patch_sha256") or "")
    if not patch_sha:
        raise PatchBindingError("patch_sha256_missing")
    targets = proposal.get("targets") if isinstance(proposal.get("targets"), list) else []
    if len(targets) != 1:
        raise PatchBindingError("patch_target_count_invalid")
    target = targets[0] if isinstance(targets[0], dict) else {}
    normalized_target = {
        "path": str(target.get("path") or ""),
        "base_sha256": str(target.get("base_sha256") or ""),
        "after_sha256_expected": str(target.get("after_sha256_expected") or ""),
        "operation": str(target.get("operation") or ""),
    }
    if not all(normalized_target.values()):
        raise PatchBindingError("patch_target_fields_missing")
    apply_payload = proposal.get("apply_payload") if isinstance(proposal.get("apply_payload"), dict) else {}
    apply_payload_hash = _validate_apply_payload_for_binding(apply_payload, normalized_target)
    safety = proposal.get("safety") if isinstance(proposal.get("safety"), dict) else {}
    verification = proposal.get("verification_plan") if isinstance(proposal.get("verification_plan"), dict) else {}
    binding = {
        "patch_binding_version": PATCH_BINDING_VERSION,
        "patch_id": patch_id,
        "proposal_status": "proposed",
        "patch_sha256": patch_sha,
        "apply_payload_sha256": apply_payload_hash,
        "targets": [normalized_target],
        "safety": {
            "project_root_confined": bool(safety.get("project_root_confined", False)),
            "secret_path": bool(safety.get("secret_path", False)),
            "binary_file": bool(safety.get("binary_file", False)),
            "file_count": int(safety.get("file_count", 0) or 0),
            "patch_size_ok": bool(safety.get("patch_size_ok", False)),
            "target_size_ok": bool(safety.get("target_size_ok", False)),
            "symlink_safe": bool(safety.get("symlink_safe", False)),
        },
        "verification_plan_checks": [str(item) for item in (verification.get("checks") if isinstance(verification.get("checks"), list) else [])],
    }
    ok, reason = validate_patch_binding_safety(binding)
    if not ok:
        raise PatchBindingError(reason)
    return binding


def build_patch_apply_approved_operation(patch_binding: dict) -> dict:
    binding = _normalize_patch_binding(patch_binding)
    ok, reason = validate_patch_binding_safety(binding)
    if not ok:
        raise PatchBindingError(reason)
    return {
        "operation": PATCH_APPLY_PURPOSE,
        "patch_id": binding["patch_id"],
        "patch_sha256": binding["patch_sha256"],
        "apply_payload_sha256": binding["apply_payload_sha256"],
        "targets": [
            {
                "path": target["path"],
                "base_sha256": target["base_sha256"],
                "after_sha256_expected": target["after_sha256_expected"],
                "operation": target["operation"],
            }
            for target in binding["targets"]
        ],
    }


def validate_patch_apply_approval(
    approval_id_or_record,
    *,
    approval_path: str | Path | None = None,
    user_id: str,
    session_id: str,
    expected_patch_binding: dict,
    expected_approved_operation: dict,
    now: datetime | None = None,
) -> dict:
    record = approval_id_or_record if isinstance(approval_id_or_record, dict) else None
    approval_id = ""
    if record is None:
        approval_id = str(approval_id_or_record or "")
        if approval_path is None:
            return _validation(False, "approval_path_required", approval_id=approval_id)
        try:
            record = _load_approval_state_strict(approval_path, approval_id)
        except ApprovalStoreCorruptError:
            return _validation(False, "approval_store_corrupt", approval_id=approval_id)
    if not record:
        return _validation(False, "approval_not_found", approval_id=approval_id)
    if record.get("status") != "pending":
        return _validation(False, f"approval_not_pending:{record.get('status')}", record=record)
    try:
        expired = approval_is_expired(record, now=now)
    except (TypeError, ValueError):
        return _validation(False, "approval_expiry_invalid", record=record)
    if expired:
        return _validation(False, "approval_expired", record=record)
    if str(record.get("user_id") or "") != str(user_id or "default"):
        return _validation(False, "approval_user_mismatch", record=record)
    if str(record.get("session_id") or "") != str(session_id or ""):
        return _validation(False, "approval_session_mismatch", record=record)
    if record.get("single_use") is not True:
        return _validation(False, "approval_single_use_required", record=record)
    if str(record.get("approval_purpose") or "") != PATCH_APPLY_PURPOSE:
        return _validation(False, "approval_purpose_mismatch", record=record)
    ok, reason = compare_approved_operations(expected_approved_operation, record.get("approved_operation") if isinstance(record.get("approved_operation"), dict) else None)
    if not ok:
        return _validation(False, reason, record=record)
    ok, reason = compare_patch_bindings(expected_patch_binding, record.get("patch_binding") if isinstance(record.get("patch_binding"), dict) else None)
    if not ok:
        return _validation(False, reason, record=record)
    if not hmac.compare_digest(str(record.get("approval_signature") or ""), approval_signature(record)):
        return _validation(False, "approval_signature_mismatch", record=record)
    return _validation(True, "", record=record)


def validate_patch_binding_safety(binding: dict) -> tuple[bool, str]:
    if not isinstance(binding, dict):
        return False, "patch_binding_invalid"
    if str(binding.get("patch_binding_version") or "") != PATCH_BINDING_VERSION:
        return False, "patch_binding_version_unsupported"
    if not str(binding.get("patch_id") or ""):
        return False, "patch_id_missing"
    if str(binding.get("proposal_status") or "") != "proposed":
        return False, "patch_proposal_status_not_proposed"
    if not str(binding.get("patch_sha256") or ""):
        return False, "patch_sha256_missing"
    if not str(binding.get("apply_payload_sha256") or ""):
        return False, "patch_apply_payload_sha256_missing"
    targets = binding.get("targets") if isinstance(binding.get("targets"), list) else []
    if len(targets) != 1:
        return False, "patch_target_count_invalid"
    target = targets[0] if isinstance(targets[0], dict) else {}
    if not all(str(target.get(key) or "") for key in ("path", "base_sha256", "after_sha256_expected", "operation")):
        return False, "patch_target_fields_missing"
    safety = binding.get("safety") if isinstance(binding.get("safety"), dict) else {}
    if safety.get("project_root_confined") is not True:
        return False, "patch_unsafe:project_root_confined"
    if safety.get("secret_path") is True:
        return False, "patch_unsafe:secret_path"
    if safety.get("binary_file") is True:
        return False, "patch_unsafe:binary_file"
    if int(safety.get("file_count", 0) or 0) != 1:
        return False, "patch_unsafe:file_count"
    if safety.get("patch_size_ok") is not True:
        return False, "patch_unsafe:patch_size"
    if safety.get("target_size_ok") is not True:
        return False, "patch_unsafe:target_size"
    if safety.get("symlink_safe") is not True:
        return False, "patch_unsafe:symlink"
    checks = binding.get("verification_plan_checks") if isinstance(binding.get("verification_plan_checks"), list) else []
    if not checks:
        return False, "patch_verification_plan_missing"
    return True, ""


def compare_patch_bindings(expected: dict | None, actual: dict | None) -> tuple[bool, str]:
    if expected is None and actual is None:
        return True, ""
    if expected is not None and actual is None:
        return False, "patch_binding_missing"
    if expected is None and actual is not None:
        return False, "patch_binding_expected_missing"
    expected_norm = _normalize_patch_binding(expected or {})
    actual_norm = _normalize_patch_binding(actual or {})
    if expected_norm.get("patch_id") != actual_norm.get("patch_id"):
        return False, "patch_id_mismatch"
    if expected_norm.get("proposal_status") != actual_norm.get("proposal_status"):
        return False, "patch_proposal_status_mismatch"
    if expected_norm.get("patch_sha256") != actual_norm.get("patch_sha256"):
        return False, "patch_sha256_mismatch"
    if expected_norm.get("apply_payload_sha256") != actual_norm.get("apply_payload_sha256"):
        return False, "patch_apply_payload_sha256_mismatch"
    expected_targets = expected_norm.get("targets") if isinstance(expected_norm.get("targets"), list) else []
    actual_targets = actual_norm.get("targets") if isinstance(actual_norm.get("targets"), list) else []
    if len(expected_targets) != len(actual_targets):
        return False, "patch_target_mismatch"
    for expected_target, actual_target in zip(expected_targets, actual_targets):
        if str(expected_target.get("path") or "") != str(actual_target.get("path") or ""):
            return False, "patch_target_mismatch"
        if str(expected_target.get("operation") or "") != str(actual_target.get("operation") or ""):
            return False, "patch_target_mismatch"
        if str(expected_target.get("base_sha256") or "") != str(actual_target.get("base_sha256") or ""):
            return False, "patch_base_sha256_mismatch"
        if str(expected_target.get("after_sha256_expected") or "") != str(actual_target.get("after_sha256_expected") or ""):
            return False, "patch_after_sha256_mismatch"
    if expected_norm.get("safety") != actual_norm.get("safety"):
        return False, "patch_safety_mismatch"
    if expected_norm.get("verification_plan_checks") != actual_norm.get("verification_plan_checks"):
        return False, "patch_verification_plan_mismatch"
    return True, ""


def compare_approved_operations(expected: dict | None, actual: dict | None) -> tuple[bool, str]:
    if expected is None and actual is None:
        return True, ""
    if expected is not None and actual is None:
        return False, "approved_operation_missing"
    if expected is None and actual is not None:
        return False, "approved_operation_expected_missing"
    expected_norm = _normalize_approved_operation(expected or {})
    actual_norm = _normalize_approved_operation(actual or {})
    if expected_norm.get("operation") != actual_norm.get("operation"):
        return False, "approved_operation_operation_mismatch"
    if expected_norm.get("patch_id") != actual_norm.get("patch_id"):
        return False, "approved_operation_patch_id_mismatch"
    if expected_norm.get("patch_sha256") != actual_norm.get("patch_sha256"):
        return False, "approved_operation_patch_sha256_mismatch"
    if expected_norm.get("apply_payload_sha256") != actual_norm.get("apply_payload_sha256"):
        return False, "approved_operation_apply_payload_sha256_mismatch"
    expected_targets = expected_norm.get("targets") if isinstance(expected_norm.get("targets"), list) else []
    actual_targets = actual_norm.get("targets") if isinstance(actual_norm.get("targets"), list) else []
    if len(expected_targets) != len(actual_targets):
        return False, "approved_operation_target_mismatch"
    for expected_target, actual_target in zip(expected_targets, actual_targets):
        if str(expected_target.get("path") or "") != str(actual_target.get("path") or ""):
            return False, "approved_operation_target_mismatch"
        if str(expected_target.get("operation") or "") != str(actual_target.get("operation") or ""):
            return False, "approved_operation_target_mismatch"
        if str(expected_target.get("base_sha256") or "") != str(actual_target.get("base_sha256") or ""):
            return False, "approved_operation_base_sha256_mismatch"
        if str(expected_target.get("after_sha256_expected") or "") != str(actual_target.get("after_sha256_expected") or ""):
            return False, "approved_operation_after_sha256_mismatch"
    return True, ""


def approval_metrics_from_validation(result: dict) -> dict:
    record = result.get("record") if isinstance(result.get("record"), dict) else {}
    operation = _normalize_approved_operation(record.get("approved_operation") if isinstance(record.get("approved_operation"), dict) else {})
    return {
        "approval_contract_version": APPROVAL_VERSION,
        "approval_id": str(record.get("approval_id") or result.get("approval_id") or ""),
        "approval_validated": bool(result.get("ok", False)),
        "approval_status": str(record.get("status") or ""),
        "approval_failure_reason": str(result.get("reason") or ""),
        "approval_purpose": str(record.get("approval_purpose") or ""),
        "approved_operation_operation": operation["operation"],
    }


def _signature_payload(record: dict) -> dict:
    boundary = record.get("boundary") if isinstance(record.get("boundary"), dict) else {}
    request = record.get("request") if isinstance(record.get("request"), dict) else {}
    contract = record.get("execution_contract") if isinstance(record.get("execution_contract"), dict) else {}
    payload = {
        "approval_version": record.get("approval_version"),
        "approval_id": record.get("approval_id"),
        "user_id": record.get("user_id"),
        "session_id": record.get("session_id"),
        "text_sha256": request.get("text_sha256"),
        "boundary_scope": boundary.get("scope"),
        "boundary_risk": boundary.get("risk"),
        "boundary_reason": boundary.get("reason"),
        "execution_contract": contract,
        "expires_at": record.get("expires_at"),
    }
    if isinstance(record.get("patch_binding"), dict):
        payload["patch_binding"] = _normalize_patch_binding(record["patch_binding"])
    if record.get("approval_purpose"):
        payload["approval_purpose"] = str(record.get("approval_purpose") or "")
    if isinstance(record.get("approved_operation"), dict):
        payload["approved_operation"] = _normalize_approved_operation(record["approved_operation"])
    return payload


def _normalize_patch_binding(binding: dict) -> dict:
    raw = binding if isinstance(binding, dict) else {}
    targets = raw.get("targets") if isinstance(raw.get("targets"), list) else []
    normalized_targets = []
    for target in targets:
        target_data = target if isinstance(target, dict) else {}
        normalized_targets.append(
            {
                "path": str(target_data.get("path") or ""),
                "base_sha256": str(target_data.get("base_sha256") or ""),
                "after_sha256_expected": str(target_data.get("after_sha256_expected") or ""),
                "operation": str(target_data.get("operation") or ""),
            }
        )
    safety = raw.get("safety") if isinstance(raw.get("safety"), dict) else {}
    checks = raw.get("verification_plan_checks") if isinstance(raw.get("verification_plan_checks"), list) else []
    return {
        "patch_binding_version": str(raw.get("patch_binding_version") or ""),
        "patch_id": str(raw.get("patch_id") or ""),
        "proposal_status": str(raw.get("proposal_status") or ""),
        "patch_sha256": str(raw.get("patch_sha256") or ""),
        "apply_payload_sha256": str(raw.get("apply_payload_sha256") or ""),
        "targets": normalized_targets,
        "safety": {
            "project_root_confined": bool(safety.get("project_root_confined", False)),
            "secret_path": bool(safety.get("secret_path", False)),
            "binary_file": bool(safety.get("binary_file", False)),
            "file_count": int(safety.get("file_count", 0) or 0),
            "patch_size_ok": bool(safety.get("patch_size_ok", False)),
            "target_size_ok": bool(safety.get("target_size_ok", False)),
            "symlink_safe": bool(safety.get("symlink_safe", False)),
        },
        "verification_plan_checks": [str(item) for item in checks],
    }


def _normalize_approved_operation(operation: dict) -> dict:
    raw = operation if isinstance(operation, dict) else {}
    targets = raw.get("targets") if isinstance(raw.get("targets"), list) else []
    normalized_targets = []
    for target in targets:
        target_data = target if isinstance(target, dict) else {}
        normalized_targets.append(
            {
                "path": str(target_data.get("path") or ""),
                "base_sha256": str(target_data.get("base_sha256") or ""),
                "after_sha256_expected": str(target_data.get("after_sha256_expected") or ""),
                "operation": str(target_data.get("operation") or ""),
            }
        )
    return {
        "operation": str(raw.get("operation") or ""),
        "patch_id": str(raw.get("patch_id") or ""),
        "patch_sha256": str(raw.get("patch_sha256") or ""),
        "apply_payload_sha256": str(raw.get("apply_payload_sha256") or ""),
        "targets": normalized_targets,
    }


def _validate_apply_payload_for_binding(payload: dict, target: dict) -> str:
    if not isinstance(payload, dict) or not payload:
        raise PatchBindingError("patch_apply_payload_missing")
    if str(payload.get("apply_payload_version") or "") != APPLY_PAYLOAD_VERSION:
        raise PatchBindingError("patch_apply_payload_version_unsupported")
    if str(payload.get("type") or "") != APPLY_PAYLOAD_TYPE:
        raise PatchBindingError("patch_apply_payload_type_unsupported")
    if str(payload.get("encoding") or "") != "utf-8":
        raise PatchBindingError("patch_apply_payload_encoding_unsupported")
    if str(payload.get("target_path") or "") != str(target.get("path") or ""):
        raise PatchBindingError("patch_apply_payload_target_mismatch")
    if str(payload.get("base_sha256") or "") != str(target.get("base_sha256") or ""):
        raise PatchBindingError("patch_apply_payload_base_mismatch")
    if str(payload.get("after_sha256_expected") or "") != str(target.get("after_sha256_expected") or ""):
        raise PatchBindingError("patch_apply_payload_after_mismatch")
    if not str(payload.get("after_content_b64") or ""):
        raise PatchBindingError("patch_apply_payload_content_missing")
    try:
        decoded = base64.b64decode(str(payload.get("after_content_b64") or "").encode("ascii"), validate=True)
    except Exception as exc:
        raise PatchBindingError("patch_apply_payload_content_invalid") from exc
    if hashlib.sha256(decoded).hexdigest() != str(target.get("after_sha256_expected") or ""):
        raise PatchBindingError("patch_apply_payload_after_hash_mismatch")
    if int(payload.get("after_size_bytes", -1) or -1) != len(decoded):
        raise PatchBindingError("patch_apply_payload_size_invalid")
    actual_hash = apply_payload_sha256(payload)
    if str(payload.get("apply_payload_sha256") or "") != actual_hash:
        raise PatchBindingError("patch_apply_payload_sha256_mismatch")
    return actual_hash


def _validation(ok: bool, reason: str, *, record: dict | None = None, approval_id: str = "") -> dict:
    return {
        "ok": ok,
        "reason": reason,
        "record": record or {},
        "approval_id": str((record or {}).get("approval_id") or approval_id or ""),
    }


def _read_events(path: str | Path) -> list[dict]:
    return _read_events_unlocked(Path(path), strict=False)


def _read_events_unlocked(path: str | Path, *, strict: bool) -> list[dict]:
    target = Path(path)
    if not target.exists():
        return []
    try:
        payload = target.read_bytes()
        text = payload.decode("utf-8")
    except (OSError, UnicodeError) as exc:
        if strict:
            raise ApprovalStoreCorruptError("approval_store_unreadable") from exc
        return []
    if strict and payload and not payload.endswith(b"\n"):
        raise ApprovalStoreCorruptError("approval_store_partial_line")
    events: list[dict] = []
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError as exc:
            if strict:
                raise ApprovalStoreCorruptError("approval_store_malformed_json") from exc
            continue
        if not isinstance(event, dict):
            if strict:
                raise ApprovalStoreCorruptError("approval_store_event_invalid")
            continue
        events.append(event)
    return events


def _load_approval_state_strict(path: str | Path, approval_id: str) -> dict | None:
    return _latest_event(_read_events_unlocked(path, strict=True), approval_id)


def _latest_event(events: list[dict], approval_id: str) -> dict | None:
    latest: dict | None = None
    expected = str(approval_id or "")
    for event in events:
        if str(event.get("approval_id") or "") == expected:
            latest = event
    return latest


@contextmanager
def _approval_store_lock(target: Path) -> Iterator[None]:
    target.parent.mkdir(parents=True, exist_ok=True)
    lock_path = target.with_name(f"{target.name}.lock")
    with lock_path.open("a+", encoding="utf-8") as lock_handle:
        fcntl.flock(lock_handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock_handle.fileno(), fcntl.LOCK_UN)


def _validate_event_transition(events: list[dict], event: dict) -> None:
    if not isinstance(event, dict):
        raise ApprovalStoreError("approval_event_invalid")
    approval_id = str(event.get("approval_id") or "").strip()
    if not approval_id:
        raise ApprovalStoreError("approval_id_required")
    event_type = str(event.get("event") or "")
    status = str(event.get("status") or "")
    current = _latest_event(events, approval_id)
    if event_type == "created" and status == "pending":
        if current is not None:
            raise ApprovalTransitionError("approval_id_already_exists")
        if not hmac.compare_digest(str(event.get("approval_signature") or ""), approval_signature(event)):
            raise ApprovalTransitionError("approval_signature_mismatch")
        return
    if (event_type, status) not in {("used", "used"), ("revoked", "revoked")}:
        raise ApprovalTransitionError("approval_transition_unsupported")
    _validate_pending_transition_source(current, event)


def _validate_pending_transition_source(current: dict | None, source: dict, *, now: datetime | None = None) -> None:
    approval_id = str(source.get("approval_id") or "")
    if current is None:
        raise ApprovalTransitionError("approval_not_found")
    current_status = str(current.get("status") or "")
    if current_status != "pending":
        raise ApprovalTransitionError(f"approval_not_pending:{current_status}")
    try:
        expired = approval_is_expired(current, now=now)
    except (TypeError, ValueError) as exc:
        raise ApprovalTransitionError("approval_expiry_invalid") from exc
    if expired:
        raise ApprovalTransitionError("approval_expired")
    if current.get("single_use") is not True:
        raise ApprovalTransitionError("approval_single_use_required")
    if str(current.get("approval_id") or "") != approval_id:
        raise ApprovalTransitionError("approval_id_mismatch")
    current_signature = str(current.get("approval_signature") or "")
    source_signature = str(source.get("approval_signature") or "")
    if not hmac.compare_digest(current_signature, approval_signature(current)):
        raise ApprovalTransitionError("approval_signature_mismatch")
    if not hmac.compare_digest(source_signature, approval_signature(source)):
        raise ApprovalTransitionError("approval_signature_mismatch")
    if _signature_payload(current) != _signature_payload(source):
        raise ApprovalTransitionError("approval_transition_binding_mismatch")


def _append_approval_event_unlocked(target: Path, event: dict) -> None:
    try:
        existing = target.read_bytes() if target.exists() else b""
    except OSError as exc:
        raise ApprovalStoreError("approval_store_read_failed") from exc
    if existing and not existing.endswith(b"\n"):
        raise ApprovalStoreCorruptError("approval_store_partial_line")
    serialized = json.dumps(_jsonable(event), ensure_ascii=False, sort_keys=True).encode("utf-8") + b"\n"
    _replace_approval_store_bytes_unlocked(target, existing + serialized)


def _replace_approval_store_bytes_unlocked(target: Path, payload: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=target.parent,
            prefix=f".{target.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temporary_path = Path(handle.name)
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        if target.exists():
            os.chmod(temporary_path, target.stat().st_mode & 0o777)
        else:
            os.chmod(temporary_path, 0o600)
        os.replace(temporary_path, target)
        temporary_path = None
        _fsync_directory(target.parent)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def _fsync_directory(path: Path) -> None:
    directory_fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(directory_fd)
    finally:
        os.close(directory_fd)


def _parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return value
