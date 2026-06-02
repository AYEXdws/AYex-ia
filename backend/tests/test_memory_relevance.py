from __future__ import annotations

from backend.src.services.memory_relevance import MemoryRelevanceInput, build_memory_relevance


def test_memory_relevance_project_work_places_project_before_recalled_memory():
    out = build_memory_relevance(
        MemoryRelevanceInput(
            text="Sıradaki adım ne?",
            message_mode="project_work",
            message_domain="project",
            message_intent="next_step",
            profile_context="Ahmet net cevap ister.",
            core_project_context="Proje durumu:\n- ad=AYEX-IA\n- siradaki=canli /chat testi",
            merged_memory="Gecmis sohbetlerden ilgili notlar:\n[1] onceki teknik karar",
        )
    )

    assert "Memory relevance:" in out.formatted_context
    assert out.formatted_context.index("Proje baglami:") < out.formatted_context.index("Hatirlanan baglam:")
    assert "Proje durumu" in out.profile_context
    assert "onceki teknik karar" in out.memory_context
    assert out.memory_relevance_version == "v0.2"
    assert out.selected_memory_count > 0


def test_memory_relevance_non_project_keeps_project_context_compact_after_memory():
    out = build_memory_relevance(
        MemoryRelevanceInput(
            text="Bugün nasıl çalışalım?",
            message_mode="normal_chat",
            message_domain="personal",
            message_intent="general_chat",
            profile_context="Ahmet kısa ve net cevap ister.",
            core_project_context="Proje durumu:\n- ad=AYEX-IA\n- faz=Memory Relevance\n- siradaki=test",
            merged_memory="Gecmis sohbetlerden ilgili notlar:\n[1] kullanici sabah plan istedi",
        )
    )

    assert out.formatted_context.index("Profil baglami:") < out.formatted_context.index("Hatirlanan baglam:")
    assert out.formatted_context.index("Hatirlanan baglam:") < out.formatted_context.index("Proje baglami (kisa):")
    assert "Proje baglami (kisa):" in out.memory_context
    assert "Proje durumu" not in out.profile_context


def test_memory_relevance_removes_duplicate_lines_across_sources():
    out = build_memory_relevance(
        MemoryRelevanceInput(
            message_mode="project_work",
            profile_context="Ahmet net cevap ister.",
            core_project_context="Proje durumu:\n- ad=AYEX-IA\nTekrar eden teknik not",
            merged_memory="Tekrar eden teknik not\nBenzersiz memory notu",
        )
    )

    assert out.formatted_context.count("Tekrar eden teknik not") == 1
    assert "Benzersiz memory notu" in out.formatted_context
    assert out.suppressed_memory_count == 1
    assert "duplicate" in out.suppressed_reasons


def test_memory_relevance_suppresses_stale_external_source_lines():
    out = build_memory_relevance(
        MemoryRelevanceInput(
            text="Memory relevance kontrol listesi",
            message_mode="project_work",
            message_domain="project",
            message_intent="next_step",
            core_project_context="Proje durumu:\n- ad=AYEX-IA",
            merged_memory=(
                "CoinGecko BTC live notu\n"
                "BBC kaynakli eski brief\n"
                "The Hacker News eski event\n"
                "Bitcoin rises quickly\n"
                "Proaktif brief: eski intel\n"
                "Memory Relevance v0.2 ranking/filtering tasarlanacak"
            ),
        )
    )

    assert "CoinGecko" not in out.formatted_context
    assert "BBC" not in out.formatted_context
    assert "The Hacker News" not in out.formatted_context
    assert "Bitcoin rises" not in out.formatted_context
    assert "Proaktif brief" not in out.formatted_context
    assert "Memory Relevance v0.2 ranking/filtering tasarlanacak" in out.formatted_context
    assert out.suppressed_memory_count == 5
    assert "stale_external_source" in out.suppressed_reasons
    assert "stale_intel" in out.suppressed_reasons


def test_memory_relevance_keeps_legitimate_crypto_preference_without_live_source_marker():
    out = build_memory_relevance(
        MemoryRelevanceInput(
            text="Ahmet'in ilgi alanlari ne?",
            message_mode="normal_chat",
            message_domain="personal",
            message_intent="general_chat",
            profile_context="Ahmet kripto ve teknoloji konularini takip eder.",
            merged_memory="Ahmet kripto piyasalarini uzun vadeli ilgi alani olarak takip ediyor.",
        )
    )

    assert "kripto" in out.formatted_context.lower()
    assert out.suppressed_memory_count == 0


def test_memory_relevance_non_project_does_not_overprioritize_project_context():
    out = build_memory_relevance(
        MemoryRelevanceInput(
            text="Bugün nasıl çalışalım?",
            message_mode="normal_chat",
            message_domain="personal",
            message_intent="general_chat",
            profile_context="Ahmet kısa ve net cevap ister.",
            core_project_context=(
                "Proje durumu:\n"
                "- ad=AYEX-IA\n"
                "- faz=Answer Specificity v0\n"
                "- siradaki=Memory Relevance v0.2"
            ),
            merged_memory="Bugün odaklı çalışma planı istiyor.",
        )
    )

    assert out.formatted_context.index("Profil baglami:") < out.formatted_context.index("Hatirlanan baglam:")
    assert out.formatted_context.index("Hatirlanan baglam:") < out.formatted_context.index("Proje baglami (kisa):")
