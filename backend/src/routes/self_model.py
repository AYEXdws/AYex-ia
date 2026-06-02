from __future__ import annotations

from fastapi import APIRouter, Depends

from backend.src.routes.deps import get_services
from backend.src.schemas import SelfOverviewResponse
from backend.src.services.container import BackendServices

router = APIRouter()


@router.get("/self/overview", response_model=SelfOverviewResponse)
def self_overview(services: BackendServices = Depends(get_services)) -> SelfOverviewResponse:
    return SelfOverviewResponse(**services.self_model.overview())
