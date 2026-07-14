from __future__ import annotations

import sqlite3

import pytest
from fastapi import HTTPException

import backend.src.actions.low_risk as low_risk_module
from backend.src.actions.approval_store import load_approval_states
from backend.src.actions.low_risk import _execution_ids
from backend.src.routes.low_risk_actions import (
    approve_low_risk_action_proposal,
    execute_low_risk_action_proposal,
    list_low_risk_action_proposals,
    retry_low_risk_action_execution,
    undo_low_risk_action_execution,
)
from backend.src.schemas import (
    LowRiskActionApprovalRequest,
    LowRiskActionExecuteRequest,
    LowRiskActionRetryRequest,
    LowRiskActionUndoRequest,
)
from backend.tests.test_low_risk_actions_v1 import _proposal, _request, _services


def _approved(services):
    proposal = _proposal(services)
    approval = approve_low_risk_action_proposal(
        proposal.id,
        LowRiskActionApprovalRequest(session_id="session-1"),
        _request(),
        services=services,
    )
    return proposal, approval


def _execute(services, proposal, approval):
    return execute_low_risk_action_proposal(
        proposal.id,
        LowRiskActionExecuteRequest(
            approval_id=approval.approval_id,
            session_id="session-1",
            confirm=True,
        ),
        _request(),
        services=services,
    )


def _reserved_execution(services, proposal, approval):
    operation_id = _execution_ids(
        proposal_id=proposal.id,
        approval_id=approval.approval_id,
        payload_hash=proposal.payload_hash,
    )[0]
    return services.state.get_low_risk_action_execution_by_operation(operation_id)


def test_approval_creation_revokes_orphan_when_proposal_state_sync_fails(tmp_path, monkeypatch):
    services = _services(tmp_path)
    proposal = _proposal(services)

    def fail_proposal_sync(*_args, **_kwargs):
        raise sqlite3.OperationalError("injected proposal state failure")

    monkeypatch.setattr(services.state, "update_low_risk_action_proposal_status", fail_proposal_sync)
    with pytest.raises(HTTPException) as error:
        approve_low_risk_action_proposal(
            proposal.id,
            LowRiskActionApprovalRequest(session_id="session-1"),
            _request(),
            services=services,
        )

    assert error.value.detail == "action_approval_state_update_failed"
    approvals = load_approval_states(services.low_risk_actions.approval_path)
    assert len(approvals) == 1
    assert approvals[0]["status"] == "revoked"
    assert services.state.get_low_risk_action_proposal(proposal.id)["status"] == "pending_approval"


def test_file_write_failure_leaves_retryable_reservation(tmp_path, monkeypatch):
    services = _services(tmp_path)
    proposal, approval = _approved(services)
    original = services.low_risk_actions._exclusive_write

    def fail_write(*_args, **_kwargs):
        raise OSError("injected file failure")

    monkeypatch.setattr(services.low_risk_actions, "_exclusive_write", fail_write)
    with pytest.raises(HTTPException) as error:
        _execute(services, proposal, approval)
    assert error.value.detail == "action_file_write_failed"

    reserved = _reserved_execution(services, proposal, approval)
    assert reserved is not None
    assert reserved["status"] == "preparing"
    assert reserved["reconciliation_status"] == "file_write_required"
    assert not (tmp_path / proposal.target).exists()
    assert services.state.recent_action_audit(limit=1)[0]["status"] == "prepared"

    retry_item = list_low_risk_action_proposals(limit=20, services=services).items[0]
    assert retry_item.status == "executing"
    assert retry_item.execution_id == reserved["id"]
    assert retry_item.execution_status == "preparing"
    assert retry_item.reconciliation_status == "file_write_required"
    assert retry_item.reconciliation_required is True
    assert retry_item.retry_available is True
    assert retry_item.undo_available is False
    assert retry_item.recovery_action == "retry_execution"
    assert not hasattr(retry_item, "approval_id")

    monkeypatch.setattr(services.low_risk_actions, "_exclusive_write", original)
    with pytest.raises(HTTPException) as wrong_session:
        retry_low_risk_action_execution(
            retry_item.execution_id,
            LowRiskActionRetryRequest(session_id="session-other", confirm=True),
            _request(),
            services=services,
        )
    assert wrong_session.value.detail == "approval_session_mismatch"

    with pytest.raises(HTTPException) as wrong_user:
        retry_low_risk_action_execution(
            retry_item.execution_id,
            LowRiskActionRetryRequest(session_id="session-1", confirm=True),
            _request("other-user"),
            services=services,
        )
    assert wrong_user.value.detail == "approval_user_mismatch"

    recovered = retry_low_risk_action_execution(
        retry_item.execution_id,
        LowRiskActionRetryRequest(session_id="session-1", confirm=True),
        _request(),
        services=services,
    )
    assert recovered.reconciliation_status == "consistent"
    assert not hasattr(recovered, "approval_id")
    assert not hasattr(recovered, "target")
    assert not hasattr(recovered, "result_hash")
    assert not hasattr(recovered, "operation_id")
    assert not hasattr(recovered, "audit_event_id")
    assert (tmp_path / proposal.target).exists()


