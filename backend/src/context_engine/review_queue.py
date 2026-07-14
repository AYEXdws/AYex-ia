from __future__ import annotations

import json
import os
import secrets
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from enum import StrEnum
from pathlib import Path
from typing import Any, Iterator

import fcntl

from pydantic import BaseModel, Field, field_validator

from backend.src.context_engine.candidates import (
    CandidateImportance,
    CandidateSourceKind,
    MemoryCandidate,
    MemoryCandidateDisposition,
    MemoryCandidateType,
    normalize_candidate_statement,
)
from backend.src.context_engine.models import SensitivityLevel
from backend.src.context_engine.validation import validate_confidence_range


DEFAULT_MEMORY_REVIEW_QUEUE_PATH = Path(".ayex/memory_review_queue.jsonl")
MAX_REVIEW_EVIDENCE_EXCERPT_CHARS = 80


class MemoryReviewStatus(StrEnum):
    PENDING_REVIEW = "pending_review"
    APPROVED_FOR_PERSISTENCE = "approved_for_persistence"
    REJECTED = "rejected"
    NEEDS_EDIT = "needs_edit"
    DUPLICATE_SUSPECTED = "duplicate_suspected"
    EXPIRED = "expired"
    APPLIED_TO_MEMORY = "applied_to_memory"
    ROLLED_BACK = "rolled_back"


class MemoryReviewQueueItem(BaseModel):
    review_item_id: str
    candidate_id: str
    candidate_type: MemoryCandidateType
    original_disposition: MemoryCandidateDisposition
    statement: str
    suggested_normalized_statement: str
    confidence: float = Field(ge=0.0, le=1.0)
    importance: CandidateImportance
    sensitivity: SensitivityLevel
    requires_user_review: bool
    detected_project_id: str | None = None
    evidence_excerpt: str
    reason_codes: list[str] = Field(default_factory=list)
    created_from: CandidateSourceKind = CandidateSourceKind.USER_MESSAGE
    originating_session_id: str | None = None
    originating_message_ref: str | None = None
    created_at: str
    review_status: MemoryReviewStatus = MemoryReviewStatus.PENDING_REVIEW
    reviewer_note: str | None = None
    reviewed_at: str | None = None
    duplicate_of: str | None = None
    merge_target_memory_id: str | None = None
    expiry_at: str | None = None

    @field_validator("confidence")
    @classmethod
    def _validate_confidence(cls, value: float) -> float:
        return validate_confidence_range(value)

    @field_validator("evidence_excerpt", "statement", "suggested_normalized_statement")
    @classmethod
    def _redact_and_cap_public_text(cls, value: str) -> str:
        return _safe_text(value)


class MemoryReviewQueueSummary(BaseModel):
    total_count: int = 0
    pending_count: int = 0
    approved_for_persistence_count: int = 0
    rejected_count: int = 0
    needs_edit_count: int = 0
    duplicate_suspected_count: int = 0
    expired_count: int = 0
    applied_to_memory_count: int = 0
    rolled_back_count: int = 0
    by_candidate_type: dict[str, int] = Field(default_factory=dict)
    by_sensitivity: dict[str, int] = Field(default_factory=dict)
    malformed_count: int = 0
    queue_exists: bool = False


def memory_review_queue_path(project_root: str | Path | None = None, *, queue_path: str | Path | None = None) -> Path:
    if queue_path is not None:
        return Path(queue_path)
    root = Path(project_root) if project_root is not None else Path.cwd()
    return root / DEFAULT_MEMORY_REVIEW_QUEUE_PATH


def build_memory_review_queue_item_from_candidate(
    candidate: MemoryCandidate,
    *,
    originating_session_id: str | None = None,
    originating_message_ref: str | None = None,
    created_at: str | None = None,
    review_item_id: str | None = None,
) -> MemoryReviewQueueItem:
    ts = created_at or _utc_now()
    normalized_statement = normalize_candidate_statement(candidate.statement)
    return MemoryReviewQueueItem(
        review_item_id=review_item_id or _generate_review_item_id(),
        candidate_id=candidate.candidate_id,
        candidate_type=candidate.candidate_type,
        original_disposition=candidate.disposition,
        statement=candidate.statement,
        suggested_normalized_statement=normalized_statement,
        confidence=candidate.confidence,
        importance=candidate.importance,
        sensitivity=candidate.sensitivity,
        requires_user_review=candidate.requires_user_review,
        detected_project_id=candidate.detected_project_id,
        evidence_excerpt=candidate.evidence_excerpt,
        reason_codes=list(candidate.reason_codes),
        created_from=candidate.created_from,
        originating_session_id=originating_session_id,
        originating_message_ref=originating_message_ref,
        created_at=ts,
        review_status=MemoryReviewStatus.PENDING_REVIEW,
    )


