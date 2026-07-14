from __future__ import annotations

import pytest
from pydantic import ValidationError

from backend.src.context_engine.candidates import (
    CandidateImportance,
    MemoryCandidate,
    MemoryCandidateDisposition,
    MemoryCandidateType,
    classify_candidate_disposition,
    classify_candidate_type,
    extract_memory_candidates_from_user_text,
    normalize_candidate_statement,
    summarize_memory_candidate_batch,
)


def _candidate_of_type(text: str, candidate_type: MemoryCandidateType):
    batch = extract_memory_candidates_from_user_text(text)
    return next(candidate for candidate in batch.candidates if candidate.candidate_type == candidate_type)


def test_explicit_addressing_preference_becomes_stable_identity_review_candidate():
    candidate = _candidate_of_type("Bana Ayex diye hitap et.", MemoryCandidateType.STABLE_IDENTITY)

    assert candidate.disposition == MemoryCandidateDisposition.REVIEW_REQUIRED
    assert candidate.requires_user_review is True
    assert candidate.confidence >= 0.85
    assert candidate.importance == CandidateImportance.HIGH
    assert "Ayex" in candidate.statement
    assert "explicit_addressing_preference" in candidate.reason_codes


def test_step_by_step_technical_preference_becomes_adaptive_preference():
    candidate = _candidate_of_type(
        "Teknik işlerde bana adım adım ve net anlatım daha iyi geliyor.",
        MemoryCandidateType.ADAPTIVE_PREFERENCE,
    )

    assert candidate.disposition == MemoryCandidateDisposition.REVIEW_REQUIRED
    assert candidate.requires_user_review is True
    assert candidate.confidence >= 0.7
    assert "step-by-step" in candidate.statement
    assert "technical_explanation_preference" in candidate.reason_codes


def test_behavioral_pattern_is_review_required_moderate_confidence():
    candidate = _candidate_of_type(
        "Uzun altyapı fazlarında somut sonuç görmeyince motivasyonum düşüyor.",
        MemoryCandidateType.BEHAVIORAL_PATTERN,
    )

    assert candidate.disposition == MemoryCandidateDisposition.REVIEW_REQUIRED
    assert candidate.requires_user_review is True
    assert 0.4 <= candidate.confidence <= 0.7
    assert candidate.sensitivity == "medium"
    assert "Hypothesis:" in candidate.statement
    assert "behavioral_pattern_hypothesis" in candidate.reason_codes


def test_current_ayex_memory_phase_creates_temporal_and_project_candidates():
    batch = extract_memory_candidates_from_user_text("Şu sıralar AYEX-IA’da memory phase’e geçiyoruz.")
    types = {candidate.candidate_type for candidate in batch.candidates}

    assert MemoryCandidateType.TEMPORAL_CONTEXT in types
    assert MemoryCandidateType.PROJECT_KNOWLEDGE in types
    project_candidate = next(candidate for candidate in batch.candidates if candidate.candidate_type == MemoryCandidateType.PROJECT_KNOWLEDGE)
    assert project_candidate.detected_project_id == "ayex-ia"
    assert "memory phase" in project_candidate.statement


def test_toolyflow_project_statement_detects_project_id():
    candidate = _candidate_of_type("Toolyflow’da SEO’ya geçtik.", MemoryCandidateType.PROJECT_KNOWLEDGE)

    assert candidate.detected_project_id == "toolyflow"
    assert candidate.disposition == MemoryCandidateDisposition.REVIEW_REQUIRED
    assert "SEO phase started" in candidate.statement


def test_generic_command_produces_no_meaningful_candidate():
    batch = extract_memory_candidates_from_user_text("Git diff komutunu ver.")

    assert batch.candidates == []
    assert batch.discarded_reason_codes == ["no_memory_signal"]
    summary = summarize_memory_candidate_batch(batch)
    assert summary["candidate_count"] == 0


def test_evidence_excerpt_is_capped_and_safe():
    text = "Bana Ayex diye hitap et. " + ("çok uzun metin " * 40)
    candidate = _candidate_of_type(text, MemoryCandidateType.STABLE_IDENTITY)

    assert len(candidate.evidence_excerpt) <= 120
    assert candidate.evidence_excerpt.endswith("…")


def test_summaries_do_not_leak_absolute_paths_or_oversized_raw_text():
    text = "Teknik işlerde bana adım adım anlat. /Users/ayexdws/secret/project " + ("raw " * 80)
    batch = extract_memory_candidates_from_user_text(text)
    summary = summarize_memory_candidate_batch(batch)
    blob = str(summary)

    assert "/Users/" not in blob
    assert "ayexdws/secret" not in blob
    assert "raw raw raw raw raw raw raw raw raw raw raw raw raw raw raw raw raw raw raw raw" not in blob


