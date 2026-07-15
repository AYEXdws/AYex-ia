from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from backend.src.operator.daily_focus import (
    ISTANBUL_TIMEZONE,
    OPERATOR_FOCUS_ITEM_ID_LIMIT,
    OPERATOR_FOCUS_LIMIT,
    OPERATOR_FOCUS_WHY_LIMIT,
    OperatorFocusError,
    istanbul_local_date,
    safe_operator_focus_text,
)
from backend.src.routes.deps import get_services
from backend.src.schemas import OperatorFocusPinRequest, OperatorFocusResponse
from backend.src.services.container import BackendServices


router = APIRouter()


@router.post("/operator/focus", response_model=OperatorFocusResponse)
def pin_operator_focus(
    payload: OperatorFocusPinRequest,
    services: BackendServices = Depends(get_services),
) -> OperatorFocusResponse:
    try:
        row = services.state.pin_operator_daily_focus(
            local_date=istanbul_local_date(),
            focus=payload.focus,
            why_it_matters=payload.why_it_matters,
            personal_item_id=payload.personal_item_id,
            personal_item_type=str(payload.personal_item_type or ""),
            actor="user",
        )
    except OperatorFocusError as exc:
        _raise_operator_focus_error(exc)
    return _focus_response(row, pinned=True)


@router.delete("/operator/focus", response_model=OperatorFocusResponse)
def clear_operator_focus(
    services: BackendServices = Depends(get_services),
) -> OperatorFocusResponse:
    try:
        row = services.state.clear_operator_daily_focus(
            local_date=istanbul_local_date(),
            actor="user",
        )
    except OperatorFocusError as exc:
        _raise_operator_focus_error(exc)
    return _focus_response(row, pinned=False)


def _focus_response(row: object, *, pinned: bool) -> OperatorFocusResponse:
    data = row if isinstance(row, dict) else {}
    item_type = str(data.get("personal_item_type") or "")
    if item_type not in {"goal", "task", "routine"}:
        item_type = ""
    return OperatorFocusResponse(
        pinned=pinned,
        local_date=safe_operator_focus_text(data.get("local_date"), limit=10),
        timezone=ISTANBUL_TIMEZONE,
        source="user_pinned" if pinned else "none",
        focus=safe_operator_focus_text(data.get("focus"), limit=OPERATOR_FOCUS_LIMIT) if pinned else "",
        why_it_matters=(
            safe_operator_focus_text(data.get("why_it_matters"), limit=OPERATOR_FOCUS_WHY_LIMIT)
            if pinned
            else ""
        ),
        personal_item_id=(
            safe_operator_focus_text(data.get("personal_item_id"), limit=OPERATOR_FOCUS_ITEM_ID_LIMIT)
            if pinned
            else ""
        ),
        personal_item_type=(item_type or None) if pinned else None,
        version=max(0, int(data.get("version") or 0)),
        created_at=safe_operator_focus_text(data.get("created_at"), limit=80),
        updated_at=safe_operator_focus_text(data.get("updated_at"), limit=80),
    )


def _raise_operator_focus_error(error: OperatorFocusError) -> None:
    if error.code == "operator_focus_item_not_found":
        raise HTTPException(status_code=404, detail="Personal state item not found") from error
    if error.code == "operator_focus_item_type_conflict":
        raise HTTPException(status_code=409, detail="Personal state item type does not match") from error
    raise HTTPException(status_code=422, detail="Operator focus is invalid or unsafe") from error


__all__ = ["clear_operator_focus", "pin_operator_focus", "router"]
