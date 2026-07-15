from __future__ import annotations

from fastapi import APIRouter, Depends

from backend.src.operator.daily_focus import istanbul_local_date
from backend.src.operator.snapshot import build_system_snapshot
from backend.src.routes.actions_review import review_actions
from backend.src.routes.deps import get_services
from backend.src.routes.insights import insights_overview
from backend.src.routes.memory_review import memory_review
from backend.src.routes.operator import operator_status
from backend.src.routes.projects_cockpit import projects_cockpit
from backend.src.schemas import OperatorTodayResponse
from backend.src.services.container import BackendServices


router = APIRouter()


@router.get("/operator/today", response_model=OperatorTodayResponse)
def operator_today(
    services: BackendServices | None = Depends(get_services),
) -> OperatorTodayResponse:
    """Read-only daily loop using the same deterministic focus policy as the snapshot."""

    runtime_services = services if getattr(services, "settings", None) is not None else None
    insight = _safe_call(insights_overview)
    operator = _safe_call(operator_status)
    projects = _safe_call(projects_cockpit)
    memory = _safe_call(lambda: memory_review(runtime_services))
    actions = _safe_call(review_actions)
    personal = (
        _safe_call(lambda: runtime_services.personal_state.daily_snapshot(limit=100))
        if runtime_services is not None and getattr(runtime_services, "personal_state", None) is not None
        else {"items": [], "counts": {}, "pending_proposals": 0}
    )
    pinned_focus = None
    if runtime_services is not None and getattr(runtime_services, "state", None) is not None:
        pinned_focus = _safe_call(
            lambda: runtime_services.state.get_operator_daily_focus(
                local_date=istanbul_local_date()
            )
        )

    snapshot = build_system_snapshot(
        operator=operator,
        today={},
        projects=projects,
        personal=personal,
        pinned_focus=pinned_focus,
        memory=memory,
        actions=actions,
        performance={},
    )
    focus = dict(snapshot.get("focus") or {})
    pending = dict(snapshot.get("pending") or {})
    active_name = str(focus.get("active_project_name") or "")
    today_focus = str(focus.get("today_focus") or "").strip()
    personal_next_step = str(focus.get("personal_next_step") or "").strip()
    next_step = str(focus.get("next_step") or "").strip()

    focus_items = [item for item in (today_focus, personal_next_step) if item]
    if active_name:
        focus_items.append(f"Aktif proje: {active_name}")
    if not focus_items:
        focus_items.append("Bugün için açık bir kişisel veya proje odağı belirle.")

    blockers = _blockers(
        top_risk=str(focus.get("top_risk") or ""),
        memory_pending=int(pending.get("memory") or 0),
        approvals=int(pending.get("approvals") or 0),
        patches=int(pending.get("patch_proposals") or 0),
        personal_proposals=int(pending.get("personal_proposals") or 0),
    )
    recommended_sequence = _sequence(
        focus=today_focus,
        personal_next_step=personal_next_step,
        next_step=next_step,
        memory_pending=int(pending.get("memory") or 0),
        approvals=int(pending.get("approvals") or 0),
        patches=int(pending.get("patch_proposals") or 0),
        personal_proposals=int(pending.get("personal_proposals") or 0),
    )
    return OperatorTodayResponse(
        ok=True,
        read_only=True,
        date_label=istanbul_local_date(),
        title=str(getattr(insight, "decision_label", "") or "Günlük operatör döngüsü"),
        summary=str(
            getattr(insight, "decision_reason", "")
            or "AYEX bugünkü operatör özetini güvenli ve salt okunur kaynaklardan üretti."
        ),
        focus_items=focus_items[:4],
        blockers=blockers[:5],
        recommended_sequence=recommended_sequence[:5],
    )


def _safe_call(fn):
    try:
        return fn()
    except Exception:
        return None


def _blockers(
    *,
    top_risk: str,
    memory_pending: int,
    approvals: int,
    patches: int,
    personal_proposals: int,
) -> list[str]:
    return [
        item
        for item in (
            top_risk,
            f"{personal_proposals} kişisel durum teklifi inceleme bekliyor." if personal_proposals else "",
            f"{memory_pending} hafıza kaydı inceleme bekliyor." if memory_pending else "",
            f"{approvals} açık onay bekliyor." if approvals else "",
            f"{patches} yama teklifi inceleme bekliyor." if patches else "",
        )
        if item
    ]


def _sequence(
    *,
    focus: str,
    personal_next_step: str,
    next_step: str,
    memory_pending: int,
    approvals: int,
    patches: int,
    personal_proposals: int,
) -> list[str]:
    steps: list[str] = []
    for item in (focus, personal_next_step, next_step):
        if item and item not in steps:
            steps.append(item)
    if personal_proposals:
        steps.append("Bekleyen kişisel durum tekliflerini redakte özet ve sürüm bağı üzerinden incele.")
    if memory_pending:
        steps.append("Bekleyen hafıza kayıtlarını redakte özet üzerinden incele.")
    if approvals or patches:
        steps.append("Bekleyen aksiyonların niyetini, riskini ve etki alanını incele.")
    if not steps:
        steps.append("Bugün için tek bir açık odak belirle.")
    return steps


__all__ = ["operator_today", "router"]
