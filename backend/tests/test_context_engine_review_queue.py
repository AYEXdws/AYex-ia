from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from backend.src.context_engine.candidates import MemoryCandidateType, extract_memory_candidates_from_user_text
from backend.src.context_engine.review_queue import (
    MemoryReviewQueueItem,
    MemoryReviewStatus,
    append_memory_review_queue_item,
    build_memory_review_queue_item_from_candidate,
    filter_memory_review_queue_items,
    memory_review_queue_path,
    read_memory_review_queue_items,
    summarize_memory_review_queue_item,
    summarize_memory_review_queue_items,
    validate_memory_review_queue_item,
)


def _candidate(text: str, candidate_type: MemoryCandidateType):
    batch = extract_memory_candidates_from_user_text(text)
    return next(item for item in batch.candidates if item.candidate_type == candidate_type)


def test_build_queue_item_from_behavioral_candidate():
    candidate = _candidate(
        "Uzun altyapı fazlarında somut sonuç görmeyince motivasyonum düşüyor.",
        MemoryCandidateType.BEHAVIORAL_PATTERN,
    )

    item = build_memory_review_queue_item_from_candidate(
        candidate,
        originating_session_id="s1",
        originating_message_ref="m1",
        created_at="2026-05-20T00:00:00Z",
        review_item_id="memreview_test",
    )

    assert item.review_item_id == "memreview_test"
    assert item.candidate_type == MemoryCandidateType.BEHAVIORAL_PATTERN
    assert item.original_disposition == "review_required"
    assert item.review_status == MemoryReviewStatus.PENDING_REVIEW
    assert item.originating_session_id == "s1"
    assert item.requires_user_review is True
    assert len(item.evidence_excerpt) <= 120


def test_build_queue_item_from_stable_identity_candidate():
    candidate = _candidate("Bana Ayex diye hitap et.", MemoryCandidateType.STABLE_IDENTITY)

    item = build_memory_review_queue_item_from_candidate(candidate, created_at="2026-05-20T00:00:00Z")

    assert item.candidate_type == MemoryCandidateType.STABLE_IDENTITY
    assert item.importance == "high"
    assert item.sensitivity == "low"
    assert "Ayex" in item.suggested_normalized_statement


def test_review_status_enum_rejects_invalid_value():
    candidate = _candidate("Bana Ayex diye hitap et.", MemoryCandidateType.STABLE_IDENTITY)
    item = build_memory_review_queue_item_from_candidate(candidate, created_at="2026-05-20T00:00:00Z")
    data = item.model_dump(mode="json")
    data["review_status"] = "waiting"

    with pytest.raises(ValidationError):
        MemoryReviewQueueItem.model_validate(data)


def test_queue_item_confidence_validates_range():
    candidate = _candidate("Bana Ayex diye hitap et.", MemoryCandidateType.STABLE_IDENTITY)
    item = build_memory_review_queue_item_from_candidate(candidate, created_at="2026-05-20T00:00:00Z")
    data = item.model_dump(mode="json")
    data["confidence"] = -0.1

    with pytest.raises(ValidationError):
        validate_memory_review_queue_item(data)


def test_append_and_read_work_in_temp_jsonl_fixture(tmp_path):
    path = tmp_path / "queue.jsonl"
    item = build_memory_review_queue_item_from_candidate(
        _candidate("Toolyflow’da SEO’ya geçtik.", MemoryCandidateType.PROJECT_KNOWLEDGE),
        created_at="2026-05-20T00:00:00Z",
        review_item_id="memreview_tooly",
    )

    append_memory_review_queue_item(path, item)
    rows, malformed, exists = read_memory_review_queue_items(path)

    assert exists is True
    assert malformed == 0
    assert len(rows) == 1
    assert rows[0].review_item_id == "memreview_tooly"
    assert rows[0].detected_project_id == "toolyflow"


def test_read_handles_malformed_lines_without_crashing(tmp_path):
    path = tmp_path / "queue.jsonl"
    item = build_memory_review_queue_item_from_candidate(
        _candidate("Bana Ayex diye hitap et.", MemoryCandidateType.STABLE_IDENTITY),
        created_at="2026-05-20T00:00:00Z",
    )
    path.write_text(json.dumps(item.model_dump(mode="json")) + "\nnot-json\n[]\n", encoding="utf-8")

    rows, malformed, exists = read_memory_review_queue_items(path)

    assert exists is True
    assert len(rows) == 1
    assert malformed == 2


def test_summary_counts_status_type_and_sensitivity():
    identity = build_memory_review_queue_item_from_candidate(
        _candidate("Bana Ayex diye hitap et.", MemoryCandidateType.STABLE_IDENTITY),
        created_at="2026-05-20T00:00:00Z",
    )
    behavioral = build_memory_review_queue_item_from_candidate(
        _candidate("Uzun altyapı fazlarında somut sonuç görmeyince motivasyonum düşüyor.", MemoryCandidateType.BEHAVIORAL_PATTERN),
        created_at="2026-05-20T00:00:01Z",
    ).model_copy(update={"review_status": MemoryReviewStatus.REJECTED})

    summary = summarize_memory_review_queue_items([identity, behavioral], malformed_count=1, queue_exists=True)

    assert summary.total_count == 2
    assert summary.pending_count == 1
    assert summary.rejected_count == 1
    assert summary.by_candidate_type["stable_identity"] == 1
    assert summary.by_candidate_type["behavioral_pattern"] == 1
    assert summary.by_sensitivity["low"] == 1
    assert summary.by_sensitivity["medium"] == 1
    assert summary.malformed_count == 1


def test_filtering_by_status_type_project_and_sensitivity():
    tooly = build_memory_review_queue_item_from_candidate(
        _candidate("Toolyflow’da SEO’ya geçtik.", MemoryCandidateType.PROJECT_KNOWLEDGE),
        created_at="2026-05-20T00:00:00Z",
    )
    identity = build_memory_review_queue_item_from_candidate(
        _candidate("Bana Ayex diye hitap et.", MemoryCandidateType.STABLE_IDENTITY),
        created_at="2026-05-20T00:00:01Z",
    ).model_copy(update={"review_status": MemoryReviewStatus.NEEDS_EDIT})

    assert filter_memory_review_queue_items([tooly, identity], candidate_type="project_knowledge") == [tooly]
    assert filter_memory_review_queue_items([tooly, identity], project_id="toolyflow") == [tooly]
    assert filter_memory_review_queue_items([tooly, identity], status="needs_edit") == [identity]
    assert filter_memory_review_queue_items([tooly, identity], sensitivity="low") == [tooly, identity]


def test_queue_item_summary_redacts_paths_and_oversized_evidence():
    candidate = _candidate("Bana Ayex diye hitap et.", MemoryCandidateType.STABLE_IDENTITY).model_copy(
        update={"evidence_excerpt": "/Users/ayexdws/private token=abc123 " + ("raw " * 80)}
    )
    item = build_memory_review_queue_item_from_candidate(candidate, created_at="2026-05-20T00:00:00Z")

    summary = summarize_memory_review_queue_item(item)
    blob = str(summary)

    assert "/Users/" not in blob
    assert "abc123" not in blob
    assert "raw raw raw raw raw raw raw raw raw raw raw raw raw raw raw raw raw raw raw raw" not in blob


def test_memory_review_queue_path_defaults_to_project_relative_runtime_path(tmp_path):
    path = memory_review_queue_path(tmp_path)

    assert path == tmp_path / ".ayex/memory_review_queue.jsonl"
