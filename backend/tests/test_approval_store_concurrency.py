from __future__ import annotations

import multiprocessing
from datetime import datetime, timezone

import pytest

from backend.src.actions import approval_store
from backend.src.actions.approval_store import (
    ApprovalStoreCorruptError,
    ApprovalTransitionError,
    append_approval_event,
    approval_signature,
    build_approval_record,
    build_revoke_approval_event,
    load_approval_state,
    load_approval_states,
    mark_approval_used,
    validate_approval,
)
from backend.src.actions.boundary import classify_action_boundary
from backend.src.actions.execution_contract import build_agent_execution_contract


TEXT = ".venv/bin/python scripts/update_ayex_project_state.py --apply --current-focus test"


def _boundary_contract():
    boundary = classify_action_boundary(text=TEXT)
    contract = build_agent_execution_contract(text=TEXT, boundary=boundary)
    return boundary, contract


def _record(approval_id: str) -> dict:
    boundary, contract = _boundary_contract()
    return build_approval_record(
        text=TEXT,
        user_id="ayex",
        session_id="s1",
        boundary=boundary,
        execution_contract=contract,
        now=datetime.now(timezone.utc),
        ttl_seconds=3600,
        approval_id=approval_id,
    )


def _append_worker(path: str, record: dict, start, results) -> None:
    start.wait()
    try:
        append_approval_event(path, record)
        results.put(("ok", record["approval_id"]))
    except Exception as exc:  # pragma: no cover - asserted in parent process
        results.put(("error", type(exc).__name__, str(exc)))


def _transition_worker(kind: str, path: str, record: dict, start, results) -> None:
    start.wait()
    try:
        if kind == "used":
            event = mark_approval_used(path, record)
        else:
            event = build_revoke_approval_event(record)
            append_approval_event(path, event)
        results.put(("ok", event["status"]))
    except Exception as exc:  # pragma: no cover - asserted in parent process
        results.put(("error", type(exc).__name__, str(exc)))


def _run_workers(target, args_list: list[tuple]) -> list[tuple]:
    context = multiprocessing.get_context("spawn")
    start = context.Event()
    results = context.Queue()
    processes = [context.Process(target=target, args=(*args, start, results)) for args in args_list]
    for process in processes:
        process.start()
    start.set()
    for process in processes:
        process.join(timeout=15)
        assert process.exitcode == 0
    return [results.get(timeout=2) for _ in processes]


def test_concurrent_used_and_revoked_transitions_have_one_winner(tmp_path):
    path = tmp_path / "approvals.jsonl"
    record = _record("appr_race")
    append_approval_event(path, record)

    outcomes = _run_workers(
        _transition_worker,
        [("used", str(path), record), ("revoked", str(path), record)],
    )

    successes = [outcome for outcome in outcomes if outcome[0] == "ok"]
    failures = [outcome for outcome in outcomes if outcome[0] == "error"]
    assert len(successes) == 1
    assert len(failures) == 1
    assert successes[0][1] in {"used", "revoked"}
    assert "approval_not_pending" in failures[0][2]
    assert load_approval_state(path, record["approval_id"])["status"] == successes[0][1]
    assert len(path.read_text(encoding="utf-8").splitlines()) == 2


def test_concurrent_single_use_transition_can_only_be_consumed_once(tmp_path):
    path = tmp_path / "approvals.jsonl"
    record = _record("appr_single_use")
    append_approval_event(path, record)

    outcomes = _run_workers(
        _transition_worker,
        [("used", str(path), record), ("used", str(path), record)],
    )

    assert sum(outcome[0] == "ok" for outcome in outcomes) == 1
    assert sum(outcome[0] == "error" and "approval_not_pending:used" in outcome[2] for outcome in outcomes) == 1
    assert load_approval_state(path, record["approval_id"])["status"] == "used"


