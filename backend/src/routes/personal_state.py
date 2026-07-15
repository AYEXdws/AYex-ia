from __future__ import annotations

import re
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.src.personal_state.service import (
    PERSONAL_STATE_CHANGE_FIELDS,
    PersonalStateError,
    safe_personal_state_changes,
    safe_personal_state_text,
)
from backend.src.routes.deps import get_services
from backend.src.schemas import (
    PersonalStateCountsResponse,
    PersonalStateItemResponse,
    PersonalStateListResponse,
    PersonalStateProposalApplyRequest,
    PersonalStateProposalListResponse,
    PersonalStateProposalRejectRequest,
    PersonalStateProposalRequest,
    PersonalStateProposalResponse,
    PersonalStateProposalUndoRequest,
)
from backend.src.services.container import BackendServices

router = APIRouter()
STATUS_RE = re.compile(r"^[a-z][a-z0-9_-]{0,39}$")


@router.get("/personal/state", response_model=PersonalStateListResponse)
def list_personal_state(
    item_type: Literal["goal", "task", "routine"] | None = Query(default=None),
    status: str | None = Query(default=None, max_length=40),
    limit: int = Query(default=50, ge=1, le=100),
    services: BackendServices = Depends(get_services),
) -> PersonalStateListResponse:
    normalized_status = _validated_status(status)
    result = services.personal_state.list_items(
        item_type=str(item_type or ""),
        status=normalized_status,
        limit=limit,
    )
    items = [item for row in result.get("items", []) if (item := _item_response(row)) is not None]
    counts = dict(result.get("counts") or {})
    return PersonalStateListResponse(
        items=items,
        counts=PersonalStateCountsResponse(
            goal=max(0, int(counts.get("goal") or 0)),
            task=max(0, int(counts.get("task") or 0)),
            routine=max(0, int(counts.get("routine") or 0)),
            due_tasks=max(0, int(counts.get("due_tasks") or 0)),
            due_routines=max(0, int(counts.get("due_routines") or 0)),
        ),
    )


@router.get("/personal/state/{item_id}", response_model=PersonalStateItemResponse)
def get_personal_state_item(
    item_id: str,
    services: BackendServices = Depends(get_services),
) -> PersonalStateItemResponse:
    row = services.personal_state.get_item(item_id)
    item = _item_response(row) if row else None
    if item is None:
        raise HTTPException(status_code=404, detail="Personal state item not found")
    return item


@router.get("/personal/state-proposals", response_model=PersonalStateProposalListResponse)
def list_personal_state_proposals(
    status: Literal["pending_review", "applied", "rejected", "undone"] | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    services: BackendServices = Depends(get_services),
) -> PersonalStateProposalListResponse:
    rows = services.personal_state.list_proposals(status=str(status or ""), limit=limit)
    proposals = [
        proposal
        for row in rows
        if (proposal := _proposal_response(row)) is not None
    ]
    return PersonalStateProposalListResponse(proposals=proposals)


@router.post("/personal/state-proposals", response_model=PersonalStateProposalResponse)
def create_personal_state_proposal(
    payload: PersonalStateProposalRequest,
    services: BackendServices = Depends(get_services),
) -> PersonalStateProposalResponse:
    data = payload.model_dump(exclude={"changes"})
    data["target_id"] = str(data.get("target_id") or "")
    data["changes"] = payload.changes.model_dump(exclude_unset=True)
    try:
        row = services.personal_state.create_proposal(data)
    except PersonalStateError as exc:
        _raise_personal_state_error(exc)
    proposal = _proposal_response(row)
    if proposal is None:
        raise HTTPException(status_code=409, detail="Personal state proposal could not be represented safely")
    return proposal


