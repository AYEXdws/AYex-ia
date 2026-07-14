from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from backend.src.actions.low_risk import LowRiskActionService
from backend.src.memory.sqlite_state import SQLiteStateStore
from backend.src.routes.low_risk_actions import (
    approve_low_risk_action_proposal,
    create_low_risk_action_proposal,
    execute_low_risk_action_proposal,
    list_low_risk_action_proposals,
    undo_low_risk_action_execution,
)
import backend.src.routes.actions_review as actions_review_route
from backend.src.schemas import (
    LowRiskActionApprovalRequest,
    LowRiskActionExecuteRequest,
    LowRiskActionProposalRequest,
    LowRiskActionUndoRequest,
)


def _request(user_id: str = "ayex") -> Request:
    request = Request({"type": "http", "method": "POST", "path": "/actions", "headers": []})
    request.state.user_id = user_id
    return request


def _services(tmp_path):
    state = SQLiteStateStore(tmp_path / ".ayex" / "state.db")
    low_risk = LowRiskActionService(
        state_store=state,
        project_root=tmp_path,
        approval_path=tmp_path / ".ayex" / "action_approvals.jsonl",
    )
    return SimpleNamespace(state=state, low_risk_actions=low_risk)


def _proposal(services):
    return create_low_risk_action_proposal(
        LowRiskActionProposalRequest(
            operation="document.create",
            title="Daily operator decision",
            content="Canonical next step: finish the approval-bound action pilot.",
        ),
        _request(),
        services=services,
    )


def test_document_action_requires_exact_approval_then_supports_undo(tmp_path):
    services = _services(tmp_path)
    proposal = _proposal(services)
    target = tmp_path / proposal.target

    assert proposal.status == "pending_approval"
    assert proposal.requires_approval is True
    assert not target.exists()
    listed = list_low_risk_action_proposals(limit=20, services=services)
    assert listed.total == 1
    raw_list_item = services.low_risk_actions.list_proposals(limit=20)[0]
    for private_field in (
        "target",
        "content",
        "payload",
        "payload_hash",
        "approval_id",
        "operation_id",
        "audit_event_id",
        "result_hash",
    ):
        assert not hasattr(listed.items[0], private_field)
        assert private_field not in raw_list_item

    approval = approve_low_risk_action_proposal(
        proposal.id,
        LowRiskActionApprovalRequest(session_id="session-1"),
        _request(),
        services=services,
    )
    assert approval.single_use is True
    assert not target.exists()

    execution = execute_low_risk_action_proposal(
        proposal.id,
        LowRiskActionExecuteRequest(
            approval_id=approval.approval_id,
            session_id="session-1",
            confirm=True,
        ),
        _request(),
        services=services,
    )
    assert execution.status == "executed"
    assert execution.rollback_status == "available"
    assert execution.operation_id.startswith("actop_")
    assert execution.audit_event_id.startswith("actaudit_")
    assert execution.reconciliation_status == "consistent"
    assert execution.reconciliation_required is False
    assert target.exists()
    assert services.state.counts()["low_risk_action_executions"] == 1

    executed_list = list_low_risk_action_proposals(limit=20, services=services)
    executed_item = executed_list.items[0]
    assert executed_item.execution_id == execution.id
    assert executed_item.execution_status == "executed"
    assert executed_item.rollback_status == "available"
    assert executed_item.reconciliation_status == "consistent"
    assert executed_item.reconciliation_required is False
    assert executed_item.retry_available is False
    assert executed_item.undo_available is True
    assert executed_item.recovery_action == "none"
    serialized_list = executed_list.model_dump_json()
    assert approval.approval_id not in serialized_list
    assert proposal.target not in serialized_list
    assert proposal.payload_hash not in serialized_list

    repeated = execute_low_risk_action_proposal(
        proposal.id,
        LowRiskActionExecuteRequest(
            approval_id=approval.approval_id,
            session_id="session-1",
            confirm=True,
        ),
        _request(),
        services=services,
    )
    assert repeated.id == execution.id
    assert services.state.counts()["low_risk_action_executions"] == 1

    undone = undo_low_risk_action_execution(
        execution.id,
        LowRiskActionUndoRequest(session_id="session-1", confirm=True),
        _request(),
        services=services,
    )
    assert undone.status == "undone"
    assert undone.rollback_status == "used"
    assert not target.exists()

    undone_item = list_low_risk_action_proposals(limit=20, services=services).items[0]
    assert undone_item.execution_id == execution.id
    assert undone_item.execution_status == "undone"
    assert undone_item.undo_available is False
    assert undone_item.reconciliation_required is False

    repeated_undo = undo_low_risk_action_execution(
        execution.id,
        LowRiskActionUndoRequest(session_id="session-1", confirm=True),
        _request(),
        services=services,
    )
    assert repeated_undo.id == execution.id
    assert repeated_undo.status == "undone"


