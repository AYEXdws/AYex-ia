from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from starlette.requests import Request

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
    read_memory_review_queue_items,
    write_memory_review_queue_items,
)
from backend.src.memory.sqlite_state import SQLiteStateStore
from backend.src.schemas import MemoryApplyRequest, MemoryUndoRequest


def _request() -> Request:
    request = Request({"type": "http", "method": "POST", "path": "/memory", "headers": []})
    request.state.user_id = "ayex"
    return request


def _item(item_id: str, *, text: str = "Ahmet concise technical answers prefers", sensitivity=SensitivityLevel.LOW):
    return MemoryReviewQueueItem(
        review_item_id=item_id,
        candidate_id=f"candidate-{item_id}",
        candidate_type=MemoryCandidateType.ADAPTIVE_PREFERENCE,
        original_disposition=MemoryCandidateDisposition.REVIEW_REQUIRED,
        statement=text,
        suggested_normalized_statement=text,
        confidence=0.82,
        importance=CandidateImportance.MEDIUM,
        sensitivity=sensitivity,
        requires_user_review=True,
        evidence_excerpt="redacted evidence",
        reason_codes=["explicit_preference"],
        created_from=CandidateSourceKind.USER_MESSAGE,
        created_at="2026-07-14T10:00:00Z",
        review_status=MemoryReviewStatus.APPROVED_FOR_PERSISTENCE,
        reviewed_at="2026-07-14T10:01:00Z",
    )


def _setup(tmp_path, monkeypatch, items):
    monkeypatch.setattr(memory_route, "PROJECT_ROOT", tmp_path)
    queue_path = tmp_path / ".ayex" / "memory_review_queue.jsonl"
    write_memory_review_queue_items(queue_path, items)
    state = SQLiteStateStore(tmp_path / "state.db")
    return SimpleNamespace(state=state), queue_path


def test_approved_memory_apply_and_undo_lifecycle(tmp_path, monkeypatch):
    services, queue_path = _setup(tmp_path, monkeypatch, [_item("review-1")])

    review = memory_route.memory_review()
    assert review.total_pending == 0
    assert review.total_approved_pending_apply == 1
    assert review.approved_items[0].id == "review-1"

    applied = memory_route.apply_memory_review_item(
        "review-1",
        _request(),
        MemoryApplyRequest(confirm=True),
        services=services,
    )

    assert applied.lifecycle_status == "active"
    assert applied.audit_event_type == "memory_applied"
    assert applied.operation_id.startswith("memop_apply_")
    assert applied.audit_event_id.startswith("memaudit_")
    assert applied.queue_synchronized is True
    assert applied.reconciliation_required is False
    assert services.state.counts()["memory_records"] == 1
    assert services.state.counts()["memory_record_audit"] == 1
    assert services.state.search_long_term_memory(query="concise technical")
    records = memory_route.list_memory_records(services=services)
    assert records.total == 1
    assert records.items[0].id == applied.id
    assert records.items[0].lifecycle_status == "active"
    assert records.items[0].reconciliation_status == "synchronized"
    assert not hasattr(records.items[0], "content")
    queue_items, malformed, _exists = read_memory_review_queue_items(queue_path)
    assert malformed == 0
    assert queue_items[0].review_status == MemoryReviewStatus.APPLIED_TO_MEMORY

    undone = memory_route.undo_memory_record(
        applied.id,
        _request(),
        MemoryUndoRequest(confirm=True, reason="Preference changed"),
        services=services,
    )

    assert undone.lifecycle_status == "rolled_back"
    assert undone.applied_version == 2
    assert undone.operation_id.startswith("memop_undo_")
    assert undone.audit_event_id.startswith("memaudit_")
    assert undone.queue_synchronized is True
    assert services.state.search_long_term_memory(query="concise technical") == []
    assert services.state.counts()["memory_record_audit"] == 2
    queue_items, _, _ = read_memory_review_queue_items(queue_path)
    assert queue_items[0].review_status == MemoryReviewStatus.ROLLED_BACK


def test_memory_apply_is_idempotent_for_same_review_item(tmp_path, monkeypatch):
    services, _queue_path = _setup(tmp_path, monkeypatch, [_item("review-1")])

    first = memory_route.apply_memory_review_item(
        "review-1", _request(), MemoryApplyRequest(confirm=True), services=services
    )
    second = memory_route.apply_memory_review_item(
        "review-1", _request(), MemoryApplyRequest(confirm=True), services=services
    )

    assert second.id == first.id
    assert second.reason == "already_applied"
    assert second.operation_id == first.operation_id
    assert second.audit_event_id == first.audit_event_id
    assert services.state.counts()["memory_records"] == 1
    assert services.state.counts()["memory_record_audit"] == 1


