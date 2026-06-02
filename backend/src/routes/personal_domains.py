from __future__ import annotations

from fastapi import APIRouter, Depends

from backend.src.routes.deps import get_services
from backend.src.schemas import PersonalDomainCardResponse, PersonalDomainsResponse
from backend.src.services.container import BackendServices

router = APIRouter()


@router.get("/self/domains", response_model=PersonalDomainsResponse)
def personal_domains(services: BackendServices = Depends(get_services)) -> PersonalDomainsResponse:
    """Read-only map of personal operation domains."""

    projects_count = _count(lambda: services.projects.list(limit=100))
    overview = _safe_self_overview(services)
    decisions_count = int((overview.get("counts") or {}).get("decision_history") or 0)
    domains = [
        PersonalDomainCardResponse(
            id="projects",
            title="Projects",
            status="active" if projects_count else "needs_setup",
            summary="Project state mevcut ve cockpit tarafina bagli.",
            current_count=projects_count,
            next_step="Open loop, decision, risk ve next action alanlarini duzenli kullan.",
        ),
        PersonalDomainCardResponse(
            id="decisions",
            title="Decisions",
            status="active" if decisions_count else "needs_history",
            summary="Decision history var ama gunluk karar dongusune daha net baglanmali.",
            current_count=decisions_count,
            next_step="Kararlari aktif proje ve daily loop ile iliskilendir.",
        ),
        PersonalDomainCardResponse(
            id="tasks",
            title="Tasks",
            status="designed_not_implemented",
            summary="Task domain henuz ayri state olarak uygulanmadi.",
            current_count=0,
            next_step="Task modelini project next actions ile cakismayacak sekilde tasarla.",
        ),
        PersonalDomainCardResponse(
            id="routines",
            title="Routines",
            status="designed_not_implemented",
            summary="Routine domain henuz ayri state olarak uygulanmadi.",
            current_count=0,
            next_step="Once daily operator loop stabilize olsun; sonra routine state ekle.",
        ),
        PersonalDomainCardResponse(
            id="goals",
            title="Goals",
            status="designed_not_implemented",
            summary="Goal domain henuz ayri state olarak uygulanmadi.",
            current_count=0,
            next_step="Goal -> project -> task hiyerarsisini netlestir.",
        ),
    ]
    return PersonalDomainsResponse(
        ok=True,
        read_only=True,
        summary="AYEX personal domain haritasi read-only olarak hazirlandi; write-capable task/routine/goal state henuz yok.",
        domains=domains,
    )


def _count(fn) -> int:
    try:
        return len(list(fn() or []))
    except Exception:
        return 0


def _safe_self_overview(services: BackendServices) -> dict:
    try:
        return dict(services.self_model.overview())
    except Exception:
        return {"counts": {}}
