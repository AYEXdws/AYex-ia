from __future__ import annotations

from fastapi import APIRouter

from backend.src.routes.actions_review import review_actions
from backend.src.routes.memory_review import memory_review
from backend.src.routes.operator import operator_status
from backend.src.routes.projects_cockpit import projects_cockpit
from backend.src.schemas import (
    ActionsReviewResponse,
    InsightCardResponse,
    InsightsOverviewResponse,
    MemoryReviewResponse,
    OperatorStatusResponse,
    ProjectCockpitResponse,
)

router = APIRouter()


@router.get("/insights/overview", response_model=InsightsOverviewResponse)
def insights_overview() -> InsightsOverviewResponse:
    """Read-only synthesis of existing safe operator metadata."""

    operator = _safe_operator_status()
    memory = _safe_memory_review()
    actions = _safe_actions_review()
    projects = _safe_projects_cockpit()

    active_project = projects.active_project
    active_name = active_project.name if active_project else ""
    primary_focus = _primary_focus(active_name)
    cards = _insight_cards(
        changed_entries=operator.changed_entries,
        memory_pending=memory.total_pending,
        patch_proposals=actions.patch_proposals_count,
        approvals=actions.approvals_count,
        active_project=active_name,
        project_risk=projects.risk_level,
        project_summary=projects.project_summary,
    )
    top_risk = _top_risk(operator.changed_entries, actions.patch_proposals_count, memory.total_pending, projects.risk_level)
    next_best_step = _next_best_step(active_name, operator.changed_entries, actions.patch_proposals_count, memory.total_pending)
    decision = _decision_surface(
        active_project=active_name,
        changed_entries=operator.changed_entries,
        memory_pending=memory.total_pending,
        approvals=actions.approvals_count,
        patch_proposals=actions.patch_proposals_count,
        project_risk=projects.risk_level,
    )

    return InsightsOverviewResponse(
        ok=True,
        read_only=True,
        system_state=_system_state(operator.health_label, operator.system_health_verdict),
        primary_focus=primary_focus,
        top_risk=top_risk,
        next_best_step=next_best_step,
        pending_attention=_pending_attention(memory.total_pending, actions.approvals_count, actions.patch_proposals_count),
        decision_label=decision["decision_label"],
        decision_reason=decision["decision_reason"],
        today_focus=decision["today_focus"],
        avoid_now=decision["avoid_now"],
        insight_cards=cards[:5],
    )


def _safe_operator_status() -> OperatorStatusResponse:
    try:
        return operator_status()
    except Exception:
        return OperatorStatusResponse(
            ok=False,
            read_only=True,
            system_health_verdict="unknown",
            health_label="Bilinmiyor",
            health_reason="Operatör durumu kaynağı okunamadı.",
            recommended_next_step="Salt okunur kaynakları tek tek doğrula.",
            risk_level="warning",
            pending_summary="Bekleyen operatör kayıtlarının özeti okunamadı.",
        )


def _safe_memory_review() -> MemoryReviewResponse:
    try:
        return memory_review()
    except Exception:
        return MemoryReviewResponse(ok=False, read_only=True, total_pending=0, items=[])


def _safe_actions_review() -> ActionsReviewResponse:
    try:
        return review_actions()
    except Exception:
        return ActionsReviewResponse(ok=False, read_only=True)


def _safe_projects_cockpit() -> ProjectCockpitResponse:
    try:
        return projects_cockpit()
    except Exception:
        return ProjectCockpitResponse(
            ok=False,
            read_only=True,
            project_summary="Proje kokpiti kaynağı okunamadı.",
            recommended_next_step="Proje kaynaklarını salt okunur olarak doğrula.",
            risk_level="warning",
        )


def _system_state(health_label: str, verdict: str) -> str:
    label = str(health_label or "").strip()
    state = str(verdict or "unknown").strip()
    if label and state:
        return f"{label} ({state})"
    return label or state or "unknown"


def _primary_focus(active_project: str) -> str:
    if active_project:
        return f"Aktif odak: {active_project}"
    return "Aktif proje yok; önce ana proje odağı netleşmeli."