def test_duplicate_active_memory_is_blocked_and_queue_restored(tmp_path, monkeypatch):
    services, queue_path = _setup(tmp_path, monkeypatch, [_item("review-1"), _item("review-2")])
    memory_route.apply_memory_review_item(
        "review-1", _request(), MemoryApplyRequest(confirm=True), services=services
    )

    with pytest.raises(HTTPException) as error:
        memory_route.apply_memory_review_item(
            "review-2", _request(), MemoryApplyRequest(confirm=True), services=services
        )

    assert error.value.status_code == 409
    assert error.value.detail == "duplicate_active_memory"
    queue_items, _, _ = read_memory_review_queue_items(queue_path)
    second = next(item for item in queue_items if item.review_item_id == "review-2")
    assert second.review_status == MemoryReviewStatus.APPROVED_FOR_PERSISTENCE


def test_memory_apply_requires_confirmation_and_blocks_high_sensitivity(tmp_path, monkeypatch):
    services, _queue_path = _setup(
        tmp_path,
        monkeypatch,
        [_item("review-high", sensitivity=SensitivityLevel.HIGH)],
    )

    with pytest.raises(HTTPException) as confirmation_error:
        memory_route.apply_memory_review_item(
            "review-high", _request(), MemoryApplyRequest(confirm=False), services=services
        )
    with pytest.raises(HTTPException) as sensitivity_error:
        memory_route.apply_memory_review_item(
            "review-high", _request(), MemoryApplyRequest(confirm=True), services=services
        )

    assert confirmation_error.value.status_code == 409
    assert sensitivity_error.value.detail == "high_sensitivity_memory_requires_manual_handling"
    assert services.state.counts()["memory_records"] == 0


def test_memory_undo_is_idempotent_and_reuses_audit_identity(tmp_path, monkeypatch):
    services, _queue_path = _setup(tmp_path, monkeypatch, [_item("review-1")])
    applied = memory_route.apply_memory_review_item(
        "review-1", _request(), MemoryApplyRequest(confirm=True), services=services
    )

    first = memory_route.undo_memory_record(
        applied.id, _request(), MemoryUndoRequest(confirm=True), services=services
    )
    second = memory_route.undo_memory_record(
        applied.id, _request(), MemoryUndoRequest(confirm=True), services=services
    )

    assert second.lifecycle_status == "rolled_back"
    assert second.reason == "already_undone"
    assert second.operation_id == first.operation_id
    assert second.audit_event_id == first.audit_event_id
    assert services.state.counts()["memory_record_audit"] == 2


def test_memory_apply_audit_failure_rolls_back_sqlite_transaction(tmp_path, monkeypatch):
    services, queue_path = _setup(tmp_path, monkeypatch, [_item("review-1")])

    def fail_audit(*args, **kwargs):
        _ = (args, kwargs)
        raise RuntimeError("injected_audit_failure")

    monkeypatch.setattr(services.state, "_append_memory_record_audit", fail_audit)

    with pytest.raises(HTTPException) as error:
        memory_route.apply_memory_review_item(
            "review-1", _request(), MemoryApplyRequest(confirm=True), services=services
        )

    assert error.value.detail == "memory_apply_failed"
    counts = services.state.counts()
    assert counts["memory_records"] == 0
    assert counts["memory_record_audit"] == 0
    assert counts["long_term_memory"] == 0
    queue_items, malformed, _exists = read_memory_review_queue_items(queue_path)
    assert malformed == 0
    assert queue_items[0].review_status == MemoryReviewStatus.APPROVED_FOR_PERSISTENCE


def test_memory_undo_audit_failure_rolls_back_sqlite_transaction(tmp_path, monkeypatch):
    services, queue_path = _setup(tmp_path, monkeypatch, [_item("review-1")])
    applied = memory_route.apply_memory_review_item(
        "review-1", _request(), MemoryApplyRequest(confirm=True), services=services
    )

    def fail_audit(*args, **kwargs):
        _ = (args, kwargs)
        raise RuntimeError("injected_audit_failure")

    monkeypatch.setattr(services.state, "_append_memory_record_audit", fail_audit)
    with pytest.raises(HTTPException) as error:
        memory_route.undo_memory_record(
            applied.id, _request(), MemoryUndoRequest(confirm=True), services=services
        )

    assert error.value.detail == "memory_undo_failed"
    record = services.state.get_memory_record(applied.id)
    assert record is not None
    assert record["lifecycle_status"] == "active"
    assert record["reconciliation_status"] == "synchronized"
    assert services.state.counts()["memory_record_audit"] == 1
    assert services.state.search_long_term_memory(query="concise technical")
    queue_items, _, _ = read_memory_review_queue_items(queue_path)
    assert queue_items[0].review_status == MemoryReviewStatus.APPLIED_TO_MEMORY
