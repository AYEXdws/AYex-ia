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


def test_memory_relevance_project_scope_suppresses_other_project_memory():
    out = build_memory_relevance(
        MemoryRelevanceInput(
            text="AYEX-IA projesinde sıradaki adım ne?",
            message_mode="project_work",
            message_domain="project",
            message_intent="next_step",
            active_project_id="ayex-ia",
            core_project_context="Proje durumu:\n- ad=AYEX-IA\n- faz=Memory v1",
            merged_memory=(
                "Toolyflow project state update: SEO phase started.\n"
                "AYEX-IA için onaylı hafıza akışı tasarlanıyor."
            ),
        )
    )

    assert "Proje durumu" in out.formatted_context
    assert "Toolyflow" not in out.formatted_context
    assert "onaylı hafıza" in out.formatted_context
    assert "cross_project_memory" in out.suppressed_reasons


def test_memory_relevance_infers_active_project_scope_from_canonical_context():
    out = build_memory_relevance(
        MemoryRelevanceInput(
            text="Sıradaki proje adımı ne?",
            message_mode="project_work",
            message_domain="project",
            core_project_context="Proje durumu:\n- ad=AYEX-IA\n- siradaki=memory apply",
            merged_memory="MindBloom project state update: design phase started.",
        )
    )

    assert "MindBloom" not in out.formatted_context
    assert "cross_project_memory" in out.suppressed_reasons


def test_memory_relevance_suppresses_stale_irrelevant_recalled_memory():
    out = build_memory_relevance(
        MemoryRelevanceInput(
            text="AYEX-IA memory apply nasıl ilerliyor?",
            message_mode="project_work",
            message_domain="project",
            active_project_id="ayex-ia",
            core_project_context="AYEX-IA current phase: Memory v1",
            merged_memory=(
                "created_at=2020-01-01 eski kişisel alışveriş notu\n"
                "AYEX-IA memory apply approval akışı"
            ),
        )
    )

    assert "alışveriş" not in out.formatted_context
    assert "memory apply approval" in out.formatted_context
    assert "stale_irrelevant_memory" in out.suppressed_reasons


def test_memory_relevance_keeps_old_same_project_fact_behind_canonical_context():
    out = build_memory_relevance(
        MemoryRelevanceInput(
            text="AYEX-IA kararı neydi?",
            message_mode="project_work",
            message_domain="project",
            active_project_id="ayex-ia",
            core_project_context="AYEX-IA current phase: Memory v1",
            merged_memory="AYEX-IA decision created_at=2020-01-01: local-first operation is required.",
        )
    )

    assert "local-first" in out.formatted_context
    assert out.formatted_context.index("Proje baglami:") < out.formatted_context.index("Hatirlanan baglam:")


def test_memory_relevance_suppresses_sensitive_recalled_line():
    out = build_memory_relevance(
        MemoryRelevanceInput(
            text="Proje durumu ne?",
            message_mode="project_work",
            message_domain="project",
            core_project_context="Proje durumu:\n- ad=AYEX-IA",
            merged_memory="token=placeholder-sensitive-value\nAYEX-IA memory review bekliyor.",
        )
    )

    assert "placeholder-sensitive-value" not in out.formatted_context
    assert "memory review" in out.formatted_context
    assert "sensitive_content" in out.suppressed_reasons


def test_memory_relevance_suppresses_unrelated_live_domain_memory_for_project_work():
    out = build_memory_relevance(
        MemoryRelevanceInput(
            text="Project State sıradaki adımı nedir?",
            message_mode="project_work",
            message_domain="project",
            core_project_context="AYEX-IA Project State canonical source",
            merged_memory="Bitcoin uzun vadeli fiyat değerlendirmesi\nProject State migration tamamlandı.",
        )
    )

    assert "Bitcoin" not in out.formatted_context
    assert "migration tamamlandı" in out.formatted_context
    assert "cross_domain_memory" in out.suppressed_reasons
