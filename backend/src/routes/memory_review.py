from __future__ import annotations

import json
import re
import secrets
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request

from backend.src.context_engine.review_queue import (
    MemoryReviewStatus,
    memory_review_queue_path,
    read_memory_review_queue_items,
    transition_memory_review_queue_item_status,
    update_memory_review_queue_item_status,
)
from backend.src.context_engine.models import SensitivityLevel
from backend.src.routes.deps import get_services
from backend.src.schemas import (
    MemoryApplyRequest,
    MemoryLifecycleResponse,
    MemoryRecordItemResponse,
    MemoryRecordListResponse,
    MemoryReviewDecisionRequest,
    MemoryReviewDecisionResponse,
    MemoryReviewItemResponse,
    MemoryReviewResponse,
    MemoryUndoRequest,
)
from backend.src.services.container import BackendServices

PROJECT_ROOT = Path(__file__).resolve().parents[3]
MAX_ITEMS = 10
MAX_SUMMARY_CHARS = 120
MAX_REASON_CHARS = 140

router = APIRouter()


@router.get("/memory/review", response_model=MemoryReviewResponse)
def memory_review(services: BackendServices = Depends(get_services)) -> MemoryReviewResponse:
    """Read-only, redacted view of pending memory review candidates."""

    path, _audit_path = _memory_review_paths(services)
    items, _malformed_count, _exists = read_memory_review_queue_items(path)
    pending = [item for item in items if item.review_status == MemoryReviewStatus.PENDING_REVIEW]
    approved = [item for item in items if item.review_status == MemoryReviewStatus.APPROVED_FOR_PERSISTENCE]
    pending.sort(key=lambda item: item.created_at or "", reverse=True)
    approved.sort(key=lambda item: item.reviewed_at or item.created_at or "", reverse=True)

    return MemoryReviewResponse(
        ok=True,
        read_only=True,
        total_pending=len(pending),
        total_approved_pending_apply=len(approved),
        items=[_safe_item(item) for item in pending[:MAX_ITEMS]],
        approved_items=[_safe_item(item) for item in approved[:MAX_ITEMS]],
    )


@router.get("/memory/records", response_model=MemoryRecordListResponse)
def list_memory_records(services: BackendServices = Depends(get_services)) -> MemoryRecordListResponse:
    rows = services.state.list_memory_records(limit=20, include_rolled_back=True)
    items = [
        MemoryRecordItemResponse(
            id=str(row["id"]),
            review_item_id=str(row["review_item_id"]),
            memory_type=str(row["memory_type"]),
            project_id=str(row["project_id"]),
            confidence=round(float(row["confidence"] or 0.0), 3),
            lifecycle_status=str(row["lifecycle_status"]),
            reconciliation_status=str(row.get("reconciliation_status") or "unknown"),
            applied_version=int(row["applied_version"] or 1),
            redacted_summary=_redacted_summary(str(row["redacted_summary"])),
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
        )
        for row in rows
    ]
    return MemoryRecordListResponse(total=len(items), items=items)


@router.post("/memory/review/{item_id}/approve", response_model=MemoryReviewDecisionResponse)
def approve_memory_review_item(
    item_id: str,
    request: Request,
    payload: MemoryReviewDecisionRequest | None = None,
    services: BackendServices = Depends(get_services),
) -> MemoryReviewDecisionResponse:
    return _decide_memory_review_item(
        item_id=item_id,
        new_status=MemoryReviewStatus.APPROVED_FOR_PERSISTENCE,
        payload=payload,
        request=request,
        services=services,
    )


@router.post("/memory/review/{item_id}/reject", response_model=MemoryReviewDecisionResponse)
def reject_memory_review_item(
    item_id: str,
    request: Request,
    payload: MemoryReviewDecisionRequest | None = None,
    services: BackendServices = Depends(get_services),
) -> MemoryReviewDecisionResponse:
    return _decide_memory_review_item(
        item_id=item_id,
        new_status=MemoryReviewStatus.REJECTED,
        payload=payload,
        request=request,
        services=services,
    )


