from __future__ import annotations

from dataclasses import dataclass, replace
import re
from typing import Any, Literal


ChatMode = Literal[
    "smalltalk",
    "personal",
    "project_work",
    "operator_status",
    "action_request",
    "live_data",
]
ChatIntent = Literal[
    "general_chat",
    "personal_context",
    "project_work",
    "project_status",
    "next_step",
    "operator_status",
    "action_request",
    "live_lookup",
    "decision",
    "explanation",
]
ChatDomain = Literal["general", "personal", "project", "technical", "external"]
DecisionPath = Literal["deterministic_rule", "bounded_fallback"]

CHAT_MODES: tuple[ChatMode, ...] = (
    "smalltalk",
    "personal",
    "project_work",
    "operator_status",
    "action_request",
    "live_data",
)

_ACTION_MARKERS = (
    "onayla",
    "reddet",
    "uygula",
    "geri al",
    "restore et",
    "dosya olustur",
    "belge olustur",
    "dokuman olustur",
    "create a document",
    "create document",
    "state guncelle",
    "guncelle",
    "hafizaya yaz",
    "commit at",
    "commit yap",
    "push et",
    "deploy et",
    "kodu duzelt",
    "hatayi duzelt",
    "testi calistir",
    "testleri calistir",
)
_LIVE_MARKERS = (
    "internette",
    "webde",
    "googlela",
    "guncel veri",
    "canli veri",
    "son dakika",
    "bugunku piyasa",
    "piyasa",
    "bitcoin",
    "btc",
    "ethereum",
    "eth",
    "coin",
    "hangi coini",
    "kripto",
    "hisse",
    "dolar kuru",
    "hava durumu",
    "http://",
    "https://",
    "www.",
)
_OPERATOR_MARKERS = (
    "cockpit ne diyor",
    "operator ne diyor",
    "operator durumu",
    "sistemin durumu",
    "sistem durumu",
    "ayex-ia ne durumda",
    "ayex ia ne durumda",
    "ayex-ia su an ne durumda",
    "ayex ia su an ne durumda",
    "su an sistem ne durumda",
    "su an neredeyiz",
    "su an nerede duruyoruz",
    "nerede duruyoruz",
    "bugunku odak",
    "en buyuk risk",
    "bekleyen ne var",
    "bekleyenler ne",
    "bekleyen is var mi",
)
_PROJECT_MARKERS = (
    "ayex-ia",
    "ayex ia",
    "proje",
    "project",
    "backend",
    "frontend",
    "kod tabani",
    "repo",
    "faz",
    "roadmap",
    "mimari",
    "endpoint",
    "sqlite",
    "context engine",
    "memory relevance",
    "cekirdek",
    "corecontext",
    "/chat",
    "/action",
)
_PROJECT_STATUS_MARKERS = (
    "hangi asama",
    "hangi asamada",
    "su an hangi asamada",
    "proje durumu",
    "ne durumdayiz",
    "neredeyiz",
    "bugunku ilerleme",
    "ilerlemeyi ozetle",
    "teknik olarak ozetle",
    "son yaptigimiz",
    "son teknik is",
    "ne yaptik",
    "az once ne yaptik",
)
_NEXT_STEP_MARKERS = (
    "siradaki adim",
    "siradaki mantikli adim",
    "sonraki adim",
    "ne kaldi",
    "ne yapmaliyiz",
    "en mantikli adim",
    "ne eksik",
    "eksikler",
    "fazina gecmeden once",
    "neyi dogrulamaliyiz",
    "dogrulamamiz gereken",
    "gecmeden once",
    "dogrulamak icin",
    "kontrol listesi",
    "teknik kontrol",
    "madde madde ve teknik",
    "fazini dogrulamak",
)
_PERSONAL_MARKERS = (
    "benim icin",
    "bana gore",
    "beni tani",
    "hedefim",
    "hedeflerim",
    "hayatim",
    "rutinim",
    "tercihim",
    "karakterime",
    "bugun kendimi",
    "ne hissediyorum",
    "ben nasil",
)
_PERSONAL_TOKEN_PREFIXES = ("hedefim", "hedeflerim", "rutinim", "hayatim", "tercihim", "karakterim")
_TECHNICAL_MARKERS = (
    "kod",
    "pytest",
    "backend",
    "frontend",
    "route",
    "context",
    "schema",
    "sqlite",
    "endpoint",
)
_EXPLANATION_MARKERS = ("neden", "niye", "acikla", "anlat", "yorumla")
_DECISION_MARKERS = (
    "hangi coin",
    "hangi coini",
    "hangi kripto",
    "hangi token",
    "hangi hisse",
    "almaliyim",
    "almam lazim",
    "en mantikli",
    "kisa vade",
    "kisa vadede",
)
_GREETING_MARKERS = (
    "merhaba",
    "selam",
    "gunaydin",
    "iyi aksamlar",
    "nasilsin",
    "tesekkur",
    "sohbet edelim",
)
_PERSONAL_DIRECTION_MARKERS = (
    "ne yapmaliyim",
    "ne yapayim",
    "nasil ilerlemeliyim",
    "neye odaklanmaliyim",
    "hangi adimi atmaliyim",
    "nasil karar vermeliyim",
)
_PERSONAL_DAILY_CONTEXT_MARKERS = (
    "ders",
    "okul",
    "sinav",
    "yks",
    "uyku",
    "uykusuz",
    "yorgun",
    "stres",
    "arkadas",
    "iliski",
    "aile",
    "spor",
    "saglik",
    "gunluk",
    "kendim",
)