def _top_risk(changed_entries: int, patch_proposals: int, memory_pending: int, project_risk: str) -> str:
    if changed_entries > 100:
        return f"Çalışma ağacı çok kirli: {changed_entries} değişiklik operatör kararlarını belirsizleştirebilir."
    if patch_proposals:
        return (
            f"{patch_proposals} yama teklifi bekliyor; özetler incelenmeli, "
            "yama uygulama ve geri yükleme ürün arayüzünde kapalı kalmalı."
        )
    if memory_pending:
        return f"{memory_pending} hafıza adayı bekliyor; kalıcı hafızaya uygulanmadan önce açıkça incelenmeli."
    if project_risk in {"warning", "critical"}:
        return "Proje kokpiti, proje alanlarında eksik veya zayıf sinyal bildiriyor."
    return "Düşük risk: sistemi kararlı tut ve aktif projede ilerle."


def _next_best_step(active_project: str, changed_entries: int, patch_proposals: int, memory_pending: int) -> str:
    if changed_entries > 100:
        return "Önce depo düzeni planını uygula; ardından kokpitteki bekleyen kayıtları risk sırasıyla incele."
    if patch_proposals:
        return (
            "Yama tekliflerinin redakte özetlerini incele; ürün arayüzünde yama uygulama ve geri yüklemeyi kapalı tut."
        )
    if memory_pending:
        return (
            "Hafıza İncelemesi'ndeki adayı redakte özet üzerinden değerlendir; uygunsa açıkça onayla, "
            "ayrı uygulama adımıyla kaydet ve gerektiğinde geri al."
        )
    if active_project and active_project.lower() == "ayex-ia":
        return "AYEX-IA için operatör ürünleşmesini sürdür; sıradaki adım kokpit karar yüzeyini sadeleştirmek."
    if active_project:
        return "Aktif proje için sıradaki aksiyon, risk ve karar sayaçlarını güncel tut."
    return "Önce bir ana proje odağı belirle; ardından operatör kokpiti kararlarını o projeye bağla."


def _pending_attention(memory_pending: int, approvals: int, patch_proposals: int) -> str:
    parts = [
        f"{memory_pending} hafıza adayı" if memory_pending else "",
        f"{approvals} onay" if approvals else "",
        f"{patch_proposals} yama teklifi" if patch_proposals else "",
    ]
    visible = [part for part in parts if part]
    if not visible:
        return "Bekleyen operatör kaydı görünmüyor."
    return "Bekleyenler: " + ", ".join(visible) + "."


def _decision_surface(
    *,
    active_project: str,
    changed_entries: int,
    memory_pending: int,
    approvals: int,
    patch_proposals: int,
    project_risk: str,
) -> dict[str, str]:
    if changed_entries > 100:
        return {
            "decision_label": "Önce sistemi kararlı hale getir",
            "decision_reason": "Çalışma ağacı çok kirliyken yeni yetenek eklemek inceleme ve yayınlama riskini büyütür.",
            "today_focus": "Değişiklikleri mantıksal commit gruplarına ayır ve kokpit karar yüzeyini temiz tut.",
            "avoid_now": "Mevcut onay zincirini atlayan yeni hafıza veya aksiyon davranışı ekleme.",
        }
    if patch_proposals or approvals:
        return {
            "decision_label": "Aksiyon güvenliğini incele",
            "decision_reason": "Bekleyen onay veya yama teklifi varken önce niyet, risk ve etki alanı netleştirilmeli.",
            "today_focus": (
                "Bekleyen onayları ve yama tekliflerinin redakte özetlerini incele; yalnızca izin verilen "
                "düşük riskli belge aksiyonlarını açık onayla çalıştır."
            ),
            "avoid_now": "Yama uygulama veya geri yüklemeyi ürün yüzeyine açma; açık onayı atlama.",
        }
    if memory_pending:
        return {
            "decision_label": "Hafıza incelemesine odaklan",
            "decision_reason": "Kalıcı hafıza bir güven sınırıdır; bekleyen adaylar gerçek kabul edilmeden incelenmeli.",
            "today_focus": (
                "Hafıza adaylarını tür, güven puanı ve redakte özet üzerinden değerlendir; uygun adayı açıkça "
                "onayla, ayrı uygulama adımıyla kaydet ve gerektiğinde geri al."
            ),
            "avoid_now": "Ham kanıt göstermek, otomatik onay vermek veya incelemeden kalıcı hafıza yazmak.",
        }
    if project_risk in {"warning", "critical"}:
        return {
            "decision_label": "Proje durumunu netleştir",
            "decision_reason": "Proje alanları zayıfsa AYEX-IA sıradaki adımı doğru bağlama oturtamaz.",
            "today_focus": "Aktif proje için açık döngü, risk, karar ve sıradaki aksiyon alanlarını tamamla.",
            "avoid_now": "Kamusal veya fiziksel genişlemeye geçme.",
        }
    if active_project:
        return {
            "decision_label": "Üretime devam et",
            "decision_reason": "Büyük bir bekleyen kayıt veya güvenlik riski görünmüyor; aktif proje üzerinden ilerlemek mantıklı.",
            "today_focus": f"{active_project} için en yakın sıradaki aksiyonu tamamla.",
            "avoid_now": "Çekirdeğe bağlanmayan yeni yan özellik ekleme.",
        }
    return {
        "decision_label": "Ana odağı seç",
        "decision_reason": "Aktif proje yoksa kokpit sayaçları karar üretmek için yeterli bağlama sahip değildir.",
        "today_focus": "Önce tek ana proje odağını belirle.",
        "avoid_now": "Kamusal, fiziksel ve otomasyon katmanlarını aynı anda büyütme.",
    }