@router.post("/memory/review/{item_id}/apply", response_model=MemoryLifecycleResponse)
def apply_memory_review_item(
    item_id: str,
    request: Request,
    payload: MemoryApplyRequest,
    services: BackendServices = Depends(get_services),
) -> MemoryLifecycleResponse:
    if not payload.confirm:
        raise HTTPException(status_code=409, detail="Explicit apply confirmation is required")
    queue_path, _audit_path = _memory_review_paths(services)
    item = _find_review_item(queue_path, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="memory_review_item_not_found")
    if item.review_status not in {
        MemoryReviewStatus.APPROVED_FOR_PERSISTENCE,
        MemoryReviewStatus.APPLIED_TO_MEMORY,
    }:
        raise HTTPException(status_code=409, detail="memory_review_item_not_approved")
    if item.sensitivity == SensitivityLevel.HIGH:
        raise HTTPException(status_code=409, detail="high_sensitivity_memory_requires_manual_handling")

    actor = str(getattr(getattr(request, "state", None), "user_id", "ayex"))
    try:
        record, reason = services.state.apply_memory_record(
            review_item_id=item.review_item_id,
            memory_type=item.candidate_type.value,
            content=item.suggested_normalized_statement or item.statement,
            project_id=item.detected_project_id or "",
            confidence=item.confidence,
            source_ref=item.candidate_id,
            actor=actor,
        )
    except Exception as exc:
        raise HTTPException(status_code=409, detail="memory_apply_failed") from exc
    if reason == "duplicate_active_memory":
        raise HTTPException(status_code=409, detail=reason)
    if not record:
        raise HTTPException(status_code=409, detail=reason or "memory_apply_failed")

    queue_synchronized, reconciliation_status = _synchronize_queue_status(
        queue_path,
        review_item_id=item_id,
        expected_status=MemoryReviewStatus.APPROVED_FOR_PERSISTENCE,
        target_status=MemoryReviewStatus.APPLIED_TO_MEMORY,
    )
    record, reconciliation_status, reconciliation_required = _persist_reconciliation_status(
        services.state,
        record,
        queue_synchronized=queue_synchronized,
        reconciliation_status=reconciliation_status,
    )
    return _memory_lifecycle_response(
        record,
        event_type="memory_applied",
        reason=reason if not reconciliation_required else reconciliation_status,
        queue_synchronized=queue_synchronized,
        reconciliation_status=reconciliation_status,
        reconciliation_required=reconciliation_required,
    )


@router.post("/memory/{memory_id}/undo", response_model=MemoryLifecycleResponse)
def undo_memory_record(
    memory_id: str,
    request: Request,
    payload: MemoryUndoRequest,
    services: BackendServices = Depends(get_services),
) -> MemoryLifecycleResponse:
    if not payload.confirm:
        raise HTTPException(status_code=409, detail="Explicit undo confirmation is required")
    actor = str(getattr(getattr(request, "state", None), "user_id", "ayex"))
    try:
        record, reason = services.state.undo_memory_record(memory_id, actor=actor)
    except Exception as exc:
        raise HTTPException(status_code=409, detail="memory_undo_failed") from exc
    if not record:
        raise HTTPException(status_code=404 if reason == "memory_record_not_found" else 409, detail=reason)
    queue_synchronized = True
    reconciliation_status = "synchronized"
    if record["lifecycle_status"] == "rolled_back":
        queue_path, _audit_path = _memory_review_paths(services)
        queue_synchronized, reconciliation_status = _synchronize_queue_status(
            queue_path,
            review_item_id=record["review_item_id"],
            expected_status=MemoryReviewStatus.APPLIED_TO_MEMORY,
            target_status=MemoryReviewStatus.ROLLED_BACK,
            reviewer_note=payload.reason,
        )
    record, reconciliation_status, reconciliation_required = _persist_reconciliation_status(
        services.state,
        record,
        queue_synchronized=queue_synchronized,
        reconciliation_status=reconciliation_status,
    )
    return _memory_lifecycle_response(
        record,
        event_type="memory_rolled_back",
        reason=reason if not reconciliation_required else reconciliation_status,
        queue_synchronized=queue_synchronized,
        reconciliation_status=reconciliation_status,
        reconciliation_required=reconciliation_required,
    )


