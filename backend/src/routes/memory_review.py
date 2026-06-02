from __future__ import annotations

import json
import re
import secrets
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request

from backend.src.context_engine.review_queue import (
    MemoryReviewStatus,
    memory_review_queue_path,
    read_memory_review_queue_items,
    update_memory_review_queue_item_status,
)
from backend.src.schemas import MemoryReviewDecisionRequest, MemoryReviewDecisionResponse, MemoryReviewItemResponse, MemoryReviewResponse

PROJECT_ROOT = Path(__file__).resolve().parents[3]
MAX_ITEMS = 10
MAX_SUMMARY_CHARS = 120
MAX_REASON_CHARS = 140
MEMORY_REVIEW_AUDIT_PATH = PROJECT_ROOT / ".ayex" / "memory_review_audit.jsonl"

router = APIRouter()


@router.get("/memory/review", response_model=MemoryReviewResponse)
def memory_review() -> MemoryReviewResponse:
    """Read-only, redacted view of pending memory review candidates."""

    path = memory_review_queue_path(PROJECT_ROOT)
    items, _malformed_count, _exists = read_memory_review_queue_items(path)
    pending = [item for item in items if item.review_status == MemoryReviewStatus.PENDING_REVIEW]
    pending.sort(key=lambda item: item.created_at or "", reverse=True)

    return MemoryReviewResponse(
        ok=True,
        read_only=True,
        total_pending=len(pending),
        items=[_safe_item(item) for item in pending[:MAX_ITEMS]],
    )


@router.post("/memory/review/{item_id}/approve", response_model=MemoryReviewDecisionResponse)
def approve_memory_review_item(
    item_id: str,
    request: Request,
    payload: MemoryReviewDecisionRequest | None = None,
) -> MemoryReviewDecisionResponse:
    return _decide_memory_review_item(
        item_id=item_id,
        new_status=MemoryReviewStatus.APPROVED_FOR_PERSISTENCE,
        payload=payload,
        request=request,
    )


@router.post("/memory/review/{item_id}/reject", response_model=MemoryReviewDecisionResponse)
def reject_memory_review_item(
    item_id: str,
    request: Request,
    payload: MemoryReviewDecisionRequest | None = None,
) -> MemoryReviewDecisionResponse:
    return _decide_memory_review_item(
        item_id=item_id,
        new_status=MemoryReviewStatus.REJECTED,
        payload=payload,
        request=request,
    )


def _decide_memory_review_item(
    *,
    item_id: str,
    new_status: MemoryReviewStatus,
    payload: MemoryReviewDecisionRequest | None,
    request: Request,
) -> MemoryReviewDecisionResponse:
    previous, updated, reason = update_memory_review_queue_item_status(
        memory_review_queue_path(PROJECT_ROOT),
        review_item_id=item_id,
        new_status=new_status,
        reviewer_note=(payload.reviewer_note if payload else ""),
    )
    if not previous or not updated:
        raise HTTPException(status_code=404 if reason == "memory_review_item_not_found" else 409, detail=reason)

    audit_event_id = _append_memory_review_audit_event(
        previous=previous,
        updated=updated,
        user_id=str(getattr(getattr(request, "state", None), "user_id", "ayex")),
        decision=new_status.value,
        reason=reason or "memory_review_decision_recorded",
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


def _append_memory_review_audit_event(*, previous, updated, user_id: str, decision: str, reason: str) -> str:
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
    MEMORY_REVIEW_AUDIT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with MEMORY_REVIEW_AUDIT_PATH.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(event, ensure_ascii=False, sort_keys=True) + "\n")
    return event_id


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
