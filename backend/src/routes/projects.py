from __future__ import annotations

from datetime import datetime, timezone
import re

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.src.routes.deps import get_services
from backend.src.schemas import (
    ProjectCreateRequest,
    ProjectListResponse,
    ProjectRecord,
    ProjectStateProposalRequest,
    ProjectStateProposalResponse,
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
    return ProjectStateResponse(
        project_id=row["project_id"],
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
    if SENSITIVE_VALUE_RE.search("\n".join(values)):
        raise HTTPException(status_code=422, detail="Sensitive-looking values are not accepted in project state proposals")


def _safe_state_list(values: list[str], *, limit: int = 500) -> list[str]:
    return [_safe_state_text(value, limit=limit) for value in list(values or [])[:50]]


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
