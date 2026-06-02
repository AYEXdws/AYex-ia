from __future__ import annotations

import hashlib
import json

from backend.src.actions.audit_log import (
    REDACTED_PREVIEW,
    append_action_audit_event,
    build_action_audit_event,
    redact_action_text_preview,
    summarize_execution_contract,
)


def test_redacts_sensitive_markers_and_keeps_sha256():
    text = "cat .env Authorization: Bearer TOKEN API_KEY PASSWORD PRIVATE KEY credentials"
    redaction = redact_action_text_preview(text)
    event = build_action_audit_event(
        user_id="u1",
        session_id="s1",
        text=text,
        approved=False,
        boundary_metrics={
            "boundary_decision": "confirmation_required",
            "action_scope": "secrets.read",
            "action_risk": "approval",
            "requires_confirmation": True,
            "boundary_reason": "secret_file_read_requires_confirmation",
            "blocked_reason": "",
        },
        execution_contract=None,
        result={"status": "requires_approval", "source": "action_boundary", "ok": False},
    )

    assert redaction["text_preview"] == REDACTED_PREVIEW
    assert redaction["applied"] is True
    assert set(redaction["reasons"]) >= {"env_file", "authorization_header", "bearer_token", "token_marker", "api_key_marker"}
    assert event["request"]["text_preview"] == REDACTED_PREVIEW
    assert event["request"]["text_sha256"] == hashlib.sha256(text.encode("utf-8")).hexdigest()
    assert event["redaction"]["applied"] is True


def test_caps_non_sensitive_text_preview():
    text = "a" * 400
    redaction = redact_action_text_preview(text)

    assert redaction["text_preview"] == "a" * 300
    assert redaction["applied"] is False


def test_summarizes_execution_contract_only():
    summary = summarize_execution_contract(
        {
            "agent_contract_version": "v0",
            "execution_mode": "approval_required",
            "task_type": "project_state.update",
            "task_text": "do not include this exact text in summary",
            "touches": {"files": (".ayex/state.db",), "state_domains": ("project_state",)},
        }
    )

    assert summary == {
        "agent_contract_version": "v0",
        "execution_mode": "approval_required",
        "task_type": "project_state.update",
        "touched_files": [".ayex/state.db"],
        "state_domains_touched": ["project_state"],
    }


def test_appends_valid_one_line_jsonl_event(tmp_path):
    path = tmp_path / "audit" / "action_audit.jsonl"
    event = build_action_audit_event(
        user_id="u1",
        session_id="s1",
        text="list files",
        approved=False,
        boundary_metrics={
            "boundary_decision": "direct",
            "action_scope": "filesystem.list",
            "action_risk": "direct",
            "requires_confirmation": False,
            "boundary_reason": "read_only_filesystem_list",
            "blocked_reason": "",
        },
        execution_contract={
            "agent_contract_version": "v0",
            "execution_mode": "direct",
            "task_type": "file_list",
            "touches": {"files": ("project_files",), "state_domains": ()},
        },
        result={"status": "ok", "source": "model_direct", "ok": True, "tool": "tool", "used_model": "m", "latency_ms": 7},
    )

    append_action_audit_event(path, event)

    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    loaded = json.loads(lines[0])
    assert loaded["audit_version"] == "v0"
    assert loaded["request"]["text_preview"] == "list files"
    assert loaded["execution_contract"]["task_type"] == "file_list"
    assert loaded["result"]["status"] == "ok"
