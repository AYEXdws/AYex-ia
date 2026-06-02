from __future__ import annotations

import re
from pathlib import Path

from fastapi import APIRouter

from backend.src.context_engine.review_queue import (
    MemoryReviewStatus,
    memory_review_queue_path,
    read_memory_review_queue_items,
)
from backend.src.schemas import MemoryReviewItemResponse, MemoryReviewResponse

PROJECT_ROOT = Path(__file__).resolve().parents[3]
MAX_ITEMS = 10
MAX_SUMMARY_CHARS = 120
MAX_REASON_CHARS = 140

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
