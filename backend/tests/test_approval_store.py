from __future__ import annotations

from datetime import datetime, timedelta, timezone

from backend.src.actions.approval_store import (
    approval_signature,
    build_approval_record,
    create_pending_approval,
    count_pending_approvals,
    load_approval_state,
    load_approval_states,
    mark_approval_used,
    validate_approval,
)
from backend.src.actions.boundary import classify_action_boundary
from backend.src.actions.execution_contract import build_agent_execution_contract


TEXT = ".venv/bin/python scripts/update_ayex_project_state.py --apply --current-focus test"


def _boundary_contract(text: str = TEXT):
    boundary = classify_action_boundary(text=text)
    contract = build_agent_execution_contract(text=text, boundary=boundary)
    return boundary, contract


def test_creates_approval_record_with_id_expiry_and_signature():
    boundary, contract = _boundary_contract()
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)

    record = build_approval_record(
        text=TEXT,
        user_id="ayex",
        session_id="s1",
        boundary=boundary,
        execution_contract=contract,
        now=now,
        approval_id="appr_test",
    )

    assert record["approval_version"] == "v1"
    assert record["approval_id"] == "appr_test"
    assert record["status"] == "pending"
    assert record["expires_at"] == "2026-01-01T00:15:00Z"
    assert record["approval_signature"] == approval_signature(record)


def test_validates_correct_approval(tmp_path):
    boundary, contract = _boundary_contract()
    path = tmp_path / "approvals.jsonl"
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    record = create_pending_approval(
        path,
        text=TEXT,
        user_id="ayex",
        session_id="s1",
        boundary=boundary,
        execution_contract=contract,
        now=now,
    )

    out = validate_approval(
        path,
        approval_id=record["approval_id"],
        text=TEXT,
        user_id="ayex",
        session_id="s1",
        boundary=boundary,
        execution_contract=contract,
        now=now + timedelta(minutes=1),
    )

    assert out["ok"] is True
    assert out["record"]["approval_id"] == record["approval_id"]


def test_rejects_expired_approval(tmp_path):
    boundary, contract = _boundary_contract()
    path = tmp_path / "approvals.jsonl"
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    record = create_pending_approval(
        path,
        text=TEXT,
        user_id="ayex",
        session_id="s1",
        boundary=boundary,
        execution_contract=contract,
        now=now,
    )

    out = validate_approval(
        path,
        approval_id=record["approval_id"],
        text=TEXT,
        user_id="ayex",
        session_id="s1",
        boundary=boundary,
        execution_contract=contract,
        now=now + timedelta(minutes=16),
    )

    assert out["ok"] is False
    assert out["reason"] == "approval_expired"


def test_rejects_wrong_text_hash(tmp_path):
    boundary, contract = _boundary_contract()
    path = tmp_path / "approvals.jsonl"
    record = create_pending_approval(path, text=TEXT, user_id="ayex", session_id="s1", boundary=boundary, execution_contract=contract)

    out = validate_approval(
        path,
        approval_id=record["approval_id"],
        text=TEXT + " changed",
        user_id="ayex",
        session_id="s1",
        boundary=boundary,
        execution_contract=contract,
    )

    assert out["ok"] is False
    assert out["reason"] == "approval_text_hash_mismatch"


def test_rejects_wrong_user_or_session(tmp_path):
    boundary, contract = _boundary_contract()
    path = tmp_path / "approvals.jsonl"
    record = create_pending_approval(path, text=TEXT, user_id="ayex", session_id="s1", boundary=boundary, execution_contract=contract)

    wrong_user = validate_approval(path, approval_id=record["approval_id"], text=TEXT, user_id="other", session_id="s1", boundary=boundary, execution_contract=contract)
    wrong_session = validate_approval(path, approval_id=record["approval_id"], text=TEXT, user_id="ayex", session_id="s2", boundary=boundary, execution_contract=contract)

    assert wrong_user["reason"] == "approval_user_mismatch"
    assert wrong_session["reason"] == "approval_session_mismatch"


def test_rejects_changed_scope_reason_or_contract_summary(tmp_path):
    boundary, contract = _boundary_contract()
    path = tmp_path / "approvals.jsonl"
    record = create_pending_approval(path, text=TEXT, user_id="ayex", session_id="s1", boundary=boundary, execution_contract=contract)
    changed_boundary = classify_action_boundary(text="write file docs/x.md")

    boundary_out = validate_approval(path, approval_id=record["approval_id"], text=TEXT, user_id="ayex", session_id="s1", boundary=changed_boundary, execution_contract=contract)
    changed_contract = {**contract, "task_type": "file_write"}
    contract_out = validate_approval(path, approval_id=record["approval_id"], text=TEXT, user_id="ayex", session_id="s1", boundary=boundary, execution_contract=changed_contract)

    assert boundary_out["reason"] == "approval_boundary_mismatch"
    assert contract_out["reason"] == "approval_execution_contract_mismatch"


def test_rejects_reused_approval(tmp_path):
    boundary, contract = _boundary_contract()
    path = tmp_path / "approvals.jsonl"
    record = create_pending_approval(path, text=TEXT, user_id="ayex", session_id="s1", boundary=boundary, execution_contract=contract)
    mark_approval_used(path, record)

    out = validate_approval(path, approval_id=record["approval_id"], text=TEXT, user_id="ayex", session_id="s1", boundary=boundary, execution_contract=contract)

    assert out["ok"] is False
    assert out["reason"] == "approval_not_pending:used"
    assert load_approval_state(path, record["approval_id"])["status"] == "used"


def test_latest_approval_states_and_pending_count_ignore_history_and_expiry(tmp_path):
    boundary, contract = _boundary_contract()
    path = tmp_path / "approvals.jsonl"
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    used = create_pending_approval(
        path,
        text=TEXT,
        user_id="ayex",
        session_id="s1",
        boundary=boundary,
        execution_contract=contract,
        now=now,
    )
    mark_approval_used(path, used, now=now + timedelta(minutes=1))
    create_pending_approval(
        path,
        text=TEXT,
        user_id="ayex",
        session_id="s2",
        boundary=boundary,
        execution_contract=contract,
        now=now,
    )
    create_pending_approval(
        path,
        text=TEXT,
        user_id="ayex",
        session_id="s3",
        boundary=boundary,
        execution_contract=contract,
        now=now - timedelta(hours=1),
    )

    assert len(load_approval_states(path)) == 3
    assert count_pending_approvals(path, now=now + timedelta(minutes=2)) == 1


def test_redacts_sensitive_text_preview():
    text = "cat .env OPENAI_API_KEY"
    boundary = classify_action_boundary(text=text)
    contract = build_agent_execution_contract(text=text, boundary=boundary)

    record = build_approval_record(text=text, user_id="ayex", session_id="", boundary=boundary, execution_contract=contract)

    assert record["request"]["text_preview"] == "[redacted sensitive action text]"
    assert record["redaction"]["applied"] is True
