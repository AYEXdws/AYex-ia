from __future__ import annotations

from types import SimpleNamespace

from backend.src.services.query_context import (
    MessageUnderstanding,
    build_answer_specificity_policy,
    build_query_context,
    build_response_policy,
    classify_message_v0,
    detect_response_mode,
)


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
