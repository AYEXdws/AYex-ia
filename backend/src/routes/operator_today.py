from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter

from backend.src.routes.actions_review import review_actions
from backend.src.routes.insights import insights_overview
from backend.src.routes.memory_review import memory_review
from backend.src.routes.operator import operator_status
from backend.src.routes.projects_cockpit import projects_cockpit
from backend.src.schemas import OperatorTodayResponse

router = APIRouter()


@router.get("/operator/today", response_model=OperatorTodayResponse)
def operator_today() -> OperatorTodayResponse:
    """Read-only daily operator loop from safe cockpit metadata."""

    insight = _safe_call(insights_overview)
    operator = _safe_call(operator_status)
    projects = _safe_call(projects_cockpit)
    memory = _safe_call(memory_review)
    actions = _safe_call(review_actions)

    active = getattr(projects, "active_project", None)
    active_name = getattr(active, "name", "") or "Aktif proje yok"
    memory_pending = int(getattr(memory, "total_pending", 0) or 0)
    approvals = int(getattr(actions, "approvals_count", 0) or 0)
    patches = int(getattr(actions, "patch_proposals_count", 0) or 0)
    changed = int(getattr(operator, "changed_entries", 0) or 0)

    focus_items = [
        str(getattr(insight, "today_focus", "") or getattr(insight, "next_best_step", "") or "Bugünkü odak hesaplanamadı."),
        f"Aktif proje: {active_name}",
    ]
    blockers = [
        item
        for item in (
            f"Çalışma ağacındaki {changed} değişiklik depo düzeni dikkati istiyor." if changed > 0 else "",
            f"{memory_pending} hafıza adayı inceleme bekliyor." if memory_pending else "",
            f"{approvals} açık onay bekliyor." if approvals else "",
            f"{patches} yama teklifi inceleme bekliyor." if patches else "",
        )
        if item
    ]
    recommended_sequence = _sequence(
        changed_entries=changed,
        memory_pending=memory_pending,
        approvals=approvals,
        patches=patches,
        next_step=str(getattr(insight, "next_best_step", "") or ""),
    )
    return OperatorTodayResponse(
        ok=True,
        read_only=True,
        date_label=datetime.now(tz=timezone.utc).strftime("%Y-%m-%d"),
        title=str(getattr(insight, "decision_label", "") or "Günlük operatör döngüsü"),
        summary=str(
            getattr(insight, "decision_reason", "")
            or "AYEX bugünkü operatör özetini salt okunur kaynaklardan üretti."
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


def _sequence(*, changed_entries: int, memory_pending: int, approvals: int, patches: int, next_step: str) -> list[str]:
    steps: list[str] = []
    if changed_entries > 0:
        steps.append("Önce depo durumunu temiz ve mantıksal commit gruplarıyla sabitle.")
    if approvals:
        steps.append(
            "Bekleyen onayın niyetini, riskini ve etki alanını incele; yalnızca izin verilen düşük riskli belge "
            "aksiyonunu açık onayla çalıştır."
        )
    if patches:
        steps.append(
            "Yama tekliflerinin redakte özetlerini incele; yama uygulama ve geri yüklemeyi ürün arayüzünde kapalı tut."
        )
    if memory_pending:
        steps.append(
            "Hafıza adaylarını tür, güven puanı ve redakte özet üzerinden incele; uygun adayı açıkça onayla, "
            "ayrı uygulama adımıyla kaydet ve gerektiğinde geri al."
        )
    if next_step:
        steps.append(next_step)
    if not steps:
        steps.append("Aktif proje için tek bir sıradaki aksiyon seç ve tamamla.")
    return steps