@dataclass(frozen=True)
class ChatIntentDecision:
    """Single local decision contract for one user turn."""

    category: str
    confidence: float
    mode: ChatMode = "smalltalk"
    intent: ChatIntent = "general_chat"
    domain: ChatDomain = "general"
    reasons: tuple[str, ...] = ()
    decision_path: DecisionPath = "deterministic_rule"

    @property
    def fallback_required(self) -> bool:
        return self.decision_path == "bounded_fallback"


# Backwards-compatible name used by the audio response orchestrator.
IntentResult = ChatIntentDecision


class IntentRouter:
    """Deterministic typed intent router with legacy tool categories."""

    def route(self, text: str) -> ChatIntentDecision:
        return classify_chat_intent(text)


def classify_chat_intent(text: str) -> ChatIntentDecision:
    """Return the only mode/intent decision for a turn without external calls."""

    normalized = _normalize_text(text)
    if not normalized:
        return _decision(
            normalized=normalized,
            mode="smalltalk",
            intent="general_chat",
            domain="general",
            confidence=0.55,
            reasons=("empty_or_ambiguous",),
            decision_path="bounded_fallback",
        )

    project_marked = _has_any(normalized, _PROJECT_MARKERS)
    technical_marked = _has_any(normalized, _TECHNICAL_MARKERS)
    next_step_marked = _has_any(normalized, _NEXT_STEP_MARKERS)
    project_status_marked = _has_any(normalized, _PROJECT_STATUS_MARKERS)
    personal_direction = is_operator_intent_negative(normalized)

    if _has_any(normalized, _ACTION_MARKERS) or re.search(r"\bsil\b", normalized):
        domain: ChatDomain = "project" if project_marked else "technical" if technical_marked else "general"
        return _decision(
            normalized=normalized,
            mode="action_request",
            intent="action_request",
            domain=domain,
            confidence=0.95,
            reasons=("mutation_or_execution",),
        )

    if _has_any(normalized, _LIVE_MARKERS):
        intent: ChatIntent = "decision" if _has_any(normalized, _DECISION_MARKERS) else "live_lookup"
        return _decision(
            normalized=normalized,
            mode="live_data",
            intent=intent,
            domain="external",
            confidence=0.94,
            reasons=("external_or_fresh_data",),
        )

    if _has_any(normalized, _OPERATOR_MARKERS):
        return _decision(
            normalized=normalized,
            mode="operator_status",
            intent="operator_status",
            domain="project",
            confidence=0.95,
            reasons=("operator_state",),
        )

    if personal_direction:
        return _decision(
            normalized=normalized,
            mode="personal",
            intent="personal_context",
            domain="personal",
            confidence=0.9 if _has_any(normalized, _PERSONAL_DAILY_CONTEXT_MARKERS) else 0.82,
            reasons=("personal_daily_direction",),
        )

    if project_marked or project_status_marked or next_step_marked:
        if next_step_marked:
            intent = "next_step"
            reason = "project_next_step"
        elif project_status_marked:
            intent = "project_status"
            reason = "project_status"
        elif _has_any(normalized, _EXPLANATION_MARKERS):
            intent = "explanation"
            reason = "project_explanation"
        else:
            intent = "project_work"
            reason = "project_context"
        return _decision(
            normalized=normalized,
            mode="project_work",
            intent=intent,
            domain="project",
            confidence=0.91 if (project_status_marked or next_step_marked) else 0.88,
            reasons=(reason,),
        )

    if _has_any(normalized, _PERSONAL_MARKERS) or _has_token_prefix(normalized, _PERSONAL_TOKEN_PREFIXES):
        intent = "explanation" if _has_any(normalized, _EXPLANATION_MARKERS) else "personal_context"
        return _decision(
            normalized=normalized,
            mode="personal",
            intent=intent,
            domain="personal",
            confidence=0.86,
            reasons=("personal_context",),
        )

    if _has_any(normalized, _GREETING_MARKERS):
        return _decision(
            normalized=normalized,
            mode="smalltalk",
            intent="general_chat",
            domain="general",
            confidence=0.94,
            reasons=("greeting_or_social",),
        )

    if _has_any(normalized, _EXPLANATION_MARKERS):
        return _decision(
            normalized=normalized,
            mode="smalltalk",
            intent="explanation",
            domain="technical" if technical_marked else "general",
            confidence=0.72,
            reasons=("explanation_request",),
        )

    return _decision(
        normalized=normalized,
        mode="smalltalk",
        intent="general_chat",
        domain="general",
        confidence=0.58,
        reasons=("no_strong_rule_match",),
        decision_path="bounded_fallback",
    )


