from __future__ import annotations

from types import SimpleNamespace

from backend.src.services.query_context import (
    MessageUnderstanding,
    build_answer_specificity_policy,
    build_query_context,
    build_response_policy,
    classify_message_v0,
    detect_response_mode,
    response_quality_violations,
)
from backend.src.services.intent_router import classify_chat_intent


def test_detect_response_mode_marks_live_inventory_queries():
    out = detect_response_mode(
        "su an elinde hangi canli veriler var",
        intent_category="chat",
        response_style="normal",
    )

    assert out == "inventory"


def test_detect_response_mode_marks_market_decision_queries():
    out = detect_response_mode(
        "1 ay icin hangi coin daha mantikli",
        intent_category="market",
        response_style="brief",
    )

    assert out == "decision"


def test_detect_response_mode_marks_analysis_queries():
    out = detect_response_mode(
        "bu sistemi stratejik olarak analiz et ve riskleri cikar",
        intent_category="agent_task",
        response_style="deep",
    )

    assert out == "analysis"


def test_detect_response_mode_marks_conversation_repair_queries():
    out = detect_response_mode(
        "bu ia cevapları beni tatmin etmiyor, çok yapay geliyor",
        intent_category="chat",
        response_style="normal",
    )

    assert out == "conversation_repair"


def test_response_policy_for_conversation_repair_prioritizes_human_reply():
    out = build_response_policy(
        "cevaplar iyi değil, yapay geliyor ve kafam karışıyor",
        intent_category="chat",
        response_style="normal",
        response_mode="conversation_repair",
        profile_data={},
        include_intel=False,
    )

    assert "conversation repair" in out
    assert "Savunmaya gecme" in out
    assert "rapor yazma" in out
    assert "steril kaliplar" in out
    assert "endpoint" in out


def test_classify_message_v0_project_next_step_question():
    out = classify_message_v0("Son yaptığımız teknik iş neydi ve sıradaki en mantıklı adım ne?")

    assert out.domain == "project"
    assert out.intent == "next_step"
    assert out.mode == "project_work"
    assert out.confidence >= 0.7


def test_classify_message_v0_project_status_question():
    out = classify_message_v0("AYEX-IA şu an hangi aşamada?")

    assert out.domain == "project"
    assert out.intent == "project_status"
    assert out.mode == "project_work"


def test_classify_message_v0_project_status_expanded_triggers():
    for text in (
        "Bugünkü ilerleme ne durumda?",
        "İlerlemeyi özetle",
        "Teknik olarak özetle",
    ):
        out = classify_message_v0(text)

        assert out.domain == "project"
        assert out.intent == "project_status"
        assert out.mode == "project_work"


def test_classify_message_v0_project_next_step_expanded_triggers():
    for text in (
        "Ne eksik?",
        "Eksikler neler?",
        "Fazına geçmeden önce ne yapmalıyız?",
        "Neyi doğrulamalıyız?",
        "Doğrulamamız gereken şeyler ne?",
        "Geçmeden önce son kontrol ne?",
    ):
        out = classify_message_v0(text)

        assert out.domain == "project"
        assert out.intent == "next_step"
        assert out.mode == "project_work"


def test_classify_message_v0_memory_relevance_verification_prompt_is_project_work():
    out = classify_message_v0("Memory relevance fazını doğrulamak için kontrol listesi çıkar. Madde madde ve teknik olsun.")

    assert out.domain == "project"
    assert out.intent == "next_step"
    assert out.mode == "project_work"


def test_classify_message_v0_memory_relevance_before_phase_prompt_is_project_work():
    out = classify_message_v0("Memory relevance fazına geçmeden önce neyi doğrulamalıyız?")

    assert out.domain == "project"
    assert out.mode == "project_work"


def test_classify_message_v0_coin_decision_is_not_project_work():
    out = classify_message_v0("1 ay için hangi coin en mantıklı?")

    assert out.domain != "project"
    assert out.intent == "decision"
    assert out.mode != "project_work"


def test_legacy_message_understanding_is_derived_from_typed_decision():
    decision = classify_chat_intent("AYEX-IA için sıradaki mantıklı adım ne?")
    out = classify_message_v0("ignored legacy text", decision=decision)

    assert decision.mode == "project_work"
    assert decision.intent == "next_step"
    assert out.domain == decision.domain
    assert out.intent == decision.intent
    assert out.mode == "project_work"
    assert out.confidence == decision.confidence
    assert out.reasons == decision.reasons


def test_build_answer_specificity_policy_for_project_work_intents():
    for intent in ("next_step", "project_status", "explanation"):
        out = build_answer_specificity_policy(
            MessageUnderstanding(
                domain="project",
                intent=intent,
                mode="project_work",
                confidence=0.9,
                reasons=("test",),
            )
        )

        assert "Proje cevabi kurali" in out
        assert "faz/asama" in out
        assert "dosya/script/checkpoint" in out
        assert "Eksik detayi uydurma" in out