@router.post(
    "/personal/state-proposals/{proposal_id}/apply",
    response_model=PersonalStateProposalResponse,
)
def apply_personal_state_proposal(
    proposal_id: str,
    payload: PersonalStateProposalApplyRequest,
    services: BackendServices = Depends(get_services),
) -> PersonalStateProposalResponse:
    try:
        row = services.personal_state.apply_proposal(
            proposal_id,
            expected_version=payload.expected_version,
            actor="user",
        )
    except PersonalStateError as exc:
        _raise_personal_state_error(exc)
    proposal = _proposal_response(row)
    if proposal is None:
        raise HTTPException(status_code=409, detail="Personal state proposal could not be represented safely")
    return proposal


@router.post(
    "/personal/state-proposals/{proposal_id}/reject",
    response_model=PersonalStateProposalResponse,
)
def reject_personal_state_proposal(
    proposal_id: str,
    payload: PersonalStateProposalRejectRequest,
    services: BackendServices = Depends(get_services),
) -> PersonalStateProposalResponse:
    try:
        row = services.personal_state.reject_proposal(proposal_id, actor="user")
    except PersonalStateError as exc:
        _raise_personal_state_error(exc)
    proposal = _proposal_response(row)
    if proposal is None:
        raise HTTPException(status_code=409, detail="Personal state proposal could not be represented safely")
    return proposal


@router.post(
    "/personal/state-proposals/{proposal_id}/undo",
    response_model=PersonalStateProposalResponse,
)
def undo_personal_state_proposal(
    proposal_id: str,
    payload: PersonalStateProposalUndoRequest,
    services: BackendServices = Depends(get_services),
) -> PersonalStateProposalResponse:
    try:
        row = services.personal_state.undo_proposal(
            proposal_id,
            expected_version=payload.expected_version,
            reason=payload.reason,
            actor="user",
        )
    except PersonalStateError as exc:
        _raise_personal_state_error(exc)
    proposal = _proposal_response(row)
    if proposal is None:
        raise HTTPException(status_code=409, detail="Personal state proposal could not be represented safely")
    return proposal


def _validated_status(value: str | None) -> str:
    normalized = str(value or "").strip().lower()
    if normalized and not STATUS_RE.fullmatch(normalized):
        raise HTTPException(status_code=422, detail="Personal state status is invalid")
    return normalized


def _item_response(row: object) -> PersonalStateItemResponse | None:
    if not isinstance(row, dict):
        return None
    item_type = str(row.get("item_type") or "")
    if item_type not in {"goal", "task", "routine"}:
        return None
    return PersonalStateItemResponse(
        id=safe_personal_state_text(row.get("id"), limit=160),
        item_type=item_type,
        title=safe_personal_state_text(row.get("title"), limit=240),
        status=safe_personal_state_text(row.get("status"), limit=40),
        priority=max(1, min(5, int(row.get("priority") or 3))),
        summary=safe_personal_state_text(row.get("summary"), limit=1000),
        project_id=safe_personal_state_text(row.get("project_id"), limit=160),
        goal_id=safe_personal_state_text(row.get("goal_id"), limit=160),
        horizon=safe_personal_state_text(row.get("horizon"), limit=240),
        success_criteria=safe_personal_state_text(row.get("success_criteria"), limit=1000),
        due_at=safe_personal_state_text(row.get("due_at"), limit=80),
        blocker=safe_personal_state_text(row.get("blocker"), limit=500),
        cadence=safe_personal_state_text(row.get("cadence"), limit=240),
        next_occurrence=safe_personal_state_text(row.get("next_occurrence"), limit=80),
        completion_count=max(0, int(row.get("completion_count") or 0)),
        version=max(1, int(row.get("version") or 1)),
        created_at=safe_personal_state_text(row.get("created_at"), limit=80),
        updated_at=safe_personal_state_text(row.get("updated_at"), limit=80),
    )