def _decide_memory_review_item(
    *,
    item_id: str,
    new_status: MemoryReviewStatus,
    payload: MemoryReviewDecisionRequest | None,
    request: Request,
    services: BackendServices | None = None,
) -> MemoryReviewDecisionResponse:
    queue_path, audit_path = _memory_review_paths(services)
    previous, updated, reason = update_memory_review_queue_item_status(
        queue_path,
        review_item_id=item_id,
        new_status=new_status,
        reviewer_note=(payload.reviewer_note if payload else ""),
    )
    if reason or not previous or not updated:
        failure_reason = reason or "memory_review_decision_not_applied"
        status_code = 404 if failure_reason == "memory_review_item_not_found" else 409
        raise HTTPException(status_code=status_code, detail=failure_reason)
    if previous.review_status != MemoryReviewStatus.PENDING_REVIEW or updated.review_status != new_status:
        raise HTTPException(status_code=409, detail="memory_review_decision_not_applied")

    audit_event_id = _append_memory_review_audit_event(
        previous=previous,
        updated=updated,
        user_id=str(getattr(getattr(request, "state", None), "user_id", "ayex")),
        decision=new_status.value,
        reason=reason or "memory_review_decision_recorded",
        audit_path=audit_path,
    )
    safe = _safe_item(updated)
    return MemoryReviewDecisionResponse(
        ok=True,
        read_only=False,
        id=safe.id,
        previous_status=previous.review_status.value,
        new_status=updated.review_status.value,
        audit_event_id=audit_event_id,
        redacted_summary=safe.redacted_summary,
        reason=safe.reason,
    )


def _append_memory_review_audit_event(
    *, previous, updated, user_id: str, decision: str, reason: str, audit_path: Path | None = None
) -> str:
    event_id = f"memreview_audit_{datetime.now(tz=timezone.utc).strftime('%Y%m%dT%H%M%SZ')}_{secrets.token_hex(4)}"
    event = {
        "event_id": event_id,
        "created_at": datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "user_id": _redact_sensitive_text(user_id),
        "review_item_id": updated.review_item_id,
        "candidate_id": updated.candidate_id,
        "candidate_type": updated.candidate_type.value,
        "decision": decision,
        "previous_status": previous.review_status.value,
        "new_status": updated.review_status.value,
        "reason": _redact_sensitive_text(reason),
        "redaction": "raw_evidence_not_recorded",
    }
    target_path = audit_path or _memory_review_paths()[1]
    target_path.parent.mkdir(parents=True, exist_ok=True)
    with target_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(event, ensure_ascii=False, sort_keys=True) + "\n")
    return event_id


def _memory_review_paths(services: object | None = None) -> tuple[Path, Path]:
    settings = getattr(services, "settings", None)
    if settings is None:
        queue_path = memory_review_queue_path(PROJECT_ROOT)
        return queue_path, queue_path.parent / "memory_review_audit.jsonl"

    data_dir_value = str(getattr(settings, "data_dir", "") or "").strip()
    queue_path_value = str(getattr(settings, "memory_review_queue_path", "") or "").strip()
    data_dir = Path(data_dir_value).expanduser().resolve() if data_dir_value else None
    if queue_path_value:
        queue_path = Path(queue_path_value).expanduser().resolve()
    elif data_dir is not None:
        queue_path = data_dir / "memory_review_queue.jsonl"
    else:
        queue_path = memory_review_queue_path(PROJECT_ROOT)

    audit_dir = data_dir if data_dir is not None else queue_path.parent
    return queue_path, audit_dir / "memory_review_audit.jsonl"


