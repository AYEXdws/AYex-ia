from __future__ import annotations

import multiprocessing
from pathlib import Path
from queue import Empty

import pytest

from backend.src.context_engine import review_queue
from backend.src.context_engine.candidates import MemoryCandidateType, extract_memory_candidates_from_user_text
from backend.src.context_engine.review_queue import (
    MemoryReviewStatus,
    append_memory_review_queue_item,
    build_memory_review_queue_item_from_candidate,
    enqueue_memory_review_candidates,
    read_memory_review_queue_items,
    transition_memory_review_queue_item_status,
    write_memory_review_queue_items,
)


def _candidate():
    batch = extract_memory_candidates_from_user_text("Bana Ayex diye hitap et.")
    return next(item for item in batch.candidates if item.candidate_type == MemoryCandidateType.STABLE_IDENTITY)


def _append_worker(path: str, index: int, barrier, results) -> None:
    try:
        item = build_memory_review_queue_item_from_candidate(
            _candidate(),
            review_item_id=f"memreview_concurrent_{index}",
        )
        barrier.wait(timeout=10)
        append_memory_review_queue_item(path, item)
        results.put("")
    except Exception as exc:  # pragma: no cover - surfaced through the parent assertion
        results.put(repr(exc))


def _enqueue_worker(path: str, barrier, results) -> None:
    try:
        barrier.wait(timeout=10)
        result = enqueue_memory_review_candidates([_candidate()], queue_path=path)
        results.put((result["enqueued_count"], result["duplicate_suppressed_count"], ""))
    except Exception as exc:  # pragma: no cover - surfaced through the parent assertion
        results.put((0, 0, repr(exc)))


def _transition_worker(path: str, new_status: str, barrier, results) -> None:
    try:
        barrier.wait(timeout=10)
        _previous, updated, reason = transition_memory_review_queue_item_status(
            path,
            review_item_id="memreview_competing_transition",
            expected_statuses={MemoryReviewStatus.PENDING_REVIEW},
            new_status=MemoryReviewStatus(new_status),
        )
        results.put((updated.review_status.value if updated else "", reason, ""))
    except Exception as exc:  # pragma: no cover - surfaced through the parent assertion
        results.put(("", "", repr(exc)))


def _run_concurrently(target, arguments: list[tuple]) -> list:
    context = multiprocessing.get_context("fork")
    barrier = context.Barrier(len(arguments) + 1)
    results = context.Queue()
    processes = [context.Process(target=target, args=(*args, barrier, results)) for args in arguments]

    for process in processes:
        process.start()
    barrier.wait(timeout=10)
    for process in processes:
        process.join(timeout=15)
        assert not process.is_alive()
        assert process.exitcode == 0

    collected = []
    for _process in processes:
        try:
            collected.append(results.get(timeout=3))
        except Empty as exc:  # pragma: no cover - diagnostic guard
            raise AssertionError("worker_did_not_report_result") from exc
    return collected


def test_simultaneous_process_appends_preserve_every_row(tmp_path):
    path = tmp_path / "queue.jsonl"
    worker_count = 8

    results = _run_concurrently(
        _append_worker,
        [(str(path), index) for index in range(worker_count)],
    )

    rows, malformed, exists = read_memory_review_queue_items(path)
    assert results == [""] * worker_count
    assert exists is True
    assert malformed == 0
    assert len(rows) == worker_count
    assert {row.review_item_id for row in rows} == {
        f"memreview_concurrent_{index}" for index in range(worker_count)
    }


def test_concurrent_enqueue_suppresses_duplicate_candidate(tmp_path):
    path = tmp_path / "queue.jsonl"

    results = _run_concurrently(
        _enqueue_worker,
        [(str(path),), (str(path),)],
    )

    rows, malformed, _exists = read_memory_review_queue_items(path)
    assert all(error == "" for _enqueued, _suppressed, error in results)
    assert sum(enqueued for enqueued, _suppressed, _error in results) == 1
    assert sum(suppressed for _enqueued, suppressed, _error in results) == 1
    assert malformed == 0
    assert len(rows) == 1


