from __future__ import annotations

from datetime import datetime, timezone
import re

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.src.routes.deps import get_services
from backend.src.projects.service import ProjectStateProposalError
from backend.src.schemas import (
    ProjectCreateRequest,
    ProjectListResponse,
    ProjectRecord,
    ProjectStateProposalApplyRequest,
    ProjectStateProposalChanges,
    ProjectStateProposalDecisionResponse,
    ProjectStateProposalListItemResponse,
    ProjectStateProposalListResponse,
    ProjectStateProposalRequest,
    ProjectStateProposalRejectRequest,
    ProjectStateProposalResponse,
    ProjectStateProposalUndoRequest,
    ProjectStateResponse,
    ProjectUpdateRequest,
)
from backend.src.services.container import BackendServices

router = APIRouter()
PROJECT_STATE_FIELDS = (
    "purpose",
    "current_phase",
    "current_focus",
    "open_loops",
    "decisions",
    "risks",
    "next_actions",
    "source_refs",
)
SENSITIVE_VALUE_RE = re.compile(
    r"(?i)(authorization\s*:\s*bearer|api[_-]?key\s*[:=]|token\s*[:=]|password\s*[:=]|secret\s*[:=]|credential\s*[:=]|-----begin [a-z ]*private key-----)"
)
ABSOLUTE_PATH_RE = re.compile(r"(?<!\w)(?:/Users/|/home/|/var/|/private/|~/)[^\s]+")
PRIVATE_DATA_RE = re.compile(r"(?i)(?:\.env|\.ayex)(?:[/\\][^\s]*)?")


@router.get("/projects", response_model=ProjectListResponse)
def list_projects(
    include_archived: bool = Query(default=False),
    limit: int = Query(default=24, ge=1, le=200),
    services: BackendServices = Depends(get_services),
) -> ProjectListResponse:
    rows = services.projects.list(limit=limit, include_archived=include_archived)
    return ProjectListResponse(projects=[ProjectRecord(**row) for row in rows])


@router.post("/projects", response_model=ProjectRecord)
def create_project(payload: ProjectCreateRequest, services: BackendServices = Depends(get_services)) -> ProjectRecord:
    row = services.projects.create(payload.model_dump())
    return ProjectRecord(**row)


@router.get("/projects/{project_id}", response_model=ProjectRecord)
def get_project(project_id: str, services: BackendServices = Depends(get_services)) -> ProjectRecord:
    row = services.projects.get(project_id)
    if not row:
        raise HTTPException(status_code=404, detail="Project not found")
    return ProjectRecord(**row)


@router.patch("/projects/{project_id}", response_model=ProjectRecord)
def update_project(
    project_id: str,
    payload: ProjectUpdateRequest,
    services: BackendServices = Depends(get_services),
) -> ProjectRecord:
    row = services.projects.update(project_id, payload.model_dump(exclude_none=True))
    if not row:
        raise HTTPException(status_code=404, detail="Project not found")
    return ProjectRecord(**row)


@router.get("/projects/{project_id}/state", response_model=ProjectStateResponse)
def get_project_state(project_id: str, services: BackendServices = Depends(get_services)) -> ProjectStateResponse:
    row = services.projects.get_state(project_id)
    if not row:
        raise HTTPException(status_code=404, detail="Project state not found")
    return _project_state_response(row)


@router.post("/projects/{project_id}/state-proposals", response_model=ProjectStateProposalResponse)
def create_project_state_proposal(
    project_id: str,
    payload: ProjectStateProposalRequest,
    services: BackendServices = Depends(get_services),
) -> ProjectStateProposalResponse:
    data = payload.model_dump(exclude_none=True)
    reason = str(data.pop("reason", "") or "").strip()
    source = str(data.pop("source", "user") or "user").strip() or "user"
    proposal = {field: data[field] for field in PROJECT_STATE_FIELDS if field in data}
    if not proposal:
        raise HTTPException(status_code=422, detail="At least one project state field is required")
    _validate_state_proposal({**proposal, "reason": reason, "source": source})
    row = services.projects.create_state_proposal(
        project_id,
        proposal=proposal,
        reason=reason,
        source=source,
    )
    if not row:
        raise HTTPException(status_code=404, detail="Project not found")
    changed_fields = sorted(proposal)
    return ProjectStateProposalResponse(
        id=row["id"],
        project_id=row["project_id"],
        status=row["status"],
        changed_fields=changed_fields,
        summary=f"{len(changed_fields)} project state field proposed; canonical state unchanged.",
        created_at=row["created_at"],
    )


