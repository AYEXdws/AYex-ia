from __future__ import annotations

import json
from datetime import datetime, timezone

from scripts.view_action_activity import build_view_data, render_json, render_table


def _write_jsonl(path, rows):
    path.write_text("\n".join(json.dumps(row, sort_keys=True) if isinstance(row, dict) else str(row) for row in rows) + "\n", encoding="utf-8")


def _audit_event(**overrides):
    event = {
        "audit_version": "v0",
        "event_id": "evt_1",
        "ts": "2026-04-29T10:00:00Z",
        "user_id": "ayex",
        "session_id": "s1",
        "route": "/action",
        "request": {
            "text_preview": "normal action",
            "text_sha256": "hash1",
            "approved": False,
        },
        "boundary": {
            "decision": "direct",
            "scope": "project_state.suggest",
            "risk": "direct",
            "requires_confirmation": False,
            "reason": "project_state_suggestion_is_read_only",
            "blocked_reason": "",
        },
        "approval": {
            "required": False,
            "approved": False,
            "method": "",
            "approval_text_sha256": "",
            "approval_version": "",
            "approval_id": "",
            "approval_status": "",
            "approval_validated": False,
            "approval_failure_reason": "",
        },
        "execution_contract": {
            "agent_contract_version": "v0",
            "execution_mode": "direct",
            "task_type": "project_state.suggest",
            "touched_files": [],
            "state_domains_touched": ["project_state"],
        },
        "result": {
            "status": "ok",
            "source": "bounded_agent_loop",
            "ok": True,
            "tool": "",
            "used_model": "",
            "latency_ms": 10,
        },
        "redaction": {
            "applied": False,
            "reasons": [],
        },
    }
    event.update(overrides)
    return event


def _approval_event(**overrides):
    event = {
        "approval_version": "v1",
        "approval_id": "appr_1",
        "event": "created",
        "status": "pending",
        "created_at": "2026-04-29T10:00:00Z",
        "expires_at": "2026-04-29T10:15:00Z",
        "used_at": "",
        "user_id": "ayex",
        "session_id": "s1",
        "route": "/action",
        "request": {
            "text_sha256": "hash1",
            "text_preview": "project apply",
        },
        "boundary": {
            "decision": "confirmation_required",
            "scope": "project_state.update",
            "risk": "approval",
            "reason": "project_state_apply_requires_confirmation",
        },
        "execution_contract": {
            "agent_contract_version": "v0",
            "execution_mode": "approval_required",
            "task_type": "project_state.update",
            "touched_files": [".ayex/state.db"],
            "state_domains_touched": ["project_state"],
        },
        "approval_signature": "do-not-render",
        "single_use": True,
        "redaction": {
            "applied": False,
            "reasons": [],
        },
    }
    event.update(overrides)
    return event


def test_missing_files_returns_empty_ok(tmp_path):
    data = build_view_data(audit_path=tmp_path / "missing_audit.jsonl", approval_path=tmp_path / "missing_approvals.jsonl")

    assert data["ok"] is True
    assert data["audit_file_exists"] is False
    assert data["approval_file_exists"] is False
    assert data["actions"] == []
    assert data["approvals"] == []


def test_valid_audit_events_are_summarized_without_raw_nested_dump(tmp_path):
    audit = tmp_path / "audit.jsonl"
    approvals = tmp_path / "approvals.jsonl"
    _write_jsonl(audit, [_audit_event()])

    data = build_view_data(
        audit_path=audit,
        approval_path=approvals,
        now=datetime(2026, 4, 29, 10, 5, tzinfo=timezone.utc),
    )

    assert data["summary"]["audit_count"] == 1
    action = data["actions"][0]
    assert action["status"] == "ok"
    assert action["scope"] == "project_state.suggest"
    assert "boundary" not in action
    assert "result" not in action


def test_sensitive_previews_are_redacted_again(tmp_path):
    audit = tmp_path / "audit.jsonl"
    approvals = tmp_path / "approvals.jsonl"
    _write_jsonl(
        audit,
        [
            _audit_event(
                request={
                    "text_preview": "cat .env OPENAI_API_KEY",
                    "text_sha256": "hash-secret",
                    "approved": False,
                }
            )
        ],
    )

    data = build_view_data(
        audit_path=audit,
        approval_path=approvals,
        now=datetime(2026, 4, 29, 10, 5, tzinfo=timezone.utc),
    )

    assert data["actions"][0]["text_preview"] == "[redacted sensitive action text]"


def test_corrupt_jsonl_lines_are_skipped_and_counted(tmp_path):
    audit = tmp_path / "audit.jsonl"
    approvals = tmp_path / "approvals.jsonl"
    audit.write_text(json.dumps(_audit_event()) + "\nnot-json\n", encoding="utf-8")
    approvals.write_text("bad\n", encoding="utf-8")

    data = build_view_data(audit_path=audit, approval_path=approvals)

    assert data["summary"]["audit_count"] == 1
    assert data["summary"]["corrupt_audit_lines"] == 1
    assert data["summary"]["corrupt_approval_lines"] == 1