def test_build_answer_specificity_policy_empty_for_normal_chat_and_market_decision():
    normal = build_answer_specificity_policy(
        MessageUnderstanding(
            domain="general",
            intent="general_chat",
            mode="normal_chat",
            confidence=0.56,
            reasons=(),
        )
    )
    market = build_answer_specificity_policy(
        MessageUnderstanding(
            domain="general",
            intent="decision",
            mode="normal_chat",
            confidence=0.72,
            reasons=("hangi coin",),
        )
    )

    assert normal == ""
    assert market == ""


def test_build_query_context_can_disable_intel_calls():
    def fail_intel(*args, **kwargs):
        _ = (args, kwargs)
        raise AssertionError("intel should not be called")

    services = SimpleNamespace(
        profile=SimpleNamespace(load=lambda: {"feedback_style": "net"}, prompt_context=lambda: "PROFILE"),
        style=SimpleNamespace(detect=lambda text, profile_style="": SimpleNamespace(style="normal")),
        intents=SimpleNamespace(route=lambda text: SimpleNamespace(category="chat")),
        chat_store=SimpleNamespace(recall_context_text=lambda **kwargs: "SESSION MEMORY"),
        long_memory=SimpleNamespace(
            build_context=lambda **kwargs: SimpleNamespace(
                as_text=lambda: "LONG MEMORY",
                conversation_hits=[{"id": "m1"}],
                event_hits=[],
            )
        ),
        intel=SimpleNamespace(get_latest_events=fail_intel, get_daily_brief=fail_intel),
    )

    out = build_query_context(
        services,
        text="ayex projesi nasil gidiyor",
        session_id="s1",
        user_id="ayex",
        include_intel=False,
    )

    assert out.intel_context == {}
    assert out.intel_context_text == ""
    assert out.intel_preview == ()
    assert "SESSION MEMORY" in out.merged_memory
    assert "LONG MEMORY" in out.merged_memory
    assert "intel" not in out.response_policy.lower()
    assert "canli sinyal" not in out.response_policy.lower()

    inventory_out = build_query_context(
        services,
        text="su an elinde hangi canli veriler var",
        session_id="s1",
        user_id="ayex",
        include_intel=False,
    )

    assert inventory_out.response_mode == "normal"
    assert "feed bazli" not in inventory_out.response_policy.lower()
    assert "canli durum envanteri" not in inventory_out.response_policy.lower()

    decision_out = build_query_context(
        services,
        text="1 ay icin hangi coin daha mantikli",
        session_id="s1",
        user_id="ayex",
        include_intel=False,
    )

    assert decision_out.response_mode == "decision"
    assert "canli sinyali oncele" not in decision_out.response_policy.lower()
    assert "proje baglami" in decision_out.response_policy.lower()

    project_decision_phrase_out = build_query_context(
        services,
        text="Son yaptığımız teknik iş neydi ve sıradaki en mantıklı adım ne?",
        session_id="s1",
        user_id="ayex",
        include_intel=False,
    )

    assert project_decision_phrase_out.response_mode == "analysis"
    assert "net edge" not in project_decision_phrase_out.response_policy.lower()


def test_build_query_context_ignores_conflicting_legacy_router_mode():
    services = SimpleNamespace(
        profile=SimpleNamespace(load=lambda: {}, prompt_context=lambda: ""),
        style=SimpleNamespace(detect=lambda text, profile_style="": SimpleNamespace(style="normal")),
        intents=SimpleNamespace(route=lambda text: SimpleNamespace(category="chat", mode="smalltalk")),
        chat_store=SimpleNamespace(model_context=lambda session_id, turns: [], recall_context_text=lambda **kwargs: ""),
        long_memory=SimpleNamespace(
            build_context=lambda **kwargs: SimpleNamespace(as_text=lambda: "", conversation_hits=[], event_hits=[])
        ),
        projects=SimpleNamespace(
            list=lambda **kwargs: [{"id": "p1", "status": "active"}],
            get_state=lambda project_id: {
                "project_id": project_id,
                "project_name": "AYEX-IA",
                "status": "active",
                "current_phase": "Chat Quality v1",
                "version": 1,
            },
        ),
        state=SimpleNamespace(search_canonical_memory_records=lambda **kwargs: []),
        intel=SimpleNamespace(),
    )

    out = build_query_context(
        services,
        text="AYEX-IA hangi aşamada?",
        session_id="s1",
        user_id="ahmet",
        include_intel=False,
    )

    assert out.chat_mode == "project_work"
    assert out.intent_decision.intent == "project_status"
    assert out.intent_decision.decision_path == "deterministic_rule"
    assert out.context_packet.mode == out.intent_decision.mode


def test_response_quality_guard_flags_sterile_copy_and_internal_jargon():
    assert response_quality_violations("Şu an odak proje state'ini güncel tutmak.") == ()

    violations = response_quality_violations(
        "Elbette, size yardımcı olabilirim. Intent router confidence score değerini endpoint metadata içinden okudu."
    )

    assert "sterile:elbette" in violations
    assert "sterile:size yardimci olabilirim" in violations
    assert "internal:intent router" in violations
    assert "internal:confidence score" in violations
    assert "internal:endpoint" in violations
    assert "internal:metadata" in violations