def validate_memory_review_queue_item(item: MemoryReviewQueueItem | dict[str, Any]) -> MemoryReviewQueueItem:
    if isinstance(item, MemoryReviewQueueItem):
        return MemoryReviewQueueItem.model_validate(item.model_dump(mode="json"))
    return MemoryReviewQueueItem.model_validate(item)


def append_memory_review_queue_item(path: str | Path, item: MemoryReviewQueueItem) -> None:
    target = Path(path)
    validated = validate_memory_review_queue_item(item)
    with _memory_review_queue_lock(target, exclusive=True):
        _append_memory_review_queue_items_unlocked(target, [validated])


def write_memory_review_queue_items(path: str | Path, items: list[MemoryReviewQueueItem]) -> None:
    target = Path(path)
    validated = [validate_memory_review_queue_item(item) for item in items]
    with _memory_review_queue_lock(target, exclusive=True):
        _write_memory_review_queue_items_unlocked(target, validated)


def update_memory_review_queue_item_status(
    path: str | Path,
    *,
    review_item_id: str,
    new_status: MemoryReviewStatus,
    reviewer_note: str = "",
    reviewed_at: str | None = None,
) -> tuple[MemoryReviewQueueItem | None, MemoryReviewQueueItem | None, str]:
    target = Path(path)
    with _memory_review_queue_lock(target, exclusive=True):
        items, malformed, _exists = _read_memory_review_queue_items_unlocked(target)
        if malformed:
            return None, None, "memory_review_queue_has_malformed_rows"
        for index, item in enumerate(items):
            if item.review_item_id != review_item_id:
                continue
            if item.review_status != MemoryReviewStatus.PENDING_REVIEW:
                return item, item, "memory_review_item_not_pending"
            updated = item.model_copy(
                update={
                    "review_status": new_status,
                    "reviewer_note": _safe_text(reviewer_note) if reviewer_note else None,
                    "reviewed_at": reviewed_at or _utc_now(),
                }
            )
            items[index] = validate_memory_review_queue_item(updated)
            _write_memory_review_queue_items_unlocked(target, items)
            return item, items[index], ""
        return None, None, "memory_review_item_not_found"


def transition_memory_review_queue_item_status(
    path: str | Path,
    *,
    review_item_id: str,
    expected_statuses: set[MemoryReviewStatus],
    new_status: MemoryReviewStatus,
    reviewer_note: str = "",
    reviewed_at: str | None = None,
) -> tuple[MemoryReviewQueueItem | None, MemoryReviewQueueItem | None, str]:
    target = Path(path)
    with _memory_review_queue_lock(target, exclusive=True):
        items, malformed, _exists = _read_memory_review_queue_items_unlocked(target)
        if malformed:
            return None, None, "memory_review_queue_has_malformed_rows"
        for index, item in enumerate(items):
            if item.review_item_id != review_item_id:
                continue
            if item.review_status not in expected_statuses:
                return item, item, "memory_review_item_invalid_transition"
            updated = item.model_copy(
                update={
                    "review_status": new_status,
                    "reviewer_note": _safe_text(reviewer_note) if reviewer_note else item.reviewer_note,
                    "reviewed_at": reviewed_at or _utc_now(),
                }
            )
            items[index] = validate_memory_review_queue_item(updated)
            _write_memory_review_queue_items_unlocked(target, items)
            return item, items[index], ""
        return None, None, "memory_review_item_not_found"


