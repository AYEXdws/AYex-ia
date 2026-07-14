from __future__ import annotations

import sqlite3
from types import SimpleNamespace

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


def _item() -> MemoryReviewQueueItem:
    return MemoryReviewQueueItem(
        review_item_id="review-reconcile",
        candidate_id="candidate-reconcile",
        candidate_type=MemoryCandidateType.ADAPTIVE_PREFERENCE,
        original_disposition=MemoryCandidateDisposition.REVIEW_REQUIRED,
        statement="Operator summaries should stay concise.",
        suggested_normalized_statement="Operator summaries should stay concise.",
        confidence=0.83,
        importance=CandidateImportance.MEDIUM,
        sensitivity=SensitivityLevel.LOW,
        requires_user_review=True,
        evidence_excerpt="redacted evidence",
        reason_codes=["explicit_preference"],
        created_from=CandidateSourceKind.USER_MESSAGE,
        created_at="2026-07-14T10:00:00Z",
        review_status=MemoryReviewStatus.APPROVED_FOR_PERSISTENCE,
        reviewed_at="2026-07-14T10:01:00Z",
    )


def _setup(tmp_path, monkeypatch):
    monkeypatch.setattr(memory_route, "PROJECT_ROOT", tmp_path)
    queue_path = tmp_path / "runtime" / "memory_review_queue.jsonl"
    monkeypatch.setattr(memory_route, "memory_review_queue_path", lambda _root: queue_path)
    write_memory_review_queue_items(queue_path, [_item()])
    return SimpleNamespace(state=SQLiteStateStore(tmp_path / "state.db")), queue_path


def test_apply_queue_failure_is_visible_and_retry_reconciles_without_duplicate(tmp_path, monkeypatch):
    services, queue_path = _setup(tmp_path, monkeypatch)
    real_transition = memory_route.transition_memory_review_queue_item_status

    def fail_transition(*args, **kwargs):
        _ = (args, kwargs)
        raise OSError("injected_queue_failure")

    monkeypatch.setattr(memory_route, "transition_memory_review_queue_item_status", fail_transition)
    first = memory_route.apply_memory_review_item(
        "review-reconcile", _request(), MemoryApplyRequest(confirm=True), services=services
    )

    assert first.ok is False
    assert first.queue_synchronized is False
    assert first.reconciliation_required is True
    assert first.reconciliation_status == "queue_sync_required"
    assert first.reason == "queue_sync_required"
    assert services.state.counts()["memory_records"] == 1
    assert services.state.counts()["memory_record_audit"] == 1
    assert services.state.get_memory_record(first.id)["reconciliation_status"] == "queue_sync_required"
    queue_items, malformed, _exists = read_memory_review_queue_items(queue_path)
    assert malformed == 0
    assert queue_items[0].review_status == MemoryReviewStatus.APPROVED_FOR_PERSISTENCE

    monkeypatch.setattr(memory_route, "transition_memory_review_queue_item_status", real_transition)
    retry = memory_route.apply_memory_review_item(
        "review-reconcile", _request(), MemoryApplyRequest(confirm=True), services=services
    )

    assert retry.ok is True
    assert retry.reconciliation_required is False
    assert retry.reason == "already_applied"
    assert retry.id == first.id
    assert retry.operation_id == first.operation_id
    assert retry.audit_event_id == first.audit_event_id
    assert services.state.counts()["memory_records"] == 1
    assert services.state.counts()["memory_record_audit"] == 1
    assert services.state.get_memory_record(first.id)["reconciliation_status"] == "synchronized"
    queue_items, _, _ = read_memory_review_queue_items(queue_path)
    assert queue_items[0].review_status == MemoryReviewStatus.APPLIED_TO_MEMORY


