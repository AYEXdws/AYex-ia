from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from backend.src.actions.approval_store import (
    build_approval_record,
    build_revoke_approval_event,
)
from backend.src.actions.boundary import classify_action_boundary
from backend.src.actions.execution_contract import build_agent_execution_contract
from scripts.revoke_action_approval import build_revoke_summary, main
from scripts.view_action_activity import build_view_data


TEXT = ".venv/bin/python scripts/update_ayex_project_state.py --apply --current-focus test"


def _record(*, now=None, approval_id="appr_test", text=TEXT):
    boundary = classify_action_boundary(text=text)
    contract = build_agent_execution_contract(text=text, boundary=boundary)
    return build_approval_record(
        text=text,
        user_id="ayex",
        session_id="s1",
        boundary=boundary,
        execution_contract=contract,
        now=now or datetime.now(timezone.utc),
        approval_id=approval_id,
    )


def _append(path, row):
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, sort_keys=True) + "\n")


def _rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip().startswith("{")]


def test_missing_approval_file_returns_not_found(tmp_path):
    out = build_revoke_summary(approval_path=tmp_path / "missing.jsonl", approval_id="appr_missing")

    assert out["ok"] is False
    assert out["status"] == "not_found"
    assert out["revoke_allowed"] is False


def test_missing_approval_id_cli_validation_fails():
    with pytest.raises(SystemExit):
        main([])


def test_dry_run_pending_approval_does_not_modify_file(tmp_path):
    path = tmp_path / "approvals.jsonl"
    _append(path, _record())
    before = path.read_text(encoding="utf-8")

    out = build_revoke_summary(
        approval_path=path,
        approval_id="appr_test",
        now=datetime(2026, 4, 29, 10, 1, tzinfo=timezone.utc),
    )

    assert out["ok"] is True
    assert out["dry_run"] is True
    assert out["status"] == "pending"
    assert out["revoke_allowed"] is True
    assert out["would_append"] is True
    assert path.read_text(encoding="utf-8") == before


def test_apply_pending_approval_appends_revoked_event(tmp_path):
    path = tmp_path / "approvals.jsonl"
    _append(path, _record())

    out = build_revoke_summary(
        approval_path=path,
        approval_id="appr_test",
        reason="manual test",
        apply=True,
        now=datetime(2026, 4, 29, 10, 1, tzinfo=timezone.utc),
    )
    rows = _rows(path)

    assert out["ok"] is True
    assert out["dry_run"] is False
    assert out["status"] == "revoked"
    assert out["appended"] is True
    assert len(rows) == 2
    assert rows[-1]["event"] == "revoked"
    assert rows[-1]["status"] == "revoked"
    assert rows[-1]["revoke_reason"] == "manual test"
    assert rows[-1]["approval_signature"]


def test_revoked_event_preserves_request_boundary_and_contract_summary():
    record = _record()
    event = build_revoke_approval_event(record, reason="cleanup", now=datetime(2026, 4, 29, 10, 1, tzinfo=timezone.utc))

    assert event["request"] == record["request"]
    assert event["boundary"] == record["boundary"]
    assert event["execution_contract"] == record["execution_contract"]
    assert event["created_at"] == record["created_at"]
    assert event["expires_at"] == record["expires_at"]
    assert event["revoked_by"] == "manual_local_cli"


def test_used_approval_cannot_be_revoked(tmp_path):
    path = tmp_path / "approvals.jsonl"
    record = _record()
    _append(path, record)
    used = {**record, "event": "used", "status": "used", "used_at": "2026-04-29T10:01:00Z"}
    _append(path, used)

    out = build_revoke_summary(approval_path=path, approval_id="appr_test")

    assert out["ok"] is False
    assert out["status"] == "used"
    assert out["revoke_allowed"] is False


def test_expired_pending_approval_cannot_be_revoked(tmp_path):
    path = tmp_path / "approvals.jsonl"
    _append(path, _record(now=datetime(2026, 4, 29, 10, 0, tzinfo=timezone.utc)))

    out = build_revoke_summary(
        approval_path=path,
        approval_id="appr_test",
        now=datetime(2026, 4, 29, 10, 20, tzinfo=timezone.utc),
    )

    assert out["ok"] is False
    assert out["status"] == "expired"
    assert out["revoke_allowed"] is False


def test_already_revoked_approval_refuses(tmp_path):
    path = tmp_path / "approvals.jsonl"
    record = _record()
    _append(path, record)
    _append(path, build_revoke_approval_event(record))

    out = build_revoke_summary(approval_path=path, approval_id="appr_test")

    assert out["ok"] is False
    assert out["status"] == "revoked"
    assert out["revoke_allowed"] is False


def test_corrupt_jsonl_lines_are_skipped_and_counted(tmp_path):
    path = tmp_path / "approvals.jsonl"
    _append(path, _record())
    with path.open("a", encoding="utf-8") as fh:
        fh.write("bad-json\n")

    out = build_revoke_summary(approval_path=path, approval_id="appr_test")

    assert out["ok"] is True
    assert out["corrupt_line_count"] == 1


def test_output_does_not_include_approval_signature_by_default(tmp_path, capsys):
    path = tmp_path / "approvals.jsonl"
    _append(path, _record())

    code = main(["--approval-id", "appr_test", "--approval-path", str(path)])
    captured = capsys.readouterr().out

    assert code == 0
    assert "approval_signature" not in captured


def test_viewer_sees_revoked_status_after_append(tmp_path):
    path = tmp_path / "approvals.jsonl"
    record = _record()
    _append(path, record)
    _append(path, build_revoke_approval_event(record))

    data = build_view_data(
        audit_path=tmp_path / "audit.jsonl",
        approval_path=path,
        now=datetime.now(timezone.utc) - timedelta(days=1),
    )

    assert data["approvals"][0]["status"] == "revoked"
    assert data["summary"]["revoked_approval_count"] == 1