def test_approvals_grouped_by_approval_id_and_linked_to_audit(tmp_path):
    audit = tmp_path / "audit.jsonl"
    approvals = tmp_path / "approvals.jsonl"
    _write_jsonl(
        approvals,
        [
            _approval_event(),
            _approval_event(event="used", status="used", used_at="2026-04-29T10:05:00Z"),
        ],
    )
    _write_jsonl(
        audit,
        [
            _audit_event(
                event_id="evt_approval",
                approval={
                    "approval_id": "appr_1",
                    "approval_status": "used",
                    "approval_validated": True,
                },
            )
        ],
    )

    data = build_view_data(audit_path=audit, approval_path=approvals)

    assert len(data["approvals"]) == 1
    approval = data["approvals"][0]
    assert approval["status"] == "used"
    assert approval["event_count"] == 2
    assert approval["linked_audit_event_ids"] == ["evt_approval"]


def test_pending_approval_marked_expired_when_past_expiry(tmp_path):
    audit = tmp_path / "audit.jsonl"
    approvals = tmp_path / "approvals.jsonl"
    _write_jsonl(approvals, [_approval_event(expires_at="2026-04-29T09:00:00Z")])

    data = build_view_data(
        audit_path=audit,
        approval_path=approvals,
        now=datetime(2026, 4, 29, 10, 0, tzinfo=timezone.utc),
    )

    assert data["approvals"][0]["status"] == "expired"
    assert data["approvals"][0]["expired"] is True
    assert data["summary"]["expired_approval_count"] == 1


def test_filters_work_for_status_scope_approval_and_event(tmp_path):
    audit = tmp_path / "audit.jsonl"
    approvals = tmp_path / "approvals.jsonl"
    _write_jsonl(
        audit,
        [
            _audit_event(event_id="evt_ok"),
            _audit_event(
                event_id="evt_blocked",
                boundary={"decision": "blocked", "scope": "shell.destructive", "risk": "blocked"},
                result={"status": "blocked", "source": "action_boundary", "ok": False},
            ),
        ],
    )
    _write_jsonl(approvals, [_approval_event(), _approval_event(approval_id="appr_2", status="used")])

    blocked = build_view_data(audit_path=audit, approval_path=approvals, status="blocked")
    scoped = build_view_data(audit_path=audit, approval_path=approvals, scope="project_state.update")
    approval = build_view_data(audit_path=audit, approval_path=approvals, approval_status="used")
    by_event = build_view_data(audit_path=audit, approval_path=approvals, event_id="evt_ok")
    by_approval_id = build_view_data(audit_path=audit, approval_path=approvals, approval_id="appr_2")

    assert [item["event_id"] for item in blocked["actions"]] == ["evt_blocked"]
    assert [item["approval_id"] for item in scoped["approvals"]] == ["appr_1", "appr_2"]
    assert [item["approval_id"] for item in approval["approvals"]] == ["appr_2"]
    assert [item["event_id"] for item in by_event["actions"]] == ["evt_ok"]
    assert [item["approval_id"] for item in by_approval_id["approvals"]] == ["appr_2"]


def test_json_output_contains_expected_summary_counts(tmp_path):
    audit = tmp_path / "audit.jsonl"
    approvals = tmp_path / "approvals.jsonl"
    _write_jsonl(audit, [_audit_event()])
    _write_jsonl(approvals, [_approval_event()])

    data = build_view_data(
        audit_path=audit,
        approval_path=approvals,
        now=datetime(2026, 4, 29, 10, 5, tzinfo=timezone.utc),
    )
    rendered = json.loads(render_json(data))

    assert rendered["ok"] is True
    assert rendered["summary"]["audit_count"] == 1
    assert rendered["summary"]["pending_approval_count"] == 1


def test_table_output_omits_full_json_and_signature(tmp_path):
    audit = tmp_path / "audit.jsonl"
    approvals = tmp_path / "approvals.jsonl"
    _write_jsonl(audit, [_audit_event()])
    _write_jsonl(approvals, [_approval_event()])

    table = render_table(build_view_data(audit_path=audit, approval_path=approvals))

    assert "Recent action attempts" in table
    assert "Approvals" in table
    assert "approval_signature" not in table
    assert '"boundary"' not in table


def test_show_actions_approvals_and_all(tmp_path):
    audit = tmp_path / "audit.jsonl"
    approvals = tmp_path / "approvals.jsonl"
    _write_jsonl(audit, [_audit_event()])
    _write_jsonl(approvals, [_approval_event()])

    only_actions = build_view_data(audit_path=audit, approval_path=approvals, show="actions")
    only_approvals = build_view_data(audit_path=audit, approval_path=approvals, show="approvals")
    all_data = build_view_data(audit_path=audit, approval_path=approvals, show="all")

    assert len(only_actions["actions"]) == 1
    assert only_actions["approvals"] == []
    assert only_approvals["actions"] == []
    assert len(only_approvals["approvals"]) == 1
    assert len(all_data["actions"]) == 1
    assert len(all_data["approvals"]) == 1