def test_undo_queue_failure_is_visible_and_retry_reconciles_without_duplicate_audit(tmp_path, monkeypatch):
    services, queue_path = _setup(tmp_path, monkeypatch)
    applied = memory_route.apply_memory_review_item(
        "review-reconcile", _request(), MemoryApplyRequest(confirm=True), services=services
    )
    real_transition = memory_route.transition_memory_review_queue_item_status

    def fail_rollback_transition(*args, **kwargs):
        if kwargs.get("new_status") == MemoryReviewStatus.ROLLED_BACK:
            return None, None, "injected_queue_failure"
        return real_transition(*args, **kwargs)

    monkeypatch.setattr(memory_route, "transition_memory_review_queue_item_status", fail_rollback_transition)
    first = memory_route.undo_memory_record(
        applied.id, _request(), MemoryUndoRequest(confirm=True), services=services
    )

    assert first.ok is False
    assert first.lifecycle_status == "rolled_back"
    assert first.reconciliation_required is True
    assert first.reason == "queue_sync_required"
    assert services.state.counts()["memory_record_audit"] == 2
    assert services.state.get_memory_record(applied.id)["reconciliation_status"] == "queue_sync_required"
    queue_items, _, _ = read_memory_review_queue_items(queue_path)
    assert queue_items[0].review_status == MemoryReviewStatus.APPLIED_TO_MEMORY

    monkeypatch.setattr(memory_route, "transition_memory_review_queue_item_status", real_transition)
    retry = memory_route.undo_memory_record(
        applied.id, _request(), MemoryUndoRequest(confirm=True), services=services
    )

    assert retry.ok is True
    assert retry.reason == "already_undone"
    assert retry.operation_id == first.operation_id
    assert retry.audit_event_id == first.audit_event_id
    assert services.state.counts()["memory_record_audit"] == 2
    assert services.state.get_memory_record(applied.id)["reconciliation_status"] == "synchronized"
    queue_items, _, _ = read_memory_review_queue_items(queue_path)
    assert queue_items[0].review_status == MemoryReviewStatus.ROLLED_BACK


def test_reconciliation_state_write_failure_is_bounded_and_retryable(tmp_path, monkeypatch):
    services, queue_path = _setup(tmp_path, monkeypatch)
    real_set_status = services.state.set_memory_reconciliation_status

    def fail_state_sync(*args, **kwargs):
        _ = (args, kwargs)
        raise OSError("injected_state_sync_failure")

    monkeypatch.setattr(services.state, "set_memory_reconciliation_status", fail_state_sync)
    first = memory_route.apply_memory_review_item(
        "review-reconcile", _request(), MemoryApplyRequest(confirm=True), services=services
    )

    assert first.ok is False
    assert first.queue_synchronized is True
    assert first.reconciliation_required is True
    assert first.reconciliation_status == "state_sync_required"
    assert first.reason == "state_sync_required"
    assert services.state.get_memory_record(first.id)["reconciliation_status"] == "queue_sync_required"
    queue_items, _, _ = read_memory_review_queue_items(queue_path)
    assert queue_items[0].review_status == MemoryReviewStatus.APPLIED_TO_MEMORY

    monkeypatch.setattr(services.state, "set_memory_reconciliation_status", real_set_status)
    retry = memory_route.apply_memory_review_item(
        "review-reconcile", _request(), MemoryApplyRequest(confirm=True), services=services
    )

    assert retry.ok is True
    assert retry.reason == "already_applied"
    assert retry.reconciliation_status == "synchronized"
    assert retry.operation_id == first.operation_id
    assert retry.audit_event_id == first.audit_event_id
    assert services.state.counts()["memory_record_audit"] == 1
    assert services.state.get_memory_record(first.id)["reconciliation_status"] == "synchronized"


def test_existing_memory_table_is_migrated_without_rewriting_records(tmp_path):
    db_path = tmp_path / "legacy-state.db"
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            """
            CREATE TABLE memory_records (
                id TEXT PRIMARY KEY,
                long_term_memory_id TEXT NOT NULL UNIQUE,
                review_item_id TEXT NOT NULL UNIQUE,
                memory_type TEXT NOT NULL,
                redacted_summary TEXT NOT NULL,
                project_id TEXT DEFAULT '',
                confidence REAL DEFAULT 0.0,
                review_status TEXT NOT NULL,
                lifecycle_status TEXT NOT NULL DEFAULT 'active',
                applied_version INTEGER NOT NULL DEFAULT 1,
                source_ref TEXT DEFAULT '',
                content_hash TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            INSERT INTO memory_records(
                id, long_term_memory_id, review_item_id, memory_type, redacted_summary,
                review_status, lifecycle_status, content_hash, created_at, updated_at
            ) VALUES('memory-1', 'long-1', 'review-1', 'preference', 'redacted',
                     'applied_to_memory', 'active', 'hash-1', '2026-07-14', '2026-07-14')
            """
        )
        conn.commit()
    finally:
        conn.close()

    store = SQLiteStateStore(db_path)
    record = store.get_memory_record("memory-1")

    assert record is not None
    assert record["reconciliation_status"] == "unknown"
    assert store.counts()["memory_records"] == 1
