from __future__ import annotations

import pytest

from backend.src.actions.intent import extract_action_proposal_draft
from backend.src.services.intent_router import IntentRouter


@pytest.mark.parametrize(
    ("text", "expected_title", "expected_content"),
    (
        (
            "Belge oluştur: Haftalık Operator Özeti\nİçerik: Bu haftanın kararlarını kısa biçimde özetle.",
            "Haftalık Operator Özeti",
            "Bu haftanın kararlarını kısa biçimde özetle.",
        ),
        (
            '"Proje Kararları" başlıklı bir doküman oluştur. İçerik: Onaylanan kararları listele.',
            "Proje Kararları",
            "Onaylanan kararları listele.",
        ),
        (
            "Create a document: Weekly Operator Brief\nContent: Summarize this week's approved decisions.",
            "Weekly Operator Brief",
            "Summarize this week's approved decisions.",
        ),
        (
            'Create a document titled "Decision Log". Content: List approved project decisions.',
            "Decision Log",
            "List approved project decisions.",
        ),
    ),
)
def test_extracts_only_explicit_document_create_drafts(text, expected_title, expected_content):
    decision = extract_action_proposal_draft(text)

    assert decision.reason == "explicit_low_risk_document_create"
    assert decision.draft is not None
    assert decision.draft.operation == "document.create"
    assert decision.draft.title == expected_title
    assert decision.draft.content == expected_content
    assert decision.draft.confidence == 0.98
    assert decision.draft.reason == "explicit_low_risk_document_create"
    assert decision.draft.requires_approval is True


@pytest.mark.parametrize(
    ("text", "expected_reason"),
    (
        ("Bir belge hazırla", "unsupported_or_ambiguous_action"),
        ("Belge oluştur: Haftalık Özet", "explicit_title_and_content_required"),
        ("Doküman oluştur ve uygun içeriği sen seç", "explicit_title_and_content_required"),
        ("Create a document about the project", "explicit_title_and_content_required"),
        ("Projeyi biraz düzenle", "destructive_or_unsupported_mutation"),
    ),
)
def test_ambiguous_or_unsupported_mutation_returns_no_draft(text, expected_reason):
    decision = extract_action_proposal_draft(text)

    assert decision.draft is None
    assert decision.reason == expected_reason


@pytest.mark.parametrize(
    ("text", "expected_reason"),
    (
        (
            "Belge oluştur: Anahtarlar\nİçerik: API_KEY=not-a-real-but-sensitive-looking-value",
            "sensitive_content_rejected",
        ),
        (
            "Create document: Deployment\nContent: Read details from /tmp/private.txt",
            "file_path_rejected",
        ),
        (
            "Belge oluştur: Repo Notu\nİçerik: Kaynak docs/private/report.md içinde.",
            "file_path_rejected",
        ),
        (
            "Create document: Repo Note\nContent: Use the source under docs/private",
            "file_path_rejected",
        ),
    ),
)
def test_secret_or_path_content_returns_no_draft(text, expected_reason):
    decision = extract_action_proposal_draft(text)

    assert decision.draft is None
    assert decision.reason == expected_reason


@pytest.mark.parametrize(
    ("text", "expected_reason"),
    (
        (
            "Belge oluştur: Eski Not\nİçerik: Eski dosyayı sil ve bununla değiştir.",
            "destructive_or_unsupported_mutation",
        ),
        (
            "Create document: Patch Plan\nContent: Apply this patch to the backend.",
            "destructive_or_unsupported_mutation",
        ),
        (
            "Create document: Command\nContent: Run sudo pmset in the shell.",
            "shell_action_rejected",
        ),
        (
            "Create document: Notice\nContent: Send email to the project team.",
            "external_action_rejected",
        ),
    ),
)
def test_destructive_shell_patch_or_external_requests_return_no_draft(text, expected_reason):
    decision = extract_action_proposal_draft(text)

    assert decision.draft is None
    assert decision.reason == expected_reason


@pytest.mark.parametrize(
    "text",
    (
        "Belge oluştur: Günlük Özet\nİçerik: Bugünün kararlarını özetle.",
        "Create a document: Daily Brief\nContent: Summarize today's decisions.",
    ),
)
def test_explicit_document_create_preserves_action_request_mode(text):
    result = IntentRouter().route(text)

    assert result.category == "chat"
    assert result.mode == "action_request"


def test_destructive_marker_does_not_match_inside_an_unrelated_word():
    decision = extract_action_proposal_draft(
        "Create document: Credit Review\nContent: Summarize the approved credit decision."
    )

    assert decision.draft is not None