def _proposal_response(row: object) -> PersonalStateProposalResponse | None:
    if not isinstance(row, dict):
        return None
    status = str(row.get("status") or "")
    item_type = str(row.get("item_type") or "")
    operation = str(row.get("operation") or "")
    if status not in {"pending_review", "applied", "rejected", "undone"}:
        return None
    if item_type not in {"goal", "task", "routine"} or operation not in {"create", "update", "archive"}:
        return None
    changes = safe_personal_state_changes(row.get("changes"))
    changed_fields = sorted(field for field in changes if field in PERSONAL_STATE_CHANGE_FIELDS)
    expected = row.get("expected_version")
    applied = row.get("applied_version")
    risk_level = str(row.get("risk_level") or "high")
    if risk_level not in {"low", "medium", "high"}:
        risk_level = "high"
    source = str(row.get("source") or "")
    if source not in {"user", "chat"}:
        source = "user"
    target_id = safe_personal_state_text(row.get("target_id"), limit=160)
    return PersonalStateProposalResponse(
        id=safe_personal_state_text(row.get("id"), limit=160),
        status=status,
        item_type=item_type,
        operation=operation,
        target_id=target_id or None,
        expected_version=int(expected) if expected is not None else None,
        changed_fields=changed_fields,
        changes=changes,
        redacted_summary=safe_personal_state_text(row.get("redacted_summary"), limit=240),
        risk_level=risk_level,
        reason=safe_personal_state_text(row.get("reason"), limit=500),
        source=source,
        created_at=safe_personal_state_text(row.get("created_at"), limit=80),
        reviewed_at=safe_personal_state_text(row.get("reviewed_at"), limit=80),
        applied_version=int(applied) if applied is not None else None,
        undo_available=bool(row.get("undo_available")),
        undone_at=safe_personal_state_text(row.get("undone_at"), limit=80),
    )


def _raise_personal_state_error(error: PersonalStateError) -> None:
    if error.code in {"personal_state_item_not_found", "personal_state_proposal_not_found"}:
        raise HTTPException(status_code=404, detail="Personal state record not found") from error
    if error.code in {
        "personal_state_item_type_invalid",
        "personal_state_operation_invalid",
        "personal_state_source_invalid",
        "personal_state_reason_invalid",
        "personal_state_changes_invalid",
        "personal_state_create_binding_invalid",
        "personal_state_title_required",
        "personal_state_target_required",
        "personal_state_expected_version_required",
        "personal_state_expected_version_invalid",
        "personal_state_changes_required",
        "personal_state_archive_changes_forbidden",
        "personal_state_archive_operation_required",
        "personal_state_priority_invalid",
        "personal_state_completion_count_invalid",
        "personal_state_changes_too_long",
        "personal_state_status_invalid",
        "personal_state_datetime_invalid",
        "personal_state_sensitive",
        "personal_state_undo_reason_invalid",
        "personal_state_project_not_found",
        "personal_state_goal_not_found",
        "personal_state_goal_reference_invalid",
    }:
        raise HTTPException(status_code=422, detail="Personal state proposal is invalid or unsafe") from error
    details = {
        "personal_state_version_conflict": "Personal state version changed; reload before review",
        "personal_state_item_type_conflict": "Personal state target type does not match the proposal",
        "personal_state_proposal_not_pending": "Personal state proposal is no longer pending review",
        "personal_state_proposal_not_applied": "Only an applied personal state proposal can be undone",
        "personal_state_proposal_already_undone": "Personal state proposal has already been undone",
        "personal_state_undo_stale": "Personal state changed after this proposal was applied",
        "personal_state_undo_unavailable": "Personal state proposal has no safe undo snapshot",
        "personal_state_snapshot_invalid": "Personal state undo snapshot is invalid",
        "personal_state_snapshot_sensitive": "Personal state undo snapshot is unsafe",
        "personal_state_snapshot_integrity": "Personal state undo snapshot integrity check failed",
        "personal_state_snapshot_version_conflict": "Personal state undo snapshot is not version-bound",
        "personal_state_apply_conflict": "Personal state proposal could not be applied atomically",
        "personal_state_reject_conflict": "Personal state proposal could not be rejected atomically",
        "personal_state_undo_conflict": "Personal state proposal could not be undone atomically",
    }
    raise HTTPException(status_code=409, detail=details.get(error.code, "Personal state review conflict")) from error