def resolve_chat_intent(text: str, routed_result: Any = None) -> ChatIntentDecision:
    """Normalize legacy/custom router output into the typed local decision."""

    if isinstance(routed_result, ChatIntentDecision):
        return routed_result
    local = classify_chat_intent(text)
    category = str(getattr(routed_result, "category", "") or "").strip()
    return replace(local, category=category) if category else local


def classify_chat_mode(text: str) -> tuple[ChatMode, float, tuple[str, ...]]:
    """Compatibility projection of the typed turn decision."""

    decision = classify_chat_intent(text)
    return decision.mode, decision.confidence, decision.reasons


def is_operator_intent_negative(text: str) -> bool:
    """Return true for self-directed daily guidance without project/operator scope."""

    normalized = _normalize_text(text)
    if not normalized or _has_any(normalized, _PROJECT_MARKERS) or _has_any(normalized, _OPERATOR_MARKERS):
        return False
    return _has_any(normalized, _PERSONAL_DIRECTION_MARKERS)


def _decision(
    *,
    normalized: str,
    mode: ChatMode,
    intent: ChatIntent,
    domain: ChatDomain,
    confidence: float,
    reasons: tuple[str, ...],
    decision_path: DecisionPath = "deterministic_rule",
) -> ChatIntentDecision:
    return ChatIntentDecision(
        category=_category_for_text(mode=mode, normalized=normalized),
        confidence=confidence,
        mode=mode,
        intent=intent,
        domain=domain,
        reasons=reasons,
        decision_path=decision_path,
    )


def _legacy_category(*, mode: ChatMode, normalized: str) -> str:
    _ = normalized
    if mode == "live_data":
        return "search"
    return "chat"


def _category_for_text(*, mode: ChatMode, normalized: str) -> str:
    if _has_url(normalized):
        return "url_read"
    tokens = set(normalized.split())
    if _is_market_request(normalized, tokens):
        return "market"
    if _is_search_request(normalized, tokens):
        return "search"
    if _is_agent_task(normalized):
        return "agent_task"
    return _legacy_category(mode=mode, normalized=normalized)


def _normalize_text(text: str) -> str:
    out = str(text or "").lower()
    for source, target in {
        "ı": "i",
        "ğ": "g",
        "ü": "u",
        "ş": "s",
        "ö": "o",
        "ç": "c",
    }.items():
        out = out.replace(source, target)
    out = out.replace("\u0307", "")
    return " ".join(out.split())


def _has_any(text: str, markers: tuple[str, ...]) -> bool:
    for marker in markers:
        if marker.startswith(("http://", "https://", "www.", "/")):
            if marker in text:
                return True
            continue
        if re.search(rf"(?<!\w){re.escape(marker)}(?!\w)", text):
            return True
    return False


def _has_token_prefix(text: str, prefixes: tuple[str, ...]) -> bool:
    return any(token.startswith(prefixes) for token in text.split())


def _has_url(text: str) -> bool:
    return "http://" in text or "https://" in text or "www." in text


def _is_search_request(text: str, tokens: set[str]) -> bool:
    triggers = {"arastir", "arasir", "ara", "internette", "webde", "googlela", "kimdir"}
    return bool(tokens.intersection(triggers)) or "hakkinda bilgi" in text


def _is_market_request(text: str, tokens: set[str]) -> bool:
    keys = {"piyasa", "btc", "bitcoin", "eth", "ethereum", "altin", "dolar", "kur", "kripto"}
    return bool(tokens.intersection(keys)) or "piyasa" in text


def _is_agent_task(text: str) -> bool:
    return any(marker in text for marker in ("arastir", "analiz et", "karsilastir", "rapor hazirla", "plan cikar"))