def test_audit_transaction_failure_keeps_file_recoverable(tmp_path):
    services = _services(tmp_path)
    proposal, approval = _approved(services)
    conn = sqlite3.connect(services.state.path)
    try:
        conn.execute(
            """
            CREATE TRIGGER fail_low_risk_audit_update
            BEFORE UPDATE ON action_audit
            WHEN NEW.status = 'reconciliation_required'
            BEGIN
                SELECT RAISE(ABORT, 'injected audit failure');
            END
            """
        )
        conn.commit()
    finally:
        conn.close()

    with pytest.raises(HTTPException) as error:
        _execute(services, proposal, approval)
    assert error.value.detail == "action_reconciliation_required"
    assert (tmp_path / proposal.target).exists()
    reserved = _reserved_execution(services, proposal, approval)
    assert reserved is not None
    assert reserved["status"] == "preparing"
    assert reserved["reconciliation_status"] == "file_write_required"
    assert services.state.recent_action_audit(limit=1)[0]["status"] == "prepared"

    conn = sqlite3.connect(services.state.path)
    try:
        conn.execute("DROP TRIGGER fail_low_risk_audit_update")
        conn.commit()
    finally:
        conn.close()
    recovered = _execute(services, proposal, approval)
    assert recovered.reconciliation_status == "consistent"
    assert services.state.recent_action_audit(limit=1)[0]["status"] == "ok"


def test_approval_sync_failure_is_bounded_and_retryable(tmp_path, monkeypatch):
    services = _services(tmp_path)
    proposal, approval = _approved(services)
    original = low_risk_module.mark_approval_used

    def fail_approval_sync(*_args, **_kwargs):
        raise OSError("injected approval ledger failure")

    monkeypatch.setattr(low_risk_module, "mark_approval_used", fail_approval_sync)
    with pytest.raises(HTTPException) as error:
        _execute(services, proposal, approval)
    assert error.value.detail == "action_reconciliation_required"
    reserved = _reserved_execution(services, proposal, approval)
    assert reserved is not None
    assert reserved["status"] == "executed"
    assert reserved["reconciliation_status"] == "approval_sync_required"
    assert services.state.recent_action_audit(limit=1)[0]["status"] == "reconciliation_required"

    retry_item = list_low_risk_action_proposals(limit=20, services=services).items[0]
    assert retry_item.status == "executed"
    assert retry_item.execution_id == reserved["id"]
    assert retry_item.reconciliation_status == "approval_sync_required"
    assert retry_item.reconciliation_required is True
    assert retry_item.retry_available is True
    assert retry_item.undo_available is False
    assert retry_item.recovery_action == "retry_execution"

    monkeypatch.setattr(low_risk_module, "mark_approval_used", original)
    recovered = retry_low_risk_action_execution(
        retry_item.execution_id,
        LowRiskActionRetryRequest(session_id="session-1", confirm=True),
        _request(),
        services=services,
    )
    assert recovered.reconciliation_status == "consistent"
    assert services.state.counts()["low_risk_action_executions"] == 1


def test_undo_state_failure_recovers_without_redeleting(tmp_path, monkeypatch):
    services = _services(tmp_path)
    proposal, approval = _approved(services)
    execution = _execute(services, proposal, approval)
    original = services.state.complete_low_risk_action_undo

    def fail_undo_state(*_args, **_kwargs):
        raise sqlite3.OperationalError("injected undo state failure")

    monkeypatch.setattr(services.state, "complete_low_risk_action_undo", fail_undo_state)
    with pytest.raises(HTTPException) as error:
        undo_low_risk_action_execution(
            execution.id,
            LowRiskActionUndoRequest(session_id="session-1", confirm=True),
            _request(),
            services=services,
        )
    assert error.value.detail == "action_reconciliation_required"
    assert not (tmp_path / proposal.target).exists()
    pending = services.state.get_low_risk_action_execution(execution.id)
    assert pending is not None
    assert pending["status"] == "executed"
    assert pending["reconciliation_status"] == "undo_pending"

    undo_item = list_low_risk_action_proposals(limit=20, services=services).items[0]
    assert undo_item.status == "executed"
    assert undo_item.execution_id == execution.id
    assert undo_item.reconciliation_status == "undo_pending"
    assert undo_item.reconciliation_required is True
    assert undo_item.retry_available is False
    assert undo_item.undo_available is True
    assert undo_item.recovery_action == "retry_undo"

    monkeypatch.setattr(services.state, "complete_low_risk_action_undo", original)
    with pytest.raises(HTTPException) as wrong_session:
        undo_low_risk_action_execution(
            undo_item.execution_id,
            LowRiskActionUndoRequest(session_id="session-other", confirm=True),
            _request(),
            services=services,
        )
    assert wrong_session.value.detail == "approval_session_mismatch"

    with pytest.raises(HTTPException) as wrong_user:
        undo_low_risk_action_execution(
            undo_item.execution_id,
            LowRiskActionUndoRequest(session_id="session-1", confirm=True),
            _request("other-user"),
            services=services,
        )
    assert wrong_user.value.detail == "approval_user_mismatch"

    recovered = undo_low_risk_action_execution(
        execution.id,
        LowRiskActionUndoRequest(session_id="session-1", confirm=True),
        _request(),
        services=services,
    )
    assert recovered.status == "undone"
    assert recovered.reconciliation_status == "consistent"
    assert not hasattr(recovered, "approval_id")
    assert not hasattr(recovered, "target")
