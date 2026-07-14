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
            health_reason="Operator status kaynagi okunamadi.",
            recommended_next_step="Read-only kaynaklari tek tek dogrula.",
            risk_level="warning",
            pending_summary="Operator pending ozeti okunamadi.",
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
            project_summary="Project cockpit kaynagi okunamadi.",
            recommended_next_step="Proje kaynaklarini read-only olarak dogrula.",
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
    return "Aktif proje yok; once ana proje odagi netlesmeli."


def _top_risk(changed_entries: int, patch_proposals: int, memory_pending: int, project_risk: str) -> str:
    if changed_entries > 100:
        return f"Worktree cok kirli: {changed_entries} changed entry operator kararlarini bulandirabilir."
    if patch_proposals:
        return f"Patch proposal bekliyor: {patch_proposals} proposal action safety dikkati gerektiriyor."
    if memory_pending:
        return f"Memory review bekliyor: {memory_pending} aday kalici hafizaya donusmeden incelenmeli."
    if project_risk in {"warning", "critical"}:
        return "Project cockpit proje alanlarinda eksik veya zayif sinyal bildiriyor."
    return "Dusuk risk: stabilize and continue."


def _next_best_step(active_project: str, changed_entries: int, patch_proposals: int, memory_pending: int) -> str:
    if changed_entries > 100:
        return "Once repo hygiene planini uygula; sonra cockpit panellerindeki pending kayitlari sirayla incele."
    if patch_proposals:
        return "Patch proposal ozetlerini read-only incele; yan etkili execution akisini yeni bir faza birak."
    if memory_pending:
        return "Memory Review panelinde bekleyen adaylari icerik acmadan siniflandir; kalici hafiza yazimini yeni bir faza birak."
    if active_project and active_project.lower() == "ayex-ia":
        return "AYEX-IA icin operator/productization cizgisini surdur; siradaki adim cockpit karar yuzeyini sadeleştirmek."
    if active_project:
        return "Aktif proje icin next action, risk ve karar sayaclarini temiz tut."
    return "Once bir ana proje odagi belirle; sonra operator cockpit kararlarini o projeye bagla."


def _pending_attention(memory_pending: int, approvals: int, patch_proposals: int) -> str:
    parts = [
        f"{memory_pending} memory candidate" if memory_pending else "",
        f"{approvals} approval" if approvals else "",
        f"{patch_proposals} patch proposal" if patch_proposals else "",
    ]
    visible = [part for part in parts if part]
    if not visible:
        return "Bekleyen operator kaydi gorunmuyor."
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
            "decision_label": "Once stabilize et",
            "decision_reason": "Worktree cok kirli oldugunda yeni capability eklemek review ve deploy riskini buyutur.",
            "today_focus": "Degisiklikleri commit/alan gruplarina ayir ve cockpit karar yuzeyini temiz tut.",
            "avoid_now": "Yeni write-capable memory/action davranisi ekleme.",
        }
    if patch_proposals or approvals:
        return {
            "decision_label": "Action safety'yi incele",
            "decision_reason": "Bekleyen approval veya patch proposal varken once risk ve niyet netlestirilmeli.",
            "today_focus": "Action Review ozetlerini oku; yan etkili execution akisini ayri fazda tut.",
            "avoid_now": "Tek tik execution veya otomatik onay ekleme.",
        }
    if memory_pending:
        return {
            "decision_label": "Memory review'e odaklan",
            "decision_reason": "Kalici hafiza guven siniridir; pending adaylar truth kabul edilmeden incelenmeli.",
            "today_focus": "Memory adaylarini tip, confidence ve redacted summary seviyesinde siniflandir.",
            "avoid_now": "Raw evidence gostermek veya otomatik kalici hafiza yazmak.",
        }
    if project_risk in {"warning", "critical"}:
        return {
            "decision_label": "Project state'i netlestir",
            "decision_reason": "Proje alanlari zayifsa AYEX-IA siradaki adimi dogru baglama oturtamaz.",
            "today_focus": "Aktif proje icin open loop, risk, karar ve next action alanlarini tamamla.",
            "avoid_now": "Public/physical genislemeye gecme.",
        }
    if active_project:
        return {
            "decision_label": "Uretime devam et",
            "decision_reason": "Buyuk pending veya safety riski gorunmuyor; aktif proje uzerinden ilerlemek mantikli.",
            "today_focus": f"{active_project} icin en yakin next action'i tamamla.",
            "avoid_now": "Cekirdege baglanmayan yeni yan ozellik ekleme.",
        }
    return {
        "decision_label": "Ana odagi sec",
        "decision_reason": "Aktif proje yoksa cockpit sayilari karar uretmek icin yeterli baglama sahip degil.",
        "today_focus": "Once tek ana proje odagini belirle.",
        "avoid_now": "Ayni anda public, physical ve automation katmanlarini buyutme.",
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
                title="Repo hygiene once geliyor",
                severity="warning",
                summary=f"Worktree {changed_entries} changed entry ile cok kirli.",
                why_it_matters="Bu kadar degisiklik varken product kararlarini ve review siralamasini ayirmak zorlasir.",
                suggested_direction="Yeni write-capable ozellik eklemeden once degisiklikleri alanlara ayir.",
            )
        )
    if memory_pending:
        cards.append(
            InsightCardResponse(
                id="memory-review-pending",
                type="memory",
                title="Memory review bekliyor",
                severity="attention",
                summary=f"{memory_pending} memory adayi pending durumda.",
                why_it_matters="Kalici hafiza operator guven siniridir; adaylar review olmadan truth kabul edilmemeli.",
                suggested_direction="Adaylari read-only panelde sayi ve tip olarak izle; kalici hafiza yazimi sonraki fazda kalsin.",
            )
        )
    if patch_proposals or approvals:
        cards.append(
            InsightCardResponse(
                id="action-safety-attention",
                type="action",
                title="Action safety dikkat istiyor",
                severity="warning",
                summary=f"{approvals} approval ve {patch_proposals} patch proposal gorunuyor.",
                why_it_matters="Patch ve approval kayitlari yan etki riski tasir; gorunurluk ile execution ayni faza karistirilmamali.",
                suggested_direction="Ozetleri incele, fakat yan etkili execution butonlarini ayri tasarim fazina birak.",
            )
        )
    if active_project:
        cards.append(
            InsightCardResponse(
                id="active-project-focus",
                type="project",
                title="Aktif proje odagi var",
                severity="info" if project_risk not in {"warning", "critical"} else "warning",
                summary=project_summary or f"Aktif proje {active_project}.",
                why_it_matters="Operator cockpit karar uretmek icin proje odagini sistem durumu ile baglamali.",
                suggested_direction="Project Cockpit sayaclarini roadmap kararindan once guncel ve okunur tut.",
            )
        )
    if not cards:
        cards.append(
            InsightCardResponse(
                id="stabilize-and-continue",
                type="system",
                title="Stabilize and continue",
                severity="low",
                summary="Buyuk pending veya safety riski gorunmuyor.",
                why_it_matters="Dusuk riskli durumda yeni aksiyon eklemek yerine gorunurlugu sade tutmak daha degerli.",
                suggested_direction="Mevcut cockpit panellerini kullanarak v1 karar akisina gec.",
            )
        )
    return cards