def test_wrong_session_cannot_use_action_approval(tmp_path):
    services = _services(tmp_path)
    proposal = _proposal(services)
    approval = approve_low_risk_action_proposal(
        proposal.id,
        LowRiskActionApprovalRequest(session_id="session-1"),
        _request(),
        services=services,
    )

    with pytest.raises(HTTPException) as error:
        execute_low_risk_action_proposal(
            proposal.id,
            LowRiskActionExecuteRequest(
                approval_id=approval.approval_id,
                session_id="session-other",
                confirm=True,
            ),
            _request(),
            services=services,
        )

    assert error.value.detail == "approval_session_mismatch"
    assert not (tmp_path / proposal.target).exists()


def test_action_execution_requires_confirmation(tmp_path):
    services = _services(tmp_path)
    proposal = _proposal(services)
    approval = approve_low_risk_action_proposal(
        proposal.id,
        LowRiskActionApprovalRequest(session_id="session-1"),
        _request(),
        services=services,
    )

    with pytest.raises(HTTPException) as error:
        execute_low_risk_action_proposal(
            proposal.id,
            LowRiskActionExecuteRequest(
                approval_id=approval.approval_id,
                session_id="session-1",
                confirm=False,
            ),
            _request(),
            services=services,
        )

    assert error.value.status_code == 409
    assert not (tmp_path / proposal.target).exists()


def test_undo_rejects_document_modified_after_execution(tmp_path):
    services = _services(tmp_path)
    proposal = _proposal(services)
    approval = approve_low_risk_action_proposal(
        proposal.id,
        LowRiskActionApprovalRequest(session_id="session-1"),
        _request(),
        services=services,
    )
    execution = execute_low_risk_action_proposal(
        proposal.id,
        LowRiskActionExecuteRequest(approval_id=approval.approval_id, session_id="session-1", confirm=True),
        _request(),
        services=services,
    )
    target = tmp_path / execution.target
    target.write_text("changed after action\n", encoding="utf-8")

    with pytest.raises(HTTPException) as error:
        undo_low_risk_action_execution(
            execution.id,
            LowRiskActionUndoRequest(session_id="session-1", confirm=True),
            _request(),
            services=services,
        )

    assert error.value.detail == "action_rollback_hash_mismatch"
    assert target.exists()


def test_sensitive_looking_document_is_rejected(tmp_path):
    services = _services(tmp_path)

    with pytest.raises(HTTPException) as error:
        create_low_risk_action_proposal(
            LowRiskActionProposalRequest(title="Private", content="token=example-sensitive-looking-value"),
            _request(),
            services=services,
        )

    assert error.value.status_code == 422
    assert services.state.counts()["low_risk_action_proposals"] == 0


def test_action_review_exposes_only_safe_low_risk_metadata(tmp_path, monkeypatch):
    services = _services(tmp_path)
    proposal = _proposal(services)
    monkeypatch.setenv("AYEX_STATE_DB_PATH", str(services.state.path))
    monkeypatch.setattr(actions_review_route, "ACTION_APPROVAL_LOG_PATH", tmp_path / "none-approvals.jsonl")
    monkeypatch.setattr(actions_review_route, "ACTION_AUDIT_LOG_PATH", tmp_path / "none-audit.jsonl")
    monkeypatch.setattr(actions_review_route, "PATCH_PROPOSAL_DIR", tmp_path / "none-patches")
    monkeypatch.setattr(actions_review_route, "PATCH_APPLY_EVENT_PATH", tmp_path / "none-apply.jsonl")
    monkeypatch.setattr(actions_review_route, "PATCH_RECOVERY_EVENT_PATH", tmp_path / "none-recovery.jsonl")

    review = actions_review_route.review_actions()

    assert review.low_risk_proposals_count == 1
    assert review.low_risk_proposals[0].id == proposal.id
    assert review.low_risk_proposals[0].operation == "document.create"
    assert not hasattr(review.low_risk_proposals[0], "payload")

    approval = approve_low_risk_action_proposal(
        proposal.id,
        LowRiskActionApprovalRequest(session_id="session-test"),
        _request(),
        services=services,
    )
    execute_low_risk_action_proposal(
        proposal.id,
        LowRiskActionExecuteRequest(
            approval_id=approval.approval_id,
            session_id="session-test",
            confirm=True,
        ),
        _request(),
        services=services,
    )

    completed_review = actions_review_route.review_actions()
    assert completed_review.low_risk_proposals_count == 0
    assert completed_review.low_risk_proposals[0].status == "executed"
