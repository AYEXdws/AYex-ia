from __future__ import annotations

from fastapi import APIRouter, Depends

from backend.src.routes.deps import get_services
from backend.src.schemas import (
    ActionExecuteRequest,
    ActionExecuteResponse,
    PermissionGrantListResponse,
    PermissionGrantResponse,
)
from backend.src.services.container import BackendServices

router = APIRouter()


@router.get("/actions/grants", response_model=PermissionGrantListResponse)
def list_permission_grants(services: BackendServices = Depends(get_services)) -> PermissionGrantListResponse:
    rows = services.action_policy.list_grants()
    return PermissionGrantListResponse(grants=[PermissionGrantResponse(**row) for row in rows])


@router.post("/actions/execute", response_model=ActionExecuteResponse, deprecated=True)
def execute_action(
    payload: ActionExecuteRequest,
    services: BackendServices = Depends(get_services),
) -> ActionExecuteResponse:
    if bool(getattr(getattr(services, "settings", None), "web_mvp_only", False)):
        return ActionExecuteResponse(
            status="blocked",
            scope="legacy.action",
            reason="action_execution_not_available",
            requires_approval=False,
            result={},
        )
    row = services.action_policy.execute(
        action_type=payload.action_type,
        target=payload.target,
        content=payload.content,
        approved=payload.approved,
    )
    row["result"] = dict(row.get("result") or {})
    return ActionExecuteResponse(**row)
