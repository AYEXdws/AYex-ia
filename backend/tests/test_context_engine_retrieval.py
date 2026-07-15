from __future__ import annotations

import copy
import json

from backend.src.context_engine.bootstrap import load_default_seed_context_bundle
from backend.src.context_engine.models import AdaptivePreferenceItem, ContextApprovalStatus, StableIdentityItem
from backend.src.context_engine.retrieval import (
    ContextRetrievalRequest,
    RetrievalDomain,
    RetrievalIntent,
    infer_retrieval_domains,
    infer_retrieval_intent,
    retrieve_context,
    summarize_context_packet,
)


def _seed_bundle():
    return load_default_seed_context_bundle()


def test_intent_inference_for_core_intents():
    assert infer_retrieval_intent("Ben neden böyle çalışıyorum?") == RetrievalIntent.SELF_UNDERSTANDING
    assert infer_retrieval_intent("Şu an AYEX-IA projesinde neredeyiz?") == RetrievalIntent.PROJECT_STATUS
    assert infer_retrieval_intent("Neden ChatGPT yerine AYEX-IA?") == RetrievalIntent.PRODUCT_VISION
    assert infer_retrieval_intent("Teknik olarak adım adım nasıl yapacağız?") == RetrievalIntent.TECHNICAL_EXECUTION
    assert infer_retrieval_intent("Sırada ne var?") == RetrievalIntent.PROJECT_STRATEGY
    assert infer_retrieval_intent("selam") == RetrievalIntent.GENERAL_CONTEXT
    assert infer_retrieval_intent("") == RetrievalIntent.UNKNOWN


def test_domain_inference():
    assert infer_retrieval_domains("Ben kimim?", intent=RetrievalIntent.SELF_UNDERSTANDING) == [
        RetrievalDomain.IDENTITY,
        RetrievalDomain.PREFERENCE,
        RetrievalDomain.BEHAVIORAL_PATTERN,
        RetrievalDomain.TEMPORAL,
    ]
    assert RetrievalDomain.PROJECT in infer_retrieval_domains("Şu an projede neredeyiz?", intent=RetrievalIntent.PROJECT_STATUS)
    assert RetrievalDomain.WORKSPACE in infer_retrieval_domains("Şu an projede neredeyiz?", intent=RetrievalIntent.PROJECT_STATUS)
    assert RetrievalDomain.PREFERENCE in infer_retrieval_domains("Teknik plan", intent=RetrievalIntent.TECHNICAL_EXECUTION)


def test_project_query_retrieves_project_but_excludes_candidate_temporal_item():
    packet = retrieve_context(_seed_bundle(), ContextRetrievalRequest(query="Şu an AYEX-IA projesinde neredeyiz?"))

    assert packet.intent == RetrievalIntent.PROJECT_STATUS
    assert "ayex-ia" in packet.project_ids_included
    assert any(item.domain == RetrievalDomain.PROJECT and item.item_id == "ayex-ia" for item in packet.items)
    assert all(item.domain != RetrievalDomain.TEMPORAL for item in packet.items)
    assert "unapproved_durable_context_excluded" in packet.retrieval_notes


def test_product_vision_query_retrieves_product_thesis_or_decision_context():
    packet = retrieve_context(_seed_bundle(), ContextRetrievalRequest(query="Beni ChatGPT yerine AYEX-IA kullanmaya itecek temel fark ne?"))
    summaries = " ".join(item.summary for item in packet.items)

    assert packet.intent == RetrievalIntent.PRODUCT_VISION
    assert any(item.domain == RetrievalDomain.PROJECT for item in packet.items)
    assert "generic chat" in summaries or "Context Engine" in summaries
    assert "phase=context_engine_v0" not in summaries


def test_self_understanding_query_excludes_candidate_behavioral_pattern():
    packet = retrieve_context(_seed_bundle(), ContextRetrievalRequest(query="Ben bu uzun altyapı işlerinden neden bu kadar sıkıldım?"))

    assert packet.intent == RetrievalIntent.SELF_UNDERSTANDING
    assert packet.candidate_pattern_count == 0
    assert "candidate_behavioral_patterns_excluded_from_durable_context" in packet.retrieval_notes
    assert all(item.domain != RetrievalDomain.BEHAVIORAL_PATTERN for item in packet.items)


def test_behavioral_candidates_excluded_for_general_project_query_by_default():
    packet = retrieve_context(_seed_bundle(), ContextRetrievalRequest(query="AYEX-IA projesinde neredeyiz?"))

    assert packet.candidate_pattern_count == 0
    assert all(item.domain != RetrievalDomain.BEHAVIORAL_PATTERN for item in packet.items)


def test_technical_execution_query_retrieves_preferences_and_project_next_focus():
    bundle = _seed_bundle()
    bundle.preference_items[0].approval_status = ContextApprovalStatus.APPROVED
    packet = retrieve_context(bundle, ContextRetrievalRequest(query="Teknik olarak sırada neyi yapmalıyız?"))

    assert packet.intent == RetrievalIntent.TECHNICAL_EXECUTION
    assert any(item.domain == RetrievalDomain.PREFERENCE for item in packet.items)
    project_items = [item for item in packet.items if item.domain == RetrievalDomain.PROJECT]
    assert project_items
    assert all("context_engine_v0" not in item.summary for item in project_items)
    assert all("next=seed context" not in item.summary for item in project_items)


def test_max_items_cap_enforced():
    packet = retrieve_context(_seed_bundle(), ContextRetrievalRequest(query="AYEX-IA proje teknik plan vizyon", max_items=2))

    assert 0 < len(packet.items) <= 2


