from __future__ import annotations

from backend.src.context_engine.candidates import (
    CandidateImportance,
    CandidateSourceKind,
    MemoryCandidateDisposition,
    MemoryCandidateType,
)
from backend.src.context_engine.models import SensitivityLevel
from backend.src.context_engine.review_queue import (
    MemoryReviewQueueItem,
    MemoryReviewStatus,
    append_memory_review_queue_item,
    read_memory_review_queue_items,
    update_memory_review_queue_item_status,
)


def _queue_item() -> MemoryReviewQueueItem:
    return MemoryReviewQueueItem(
        review_item_id="review_1",
        candidate_id="candidate_1",
        candidate_type=MemoryCandidateType.STABLE_IDENTITY,
        original_disposition=MemoryCandidateDisposition.REVIEW_REQUIRED,
        statement="Ahmet prefers concise operator summaries.",
        suggested_normalized_statement="Ahmet prefers concise operator summaries.",
        confidence=0.8,
        importance=CandidateImportance.MEDIUM,
        sensitivity=SensitivityLevel.LOW,
        requires_user_review=True,
        evidence_excerpt="safe excerpt",
        reason_codes=["operator_preference"],
        created_from=CandidateSourceKind.USER_MESSAGE,
        created_at="2026-06-02T00:00:00Z",
    )


def test_memory_review_decision_updates_pending_item_only(tmp_path):
    queue_path = tmp_path / "memory_review_queue.jsonl"
    append_memory_review_queue_item(queue_path, _queue_item())

    previous, updated, reason = update_memory_review_queue_item_status(
        queue_path,
        review_item_id="review_1",
        new_status=MemoryReviewStatus.APPROVED_FOR_PERSISTENCE,
    )
    assert reason == ""
    assert previous is not None
    assert updated is not None
    assert previous.review_status == MemoryReviewStatus.PENDING_REVIEW
    assert updated.review_status == MemoryReviewStatus.APPROVED_FOR_PERSISTENCE

    second_previous, second_updated, second_reason = update_memory_review_queue_item_status(
        queue_path,
        review_item_id="review_1",
        new_status=MemoryReviewStatus.REJECTED,
    )
    assert second_reason == "memory_review_item_not_pending"
    assert second_previous is not None
    assert second_updated is not None
    assert second_updated.review_status == MemoryReviewStatus.APPROVED_FOR_PERSISTENCE

    items, malformed_count, exists = read_memory_review_queue_items(queue_path)
    assert exists is True
    assert malformed_count == 0
    assert len(items) == 1
    assert items[0].review_status == MemoryReviewStatus.APPROVED_FOR_PERSISTENCE
