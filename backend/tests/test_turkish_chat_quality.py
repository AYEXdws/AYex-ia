from __future__ import annotations

import pytest

from backend.src.services.intent_router import classify_chat_intent
from backend.src.services.query_context import build_response_policy, response_quality_violations


MODE_FIXTURES = {
    "smalltalk": (
        "Merhaba, nasılsın?",
        "Selam AYEX",
        "Günaydın",
        "İyi akşamlar",
        "Biraz sohbet edelim",
        "Teşekkür ederim",
    ),
    "personal": (
        "Benim için bu haftayı nasıl sadeleştirirsin?",
        "Hedeflerime göre bugün neye odaklanmalıyım?",
        "Bugün kendimi dağınık hissediyorum",
        "Rutinimi daha sürdürülebilir hale nasıl getiririm?",
        "Karakterime uygun çalışma düzeni ne olur?",
        "Hayatımda hangi yükü azaltmalıyım?",
    ),
    "project_work": (
        "AYEX-IA projesinin sıradaki adımını planla",
        "Backend mimarisini analiz et",
        "Aktif projede ne eksik?",
        "Memory relevance fazını doğrulamak için kontrol listesi çıkar",
        "Frontend ve endpoint sözleşmesini karşılaştır",
        "Repo hangi aşamada?",
    ),
    "operator_status": (
        "AYEX-IA ne durumda?",
        "Şu an neredeyiz?",
        "Sistemin durumu ne?",
        "Cockpit ne diyor?",
        "Bekleyen ne var?",
        "Bugünkü odak ve en büyük risk ne?",
    ),
    "action_request": (
        "Bekleyen patch'i onayla ve uygula",
        "Bu dosyayı sil",
        "Değişiklikleri commit yap",
        "Project state'i güncelle",
        "Bu tercihi hafızaya yaz",
        "Testleri çalıştır",
    ),
    "live_data": (
        "Bugünkü piyasa ne diyor?",
        "Bitcoin fiyatı şu an ne?",
        "Amasya hava durumu nasıl?",
        "Son dakika gelişmelerini bul",
        "Bu konuyu internette araştır",
        "https://example.com sayfasını oku",
    ),
}


@pytest.mark.parametrize(
    ("expected_mode", "text"),
    [(mode, text) for mode, examples in MODE_FIXTURES.items() for text in examples],
)
def test_turkish_paraphrases_use_deterministic_typed_mode(expected_mode, text):
    result = classify_chat_intent(text)

    assert result.mode == expected_mode
    assert result.decision_path == "deterministic_rule"
    assert result.fallback_required is False
    assert result.confidence >= 0.7


@pytest.mark.parametrize(
    "text",
    (
        "Buna bir bakalım",
        "Bunu konuşabiliriz",
        "Şöyle bir şey var",
        "Bu konu hakkında düşünüyorum",
    ),
)
def test_low_confidence_path_is_local_bounded_and_explicit(text):
    result = classify_chat_intent(text)

    assert result.mode == "smalltalk"
    assert result.decision_path == "bounded_fallback"
    assert result.fallback_required is True
    assert result.confidence <= 0.6


def test_natural_response_policy_explicitly_blocks_boilerplate_and_internal_jargon():
    policy = build_response_policy(
        "Şu an ne yapmalıyız?",
        intent_category="chat",
        response_style="normal",
        response_mode="normal",
        profile_data={},
        include_intel=False,
    )

    normalized = policy.lower()
    assert "elbette" in normalized
    assert "memnuniyet duyarim" in normalized
    assert "size yardimci olabilirim" in normalized
    assert "ic sistem jargonu" in normalized
    assert "endpoint" in normalized
    assert "metadata" in normalized
    assert "kullanma" in normalized


def test_direct_turkish_answer_fixture_has_no_quality_violations():
    answer = "Şu an ana odak Chat Quality v1. Önce intent ve context sözleşmesini sabitle, sonra streaming'e geç."

    assert response_quality_violations(answer) == ()
