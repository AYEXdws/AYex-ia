from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.src.routes.deps import get_services
from backend.src.schemas import ProjectCreateRequest, ProjectListResponse, ProjectRecord, ProjectUpdateRequest
from backend.src.services.container import BackendServices

router = APIRouter()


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