@router.get(
    "/projects/{project_id}/state-proposals",
    response_model=ProjectStateProposalListResponse,
    response_model_exclude_none=True,
)
def list_project_state_proposals(
    project_id: str,
    limit: int = Query(default=50, ge=1, le=100),
    services: BackendServices = Depends(get_services),
) -> ProjectStateProposalListResponse:
    normalized_limit = limit if isinstance(limit, int) else 50
    result = services.projects.list_state_proposals(project_id, limit=normalized_limit)
    if not result:
        raise HTTPException(status_code=404, detail="Project state not found")
    items = [
        item
        for row in list(result.get("proposals") or [])
        if (item := _safe_proposal_item(row)) is not None
    ]
    return ProjectStateProposalListResponse(
        project_id=_safe_state_text(result["project_id"], limit=160),
        canonical_version=max(1, int(result.get("canonical_version") or 1)),
        proposals=items,
    )


@router.post(
    "/projects/{project_id}/state-proposals/{proposal_id}/apply",
    response_model=ProjectStateProposalDecisionResponse,
    response_model_exclude_none=True,
)
def apply_project_state_proposal(
    project_id: str,
    proposal_id: str,
    payload: ProjectStateProposalApplyRequest,
    services: BackendServices = Depends(get_services),
) -> ProjectStateProposalDecisionResponse:
    try:
        row = services.projects.apply_state_proposal(
            project_id,
            proposal_id,
            expected_version=payload.expected_version,
            actor="user",
        )
    except ProjectStateProposalError as exc:
        _raise_proposal_error(exc)
    return ProjectStateProposalDecisionResponse(
        id=_safe_state_text(row["id"], limit=160),
        project_id=_safe_state_text(row["project_id"], limit=160),
        status="applied",
        changed_fields=_safe_changed_fields(row.get("changed_fields")),
        previous_version=max(1, int(row["previous_version"])),
        version=max(1, int(row["version"])),
        reviewed_at=str(row["reviewed_at"]),
        canonical_state=_project_state_response(row["state"]),
    )


@router.post(
    "/projects/{project_id}/state-proposals/{proposal_id}/undo",
    response_model=ProjectStateProposalDecisionResponse,
    response_model_exclude_none=True,
)
def undo_project_state_proposal(
    project_id: str,
    proposal_id: str,
    payload: ProjectStateProposalUndoRequest,
    services: BackendServices = Depends(get_services),
) -> ProjectStateProposalDecisionResponse:
    reason = " ".join(payload.reason.split())
    if len(reason) < 3:
        raise HTTPException(status_code=422, detail="Undo reason must contain at least 3 characters")
    _validate_undo_reason(reason)
    try:
        row = services.projects.undo_state_proposal(
            project_id,
            proposal_id,
            expected_version=payload.expected_version,
            reason=reason,
            actor="user",
        )
    except ProjectStateProposalError as exc:
        _raise_proposal_error(exc)
    return ProjectStateProposalDecisionResponse(
        id=_safe_state_text(row["id"], limit=160),
        project_id=_safe_state_text(row["project_id"], limit=160),
        status="undone",
        changed_fields=_safe_changed_fields(row.get("changed_fields")),
        previous_version=max(1, int(row["previous_version"])),
        version=max(1, int(row["version"])),
        reviewed_at=str(row["reviewed_at"]),
        undone_at=str(row["undone_at"]),
        canonical_state=_project_state_response(row["state"]),
    )