def _safe_item(item) -> MemoryReviewItemResponse:
    return MemoryReviewItemResponse(
        id=str(item.review_item_id or item.candidate_id or ""),
        status=item.review_status.value,
        created_at=str(item.created_at or ""),
        source_type=item.created_from.value,
        suggested_memory_type=item.candidate_type.value,
        confidence=round(float(item.confidence or 0.0), 3),
        redacted_summary=_redacted_summary(item.suggested_normalized_statement or item.statement),
        reason=_redacted_reason(item.reason_codes),
    )


def _find_review_item(path: Path, item_id: str):
    items, malformed, _exists = read_memory_review_queue_items(path)
    if malformed:
        raise HTTPException(status_code=409, detail="memory_review_queue_has_malformed_rows")
    return next((item for item in items if item.review_item_id == item_id), None)


def _synchronize_queue_status(
    queue_path: Path,
    *,
    review_item_id: str,
    expected_status: MemoryReviewStatus,
    target_status: MemoryReviewStatus,
    reviewer_note: str = "",
) -> tuple[bool, str]:
    try:
        _previous, updated, _reason = transition_memory_review_queue_item_status(
            queue_path,
            review_item_id=review_item_id,
            expected_statuses={expected_status},
            new_status=target_status,
            reviewer_note=reviewer_note,
        )
        if updated and updated.review_status == target_status:
            return True, "synchronized"

        items, malformed, _exists = read_memory_review_queue_items(queue_path)
        if not malformed:
            current = next((item for item in items if item.review_item_id == review_item_id), None)
            if current and current.review_status == target_status:
                return True, "synchronized"
    except Exception:
        pass
    return False, "queue_sync_required"


def _persist_reconciliation_status(
    state,
    record: dict,
    *,
    queue_synchronized: bool,
    reconciliation_status: str,
) -> tuple[dict, str, bool]:
    operation_id = str(record.get("operation_id") or "")
    audit_event_id = str(record.get("audit_event_id") or "")
    desired_status = "synchronized" if queue_synchronized else "queue_sync_required"
    try:
        updated = state.set_memory_reconciliation_status(
            str(record["id"]),
            status=desired_status,
            operation_id=operation_id,
            audit_event_id=audit_event_id,
        )
    except Exception:
        return record, "state_sync_required", True
    if not updated:
        return record, "state_sync_required", True
    updated.update(operation_id=operation_id, audit_event_id=audit_event_id)
    return updated, reconciliation_status, not queue_synchronized


def _memory_lifecycle_response(
    record: dict,
    *,
    event_type: str,
    reason: str = "",
    queue_synchronized: bool = True,
    reconciliation_status: str = "synchronized",
    reconciliation_required: bool = False,
) -> MemoryLifecycleResponse:
    return MemoryLifecycleResponse(
        ok=not reconciliation_required,
        id=str(record["id"]),
        review_item_id=str(record["review_item_id"]),
        lifecycle_status=str(record["lifecycle_status"]),
        memory_type=str(record["memory_type"]),
        redacted_summary=_redacted_summary(str(record["redacted_summary"])),
        applied_version=int(record["applied_version"] or 1),
        audit_event_type=event_type,
        operation_id=str(record.get("operation_id") or ""),
        audit_event_id=str(record.get("audit_event_id") or ""),
        queue_synchronized=queue_synchronized,
        reconciliation_required=reconciliation_required,
        reconciliation_status=reconciliation_status,
        reason=str(reason or ""),
    )


def _redacted_summary(value: str) -> str:
    text = _redact_sensitive_text(value)
    if not text:
        return "Memory adayi var; icerik guvenlik nedeniyle gosterilmiyor."
    if len(text) <= MAX_SUMMARY_CHARS:
        return text
    return f"{text[: MAX_SUMMARY_CHARS - 1]}…"


def _redacted_reason(reason_codes: list[str]) -> str:
    codes = [_redact_sensitive_text(code).strip() for code in reason_codes[:4] if str(code or "").strip()]
    if not codes:
        return "review_required_candidate"
    text = ", ".join(codes)
    if len(text) <= MAX_REASON_CHARS:
        return text
    return f"{text[: MAX_REASON_CHARS - 1]}…"


def _redact_sensitive_text(value: str) -> str:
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
    return text