def test_competing_transition_allows_exactly_one_winner(tmp_path):
    path = tmp_path / "queue.jsonl"
    item = build_memory_review_queue_item_from_candidate(
        _candidate(),
        review_item_id="memreview_competing_transition",
    )
    append_memory_review_queue_item(path, item)

    results = _run_concurrently(
        _transition_worker,
        [
            (str(path), MemoryReviewStatus.APPROVED_FOR_PERSISTENCE.value),
            (str(path), MemoryReviewStatus.REJECTED.value),
        ],
    )

    rows, malformed, _exists = read_memory_review_queue_items(path)
    reasons = [reason for _status, reason, error in results if not error]
    assert all(error == "" for _status, _reason, error in results)
    assert reasons.count("") == 1
    assert reasons.count("memory_review_item_invalid_transition") == 1
    assert malformed == 0
    assert len(rows) == 1
    assert rows[0].review_status in {
        MemoryReviewStatus.APPROVED_FOR_PERSISTENCE,
        MemoryReviewStatus.REJECTED,
    }


def test_malformed_row_is_preserved_but_never_trusted_during_enqueue(tmp_path):
    path = tmp_path / "queue.jsonl"
    path.write_text("not-json\n", encoding="utf-8")

    result = enqueue_memory_review_candidates([_candidate()], queue_path=path)

    assert result["malformed_queue_count"] == 1
    assert result["enqueued_count"] == 1
    rows, malformed, _exists = read_memory_review_queue_items(path)
    assert malformed == 1
    assert len(rows) == 1
    assert path.read_text(encoding="utf-8").startswith("not-json\n")


def test_malformed_row_is_preserved_during_atomic_append(tmp_path):
    path = tmp_path / "queue.jsonl"
    path.write_text("not-json\n", encoding="utf-8")
    item = build_memory_review_queue_item_from_candidate(_candidate())

    append_memory_review_queue_item(path, item)

    rows, malformed, _exists = read_memory_review_queue_items(path)
    assert malformed == 1
    assert len(rows) == 1
    assert path.read_text(encoding="utf-8").startswith("not-json\n")


def test_malformed_queue_blocks_status_rewrite(tmp_path):
    path = tmp_path / "queue.jsonl"
    item = build_memory_review_queue_item_from_candidate(
        _candidate(),
        review_item_id="memreview_malformed_transition",
    )
    path.write_text(
        review_queue._serialize_memory_review_queue_item(item) + "\nnot-json\n",
        encoding="utf-8",
    )
    original = path.read_bytes()

    _previous, updated, reason = transition_memory_review_queue_item_status(
        path,
        review_item_id=item.review_item_id,
        expected_statuses={MemoryReviewStatus.PENDING_REVIEW},
        new_status=MemoryReviewStatus.APPROVED_FOR_PERSISTENCE,
    )

    assert updated is None
    assert reason == "memory_review_queue_has_malformed_rows"
    assert path.read_bytes() == original


def test_failed_atomic_replace_preserves_original_queue(tmp_path, monkeypatch):
    path = tmp_path / "queue.jsonl"
    original = build_memory_review_queue_item_from_candidate(
        _candidate(),
        review_item_id="memreview_original",
    )
    replacement = build_memory_review_queue_item_from_candidate(
        _candidate(),
        review_item_id="memreview_replacement",
    )
    append_memory_review_queue_item(path, original)

    def fail_replace(_source: Path, _target: Path) -> None:
        raise OSError("replace_failed")

    monkeypatch.setattr(review_queue.os, "replace", fail_replace)
    with pytest.raises(OSError, match="replace_failed"):
        write_memory_review_queue_items(path, [replacement])

    rows, malformed, _exists = read_memory_review_queue_items(path)
    assert malformed == 0
    assert [row.review_item_id for row in rows] == ["memreview_original"]
    assert list(tmp_path.glob(".queue.jsonl.*.tmp")) == []
