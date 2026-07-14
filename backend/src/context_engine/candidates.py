from __future__ import annotations

import hashlib
import re
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, field_validator

from backend.src.context_engine.models import SensitivityLevel
from backend.src.context_engine.validation import validate_confidence_range


EXTRACTION_VERSION = "v0"
MAX_EVIDENCE_EXCERPT_CHARS = 120
MAX_INPUT_SUMMARY_CHARS = 140


class MemoryCandidateDisposition(StrEnum):
    DISCARD = "discard"
    SESSION_ONLY = "session_only"
    REVIEW_REQUIRED = "review_required"


class MemoryCandidateType(StrEnum):
    STABLE_IDENTITY = "stable_identity"
    ADAPTIVE_PREFERENCE = "adaptive_preference"
    BEHAVIORAL_PATTERN = "behavioral_pattern"
    TEMPORAL_CONTEXT = "temporal_context"
    PROJECT_KNOWLEDGE = "project_knowledge"
    UNKNOWN = "unknown"


class CandidateImportance(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class CandidateSourceKind(StrEnum):
    USER_MESSAGE = "user_message"
    CONVERSATION_SUMMARY = "conversation_summary"
    SYSTEM_EVENT = "system_event"


class MemoryCandidate(BaseModel):
    candidate_id: str
    candidate_type: MemoryCandidateType
    disposition: MemoryCandidateDisposition
    statement: str
    confidence: float = Field(ge=0.0, le=1.0)
    importance: CandidateImportance = CandidateImportance.LOW
    sensitivity: SensitivityLevel = SensitivityLevel.LOW
    requires_user_review: bool = False
    evidence_excerpt: str
    reason_codes: list[str] = Field(default_factory=list)
    detected_project_id: str | None = None
    created_from: CandidateSourceKind = CandidateSourceKind.USER_MESSAGE

    @field_validator("confidence")
    @classmethod
    def _validate_confidence(cls, value: float) -> float:
        return validate_confidence_range(value)


class MemoryCandidateBatch(BaseModel):
    extraction_version: str = EXTRACTION_VERSION
    source_kind: CandidateSourceKind = CandidateSourceKind.USER_MESSAGE
    input_summary: str
    candidates: list[MemoryCandidate] = Field(default_factory=list)
    discarded_reason_codes: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    summary_counts: dict[str, dict[str, int]] = Field(default_factory=dict)


def extract_memory_candidates_from_user_text(text: str) -> MemoryCandidateBatch:
    source = str(text or "")
    normalized = _normalize(source)
    warnings: list[str] = []
    if _contains_secret_marker(normalized):
        warnings.append("secret_like_input_redacted_in_summary")
    if _contains_sensitive_value(source):
        warnings.append("sensitive_content_suppressed")
        return MemoryCandidateBatch(
            source_kind=CandidateSourceKind.USER_MESSAGE,
            input_summary="[sensitive content suppressed]",
            candidates=[],
            discarded_reason_codes=["sensitive_content_suppressed"],
            warnings=warnings,
            summary_counts=_summary_counts([]),
        )

    candidates: list[MemoryCandidate] = []
    candidates.extend(_stable_identity_candidates(source, normalized))
    candidates.extend(_adaptive_preference_candidates(source, normalized))
    candidates.extend(_behavioral_pattern_candidates(source, normalized))
    candidates.extend(_temporal_context_candidates(source, normalized))
    candidates.extend(_project_knowledge_candidates(source, normalized))

    candidates = _dedupe_candidates(candidates)
    discarded = [] if candidates else ["no_memory_signal"]
    return MemoryCandidateBatch(
        source_kind=CandidateSourceKind.USER_MESSAGE,
        input_summary=_safe_excerpt(source, limit=MAX_INPUT_SUMMARY_CHARS),
        candidates=candidates,
        discarded_reason_codes=discarded,
        warnings=warnings,
        summary_counts=_summary_counts(candidates),
    )


def summarize_memory_candidate_batch(batch: MemoryCandidateBatch) -> dict[str, Any]:
    disposition_counts = dict(batch.summary_counts.get("by_disposition") or {})
    type_counts = dict(batch.summary_counts.get("by_type") or {})
    return {
        "extraction_version": batch.extraction_version,
        "source_kind": batch.source_kind.value,
        "candidate_count": len(batch.candidates),
        "disposition_counts": disposition_counts,
        "type_counts": type_counts,
        "review_required_count": disposition_counts.get(MemoryCandidateDisposition.REVIEW_REQUIRED.value, 0),
        "session_only_count": disposition_counts.get(MemoryCandidateDisposition.SESSION_ONLY.value, 0),
        "discarded_reason_codes": list(batch.discarded_reason_codes),
        "warnings": list(batch.warnings),
        "top_candidate_summaries": [
            {
                "candidate_id": item.candidate_id,
                "candidate_type": item.candidate_type.value,
                "disposition": item.disposition.value,
                "importance": item.importance.value,
                "sensitivity": item.sensitivity.value,
                "requires_user_review": item.requires_user_review,
                "detected_project_id": item.detected_project_id,
                "statement": _safe_excerpt(item.statement, limit=120),
                "reason_codes": item.reason_codes[:6],
            }
            for item in batch.candidates[:5]
        ],
    }


def normalize_candidate_statement(statement: str) -> str:
    safe = _collapse(_redact_unsafe_public_text(statement))
    normalized = _normalize(safe)
    aliases = (
        (
            ("ahmet", "prefer", "technical", "step"),
            "Ahmet prefers technical explanations to be clear, concrete, and step-by-step when useful.",
        ),
        (
            ("ahmet", "prefer", "concise", "direct"),
            "Ahmet prefers responses to be concise and direct.",
        ),
        (
            ("ayex-ia", "project", "backend", "finish"),
            "AYEX-IA project state update: backend completed.",
        ),
        (
            ("ayex-ia", "project", "backend", "complete"),
            "AYEX-IA project state update: backend completed.",
        ),
        (
            ("toolyflow", "project", "seo", "begin"),
            "Toolyflow project state update: SEO phase started.",
        ),
        (
            ("toolyflow", "project", "seo", "start"),
            "Toolyflow project state update: SEO phase started.",
        ),
    )
    for markers, canonical in aliases:
        if all(marker in normalized for marker in markers):
            return canonical
    return safe


def classify_candidate_type(text: str) -> MemoryCandidateType:
    normalized = _normalize(text)
    if _stable_identity_candidates(text, normalized):
        return MemoryCandidateType.STABLE_IDENTITY
    if _project_knowledge_candidates(text, normalized):
        return MemoryCandidateType.PROJECT_KNOWLEDGE
    if _adaptive_preference_candidates(text, normalized):
        return MemoryCandidateType.ADAPTIVE_PREFERENCE
    if _behavioral_pattern_candidates(text, normalized):
        return MemoryCandidateType.BEHAVIORAL_PATTERN
    if _temporal_context_candidates(text, normalized):
        return MemoryCandidateType.TEMPORAL_CONTEXT
    return MemoryCandidateType.UNKNOWN


def classify_candidate_disposition(candidate_type: MemoryCandidateType, text: str) -> MemoryCandidateDisposition:
    normalized = _normalize(text)
    if candidate_type in {
        MemoryCandidateType.STABLE_IDENTITY,
        MemoryCandidateType.BEHAVIORAL_PATTERN,
        MemoryCandidateType.PROJECT_KNOWLEDGE,
    }:
        return MemoryCandidateDisposition.REVIEW_REQUIRED
    if candidate_type == MemoryCandidateType.TEMPORAL_CONTEXT:
        if _has_any(normalized, ("bu hafta", "su siralar", "şu sıralar", "su an", "şu an")):
            return MemoryCandidateDisposition.SESSION_ONLY
        return MemoryCandidateDisposition.REVIEW_REQUIRED
    if candidate_type == MemoryCandidateType.ADAPTIVE_PREFERENCE:
        if _has_any(normalized, ("bana", "benim icin", "benim için", "daha iyi", "tercih")):
            return MemoryCandidateDisposition.REVIEW_REQUIRED
        return MemoryCandidateDisposition.SESSION_ONLY
    return MemoryCandidateDisposition.DISCARD


def _stable_identity_candidates(source: str, normalized: str) -> list[MemoryCandidate]:
    candidates: list[MemoryCandidate] = []
    if _has_any(
        normalized,
        (
            "bana ayex diye hitap et",
            "bana ayex de",
            "ayex diye hitap",
            "bana ayex diyebilirsin",
            "hitap ederken ayex de",
        ),
    ):
        candidates.append(
            _candidate(
                MemoryCandidateType.STABLE_IDENTITY,
                MemoryCandidateDisposition.REVIEW_REQUIRED,
                "Ahmet prefers being addressed as Ayex.",
                source,
                confidence=0.9,
                importance=CandidateImportance.HIGH,
                sensitivity=SensitivityLevel.LOW,
                reason_codes=["explicit_addressing_preference", "stable_identity_candidate"],
            )
        )
    if _has_any(normalized, ("bana ahmetim de", "ahmetim diye hitap", "ahmetim diyebilirsin")):
        candidates.append(
            _candidate(
                MemoryCandidateType.STABLE_IDENTITY,
                MemoryCandidateDisposition.REVIEW_REQUIRED,
                "Ahmet likes being addressed as Ahmetim in warm contexts.",
                source,
                confidence=0.85,
                importance=CandidateImportance.MEDIUM,
                sensitivity=SensitivityLevel.LOW,
                reason_codes=["explicit_addressing_preference", "stable_identity_candidate"],
            )
        )
    if _has_any(normalized, ("benim adim ahmet", "benim adım ahmet", "adim ahmet", "adım ahmet", "ismim ahmet")):
        candidates.append(
            _candidate(
                MemoryCandidateType.STABLE_IDENTITY,
                MemoryCandidateDisposition.REVIEW_REQUIRED,
                "The user stated that their name is Ahmet.",
                source,
                confidence=0.94,
                importance=CandidateImportance.HIGH,
                sensitivity=SensitivityLevel.LOW,
                reason_codes=["explicit_name", "stable_identity_candidate"],
            )
        )
    amasya_match = re.search(r"\bben\s+amasya'?da\s+yasiyorum\b|\bben\s+amasya'?da\s+yaşıyorum\b", normalized)
    if amasya_match:
        candidates.append(
            _candidate(
                MemoryCandidateType.STABLE_IDENTITY,
                MemoryCandidateDisposition.REVIEW_REQUIRED,
                "Ahmet stated that he lives in Amasya.",
                source,
                confidence=0.88,
                importance=CandidateImportance.MEDIUM,
                sensitivity=SensitivityLevel.MEDIUM,
                reason_codes=["explicit_life_fact", "stable_identity_candidate"],
            )
        )
    return candidates


def _adaptive_preference_candidates(source: str, normalized: str) -> list[MemoryCandidate]:
    step_markers = (
        "adim adim",
        "adım adım",
        "adimlarla",
        "adımlarla",
        "net anlat",
        "net konus",
        "net konuş",
        "teknik ama acik",
        "teknik ama açık",
        "sonuc gormek",
        "sonuç görmek",
        "yuzeysel de olma",
        "yüzeysel de olma",
    )
    concise_markers = (
        "kisa ve net",
        "kısa ve net",
        "oz ve net",
        "öz ve net",
        "dogrudan cevap",
        "doğrudan cevap",
        "fazla uzatma",
    )
    detailed_markers = (
        "detayli anlat",
        "detaylı anlat",
        "derinlemesine anlat",
        "yuzeysel olma",
        "yüzeysel olma",
    )
    if not _has_any(normalized, (*step_markers, *concise_markers, *detailed_markers)):
        return []
    durable = _has_any(normalized, ("bana", "benim icin", "benim için", "daha iyi", "tercih", "istiyorum"))
    disposition = MemoryCandidateDisposition.REVIEW_REQUIRED if durable else MemoryCandidateDisposition.SESSION_ONLY
    if _has_any(normalized, step_markers):
        statement = "Ahmet prefers technical explanations to be clear, concrete, and step-by-step when useful."
        reason_code = "technical_explanation_preference"
    elif _has_any(normalized, concise_markers):
        statement = "Ahmet prefers responses to be concise and direct."
        reason_code = "concise_response_preference"
    else:
        statement = "Ahmet prefers thorough explanations when the topic is complex."
        reason_code = "detailed_explanation_preference"
    return [
        _candidate(
            MemoryCandidateType.ADAPTIVE_PREFERENCE,
            disposition,
            statement,
            source,
            confidence=0.72 if durable else 0.58,
            importance=CandidateImportance.MEDIUM,
            sensitivity=SensitivityLevel.LOW,
            reason_codes=["working_preference_signal", reason_code],
        )
    ]


def _behavioral_pattern_candidates(source: str, normalized: str) -> list[MemoryCandidate]:
    if not _has_any(
        normalized,
        (
            "uzun altyapi",
            "uzun altyapı",
            "somut sonuc gormeyince",
            "somut sonuç görmeyince",
            "motivasyonum dusuyor",
            "motivasyonum düşüyor",
            "cok faza bolununce",
            "çok faza bölününce",
            "yoruluyorum",
            "sikiliyorum",
            "sıkılıyorum",
        ),
    ):
        return []
    return [
        _candidate(
            MemoryCandidateType.BEHAVIORAL_PATTERN,
            MemoryCandidateDisposition.REVIEW_REQUIRED,
            "Hypothesis: long infrastructure phases without visible outcomes may reduce Ahmet's motivation.",
            source,
            confidence=0.56,
            importance=CandidateImportance.MEDIUM,
            sensitivity=SensitivityLevel.MEDIUM,
            reason_codes=["reflective_self_observation", "behavioral_pattern_hypothesis", "review_required"],
        )
    ]


def _temporal_context_candidates(source: str, normalized: str) -> list[MemoryCandidate]:
    if not _has_any(normalized, ("bu hafta", "su siralar", "şu sıralar", "su an", "şu an", "donemdeyim", "dönemdeyim", "mezuniyet donemindeyim", "mezuniyet dönemindeyim")):
        return []
    statement = "Ahmet described a current time-bound working/life context."
    if "mezuniyet" in normalized:
        statement = "Ahmet described being in a graduation-related period."
    elif _detect_project_id(normalized):
        statement = "Ahmet described a current time-bound project context."
    return [
        _candidate(
            MemoryCandidateType.TEMPORAL_CONTEXT,
            classify_candidate_disposition(MemoryCandidateType.TEMPORAL_CONTEXT, source),
            statement,
            source,
            confidence=0.62,
            importance=CandidateImportance.MEDIUM,
            sensitivity=SensitivityLevel.MEDIUM if "mezuniyet" in normalized else SensitivityLevel.LOW,
            reason_codes=["temporal_context_signal", "time_bound"],
            detected_project_id=_detect_project_id(normalized),
        )
    ]


def _project_knowledge_candidates(source: str, normalized: str) -> list[MemoryCandidate]:
    project_id = _detect_project_id(normalized)
    if not project_id:
        return []
    if not _has_any(
        normalized,
        (
            "gectik",
            "geçtik",
            "geciyoruz",
            "geçiyoruz",
            "bitti",
            "tamamlandi",
            "tamamlandı",
            "basladik",
            "başladık",
            "phase",
            "faz",
            "seo",
            "backend",
            "memory",
            "karar verdik",
            "kararlastirdik",
            "kararlaştırdık",
            "decided",
            "kullanacagiz",
            "kullanacağız",
            "sectik",
            "seçtik",
        ),
    ):
        return []
    decision_signal = _has_any(
        normalized,
        ("karar verdik", "kararlastirdik", "kararlaştırdık", "decided", "kullanacagiz", "kullanacağız", "sectik", "seçtik"),
    )
    reason_codes = ["project_state_signal", "project_id_detected", "review_required"]
    if decision_signal:
        reason_codes.insert(1, "project_decision_signal")
    return [
        _candidate(
            MemoryCandidateType.PROJECT_KNOWLEDGE,
            MemoryCandidateDisposition.REVIEW_REQUIRED,
            _project_statement(project_id, normalized),
            source,
            confidence=0.74,
            importance=CandidateImportance.HIGH if project_id == "ayex-ia" else CandidateImportance.MEDIUM,
            sensitivity=SensitivityLevel.LOW,
            reason_codes=reason_codes,
            detected_project_id=project_id,
        )
    ]


def _project_statement(project_id: str, normalized: str) -> str:
    display = {
        "ayex-ia": "AYEX-IA",
        "vadetakip": "VadeTakip",
        "toolyflow": "Toolyflow",
        "mindbloom": "MindBloom",
        "hal": "HAL",
    }.get(project_id, project_id)
    decision_signal = _has_any(
        normalized,
        ("karar verdik", "kararlastirdik", "kararlaştırdık", "decided", "kullanacagiz", "kullanacağız", "sectik", "seçtik"),
    )
    if decision_signal:
        if "sqlite" in normalized:
            return f"{display} project decision: SQLite is the canonical state store."
        if _has_any(normalized, ("local-first", "local first", "yerel oncelikli", "yerel öncelikli")):
            return f"{display} project decision: local-first operation is required."
        if _has_any(normalized, ("onay", "approval")):
            return f"{display} project decision: persistent mutations require explicit approval."
        return f"{display} project decision recorded."
    if "seo" in normalized:
        return f"{display} project state update: SEO phase started."
    if "backend" in normalized and _has_any(normalized, ("bitti", "tamamlandi", "tamamlandı")):
        return f"{display} project state update: backend completed."
    if "memory" in normalized:
        return f"{display} project state update: memory phase started."
    if _has_any(normalized, ("gectik", "geçtik", "geciyoruz", "geçiyoruz")):
        return f"{display} project state update: phase transition stated."
    return f"{display} project state update stated."


def _candidate(
    candidate_type: MemoryCandidateType,
    disposition: MemoryCandidateDisposition,
    statement: str,
    source: str,
    *,
    confidence: float,
    importance: CandidateImportance,
    sensitivity: SensitivityLevel,
    reason_codes: list[str],
    detected_project_id: str | None = None,
) -> MemoryCandidate:
    safe_statement = normalize_candidate_statement(statement)
    return MemoryCandidate(
        candidate_id=_candidate_id(candidate_type, safe_statement, detected_project_id),
        candidate_type=candidate_type,
        disposition=disposition,
        statement=safe_statement,
        confidence=confidence,
        importance=importance,
        sensitivity=sensitivity,
        requires_user_review=disposition == MemoryCandidateDisposition.REVIEW_REQUIRED,
        evidence_excerpt=_safe_excerpt(source),
        reason_codes=reason_codes,
        detected_project_id=detected_project_id,
        created_from=CandidateSourceKind.USER_MESSAGE,
    )


def _candidate_id(candidate_type: MemoryCandidateType, statement: str, project_id: str | None) -> str:
    raw = f"{candidate_type.value}|{project_id or ''}|{statement}".encode("utf-8")
    digest = hashlib.sha256(raw).hexdigest()[:12]
    return f"memcand_{digest}"


def _dedupe_candidates(candidates: list[MemoryCandidate]) -> list[MemoryCandidate]:
    seen: set[str] = set()
    out: list[MemoryCandidate] = []
    for candidate in candidates:
        if candidate.candidate_id in seen:
            continue
        seen.add(candidate.candidate_id)
        out.append(candidate)
    return out


def _summary_counts(candidates: list[MemoryCandidate]) -> dict[str, dict[str, int]]:
    by_disposition: dict[str, int] = {}
    by_type: dict[str, int] = {}
    for candidate in candidates:
        by_disposition[candidate.disposition.value] = by_disposition.get(candidate.disposition.value, 0) + 1
        by_type[candidate.candidate_type.value] = by_type.get(candidate.candidate_type.value, 0) + 1
    return {"by_disposition": by_disposition, "by_type": by_type}


def _detect_project_id(normalized: str) -> str | None:
    if _has_any(normalized, ("ayex-ia", "ayex ia", "ayexia")):
        return "ayex-ia"
    if "vadetakip" in normalized:
        return "vadetakip"
    if "toolyflow" in normalized:
        return "toolyflow"
    if "mindbloom" in normalized:
        return "mindbloom"
    if re.search(r"\bhal\b", normalized):
        return "hal"
    return None


def _safe_excerpt(value: str, *, limit: int = MAX_EVIDENCE_EXCERPT_CHARS) -> str:
    text = _collapse(_redact_unsafe_public_text(value))
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)] + "…"