def _insight_cards(
    *,
    changed_entries: int,
    memory_pending: int,
    patch_proposals: int,
    approvals: int,
    active_project: str,
    project_risk: str,
    project_summary: str,
) -> list[InsightCardResponse]:
    cards: list[InsightCardResponse] = []
    if changed_entries > 100:
        cards.append(
            InsightCardResponse(
                id="worktree-hygiene",
                type="operator",
                title="Önce depo düzeni",
                severity="warning",
                summary=f"Çalışma ağacında {changed_entries} değişiklik var.",
                why_it_matters="Bu kadar değişiklik varken ürün kararlarını ve inceleme sırasını ayırmak zorlaşır.",
                suggested_direction="Mevcut onay zincirini genişletmeden önce değişiklikleri mantıksal alanlara ayır.",
            )
        )
    if memory_pending:
        cards.append(
            InsightCardResponse(
                id="memory-review-pending",
                type="memory",
                title="Hafıza incelemesi bekliyor",
                severity="attention",
                summary=f"{memory_pending} hafıza adayı inceleme bekliyor.",
                why_it_matters="Kalıcı hafıza bir operatör güven sınırıdır; adaylar incelenmeden gerçek kabul edilmemeli.",
                suggested_direction=(
                    "Redakte özeti incele; uygun adayı açıkça onayla, ayrı uygulama adımıyla kaydet ve gerektiğinde geri al."
                ),
            )
        )
    if patch_proposals or approvals:
        cards.append(
            InsightCardResponse(
                id="action-safety-attention",
                type="action",
                title="Aksiyon güvenliği dikkat istiyor",
                severity="warning",
                summary=f"{approvals} onay ve {patch_proposals} yama teklifi görünüyor.",
                why_it_matters=(
                    "Yama teklifleri ile düşük riskli belge aksiyonları farklı güvenlik sınırlarına sahiptir."
                ),
                suggested_direction=(
                    "Redakte özetleri incele; yalnızca izin verilen düşük riskli belge aksiyonlarını açık onayla "
                    "çalıştır, yama uygulama ve geri yüklemeyi kapalı tut."
                ),
            )
        )
    if active_project:
        cards.append(
            InsightCardResponse(
                id="active-project-focus",
                type="project",
                title="Aktif proje odağı var",
                severity="info" if project_risk not in {"warning", "critical"} else "warning",
                summary=project_summary or f"Aktif proje {active_project}.",
                why_it_matters="Operatör kokpiti karar üretmek için proje odağını sistem durumuyla bağlamalı.",
                suggested_direction="Proje kokpiti sayaçlarını yol haritası kararından önce güncel ve okunur tut.",
            )
        )
    if not cards:
        cards.append(
            InsightCardResponse(
                id="stabilize-and-continue",
                type="system",
                title="Kararlı biçimde ilerle",
                severity="low",
                summary="Büyük bir bekleyen kayıt veya güvenlik riski görünmüyor.",
                why_it_matters="Düşük riskli durumda yeni aksiyon eklemek yerine görünürlüğü sade tutmak daha değerlidir.",
                suggested_direction="Mevcut kokpit panellerini kullanarak v1 karar akışında ilerle.",
            )
        )
    return cards