def test_confidence_validates_range():
    with pytest.raises(ValidationError):
        MemoryCandidate(
            candidate_id="bad",
            candidate_type="unknown",
            disposition="discard",
            statement="bad",
            confidence=1.2,
            evidence_excerpt="bad",
        )


def test_no_mutation_of_input_text_or_external_state():
    text = "Toolyflow’da SEO’ya geçtik."
    before = text[:]

    first = extract_memory_candidates_from_user_text(text)
    second = extract_memory_candidates_from_user_text(text)

    assert text == before
    assert first.model_dump(mode="json") == second.model_dump(mode="json")


def test_secret_like_input_is_redacted_in_summary_and_warned():
    batch = extract_memory_candidates_from_user_text("Bana Ayex diye hitap et. token=abc123 .env")
    summary = summarize_memory_candidate_batch(batch)
    blob = str(summary)

    assert "secret_like_input_redacted_in_summary" in batch.warnings
    assert "sensitive_content_suppressed" in batch.warnings
    assert batch.candidates == []
    assert batch.discarded_reason_codes == ["sensitive_content_suppressed"]
    assert "abc123" not in blob
    assert ".env" not in blob


def test_helper_classifiers_are_deterministic():
    assert classify_candidate_type("Toolyflow’da SEO’ya geçtik.") == MemoryCandidateType.PROJECT_KNOWLEDGE
    assert (
        classify_candidate_disposition(MemoryCandidateType.ADAPTIVE_PREFERENCE, "bana adım adım anlat")
        == MemoryCandidateDisposition.REVIEW_REQUIRED
    )
    assert normalize_candidate_statement("  /Users/ayexdws/x  token=abc  ") == "[path] token=[redacted]"


def test_duplicate_equivalent_addressing_phrasing_keeps_stable_candidate_id():
    first = _candidate_of_type("Bana Ayex diye hitap et.", MemoryCandidateType.STABLE_IDENTITY)
    second = _candidate_of_type("Hitap ederken Ayex de.", MemoryCandidateType.STABLE_IDENTITY)

    assert first.statement == second.statement
    assert first.candidate_id == second.candidate_id


def test_duplicate_equivalent_preference_phrasing_keeps_stable_candidate_id():
    first = _candidate_of_type("Bana kısa ve net cevap ver.", MemoryCandidateType.ADAPTIVE_PREFERENCE)
    second = _candidate_of_type("Cevapların öz ve net olmasını tercih ediyorum.", MemoryCandidateType.ADAPTIVE_PREFERENCE)

    assert first.statement == "Ahmet prefers responses to be concise and direct."
    assert first.statement == second.statement
    assert first.candidate_id == second.candidate_id


def test_project_decision_variants_map_to_same_project_scoped_candidate():
    first = _candidate_of_type("AYEX-IA için SQLite kullanmaya karar verdik.", MemoryCandidateType.PROJECT_KNOWLEDGE)
    second = _candidate_of_type("AYEX IA'da SQLite kullanacağız.", MemoryCandidateType.PROJECT_KNOWLEDGE)

    assert first.detected_project_id == "ayex-ia"
    assert first.statement == "AYEX-IA project decision: SQLite is the canonical state store."
    assert first.statement == second.statement
    assert first.candidate_id == second.candidate_id
    assert "project_decision_signal" in first.reason_codes


def test_profile_name_signal_has_deterministic_stable_identity_mapping():
    candidate = _candidate_of_type("Benim adım Ahmet.", MemoryCandidateType.STABLE_IDENTITY)

    assert candidate.statement == "The user stated that their name is Ahmet."
    assert candidate.disposition == MemoryCandidateDisposition.REVIEW_REQUIRED
    assert classify_candidate_type("İsmim Ahmet.") == MemoryCandidateType.STABLE_IDENTITY


def test_sensitive_content_suppression_does_not_emit_otherwise_valid_candidate():
    batch = extract_memory_candidates_from_user_text(
        "Bana kısa ve net cevap ver. authorization: Bearer placeholder-sensitive-value"
    )

    assert batch.candidates == []
    assert batch.input_summary == "[sensitive content suppressed]"
    assert batch.discarded_reason_codes == ["sensitive_content_suppressed"]


def test_normalized_statement_alias_keeps_review_fingerprint_compatible():
    current = "Ahmet prefers technical explanations to be clear, concrete, and step-by-step when useful."
    legacy_equivalent = "Ahmet prefers technical guidance to be clear and step by step."

    assert normalize_candidate_statement(legacy_equivalent) == normalize_candidate_statement(current)
