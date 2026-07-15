from __future__ import annotations

from backend.src.services.profile_service import ProfileService
from backend.src.services.response_style import ResponseStyleService


def test_default_short_effective_profile_keeps_natural_response_style():
    service = ResponseStyleService()

    decision = service.detect(
        "Bu yaklaşımı değerlendir ve ne düşündüğünü söyle.",
        profile_style="kisa ve etkili",
    )

    assert decision.style == "normal"
    assert decision.reason == "default"
    assert "1-2 paragrafta" in service.instruction_for(decision.style)


def test_explicit_short_request_activates_brief_style():
    service = ResponseStyleService()

    keyword_decision = service.detect(
        "Bunu kısaca özetle.", profile_style="kisa ve etkili"
    )
    request_style_decision = service.detect("Bunu değerlendir.", request_style="brief")

    assert keyword_decision.style == "brief"
    assert keyword_decision.reason == "keyword"
    assert request_style_decision.style == "brief"
    assert request_style_decision.reason == "explicit_request_style"


def test_decision_query_is_not_implicitly_forced_to_brief():
    service = ResponseStyleService()

    decision = service.detect(
        "Hangi yaklaşım daha mantıklı?", profile_style="kisa ve etkili"
    )

    assert decision.style == "normal"


def test_legacy_profile_default_is_softened_in_prompt_context():
    profile = ProfileService.__new__(ProfileService)
    profile.load = lambda: {
        **ProfileService.DEFAULT_PROFILE,
        "response_style": "kisa ve etkili",
    }

    context = profile.prompt_context()

    assert "cevap stili=dogal ve etkili; kisa sorulari gereksiz uzatma" in context
    assert "cevap stili=kisa ve etkili" not in context