def enqueue_memory_review_candidates(
    candidates: list[MemoryCandidate],
    *,
    queue_path: str | Path = DEFAULT_MEMORY_REVIEW_QUEUE_PATH,
    allow_duplicate: bool = False,
) -> dict[str, Any]:
    enqueueable = [
        candidate
        for candidate in candidates
        if candidate.disposition == MemoryCandidateDisposition.REVIEW_REQUIRED and candidate.requires_user_review
    ]
    target = Path(queue_path)
    with _memory_review_queue_lock(target, exclusive=True):
        existing_items, malformed, exists = _read_memory_review_queue_items_unlocked(target)
        pending_fingerprints = {
            memory_review_queue_item_fingerprint(item)
            for item in existing_items
            if item.review_status == MemoryReviewStatus.PENDING_REVIEW
        }
        duplicate_suppressed = 0
        enqueued_items: list[MemoryReviewQueueItem] = []

        for candidate in enqueueable:
            item = build_memory_review_queue_item_from_candidate(candidate)
            fingerprint = memory_review_queue_item_fingerprint(item)
            if not allow_duplicate and fingerprint in pending_fingerprints:
                duplicate_suppressed += 1
                continue
            pending_fingerprints.add(fingerprint)
            enqueued_items.append(item)

        if enqueued_items:
            _append_memory_review_queue_items_unlocked(target, enqueued_items)
        enqueued_ids = [item.review_item_id for item in enqueued_items]

    return {
        "queue_exists": exists or bool(enqueued_ids),
        "malformed_queue_count": malformed,
        "enqueueable_count": len(enqueueable),
        "enqueued_count": len(enqueued_ids),
        "duplicate_suppressed_count": duplicate_suppressed,
        "review_item_ids": enqueued_ids,
    }


def read_memory_review_queue_items(path: str | Path = DEFAULT_MEMORY_REVIEW_QUEUE_PATH) -> tuple[list[MemoryReviewQueueItem], int, bool]:
    return _read_memory_review_queue_items_unlocked(Path(path))


def _read_memory_review_queue_items_unlocked(target: Path) -> tuple[list[MemoryReviewQueueItem], int, bool]:
    if not target.exists():
        return [], 0, False
    items: list[MemoryReviewQueueItem] = []
    malformed = 0
    try:
        lines = target.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError):
        return [], 1, True
    for line in lines:
        if not line.strip():
            continue
        try:
            raw = json.loads(line)
            items.append(validate_memory_review_queue_item(raw))
        except Exception:
            malformed += 1
            continue
    return items, malformed, True


@contextmanager
def _memory_review_queue_lock(target: Path, *, exclusive: bool) -> Iterator[None]:
    target.parent.mkdir(parents=True, exist_ok=True)
    lock_path = target.with_name(f"{target.name}.lock")
    with lock_path.open("a+", encoding="utf-8") as lock_handle:
        fcntl.flock(lock_handle.fileno(), fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH)
        try:
            yield
        finally:
            fcntl.flock(lock_handle.fileno(), fcntl.LOCK_UN)


def _write_memory_review_queue_items_unlocked(target: Path, items: list[MemoryReviewQueueItem]) -> None:
    payload = "".join(f"{_serialize_memory_review_queue_item(item)}\n" for item in items).encode("utf-8")
    _replace_memory_review_queue_bytes_unlocked(target, payload)


def _append_memory_review_queue_items_unlocked(target: Path, items: list[MemoryReviewQueueItem]) -> None:
    if not items:
        return
    try:
        existing = target.read_bytes() if target.exists() else b""
    except OSError as exc:
        raise OSError("memory_review_queue_read_failed") from exc
    separator = b"\n" if existing and not existing.endswith(b"\n") else b""
    appended = "".join(f"{_serialize_memory_review_queue_item(item)}\n" for item in items).encode("utf-8")
    _replace_memory_review_queue_bytes_unlocked(target, existing + separator + appended)


def _replace_memory_review_queue_bytes_unlocked(target: Path, payload: bytes) -> None:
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
        os.replace(temporary_path, target)
        temporary_path = None
        _fsync_directory(target.parent)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def _serialize_memory_review_queue_item(item: MemoryReviewQueueItem) -> str:
    validated = validate_memory_review_queue_item(item)
    return json.dumps(validated.model_dump(mode="json"), ensure_ascii=False, sort_keys=True)


def _fsync_directory(path: Path) -> None:
    directory_fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(directory_fd)
    finally:
        os.close(directory_fd)


