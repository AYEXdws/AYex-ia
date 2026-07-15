from __future__ import annotations

import pytest

from backend.src.services.personal_state_chat import (
    build_personal_state_chat_proposal_payload,
    detect_personal_state_chat_intent,
)


@pytest.mark.parametrize(
    ("text", "item_type", "title"),
    (
        ("görev ekle: Deneme analizini tamamla", "task", "Deneme analizini tamamla"),
        ("hedef oluştur: YKS netini 80'e çıkar", "goal", "YKS netini 80'e çıkar"),
        ("rutin planla: Her sabah 20 dakika oku", "routine", "Her sabah 20 dakika oku"),
        ("Please add a task: Review the draft", "task", "Review the draft"),
        ("Create a goal: Ship V1", "goal", "Ship V1"),
        ("Schedule a routine: Read every morning", "routine", "Read every morning"),
    ),
)
def test_explicit_commands_build_bounded_create_intent(text, item_type, title):
    intent = detect_personal_state_chat_intent(text)

    assert intent.matched is True
    assert intent.accepted is True
    assert intent.item_type == item_type
    assert intent.title == title

    payload = build_personal_state_chat_proposal_payload(intent)
    assert payload == {
        "item_type": item_type,
        "operation": "create",
        "target_id": "",
        "expected_version": None,
        "changes": {"title": title},
        "reason": payload["reason"],
        "source": "chat",
    }
    assert len(payload["reason"]) >= 3


@pytest.mark.parametrize(
    "text",
    (
        "Yeni bir görev eklemeyi düşünüyorum.",
        "Görev eklemek nasıl çalışıyor?",
        "Hedef oluşturmak mantıklı mı?",
        "Could you add a task for me?",
        '"görev ekle: Süt al" diye bir örnek verdi.',
        "Bana 'hedef oluştur: V1'i bitir' dedi.",
    ),
)
def test_discussion_questions_and_quoted_text_do_not_match(text):
    intent = detect_personal_state_chat_intent(text)

    assert intent.matched is False
    assert intent.accepted is False


@pytest.mark.parametrize(
    "text",
    (
        "görev ekle:",
        "hedef oluştur",
        "rutin planla: nasıl çalışır?",
        "görev ekle: Süt al; hedef oluştur: Haftalık planı bitir",
        'görev ekle: "Süt al"',
        "add a task: what does this command do?",
    ),
)
def test_command_shaped_but_ambiguous_input_fails_closed(text):
    intent = detect_personal_state_chat_intent(text)

    assert intent.matched is True
    assert intent.accepted is False
    assert intent.rejection == "ambiguous"
    assert intent.title == ""


@pytest.mark.parametrize(
    "text",
    (
        "görev ekle: password=super-secret-value",
        "hedef oluştur: test@example.com hesabına eriş",
        "rutin planla: /Users/private/.env dosyasını oku",
        "görev ekle: IBAN: TR330006100519786457841326",
        "add a task: call +90 555 123 45 67",
    ),
)
def test_private_looking_input_fails_closed_without_retaining_title(text):
    intent = detect_personal_state_chat_intent(text)

    assert intent.matched is True
    assert intent.accepted is False
    assert intent.rejection == "sensitive"
    assert intent.title == ""