@router.post(
    "/projects/{project_id}/state-proposals/{proposal_id}/reject",
    response_model=ProjectStateProposalDecisionResponse,
    response_model_exclude_none=True,
)
def reject_project_state_proposal(
    project_id: str,
    proposal_id: str,
    payload: ProjectStateProposalRejectRequest,
    services: BackendServices = Depends(get_services),
) -> ProjectStateProposalDecisionResponse:
    try:
        row = services.projects.reject_state_proposal(project_id, proposal_id, actor="user")
    except ProjectStateProposalError as exc:
        _raise_proposal_error(exc)
    return ProjectStateProposalDecisionResponse(
        id=_safe_state_text(row["id"], limit=160),
        project_id=_safe_state_text(row["project_id"], limit=160),
        status="rejected",
        changed_fields=_safe_changed_fields(row.get("changed_fields")),
        version=max(1, int(row["version"])),
        reviewed_at=str(row["reviewed_at"]),
    )


def _project_state_response(row: dict[str, object]) -> ProjectStateResponse:
    return ProjectStateResponse(
        project_id=_safe_state_text(row["project_id"], limit=160),
        project_name=_safe_state_text(row["project_name"], limit=120),
        status=_safe_state_text(row["status"], limit=40),
        purpose=_safe_state_text(row["purpose"], limit=1000),
        current_phase=_safe_state_text(row["current_phase"], limit=240),
        current_focus=_safe_state_text(row["current_focus"], limit=500),
        open_loops=_safe_state_list(row["open_loops"]),
        decisions=_safe_state_list(row["decisions"]),
        risks=_safe_state_list(row["risks"]),
        next_actions=_safe_state_list(row["next_actions"]),
        source_refs=_safe_state_list(row["source_refs"], limit=240),
        last_reviewed_at=str(row["last_reviewed_at"] or ""),
        freshness=_freshness(row["last_reviewed_at"] or row["updated_at"]),
        version=int(row["version"] or 1),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


def _safe_proposal_item(row: dict[str, object]) -> ProjectStateProposalListItemResponse | None:
    status = str(row.get("status") or "")
    if status not in {"pending_review", "applied", "rejected", "undone"}:
        return None
    proposal = dict(row.get("proposal") or {})
    changed_fields = _safe_changed_fields(proposal)
    changes: dict[str, object] = {}
    for field in changed_fields:
        value = proposal[field]
        if field in {"open_loops", "decisions", "risks", "next_actions", "source_refs"}:
            changes[field] = _safe_state_list(value, limit=240 if field == "source_refs" else 500)
        else:
            limits = {"purpose": 1000, "current_phase": 240, "current_focus": 500}
            changes[field] = _safe_state_text(value, limit=limits[field])
    return ProjectStateProposalListItemResponse(
        id=_safe_state_text(row.get("id"), limit=160),
        project_id=_safe_state_text(row.get("project_id"), limit=160),
        status=status,
        changed_fields=changed_fields,
        changes=ProjectStateProposalChanges(**changes),
        reason=_safe_state_text(row.get("reason"), limit=500),
        source=_safe_state_text(row.get("source"), limit=80),
        created_at=_safe_state_text(row.get("created_at"), limit=80),
        reviewed_at=_safe_state_text(row.get("reviewed_at"), limit=80),
        applied_version=(
            max(1, int(row.get("applied_version") or 1))
            if int(row.get("applied_version") or 0) > 0
            else None
        ),
        undo_available=bool(row.get("undo_available")),
        undone_at=_safe_state_text(row.get("undone_at"), limit=80),
    )


def _safe_changed_fields(value: object) -> list[str]:
    if isinstance(value, dict):
        candidates = value.keys()
    elif isinstance(value, list):
        candidates = value
    else:
        candidates = []
    return sorted({str(field) for field in candidates if str(field) in PROJECT_STATE_FIELDS})


def _raise_proposal_error(error: ProjectStateProposalError) -> None:
    if error.code in {"project_state_proposal_not_found", "project_state_not_found"}:
        raise HTTPException(status_code=404, detail="Project state proposal not found") from error
    if error.code in {
        "project_state_proposal_undo_reason_invalid",
        "project_state_proposal_undo_reason_sensitive",
    }:
        raise HTTPException(status_code=422, detail="Undo reason is invalid or sensitive-looking") from error
    details = {
        "project_state_version_conflict": "Canonical project state version changed; reload before applying",
        "project_state_proposal_not_pending": "Project state proposal is no longer pending review",
        "project_state_proposal_empty": "Project state proposal has no applicable fields",
        "project_state_proposal_sensitive": "Project state proposal contains sensitive-looking values",
        "project_state_proposal_snapshot_sensitive": "Project state undo snapshot contains sensitive-looking values",
        "project_state_proposal_snapshot_invalid": "Project state undo snapshot is invalid",
        "project_state_proposal_snapshot_integrity": "Project state undo snapshot integrity check failed",
        "project_state_proposal_snapshot_version_conflict": "Project state undo snapshot is not bound to the applied version",
        "project_state_proposal_undo_unavailable": "This applied legacy proposal has no safe undo snapshot",
        "project_state_proposal_undo_stale": "Canonical project state changed after this proposal was applied",
        "project_state_proposal_already_undone": "Project state proposal has already been undone",
        "project_state_proposal_not_applied": "Only an applied project state proposal can be undone",
        "project_state_proposal_undo_conflict": "Project state proposal undo could not be committed atomically",
    }
    raise HTTPException(
        status_code=409,
        detail=details.get(error.code, "Project state proposal review conflict"),
    ) from error


def _validate_undo_reason(reason: str) -> None:
    if SENSITIVE_VALUE_RE.search(reason):
        raise HTTPException(status_code=422, detail="Sensitive-looking values are not accepted in undo reasons")
    if ABSOLUTE_PATH_RE.search(reason) or PRIVATE_DATA_RE.search(reason):
        raise HTTPException(status_code=422, detail="Private local references are not accepted in undo reasons")


def _validate_state_proposal(payload: dict[str, object]) -> None:
    values: list[str] = []
    for value in payload.values():
        if isinstance(value, list):
            if len(value) > 50:
                raise HTTPException(status_code=422, detail="Project state lists are limited to 50 items")
            values.extend(str(item or "") for item in value)
        else:
            values.append(str(value or ""))
    if any(len(value) > 1000 for value in values):
        raise HTTPException(status_code=422, detail="Project state item is too long")
    combined = "\n".join(values)
    if SENSITIVE_VALUE_RE.search(combined):
        raise HTTPException(status_code=422, detail="Sensitive-looking values are not accepted in project state proposals")
    if ABSOLUTE_PATH_RE.search(combined) or PRIVATE_DATA_RE.search(combined):
        raise HTTPException(status_code=422, detail="Private local references are not accepted in project state proposals")


def _safe_state_list(values: object, *, limit: int = 500) -> list[str]:
    if not isinstance(values, list):
        return []
    return [_safe_state_text(value, limit=limit) for value in values[:50]]


def _safe_state_text(value: object, *, limit: int) -> str:
    text = " ".join(str(value or "").split())
    if SENSITIVE_VALUE_RE.search(text):
        return "[sensitive-looking value detected]"
    text = ABSOLUTE_PATH_RE.sub("[private_path]", text)
    text = PRIVATE_DATA_RE.sub("[private_data]", text)
    return text[:limit]


def _freshness(value: object) -> str:
    raw = str(value or "").strip()
    if not raw:
        return "unknown"
    try:
        timestamp = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        age_days = (datetime.now(tz=timezone.utc) - timestamp).total_seconds() / 86400
    except ValueError:
        return "unknown"
    if age_days <= 7:
        return "fresh"
    if age_days <= 30:
        return "aging"
    return "stale"