def test_build_query_context_places_canonical_project_before_legacy_recall():
    services = SimpleNamespace(
        profile=SimpleNamespace(load=lambda: {"feedback_style": "net"}, prompt_context=lambda: "PROFILE"),
        style=SimpleNamespace(detect=lambda text, profile_style="": SimpleNamespace(style="normal")),
        intents=SimpleNamespace(
            route=lambda text: SimpleNamespace(category="chat", mode="project_work")
        ),
        chat_store=SimpleNamespace(
            model_context=lambda session_id, turns: [
                {"role": "assistant", "content": "Current-session context"},
                {"role": "user", "content": "AYEX-IA hangi fazda?"},
            ],
            recall_context_text=lambda **kwargs: "OLD CROSS-SESSION CLAIM: phase zero",
        ),
        long_memory=SimpleNamespace(
            build_context=lambda **kwargs: SimpleNamespace(
                as_text=lambda: "OLD LEGACY MEMORY CLAIM: phase one",
                conversation_hits=[{"id": "legacy"}],
                event_hits=[],
            )
        ),
        projects=SimpleNamespace(
            list=lambda **kwargs: [{"id": "p1", "status": "active"}],
            get_state=lambda project_id: {
                "project_id": project_id,
                "project_name": "AYEX-IA",
                "status": "active",
                "purpose": "Personal operating system",
                "current_phase": "CANONICAL PHASE FIVE",
                "current_focus": "Context precedence",
                "open_loops": [],
                "decisions": ["Canonical state wins"],
                "risks": [],
                "next_actions": ["Wire chat packet"],
                "version": 5,
                "updated_at": "2026-07-14T10:00:00+00:00",
            },
        ),
        state=SimpleNamespace(
            search_canonical_memory_records=lambda **kwargs: [
                {
                    "id": "m1",
                    "category": "decision",
                    "content": "Approved memory follows project state.",
                    "project_id": "p1",
                }
            ]
        ),
        intel=SimpleNamespace(),
    )

    out = build_query_context(
        services,
        text="AYEX-IA hangi fazda?",
        session_id="s1",
        user_id="ahmet",
        include_intel=False,
    )

    assert out.chat_mode == "project_work"
    assert "CANONICAL PHASE FIVE" in out.active_project_context
    assert "Approved memory follows project state" in out.approved_memory_context
    assert out.merged_memory.index("CANONICAL PHASE FIVE") < out.merged_memory.index("OLD CROSS-SESSION CLAIM")
    assert out.merged_memory.index("Approved memory follows project state") < out.merged_memory.index(
        "OLD LEGACY MEMORY CLAIM"
    )
    assert "CURRENT_MESSAGE" in out.context_packet_text
    assert "RECENT_SESSION" in out.context_packet_text
    assert "canonical Project State authoritative" in out.response_policy
    assert "eski bilgiyi birleştirme" in out.response_policy
    assert "Authoritative canonical Project State" in out.merged_memory
    assert "supporting evidence, lowest precedence" in out.merged_memory


def test_build_query_context_sanitizes_legacy_recall_without_hiding_canonical_state():
    services = SimpleNamespace(
        profile=SimpleNamespace(load=lambda: {}, prompt_context=lambda: ""),
        style=SimpleNamespace(detect=lambda text, profile_style="": SimpleNamespace(style="normal")),
        intents=SimpleNamespace(route=lambda text: SimpleNamespace(category="chat", mode="project_work")),
        chat_store=SimpleNamespace(
            model_context=lambda session_id, turns: [],
            recall_context_text=lambda **kwargs: "OLD PHASE token=private-value /Users/example/secret.txt",
        ),
        long_memory=SimpleNamespace(
            build_context=lambda **kwargs: SimpleNamespace(as_text=lambda: "", conversation_hits=[], event_hits=[])
        ),
        projects=SimpleNamespace(
            list=lambda **kwargs: [{"id": "p1", "status": "active"}],
            get_state=lambda project_id: {
                "project_id": project_id,
                "project_name": "AYEX-IA",
                "status": "active",
                "current_phase": "CURRENT CANONICAL PHASE",
                "version": 4,
            },
        ),
        state=SimpleNamespace(search_canonical_memory_records=lambda **kwargs: []),
        intel=SimpleNamespace(),
    )

    out = build_query_context(
        services,
        text="AYEX-IA hangi fazda?",
        session_id="s1",
        user_id="ahmet",
        include_intel=False,
    )

    assert "CURRENT CANONICAL PHASE" in out.merged_memory
    assert "private-value" not in out.memory_context
    assert "/Users/" not in out.memory_context
    assert "private-value" not in out.merged_memory
    assert "/Users/" not in out.merged_memory
    assert "sensitive-looking value detected" in out.merged_memory
    assert "[private_path]" in out.merged_memory
