from __future__ import annotations

import backend.src.routes.actions_review as actions_review
from backend.src.actions.approval_store import create_pending_approval, load_approval_state
from backend.src.actions.boundary import ActionBoundaryDecision, CONFIRMATION_REQUIRED
from backend.src.schemas import ActionReviewDecisionRequest


def test_action_review_reject_revokes_pending_approval(tmp_path, monkeypatch):
    approval_path = tmp_path / "action_approvals.jsonl"
    boundary = ActionBoundaryDecision(
        decision=CONFIRMATION_REQUIRED,
        scope="filesystem.write",
        risk="approval",
        requires_confirmation=True,
        reason="write_requires_confirmation",
    )
    execution_contract = {
        "agent_contract_version": "v0",
        "task_type": "file_update",
        "execution_mode": "approval_required",
        "touched_files": ["README.md"],
        "state_domains_touched": [],
    }
    record = create_pending_approval(
        approval_path,
        text="Update README.md",
        user_id="ayex",
        session_id="s1",
        boundary=boundary,
        execution_contract=execution_contract,
    )
    monkeypatch.setattr(actions_review, "ACTION_APPROVAL_LOG_PATH", approval_path)

    response = actions_review.reject_action_approval(
        record["approval_id"],
        ActionReviewDecisionRequest(reason="operator_rejected_from_test"),
    )

    assert response.ok is True
    assert response.read_only is False
    assert response.id == record["approval_id"]
    assert response.previous_status == "pending"
    assert response.new_status == "revoked"

    latest = load_approval_state(approval_path, record["approval_id"])
    assert latest is not None
    assert latest["status"] == "revoked"