def test_concurrent_appends_preserve_every_complete_record(tmp_path):
    path = tmp_path / "approvals.jsonl"
    records = [_record(f"appr_{index}") for index in range(6)]

    outcomes = _run_workers(_append_worker, [(str(path), record) for record in records])

    assert all(outcome[0] == "ok" for outcome in outcomes)
    states = load_approval_states(path)
    assert {state["approval_id"] for state in states} == {record["approval_id"] for record in records}
    assert len(path.read_text(encoding="utf-8").splitlines()) == len(records)


def test_concurrent_duplicate_approval_creation_has_one_winner(tmp_path):
    path = tmp_path / "approvals.jsonl"
    record = _record("appr_duplicate")

    outcomes = _run_workers(
        _append_worker,
        [(str(path), record), (str(path), record)],
    )

    assert sum(outcome[0] == "ok" for outcome in outcomes) == 1
    assert sum(outcome[0] == "error" and "approval_id_already_exists" in outcome[2] for outcome in outcomes) == 1
    assert len(path.read_text(encoding="utf-8").splitlines()) == 1


@pytest.mark.parametrize("corrupt_payload", [b"bad-json\n", b'{"partial":'])
def test_malformed_or_partial_store_blocks_validation_and_mutation(tmp_path, corrupt_payload):
    path = tmp_path / "approvals.jsonl"
    record = _record("appr_corrupt")
    append_approval_event(path, record)
    with path.open("ab") as handle:
        handle.write(corrupt_payload)
    before = path.read_bytes()
    boundary, contract = _boundary_contract()

    validation = validate_approval(
        path,
        approval_id=record["approval_id"],
        text=TEXT,
        user_id="ayex",
        session_id="s1",
        boundary=boundary,
        execution_contract=contract,
    )

    assert validation["ok"] is False
    assert validation["reason"] == "approval_store_corrupt"
    with pytest.raises(ApprovalStoreCorruptError):
        mark_approval_used(path, record)
    with pytest.raises(ApprovalStoreCorruptError):
        append_approval_event(path, build_revoke_approval_event(record))
    assert path.read_bytes() == before


def test_invalid_expiry_fails_closed_without_raising(tmp_path):
    path = tmp_path / "approvals.jsonl"
    record = {**_record("appr_bad_expiry"), "expires_at": "not-a-timestamp"}
    record["approval_signature"] = approval_signature(record)
    append_approval_event(path, record)
    boundary, contract = _boundary_contract()

    validation = validate_approval(
        path,
        approval_id=record["approval_id"],
        text=TEXT,
        user_id="ayex",
        session_id="s1",
        boundary=boundary,
        execution_contract=contract,
    )

    assert validation["ok"] is False
    assert validation["reason"] == "approval_expiry_invalid"
    with pytest.raises(ApprovalTransitionError, match="approval_expiry_invalid"):
        mark_approval_used(path, record)


def test_failed_atomic_replace_preserves_existing_store_and_cleans_temp(tmp_path, monkeypatch):
    path = tmp_path / "approvals.jsonl"
    first = _record("appr_existing")
    append_approval_event(path, first)
    before = path.read_bytes()

    def fail_replace(_source, _target):
        raise OSError("simulated_replace_failure")

    monkeypatch.setattr(approval_store.os, "replace", fail_replace)

    with pytest.raises(OSError, match="simulated_replace_failure"):
        append_approval_event(path, _record("appr_new"))

    assert path.read_bytes() == before
    assert list(tmp_path.glob(f".{path.name}.*.tmp")) == []


def test_transition_rejects_resigned_but_different_binding(tmp_path):
    path = tmp_path / "approvals.jsonl"
    record = _record("appr_binding")
    append_approval_event(path, record)
    changed = {**record, "session_id": "other"}
    changed["approval_signature"] = approval_signature(changed)

    with pytest.raises(ApprovalTransitionError, match="approval_transition_binding_mismatch"):
        mark_approval_used(path, changed)

    assert load_approval_state(path, record["approval_id"])["status"] == "pending"
