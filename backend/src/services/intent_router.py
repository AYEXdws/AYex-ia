from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Literal


ChatMode = Literal[
    "smalltalk",
    "personal",
    "project_work",
    "operator_status",
    "action_request",
    "live_data",
]

CHAT_MODES: tuple[ChatMode, ...] = (
    "smalltalk",
    "personal",
    "project_work",
    "operator_status",
    "action_request",
    "live_data",
)


@dataclass(frozen=True)
class IntentResult:
    category: str
    confidence: float
    mode: ChatMode = "smalltalk"
    reasons: tuple[str, ...] = ()


class IntentRouter:
    """Deterministic mode and legacy tool-category router."""

    def route(self, text: str) -> IntentResult:
        normalized = self._normalize(text)
        tokens = set(normalized.split())
        mode, mode_confidence, reasons = classify_chat_mode(normalized)

        if self._has_url(normalized):
            return IntentResult(category="url_read", confidence=0.94, mode="live_data", reasons=("url",))
        if self._is_agent_task(normalized):
            return IntentResult(
                category="agent_task",
                confidence=max(0.9, mode_confidence),
                mode=mode,
                reasons=reasons or ("agent_task",),
            )
        if self._is_market_request(normalized, tokens):
            return IntentResult(category="market", confidence=0.9, mode="live_data", reasons=("market",))
        if self._is_search_request(normalized, tokens):
            return IntentResult(category="search", confidence=0.86, mode="live_data", reasons=("search",))
        return IntentResult(category="chat", confidence=mode_confidence, mode=mode, reasons=reasons)

    def _normalize(self, text: str) -> str:
        out = text.lower()
        repl = {
            "ı": "i",
            "ğ": "g",
            "ü": "u",
            "ş": "s",
            "ö": "o",
            "ç": "c",
        }
        for src, dst in repl.items():
            out = out.replace(src, dst)
        return " ".join(out.split())

    def _has_url(self, text: str) -> bool:
        return "http://" in text or "https://" in text or "www." in text

    def _is_search_request(self, text: str, tokens: set[str]) -> bool:
        triggers = {
            "arastir",
            "arasir",
            "ara",
            "internette",
            "webde",
            "googlela",
            "nedir",
            "kimdir",
        }
        return bool(tokens.intersection(triggers)) or "hakkinda bilgi" in text

    def _is_market_request(self, text: str, tokens: set[str]) -> bool:
        keys = {"piyasa", "btc", "bitcoin", "eth", "ethereum", "altin", "dolar", "kur", "kripto"}
        return bool(tokens.intersection(keys)) or "piyasa" in text

    def _is_agent_task(self, text: str) -> bool:
        return any(k in text for k in ("arastir", "analiz et", "karsilastir", "rapor hazirla", "plan cikar"))


def classify_chat_mode(text: str) -> tuple[ChatMode, float, tuple[str, ...]]:
    """Classify the product-level chat mode without models or mutable state."""
    normalized = _normalize_text(text)
    if not normalized:
        return "smalltalk", 0.55, ("empty",)

    if _has_any(
        normalized,
        (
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
            "dolar kuru",
            "hava durumu",
            "http://",
            "https://",
            "www.",
        ),
    ):
        return "live_data", 0.94, ("external_or_fresh_data",)

    if _has_any(
        normalized,
        (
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
            "hafizaya yaz",
            "commit at",
            "push et",
            "deploy et",
            "kodu duzelt",
            "hatayi duzelt",
            "testi calistir",
        ),
    ) or re.search(r"\bsil\b", normalized):
        return "action_request", 0.93, ("mutation_or_execution",)

    if _has_any(
        normalized,
        (
            "cockpit ne diyor",
            "operator ne diyor",
            "operator durumu",
            "sistemin durumu",
            "sistem durumu",
            "ayex-ia ne durumda",
            "ayex ia ne durumda",
            "su an neredeyiz",
            "bugunku odak",
            "en buyuk risk",
            "bekleyen ne var",
            "bekleyenler ne",
        ),
    ):
        return "operator_status", 0.95, ("operator_state",)

    project_markers = (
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
    )
    project_work_markers = (
        "ne durumda",
        "hangi asama",
        "siradaki adim",
        "ne yapmaliyiz",
        "ne eksik",
        "analiz et",
        "plan cikar",
        "karsilastir",
        "dogrula",
        "test",
        "risk",
    )
    if _has_any(normalized, project_markers) or (
        _has_any(normalized, project_work_markers) and _has_any(normalized, ("sistem", "teknik", "urun"))
    ):
        return "project_work", 0.88, ("project_context",)

    if _has_any(
        normalized,
        (
            "benim icin",
            "bana gore",
            "beni tani",
            "hedefim",
            "hayatim",
            "rutinim",
            "tercihim",
            "karakterime",
            "bugun kendimi",
            "ne hissediyorum",
        ),
    ):
        return "personal", 0.84, ("personal_context",)

    return "smalltalk", 0.72, ("default_conversation",)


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
    return " ".join(out.split())


def _has_any(text: str, markers: tuple[str, ...]) -> bool:
    return any(marker in text for marker in markers)
