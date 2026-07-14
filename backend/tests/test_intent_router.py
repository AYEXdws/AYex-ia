from __future__ import annotations

import pytest

from backend.src.services.intent_router import CHAT_MODES, ChatIntentDecision, IntentRouter, classify_chat_intent


@pytest.mark.parametrize(
    ("text", "expected_mode"),
    (
        ("Merhaba, nasılsın?", "smalltalk"),
        ("Benim için hedeflerimi nasıl sadeleştirirsin?", "personal"),
        ("AYEX-IA projesinin sıradaki adımını planla", "project_work"),
        ("Cockpit ne diyor, bekleyenler ne?", "operator_status"),
        ("AYEX-IA şu an ne durumda? Kısa ve net cevap ver.", "operator_status"),
        ("Şu an nerede duruyoruz?", "operator_status"),
        ("Bekleyen patch'i onayla ve uygula", "action_request"),
        ("Bugünkü piyasa ve canlı veriler ne diyor?", "live_data"),
    ),
)
def test_intent_router_classifies_product_chat_modes(text, expected_mode):
    result = IntentRouter().route(text)

    assert result.mode == expected_mode
    assert result.mode in CHAT_MODES
    assert result.reasons


def test_action_request_outranks_operator_status_words():
    result = IntentRouter().route("Bekleyen action kaydını onayla")

    assert result.mode == "action_request"


def test_legacy_tool_categories_remain_compatible():
    router = IntentRouter()

    assert router.route("https://example.com adresini oku").category == "url_read"
    assert router.route("Bitcoin piyasası ne durumda?").category == "market"
    assert router.route("internette yeni standardı ara").category == "search"
    assert router.route("AYEX-IA mimarisini analiz et").category == "agent_task"
    assert router.route("merhaba").category == "chat"


def test_router_returns_single_typed_decision_contract():
    result = IntentRouter().route("AYEX-IA hangi aşamada ve sıradaki adım ne?")

    assert isinstance(result, ChatIntentDecision)
    assert result.mode == "project_work"
    assert result.intent == "next_step"
    assert result.domain == "project"
    assert result.decision_path == "deterministic_rule"
    assert result.fallback_required is False


def test_ambiguous_input_uses_visible_bounded_fallback_without_model_calls():
    result = classify_chat_intent("Bunu biraz ele alalım")

    assert result.mode == "smalltalk"
    assert result.intent == "general_chat"
    assert result.confidence < 0.6
    assert result.decision_path == "bounded_fallback"
    assert result.fallback_required is True
    assert result.reasons == ("no_strong_rule_match",)


@pytest.mark.parametrize(
    "text",
    (
        "Bugün çok yoruldum, ne yapmalıyım?",
        "YKS için bugün neye odaklanmalıyım?",
        "Arkadaşımla tartıştım, nasıl ilerlemeliyim?",
        "Bu akşam ne yapayım?",
    ),
)
def test_personal_daily_direction_is_not_operator_or_project_intent(text):
    result = classify_chat_intent(text)

    assert result.mode == "personal"
    assert result.intent == "personal_context"
    assert result.domain == "personal"
    assert result.reasons == ("personal_daily_direction",)


def test_project_scope_still_outranks_personal_direction_phrase():
    result = classify_chat_intent("AYEX-IA projesinde şimdi ne yapmalıyım?")

    assert result.mode == "project_work"
    assert result.domain == "project"
