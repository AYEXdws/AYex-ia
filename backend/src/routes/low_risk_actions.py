from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from backend.src.actions.low_risk import DOCUMENT_CREATE, LowRiskActionError
from backend.src.routes.deps import get_services
from backend.src.schemas import (
    LowRiskActionApprovalRequest,
    LowRiskActionApprovalResponse,
    LowRiskActionExecuteRequest,
    LowRiskActionExecutionResponse,
    LowRiskActionProposalListItemResponse,
    LowRiskActionProposalListResponse,
    LowRiskActionProposalRequest,
    LowRiskActionProposalResponse,
    LowRiskActionRecoveryResponse,
    LowRiskActionRetryRequest,
    LowRiskActionUndoRequest,
)
from backend.src.services.container import BackendServices


router = APIRouter()


@router.get("/actions/proposals", response_model=LowRiskActionProposalListResponse)
def list_low_risk_action_proposals(
    limit: int = Query(default=20, ge=1, le=100),
    services: BackendServices = Depends(get_services),
) -> LowRiskActionProposalListResponse:
    rows = services.low_risk_actions.list_proposals(limit=limit)
    items = [_proposal_list_response(row) for row in rows]
    return LowRiskActionProposalListResponse(total=len(items), items=items)


@router.post("/actions/proposals", response_model=LowRiskActionProposalResponse)
def create_low_risk_action_proposal(
    payload: LowRiskActionProposalRequest,
    request: Request,
    services: BackendServices = Depends(get_services),
) -> LowRiskActionProposalResponse:
    if payload.operation != DOCUMENT_CREATE:
        raise HTTPException(status_code=422, detail="action_operation_not_allowed")
    try:
        row = services.low_risk_actions.propose_document(
            title=payload.title,
            content=payload.content,
            user_id=_user_id(request),
        )
    except LowRiskActionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _proposal_response(row)


@router.post("/actions/proposals/{proposal_id}/approve", response_model=LowRiskActionApprovalResponse)
def approve_low_risk_action_proposal(
    proposal_id: str,
    payload: LowRiskActionApprovalRequest,
    request: Request,
    services: BackendServices = Depends(get_services),
) -> LowRiskActionApprovalResponse:
    try:
        approval = services.low_risk_actions.create_approval(
            proposal_id=proposal_id,
            user_id=_user_id(request),
            session_id=payload.session_id,
        )
        proposal = services.state.get_low_risk_action_proposal(proposal_id)
    except LowRiskActionError as exc:
        raise _action_error(exc) from exc
    return LowRiskActionApprovalResponse(
        proposal_id=proposal_id,
        approval_id=str(approval["approval_id"]),
        approval_status=str(approval["status"]),
        expires_at=str(approval["expires_at"]),
        single_use=bool(approval["single_use"]),
        redacted_summary=str((proposal or {}).get("redacted_summary") or "Low-risk action approval created."),
    )


@router.post("/actions/proposals/{proposal_id}/execute", response_model=LowRiskActionExecutionResponse)
def execute_low_risk_action_proposal(
    proposal_id: str,
    payload: LowRiskActionExecuteRequest,
    request: Request,
    services: BackendServices = Depends(get_services),
) -> LowRiskActionExecutionResponse:
    if not payload.confirm:
        raise HTTPException(status_code=409, detail="Explicit execution confirmation is required")
    try:
        row = services.low_risk_actions.execute(
            proposal_id=proposal_id,
            approval_id=payload.approval_id,
            user_id=_user_id(request),
            session_id=payload.session_id,
        )
    except LowRiskActionError as exc:
        raise _action_error(exc) from exc
    return LowRiskActionExecutionResponse(**row)


@router.post("/actions/executions/{execution_id}/retry", response_model=LowRiskActionRecoveryResponse)
def retry_low_risk_action_execution(
    execution_id: str,
    payload: LowRiskActionRetryRequest,
    request: Request,
    services: BackendServices = Depends(get_services),
) -> LowRiskActionRecoveryResponse:
    if not payload.confirm:
        raise HTTPException(status_code=409, detail="Explicit execution retry confirmation is required")
    try:
        row = services.low_risk_actions.retry_execution(
            execution_id=execution_id,
            user_id=_user_id(request),
            session_id=payload.session_id,
        )
    except LowRiskActionError as exc:
        raise _action_error(exc) from exc
    return _execution_recovery_response(row)


@router.post("/actions/executions/{execution_id}/undo", response_model=LowRiskActionRecoveryResponse)
def undo_low_risk_action_execution(
    execution_id: str,
    payload: LowRiskActionUndoRequest,
    request: Request,
    services: BackendServices = Depends(get_services),
) -> LowRiskActionRecoveryResponse:
    if not payload.confirm:
        raise HTTPException(status_code=409, detail="Explicit undo confirmation is required")
    try:
        row = services.low_risk_actions.undo(
            execution_id=execution_id,
            user_id=_user_id(request),
            session_id=payload.session_id,
        )
    except LowRiskActionError as exc:
        raise _action_error(exc) from exc
    return _execution_recovery_response(row)


def _proposal_response(row: dict) -> LowRiskActionProposalResponse:
    return LowRiskActionProposalResponse(
        id=str(row["id"]),
        operation=str(row["operation"]),
        status=str(row["status"]),
        risk_level=str(row["risk_level"]),
        target=str(row["target"]),
        redacted_summary=str(row["redacted_summary"]),
        payload_hash=str(row["payload_hash"]),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


def _proposal_list_response(row: dict) -> LowRiskActionProposalListItemResponse:
    return LowRiskActionProposalListItemResponse(
        id=str(row["id"]),
        operation=str(row["operation"]),
        status=str(row["status"]),
        risk_level=str(row["risk_level"]),
        redacted_summary=str(row["redacted_summary"]),
        execution_id=str(row.get("execution_id") or ""),
        execution_status=str(row.get("execution_status") or ""),
        rollback_status=str(row.get("rollback_status") or "unavailable"),
        reconciliation_status=str(row.get("reconciliation_status") or "unknown"),
        reconciliation_required=bool(row.get("reconciliation_required")),
        retry_available=bool(row.get("retry_available")),
        undo_available=bool(row.get("undo_available")),
        recovery_action=str(row.get("recovery_action") or "none"),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


def _execution_recovery_response(row: dict) -> LowRiskActionRecoveryResponse:
    return LowRiskActionRecoveryResponse(
        id=str(row["id"]),
        proposal_id=str(row["proposal_id"]),
        operation=str(row["operation"]),
        status=str(row["status"]),
        rollback_status=str(row["rollback_status"]),
        reconciliation_status=str(row.get("reconciliation_status") or "unknown"),
        reconciliation_required=bool(row.get("reconciliation_required")),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


def _user_id(request: Request) -> str:
    return str(getattr(getattr(request, "state", None), "user_id", "ayex"))


def _action_error(exc: LowRiskActionError) -> HTTPException:
    reason = str(exc)
    status = 404 if reason in {"action_proposal_not_found", "action_execution_not_found"} else 409
    return HTTPException(status_code=status, detail=reason)
