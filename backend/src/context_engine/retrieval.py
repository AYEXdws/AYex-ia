from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, field_validator

from backend.src.context_engine.models import (
    AdaptivePreferenceItem,
    BehavioralPatternItem,
    ContextApprovalStatus,
    ContextBundle,
    FreshnessState,
    ProjectKnowledgeRecord,
    StableIdentityItem,
    TemporalContextItem,
    WorkspaceRecord,
)


RETRIEVAL_VERSION = "v0"


class RetrievalDomain(StrEnum):
    IDENTITY = "identity"
    PREFERENCE = "preference"
    BEHAVIORAL_PATTERN = "behavioral_pattern"
    TEMPORAL = "temporal"
    PROJECT = "project"
    WORKSPACE = "workspace"


class RetrievalIntent(StrEnum):
    SELF_UNDERSTANDING = "self_understanding"
    PROJECT_STATUS = "project_status"
    PROJECT_STRATEGY = "project_strategy"
    TECHNICAL_EXECUTION = "technical_execution"
    PRODUCT_VISION = "product_vision"
    GENERAL_CONTEXT = "general_context"
    UNKNOWN = "unknown"


class ContextRetrievalRequest(BaseModel):
    query: str
    max_items: int = 8
    include_candidate_patterns: bool = False
    project_id_hint: str | None = None

    @field_validator("max_items")
    @classmethod
    def _validate_max_items(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("max_items_must_be_positive")
        return min(value, 50)


class RetrievedContextItem(BaseModel):
    domain: RetrievalDomain
    item_id: str
    relevance_score: float
    reason_codes: list[str] = Field(default_factory=list)
    summary: str
    approval_status: str | None = None
    freshness_state: str | None = None
    project_id: str | None = None


class ContextPacket(BaseModel):
    retrieval_version: str = RETRIEVAL_VERSION
    intent: RetrievalIntent
    selected_domains: list[RetrievalDomain] = Field(default_factory=list)
    items: list[RetrievedContextItem] = Field(default_factory=list)
    project_ids_included: list[str] = Field(default_factory=list)
    candidate_pattern_count: int = 0
    summary_counts: dict[str, int] = Field(default_factory=dict)
    retrieval_notes: list[str] = Field(default_factory=list)


def infer_retrieval_intent(query: str) -> RetrievalIntent:
    text = _normalize(query)
    if _has_any(text, ("neden chatgpt degil", "neden chatgpt değil", "chatgpt yerine", "fark", "urun", "ürün", "vizyon")):
        return RetrievalIntent.PRODUCT_VISION
    if _has_any(text, ("ben", "beni", "kimim", "neden boyle", "neden böyle", "nasil biriyim", "nasıl biriyim")):
        return RetrievalIntent.SELF_UNDERSTANDING
    if _has_any(text, ("adim adim", "adım adım", "teknik", "uygulama", "plan", "nasil yapacagiz", "nasıl yapacağız")):
        return RetrievalIntent.TECHNICAL_EXECUTION
    if _has_any(text, ("sirada ne", "sırada ne", "next", "strateji", "neyi yapmaliyiz", "neyi yapmalıyız")):
        return RetrievalIntent.PROJECT_STRATEGY
    if _has_any(text, ("proje", "ayex-ia", "toolyflow", "vadetakip", "neredeyiz", "neredeyim", "durum")):
        return RetrievalIntent.PROJECT_STATUS
    if text:
        return RetrievalIntent.GENERAL_CONTEXT
    return RetrievalIntent.UNKNOWN


def infer_retrieval_domains(query: str, *, intent: RetrievalIntent | None = None) -> list[RetrievalDomain]:
    resolved = intent or infer_retrieval_intent(query)
    if resolved == RetrievalIntent.SELF_UNDERSTANDING:
        return [
            RetrievalDomain.IDENTITY,
            RetrievalDomain.PREFERENCE,
            RetrievalDomain.BEHAVIORAL_PATTERN,
            RetrievalDomain.TEMPORAL,
        ]
    if resolved == RetrievalIntent.PROJECT_STATUS:
        return [RetrievalDomain.PROJECT, RetrievalDomain.TEMPORAL, RetrievalDomain.WORKSPACE]
    if resolved == RetrievalIntent.PROJECT_STRATEGY:
        return [RetrievalDomain.PROJECT, RetrievalDomain.PREFERENCE, RetrievalDomain.TEMPORAL, RetrievalDomain.WORKSPACE]
    if resolved == RetrievalIntent.TECHNICAL_EXECUTION:
        return [RetrievalDomain.PREFERENCE, RetrievalDomain.PROJECT, RetrievalDomain.TEMPORAL]
    if resolved == RetrievalIntent.PRODUCT_VISION:
        return [RetrievalDomain.PROJECT, RetrievalDomain.IDENTITY, RetrievalDomain.PREFERENCE]
    if resolved == RetrievalIntent.GENERAL_CONTEXT:
        return [RetrievalDomain.IDENTITY, RetrievalDomain.PROJECT, RetrievalDomain.TEMPORAL]
    return []


def retrieve_context(bundle: ContextBundle, request: ContextRetrievalRequest) -> ContextPacket:
    intent = infer_retrieval_intent(request.query)
    domains = infer_retrieval_domains(request.query, intent=intent)
    notes: list[str] = []
    candidates: list[RetrievedContextItem] = []
    query_tokens = _query_tokens(request.query)
    durable_identity = _approved_durable_items(bundle.identity_items)
    durable_preferences = _approved_durable_items(bundle.preference_items)
    durable_patterns = _approved_durable_items(bundle.behavioral_patterns)
    durable_temporal = _approved_durable_items(bundle.temporal_context)
    durable_item_count = sum(
        len(items)
        for items in (durable_identity, durable_preferences, durable_patterns, durable_temporal)
    )
    persistent_item_count = sum(
        len(items)
        for items in (
            bundle.identity_items,
            bundle.preference_items,
            bundle.behavioral_patterns,
            bundle.temporal_context,
        )
    )
    if durable_item_count < persistent_item_count:
        notes.append("unapproved_durable_context_excluded")

    if RetrievalDomain.IDENTITY in domains:
        candidates.extend(_identity_items(durable_identity, query_tokens=query_tokens, request=request))
    if RetrievalDomain.PREFERENCE in domains:
        candidates.extend(_preference_items(durable_preferences, query_tokens=query_tokens, request=request))
    if RetrievalDomain.BEHAVIORAL_PATTERN in domains:
        candidates.extend(_behavioral_items(durable_patterns, query_tokens=query_tokens, request=request))
        if len(durable_patterns) < len(bundle.behavioral_patterns):
            notes.append("candidate_behavioral_patterns_excluded_from_durable_context")
    if RetrievalDomain.TEMPORAL in domains:
        candidates.extend(_temporal_items(durable_temporal, query_tokens=query_tokens, request=request))
    if RetrievalDomain.PROJECT in domains:
        candidates.extend(_project_items(bundle.projects, query_tokens=query_tokens, request=request))
    if RetrievalDomain.WORKSPACE in domains:
        candidates.extend(_workspace_items(bundle.workspaces, query_tokens=query_tokens, request=request))

    ranked = sorted(candidates, key=lambda item: (-item.relevance_score, item.domain.value, item.item_id))
    limited = ranked[: request.max_items]
    project_ids = sorted({str(item.project_id) for item in limited if item.project_id})
    candidate_pattern_count = sum(
        1
        for item in limited
        if item.domain == RetrievalDomain.BEHAVIORAL_PATTERN and item.approval_status == ContextApprovalStatus.CANDIDATE.value
    )
    if not limited:
        notes.append("no_relevant_context_found")
    return ContextPacket(
        intent=intent,
        selected_domains=domains,
        items=limited,
        project_ids_included=project_ids,
        candidate_pattern_count=candidate_pattern_count,
        summary_counts=_summary_counts(limited),
        retrieval_notes=notes,
    )


def summarize_context_packet(packet: ContextPacket) -> dict[str, Any]:
    return {
        "retrieval_version": packet.retrieval_version,
        "intent": packet.intent.value,
        "selected_domains": [domain.value for domain in packet.selected_domains],
        "item_count": len(packet.items),
        "project_ids_included": packet.project_ids_included,
        "candidate_pattern_count": packet.candidate_pattern_count,
        "summary_counts": packet.summary_counts,
        "retrieval_notes": packet.retrieval_notes,
        "items": [
            {
                "domain": item.domain.value,
                "item_id": item.item_id,
                "relevance_score": round(item.relevance_score, 3),
                "reason_codes": item.reason_codes,
                "approval_status": item.approval_status,
                "freshness_state": item.freshness_state,
                "project_id": item.project_id,
                "summary": item.summary,
            }
            for item in packet.items
        ],
    }


def _identity_items(items: list[StableIdentityItem], *, query_tokens: set[str], request: ContextRetrievalRequest) -> list[RetrievedContextItem]:
    out = []
    for item in items:
        score, reasons = _base_score(
            item.statement,
            str(item.category.value),
            query_tokens=query_tokens,
            approval_status=item.approval_status,
            freshness_state=item.freshness_state,
        )
        out.append(
            RetrievedContextItem(
                domain=RetrievalDomain.IDENTITY,
                item_id=item.context_id,
                relevance_score=score,
                reason_codes=reasons,
                summary=_short_statement(item.statement),
                approval_status=item.approval_status.value,
                freshness_state=item.freshness_state.value,
            )
        )
    return out


def _preference_items(items: list[AdaptivePreferenceItem], *, query_tokens: set[str], request: ContextRetrievalRequest) -> list[RetrievedContextItem]:
    out = []
    for item in items:
        score, reasons = _base_score(
            item.statement,
            str(item.category.value),
            query_tokens=query_tokens,
            approval_status=item.approval_status,
            freshness_state=item.freshness_state,
        )
        if _has_any(" ".join(query_tokens), ("teknik", "plan", "uygulama", "adim", "adım")) and "technical" not in reasons:
            score += 0.25
            reasons.append("technical_execution_preference")
        out.append(
            RetrievedContextItem(
                domain=RetrievalDomain.PREFERENCE,
                item_id=item.context_id,
                relevance_score=score,
                reason_codes=reasons,
                summary=_short_statement(item.statement),
                approval_status=item.approval_status.value,
                freshness_state=item.freshness_state.value,
            )
        )
    return out


def _behavioral_items(items: list[BehavioralPatternItem], *, query_tokens: set[str], request: ContextRetrievalRequest) -> list[RetrievedContextItem]:
    out = []
    for item in items:
        score, reasons = _base_score(
            item.statement,
            str(item.category.value),
            query_tokens=query_tokens,
            approval_status=item.approval_status,
            freshness_state=item.freshness_state,
        )
        score += 0.1
        reasons.append("approved_behavioral_pattern")
        out.append(
            RetrievedContextItem(
                domain=RetrievalDomain.BEHAVIORAL_PATTERN,
                item_id=item.context_id,
                relevance_score=score,
                reason_codes=reasons,
                summary=_short_statement(item.statement, limit=150),
                approval_status=item.approval_status.value,
                freshness_state=item.freshness_state.value,
            )
        )
    return out


def _temporal_items(items: list[TemporalContextItem], *, query_tokens: set[str], request: ContextRetrievalRequest) -> list[RetrievedContextItem]:
    out = []
    for item in items:
        score, reasons = _base_score(
            item.statement,
            str(item.temporal_kind.value),
            query_tokens=query_tokens,
            approval_status=item.approval_status,
            freshness_state=item.freshness_state,
        )
        score += 0.15
        reasons.append("temporal_context")
        out.append(
            RetrievedContextItem(
                domain=RetrievalDomain.TEMPORAL,
                item_id=item.context_id,
                relevance_score=score,
                reason_codes=reasons,
                summary=_short_statement(item.statement, limit=150),
                approval_status=item.approval_status.value,
                freshness_state=item.freshness_state.value,
            )
        )
    return out


def _project_items(items: list[ProjectKnowledgeRecord], *, query_tokens: set[str], request: ContextRetrievalRequest) -> list[RetrievedContextItem]:
    out = []
    for project in items:
        current_phase, next_focus = _safe_project_position(project)
        text_parts = [
            project.project_id,
            project.display_name,
            project.purpose,
            project.product_thesis or "",
            current_phase,
            next_focus or "",
            " ".join(decision.title + " " + decision.rationale for decision in project.decisions),
            " ".join(loop.title for loop in project.open_loops),
        ]
        haystack = " ".join(text_parts)
        score, reasons = _base_score(
            haystack,
            project.project_id,
            query_tokens=query_tokens,
            approval_status=ContextApprovalStatus.APPROVED,
            freshness_state=FreshnessState.FRESH,
        )
        if request.project_id_hint and request.project_id_hint == project.project_id:
            score += 1.0
            reasons.append("project_id_hint_match")
        if project.project_id in query_tokens or _normalize(project.display_name) in " ".join(query_tokens):
            score += 1.0
            reasons.append("explicit_project_match")
        if _has_any(" ".join(query_tokens), ("chatgpt", "fark", "urun", "ürün", "vizyon")):
            score += 0.4
            reasons.append("product_vision_match")
        if _has_any(" ".join(query_tokens), ("sirada", "sırada", "next", "plan", "teknik")):
            score += 0.35
            reasons.append("next_focus_match")
        out.append(
            RetrievedContextItem(
                domain=RetrievalDomain.PROJECT,
                item_id=project.project_id,
                relevance_score=score,
                reason_codes=reasons,
                summary=_project_summary(project, current_phase=current_phase, next_focus=next_focus),
                approval_status=ContextApprovalStatus.APPROVED.value,
                freshness_state=FreshnessState.FRESH.value,
                project_id=project.project_id,
            )
        )
    return out


def _workspace_items(items: list[WorkspaceRecord], *, query_tokens: set[str], request: ContextRetrievalRequest) -> list[RetrievedContextItem]:
    out = []
    for workspace in items:
        score, reasons = _base_score(
            " ".join([workspace.workspace_id, workspace.project_id, workspace.display_name, workspace.reference]),
            workspace.project_id,
            query_tokens=query_tokens,
            approval_status=ContextApprovalStatus.APPROVED,
            freshness_state=FreshnessState.UNKNOWN,
        )
        if request.project_id_hint and request.project_id_hint == workspace.project_id:
            score += 0.8
            reasons.append("project_id_hint_match")
        out.append(
            RetrievedContextItem(
                domain=RetrievalDomain.WORKSPACE,
                item_id=workspace.workspace_id,
                relevance_score=score,
                reason_codes=reasons,
                summary=f"Workspace {workspace.workspace_id}: {workspace.source_type.value}, access={workspace.access_mode.value}, health={workspace.health.value}",
                approval_status=ContextApprovalStatus.APPROVED.value,
                freshness_state=workspace.health.value,
                project_id=workspace.project_id,
            )
        )
    return out


def _base_score(
    *texts: str,
    query_tokens: set[str],
    approval_status: ContextApprovalStatus,
    freshness_state: FreshnessState,
) -> tuple[float, list[str]]:
    haystack = _normalize(" ".join(texts))
    reasons: list[str] = []
    score = 0.1
    matches = sum(1 for token in query_tokens if token and token in haystack)
    if matches:
        score += min(1.0, matches * 0.12)
        reasons.append("keyword_match")
    if approval_status == ContextApprovalStatus.APPROVED:
        score += 0.2
        reasons.append("approved_context")
    if freshness_state == FreshnessState.FRESH:
        score += 0.2
        reasons.append("fresh_context")
    elif freshness_state == FreshnessState.STALE:
        score -= 0.1
        reasons.append("stale_context")
    return max(0.0, score), reasons or ["domain_selected"]


def _project_summary(
    project: ProjectKnowledgeRecord,
    *,
    current_phase: str,
    next_focus: str | None,
) -> str:
    parts = [
        f"{project.display_name}: phase={current_phase}",
        f"thesis={project.product_thesis}" if project.product_thesis else "",
        f"next={next_focus}" if next_focus else "",
    ]
    return _short_statement("; ".join(part for part in parts if part), limit=240)


def _approved_durable_items(items: list[Any]) -> list[Any]:
    return [item for item in items if item.approval_status == ContextApprovalStatus.APPROVED]


def _safe_project_position(project: ProjectKnowledgeRecord) -> tuple[str, str | None]:
    current_phase = " ".join(str(project.current_phase or "").split())
    next_focus = " ".join(str(project.next_focus or "").split()) or None
    if _normalize(current_phase) == "context_engine_v0":
        return "unknown", None
    return current_phase or "unknown", next_focus


def _summary_counts(items: list[RetrievedContextItem]) -> dict[str, int]:
    counts = {domain.value: 0 for domain in RetrievalDomain}
    for item in items:
        counts[item.domain.value] += 1
    return {key: value for key, value in counts.items() if value}


def _query_tokens(query: str) -> set[str]:
    return {part for part in _normalize(query).replace("-", " ").split() if len(part) >= 3}


def _normalize(value: str) -> str:
    table = str.maketrans({"İ": "i", "I": "i", "ı": "i", "Ş": "s", "ş": "s", "Ğ": "g", "ğ": "g", "Ü": "u", "ü": "u", "Ö": "o", "ö": "o", "Ç": "c", "ç": "c"})
    return str(value or "").translate(table).lower()


def _has_any(text: str, needles: tuple[str, ...]) -> bool:
    normalized = _normalize(text)
    return any(_normalize(needle) in normalized for needle in needles)


def _short_statement(value: str, *, limit: int = 180) -> str:
    text = " ".join(str(value or "").split())
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)] + "…"