def _redact_unsafe_public_text(value: str) -> str:
    text = str(value or "")
    text = re.sub(r"(/Users|/home|/var|/tmp|~/)[^\s]+", "[path]", text)
    text = re.sub(r"(?i)(authorization:\s*bearer\s+)[^\s]+", r"\1[redacted]", text)
    text = re.sub(r"(?i)(api[_-]?key|token|password|secret)\s*[:=]\s*[^\s]+", r"\1=[redacted]", text)
    text = text.replace(".env", "[env_file]")
    return text


def _contains_sensitive_value(value: str) -> bool:
    text = str(value or "")
    patterns = (
        r"(?i)authorization\s*:\s*bearer\s+[^\s]{4,}",
        r"(?i)(?:api[_-]?key|access[_-]?token|refresh[_-]?token|token|password|passwd|pass|secret|jwt[_-]?secret)\s*[:=]\s*[^\s]{4,}",
        r"(?i)-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
        r"\bsk-[A-Za-z0-9_-]{12,}\b",
    )
    return any(re.search(pattern, text) for pattern in patterns)


def _contains_secret_marker(normalized: str) -> bool:
    return any(marker in normalized for marker in ("token", "api_key", "apikey", "password", "secret", ".env", "authorization:"))


def _collapse(value: str) -> str:
    return " ".join(str(value or "").split())


def _normalize(value: str) -> str:
    table = str.maketrans({"İ": "i", "I": "i", "ı": "i", "Ş": "s", "ş": "s", "Ğ": "g", "ğ": "g", "Ü": "u", "ü": "u", "Ö": "o", "ö": "o", "Ç": "c", "ç": "c"})
    return _collapse(str(value or "").translate(table).lower())


def _has_any(text: str, needles: tuple[str, ...]) -> bool:
    normalized = _normalize(text)
    return any(_normalize(needle) in normalized for needle in needles)