def summarize_memory_review_queue_items(
    items: list[MemoryReviewQueueItem],
    *,
    malformed_count: int = 0,
    queue_exists: bool = True,
) -> MemoryReviewQueueSummary:
    status_counts = {status.value: 0 for status in MemoryReviewStatus}
    by_type: dict[str, int] = {}
    by_sensitivity: dict[str, int] = {}
    for item in items:
        status_counts[item.review_status.value] += 1
        by_type[item.candidate_type.value] = by_type.get(item.candidate_type.value, 0) + 1
        by_sensitivity[item.sensitivity.value] = by_sensitivity.get(item.sensitivity.value, 0) + 1
    return MemoryReviewQueueSummary(
        total_count=len(items),
        pending_count=status_counts[MemoryReviewStatus.PENDING_REVIEW.value],
        approved_for_persistence_count=status_counts[MemoryReviewStatus.APPROVED_FOR_PERSISTENCE.value],
        rejected_count=status_counts[MemoryReviewStatus.REJECTED.value],
        needs_edit_count=status_counts[MemoryReviewStatus.NEEDS_EDIT.value],
        duplicate_suspected_count=status_counts[MemoryReviewStatus.DUPLICATE_SUSPECTED.value],
        expired_count=status_counts[MemoryReviewStatus.EXPIRED.value],
        applied_to_memory_count=status_counts[MemoryReviewStatus.APPLIED_TO_MEMORY.value],
        rolled_back_count=status_counts[MemoryReviewStatus.ROLLED_BACK.value],
        by_candidate_type=by_type,
        by_sensitivity=by_sensitivity,
        malformed_count=malformed_count,
        queue_exists=queue_exists,
    )


def filter_memory_review_queue_items(
    items: list[MemoryReviewQueueItem],
    *,
    status: str = "",
    candidate_type: str = "",
    project_id: str = "",
    sensitivity: str = "",
) -> list[MemoryReviewQueueItem]:
    out: list[MemoryReviewQueueItem] = []
    for item in items:
        if status and item.review_status.value != status:
            continue
        if candidate_type and item.candidate_type.value != candidate_type:
            continue
        if project_id and (item.detected_project_id or "") != project_id:
            continue
        if sensitivity and item.sensitivity.value != sensitivity:
            continue
        out.append(item)
    return out


def summarize_memory_review_queue_item(item: MemoryReviewQueueItem) -> dict[str, Any]:
    return {
        "review_item_id": item.review_item_id,
        "candidate_id": item.candidate_id,
        "candidate_type": item.candidate_type.value,
        "original_disposition": item.original_disposition.value,
        "statement": _safe_text(item.statement),
        "suggested_normalized_statement": _safe_text(item.suggested_normalized_statement),
        "confidence": round(float(item.confidence), 3),
        "importance": item.importance.value,
        "sensitivity": item.sensitivity.value,
        "requires_user_review": item.requires_user_review,
        "detected_project_id": item.detected_project_id,
        "evidence_excerpt": _safe_text(item.evidence_excerpt),
        "reason_codes": list(item.reason_codes[:8]),
        "created_from": item.created_from.value,
        "originating_session_id": item.originating_session_id,
        "originating_message_ref": item.originating_message_ref,
        "created_at": item.created_at,
        "review_status": item.review_status.value,
        "reviewer_note": _safe_text(item.reviewer_note or "") if item.reviewer_note else None,
        "reviewed_at": item.reviewed_at,
        "duplicate_of": item.duplicate_of,
        "merge_target_memory_id": item.merge_target_memory_id,
        "expiry_at": item.expiry_at,
    }


def memory_review_queue_item_fingerprint(item: MemoryReviewQueueItem) -> str:
    statement = normalize_candidate_statement(item.suggested_normalized_statement or item.statement).lower()
    project_id = (item.detected_project_id or "").lower()
    return f"{item.candidate_type.value}|{project_id}|{statement}"


def _generate_review_item_id() -> str:
    stamp = datetime.now(tz=timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"memreview_{stamp}_{secrets.token_hex(4)}"


def _utc_now() -> str:
    return datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _safe_text(value: str) -> str:
    text = " ".join(str(value or "").split())
    text = text.replace(".env", "[env_file]")
    parts: list[str] = []
    for part in text.split(" "):
        lowered = part.lower()
        if part.startswith("/") or part.startswith("~/"):
            parts.append("[path]")
        elif any(marker in lowered for marker in ("token=", "password=", "secret=", "api_key=", "apikey=")):
            key = part.split("=", 1)[0]
            parts.append(f"{key}=[redacted]")
        else:
            parts.append(part)
    text = " ".join(parts)
    if len(text) <= MAX_REVIEW_EVIDENCE_EXCERPT_CHARS:
        return text
    return text[: MAX_REVIEW_EVIDENCE_EXCERPT_CHARS - 1] + "…"