def test_ranking_prefers_approved_fresh_directly_relevant_items():
    bundle = _seed_bundle()
    approved = StableIdentityItem(
        context_id="identity-approved-ranking",
        statement="AYEX-IA has an approved ranking signal.",
        confidence=0.5,
        sensitivity="low",
        evidence_refs=[],
        created_at="2026-05-20T00:00:00Z",
        approval_status="approved",
        freshness_state="fresh",
        decay_policy={"mode": "slow", "half_life_days": 365, "revalidation_required": False},
        category="product_principle",
    )
    candidate = StableIdentityItem(
        context_id="identity-candidate-ranking",
        statement="AYEX-IA has a candidate ranking signal.",
        confidence=1.0,
        sensitivity="low",
        evidence_refs=[],
        created_at="2026-05-20T00:00:00Z",
        approval_status="candidate",
        freshness_state="unknown",
        decay_policy={"mode": "slow", "half_life_days": 365, "revalidation_required": False},
        category="product_principle",
    )
    bundle.identity_items = [candidate, approved]

    packet = retrieve_context(bundle, ContextRetrievalRequest(query="Ben ranking signal konusunda kimim?", max_items=2))

    assert packet.items[0].item_id == "identity-approved-ranking"
    assert all(item.item_id != "identity-candidate-ranking" for item in packet.items)


def test_unknown_query_returns_safe_packet_no_crash():
    packet = retrieve_context(_seed_bundle(), ContextRetrievalRequest(query="", max_items=4))

    assert packet.intent == RetrievalIntent.UNKNOWN
    assert packet.items == []
    assert "no_relevant_context_found" in packet.retrieval_notes


def test_summaries_exclude_raw_evidence_excerpts_and_absolute_paths(tmp_path):
    packet = retrieve_context(_seed_bundle(), ContextRetrievalRequest(query="AYEX-IA projesinde neredeyiz?"))
    rendered = json.dumps(summarize_context_packet(packet), ensure_ascii=False)

    assert "excerpt_ref" not in rendered
    assert "preferred names: Ayex" not in rendered
    assert str(tmp_path) not in rendered
    assert "/Users/" not in rendered


def test_summarize_context_packet_is_compact_and_safe():
    packet = retrieve_context(_seed_bundle(), ContextRetrievalRequest(query="Teknik olarak sırada neyi yapmalıyız?", max_items=3))
    summary = summarize_context_packet(packet)

    assert summary["retrieval_version"] == "v0"
    assert summary["item_count"] <= 3
    assert "summary_counts" in summary
    assert all("evidence_refs" not in item for item in summary["items"])


def test_retrieval_does_not_mutate_input_bundle():
    bundle = _seed_bundle()
    before = bundle.model_dump(mode="json")

    retrieve_context(bundle, ContextRetrievalRequest(query="AYEX-IA projesinde neredeyiz?"))

    assert bundle.model_dump(mode="json") == before


def test_include_candidate_patterns_flag_allows_pattern_for_non_self_query():
    packet = retrieve_context(
        _seed_bundle(),
        ContextRetrievalRequest(query="AYEX-IA proje stratejisi", include_candidate_patterns=True),
    )

    assert packet.candidate_pattern_count == 0
    assert all(item.domain != RetrievalDomain.BEHAVIORAL_PATTERN for item in packet.items)
    assert "unapproved_durable_context_excluded" in packet.retrieval_notes


def test_preference_retrieval_uses_safe_short_summary():
    bundle = _seed_bundle()
    long_statement = "x" * 400
    bundle.preference_items.append(
        AdaptivePreferenceItem(
            context_id="pref-long",
            statement=long_statement,
            confidence=0.8,
            sensitivity="low",
            evidence_refs=[],
            created_at="2026-05-20T00:00:00Z",
            approval_status="approved",
            freshness_state="fresh",
            decay_policy={"mode": "moderate", "half_life_days": 30, "revalidation_required": True},
            category="working_preference",
        )
    )

    packet = retrieve_context(bundle, ContextRetrievalRequest(query="teknik plan", max_items=20))
    long_item = next(item for item in packet.items if item.item_id == "pref-long")

    assert len(long_item.summary) <= 180
    assert long_item.summary.endswith("…")


def test_candidate_seed_entries_are_never_returned_as_durable_facts():
    bundle = _seed_bundle()
    candidate_ids = {
        item.context_id
        for items in (
            bundle.identity_items,
            bundle.preference_items,
            bundle.behavioral_patterns,
            bundle.temporal_context,
        )
        for item in items
        if item.approval_status == "candidate"
    }

    packet = retrieve_context(
        bundle,
        ContextRetrievalRequest(query="Ben kimim ve AYEX-IA teknik planinda sirada ne var?", max_items=50),
    )

    assert candidate_ids
    assert candidate_ids.isdisjoint(item.item_id for item in packet.items)
    assert all(item.approval_status != "candidate" for item in packet.items)


def test_legacy_seed_phase_is_rendered_as_unknown_not_current_reality():
    packet = retrieve_context(
        _seed_bundle(),
        ContextRetrievalRequest(query="AYEX-IA projesinde neredeyiz?", max_items=20),
    )

    project = next(item for item in packet.items if item.domain == RetrievalDomain.PROJECT)
    assert "phase=unknown" in project.summary
    assert "context_engine_v0" not in project.summary
    assert "next=seed context" not in project.summary
    assert "Context seed and bootstrap loaders" not in project.summary
    assert "Memory candidate review pipeline" not in project.summary


def test_project_id_hint_boosts_project_and_workspace():
    packet = retrieve_context(
        _seed_bundle(),
        ContextRetrievalRequest(query="sırada ne var", project_id_hint="ayex-ia", max_items=5),
    )

    assert any("project_id_hint_match" in item.reason_codes for item in packet.items)
    assert "ayex-ia" in packet.project_ids_included
