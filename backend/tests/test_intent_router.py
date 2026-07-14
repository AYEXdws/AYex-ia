from __future__ import annotations

import pytest

from backend.src.services.intent_router import CHAT_MODES, IntentRouter


@pytest.mark.parametrize(
    ("text", "expected_mode"),
    (
        ("Merhaba, nasılsın?", "smalltalk"),
        ("Benim için hedeflerimi nasıl sadeleştirirsin?", "personal"),
        ("AYEX-IA projesinin sıradaki adımını planla", "project_work"),
        ("Cockpit ne diyor, bekleyenler ne?", "operator_status"),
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
