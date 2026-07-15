from __future__ import annotations

from backend.src.config.env import load_settings


def test_default_model_instructions_do_not_embed_old_external_sources(monkeypatch, tmp_path):
    monkeypatch.delenv("AYEX_MODEL_INSTRUCTIONS", raising=False)
    monkeypatch.setenv("AYEX_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("AYEX_PROFILE_PATH", str(tmp_path / "profile.json"))
    monkeypatch.setenv("AYEX_CHAT_DIR", str(tmp_path / "chats"))

    instructions = load_settings().model_instructions
    low = instructions.lower()

    assert "coingecko" not in low
    assert "bbc" not in low
    assert "the hacker news" not in low
    assert "canli veri veya web erisimi varsayma" in low
    assert "proje-state baglamini kullan" in low


def test_default_model_instructions_do_not_embed_user_age_or_project_facts(monkeypatch, tmp_path):
    monkeypatch.delenv("AYEX_MODEL_INSTRUCTIONS", raising=False)
    monkeypatch.setenv("AYEX_DATA_DIR", str(tmp_path / "data"))

    instructions = load_settings().model_instructions.lower()

    for stale_fact in ("17 yasinda", "amasya", "12. sinif", "yks", "mindbloom", "hal projelerini"):
        assert stale_fact not in instructions
    assert "saglanan profili" in instructions
    assert "canonical proje state" in instructions
    assert "bilinmeyen kabul et" in instructions


def test_memory_review_auto_enqueue_defaults_disabled(monkeypatch, tmp_path):
    monkeypatch.delenv("AYEX_MEMORY_REVIEW_AUTO_ENQUEUE_ENABLED", raising=False)
    monkeypatch.setenv("AYEX_DATA_DIR", str(tmp_path / "data"))

    settings = load_settings()

    assert settings.memory_review_auto_enqueue_enabled is False
    assert settings.memory_review_queue_path.endswith("memory_review_queue.jsonl")


def test_memory_review_auto_enqueue_can_be_enabled(monkeypatch, tmp_path):
    queue_path = tmp_path / "queue.jsonl"
    monkeypatch.setenv("AYEX_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("AYEX_MEMORY_REVIEW_AUTO_ENQUEUE_ENABLED", "true")
    monkeypatch.setenv("AYEX_MEMORY_REVIEW_QUEUE_PATH", str(queue_path))

    settings = load_settings()

    assert settings.memory_review_auto_enqueue_enabled is True
    assert settings.memory_review_queue_path == str(queue_path.resolve())
