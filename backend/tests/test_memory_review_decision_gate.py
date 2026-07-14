from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import backend.src.routes.memory_review as memory_route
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


def _route_client(*, data_dir, queue_path) -> TestClient:
    app = FastAPI()
    app.state.services = SimpleNamespace(
        settings=SimpleNamespace(
            data_dir=str(data_dir),
            memory_review_queue_path=str(queue_path),
        )
    )
    app.include_router(memory_route.router)
    return TestClient(app)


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


@pytest.mark.parametrize(
    ("decision", "expected_status"),
    [
        ("approve", MemoryReviewStatus.APPROVED_FOR_PERSISTENCE),
        ("reject", MemoryReviewStatus.REJECTED),
    ],
)
def test_memory_review_route_decision_uses_configured_queue_and_data_dir_audit(
    tmp_path, monkeypatch, decision, expected_status
):
    data_dir = tmp_path / "state-data"
    queue_path = tmp_path / "configured-queue" / "review-items.jsonl"
    monkeypatch.setattr(memory_route, "PROJECT_ROOT", tmp_path / "legacy-project-root")
    append_memory_review_queue_item(queue_path, _queue_item())

    with _route_client(data_dir=data_dir, queue_path=queue_path) as client:
        pending = client.get("/memory/review")
        response = client.post(
            f"/memory/review/review_1/{decision}",
            json={"reviewer_note": "Reviewed by operator"},
        )

    assert pending.status_code == 200
    assert pending.json()["total_pending"] == 1
    assert response.status_code == 200
    assert response.json()["previous_status"] == MemoryReviewStatus.PENDING_REVIEW.value
    assert response.json()["new_status"] == expected_status.value

    items, malformed_count, exists = read_memory_review_queue_items(queue_path)
    assert exists is True
    assert malformed_count == 0
    assert items[0].review_status == expected_status

    audit_path = data_dir / "memory_review_audit.jsonl"
    events = [json.loads(line) for line in audit_path.read_text(encoding="utf-8").splitlines()]
    assert len(events) == 1
    assert events[0]["review_item_id"] == "review_1"
    assert events[0]["decision"] == expected_status.value
    assert not (tmp_path / "legacy-project-root" / ".ayex" / "memory_review_audit.jsonl").exists()


@pytest.mark.parametrize(
    ("initial_decision", "repeated_decision", "expected_status"),
    [
        ("approve", "approve", MemoryReviewStatus.APPROVED_FOR_PERSISTENCE),
        ("approve", "reject", MemoryReviewStatus.APPROVED_FOR_PERSISTENCE),
        ("reject", "approve", MemoryReviewStatus.REJECTED),
        ("reject", "reject", MemoryReviewStatus.REJECTED),
    ],
)
def test_memory_review_route_repeated_decision_returns_409_without_audit(
    tmp_path, initial_decision, repeated_decision, expected_status
):
    data_dir = tmp_path / "data"
    queue_path = data_dir / "memory_review_queue.jsonl"
    append_memory_review_queue_item(queue_path, _queue_item())

    with _route_client(data_dir=data_dir, queue_path=queue_path) as client:
        first = client.post(f"/memory/review/review_1/{initial_decision}")
        audit_path = data_dir / "memory_review_audit.jsonl"
        audit_after_first_decision = audit_path.read_text(encoding="utf-8")
        repeated = client.post(f"/memory/review/review_1/{repeated_decision}")

    assert first.status_code == 200
    assert repeated.status_code == 409
    assert repeated.json() == {"detail": "memory_review_item_not_pending"}
    assert audit_path.read_text(encoding="utf-8") == audit_after_first_decision

    items, malformed_count, exists = read_memory_review_queue_items(queue_path)
    assert exists is True
    assert malformed_count == 0
    assert items[0].review_status == expected_status
