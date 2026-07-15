from __future__ import annotations

from types import SimpleNamespace

from backend.src.services.chat_context_packet import (
    CONTEXT_PRECEDENCE,
    CONTEXT_PRECEDENCE_POLICY,
    build_chat_context_packet,
)
from backend.src.services.chat_store import ChatStore


def _services():
    return SimpleNamespace(
        chat_store=SimpleNamespace(
            model_context=lambda session_id, turns: [
                {"role": "user", "content": "Önceki oturum içi soru"},
                {"role": "assistant", "content": "Önceki oturum içi cevap"},
                {"role": "user", "content": "AYEX-IA ne durumda?"},
            ]
        ),
        projects=SimpleNamespace(
            list=lambda **kwargs: [{"id": "p1", "status": "active"}],
            get_state=lambda project_id: {
                "project_id": project_id,
                "project_name": "AYEX-IA",
                "status": "active",
                "purpose": "Kişisel işletim sistemi",
                "current_phase": "Chat Quality v1",
                "current_focus": "Canonical context precedence",
                "open_loops": ["Streaming handoff"],
                "decisions": ["Project State is canonical"],
                "risks": ["Legacy recall contamination"],
                "next_actions": ["Integrate packet into chat route"],
                "version": 3,
                "updated_at": "2026-07-14T10:00:00+00:00",
            },
        ),
        state=SimpleNamespace(
            search_canonical_memory_records=lambda **kwargs: [
                {
                    "id": "m1",
                    "category": "decision",
                    "content": "Canonical Project State must outrank recalled conversations.",
                    "project_id": "p1",
                }
            ]
        ),
    )


def test_context_packet_has_fixed_precedence_and_deduplicates_current_message():
    packet = build_chat_context_packet(
        _services(),
        current_message="AYEX-IA ne durumda?",
        session_id="s1",
        user_id="ahmet",
        mode="operator_status",
        profile_context="Ahmet kısa ve net cevap ister.",
        repo_intel_context="Repo observation is optional.",
    )

    assert packet.precedence == CONTEXT_PRECEDENCE
    assert [section.rank for section in packet.ordered_sections()] == [1, 2, 3, 4, 5, 6]
    assert len(packet.recent_session) == 2
    assert packet.active_project is not None
    assert packet.active_project.current_phase == "Chat Quality v1"
    assert len(packet.approved_memory) == 1

    rendered = packet.render()
    assert rendered.startswith("[CONTEXT_PRECEDENCE]")
    assert CONTEXT_PRECEDENCE_POLICY in rendered
    assert "current_message -> recent_session -> active_project -> approved_memory -> profile -> repo_intel" in rendered
    assert "canonical Project State authoritative" in packet.source_trust_policy
    assert "SOURCE_TRUST" in rendered
    assert rendered.index("CURRENT_MESSAGE") < rendered.index("RECENT_SESSION")
    assert rendered.index("RECENT_SESSION") < rendered.index("ACTIVE_PROJECT")
    assert rendered.index("ACTIVE_PROJECT") < rendered.index("APPROVED_MEMORY")
    assert rendered.index("APPROVED_MEMORY") < rendered.index("PROFILE")
    assert rendered.index("PROFILE") < rendered.index("REPO_INTEL")
    assert "must never overwrite conflicting canonical Project State" in rendered


def test_context_packet_uses_canonical_search_only_and_deduplicates_memory():
    calls: list[dict] = []
    services = _services()
    services.state.search_long_term_memory = lambda **kwargs: (_ for _ in ()).throw(
        AssertionError("legacy fallback must not run")
    )
    services.state.search_canonical_memory_records = lambda **kwargs: calls.append(kwargs) or [
        {
            "id": "canonical-1",
            "category": "decision",
            "content": "Use canonical memory only.",
            "project_id": "p1",
        },
        {
            "id": "canonical-1",
            "category": "decision",
            "content": "Use canonical memory only.",
            "project_id": "p1",
        },
        {
            "id": "canonical-2",
            "category": "preference",
            "content": "  Use   canonical memory only.  ",
            "project_id": "p1",
        },
    ]

    packet = build_chat_context_packet(
        services,
        current_message="Canonical memory",
        session_id="s1",
        user_id="ahmet",
        mode="project_work",
    )

    assert calls == [{"query": "Canonical memory", "project_id": "p1", "limit": 4}]
    assert len(packet.approved_memory) == 1
    assert packet.approved_memory[0].memory_id == "canonical-1"
    assert packet.render_provider_prompt().count("Use canonical memory only.") == 1


def test_context_packet_loads_explicit_project_without_consulting_active_fallback():
    selected_calls: list[str] = []
    memory_projects: list[str] = []
    services = _services()
    services.projects.list = lambda **kwargs: (_ for _ in ()).throw(AssertionError("fallback must not run"))

    def get_state(project_id: str):
        selected_calls.append(project_id)
        return {
            "project_id": project_id,
            "project_name": "Selected Project",
            "status": "paused",
            "current_phase": "Selected canonical phase",
            "version": 2,
        }

    def search_memory(**kwargs):
        memory_projects.append(str(kwargs.get("project_id") or ""))
        return []

    services.projects.get_state = get_state
    services.state.search_canonical_memory_records = search_memory

    packet = build_chat_context_packet(
        services,
        current_message="Seçili proje ne durumda?",
        session_id="s1",
        user_id="ahmet",
        mode="project_work",
        active_project_id="selected-project",
    )

    assert selected_calls == ["selected-project"]
    assert memory_projects == ["selected-project"]
    assert packet.active_project is not None
    assert packet.active_project.project_id == "selected-project"
    assert packet.active_project.current_phase == "Selected canonical phase"


def test_context_packet_selected_project_provider_failure_is_fail_soft():
    def fail_state(project_id: str):
        raise RuntimeError(f"state unavailable for {project_id}")

    memory_projects: list[str] = []
    services = _services()
    services.projects.list = lambda **kwargs: (_ for _ in ()).throw(AssertionError("fallback must not run"))
    services.projects.get_state = fail_state
    services.state.search_canonical_memory_records = lambda **kwargs: memory_projects.append(
        str(kwargs.get("project_id") or "")
    ) or []

    packet = build_chat_context_packet(
        services,
        current_message="Seçili proje ne durumda?",
        session_id="s1",
        user_id="ahmet",
        mode="project_work",
        active_project_id="selected-project",
    )

    assert packet.active_project is None
    assert "active_project" in packet.degraded_sources
    assert memory_projects == ["selected-project"]
    assert "CURRENT_MESSAGE" in packet.render()


def test_context_packet_redacts_sensitive_assignments_and_private_paths():
    services = _services()
    services.projects.get_state = lambda project_id: {
        "project_id": project_id,
        "project_name": "AYEX-IA",
        "status": "active",
        "purpose": "token=private-value /Users/example/private.txt",
        "version": 1,
    }

    packet = build_chat_context_packet(
        services,
        current_message="durum",
        session_id="s1",
        user_id="ahmet",
        mode="project_work",
    )

    rendered = packet.render()
    assert "private-value" not in rendered
    assert "/Users/" not in rendered
    assert "sensitive-looking value detected" in rendered
    assert "[private_path]" in rendered


def test_context_packet_fails_soft_per_local_source():
    def fail(*args, **kwargs):
        _ = (args, kwargs)
        raise RuntimeError("unavailable")

    services = SimpleNamespace(
        chat_store=SimpleNamespace(model_context=fail),
        projects=SimpleNamespace(list=fail, get_state=fail),
        state=SimpleNamespace(search_canonical_memory_records=fail),
    )

    packet = build_chat_context_packet(
        services,
        current_message="Merhaba",
        session_id="s1",
        user_id="ahmet",
        mode="smalltalk",
        profile_context="Net cevap ver.",
    )

    assert packet.current_message == "Merhaba"
    assert packet.recent_session == ()
    assert packet.active_project is None
    assert packet.approved_memory == ()
    assert packet.degraded_sources == ("recent_session", "approved_memory")
    assert "CURRENT_MESSAGE" in packet.render()
    assert "PROFILE" in packet.render()


def test_smalltalk_and_personal_prompts_do_not_attach_incidental_project_context():
    for mode, message in (("smalltalk", "Bugün biraz sohbet edelim."), ("personal", "Bugün kendimi yorgun hissediyorum.")):
        services = _services()
        services.chat_store.model_context = lambda session_id, turns: []
        services.projects.list = lambda **kwargs: (_ for _ in ()).throw(
            AssertionError("incidental active project lookup must not run")
        )

        packet = build_chat_context_packet(
            services,
            current_message=message,
            session_id="s1",
            user_id="ahmet",
            mode=mode,
            profile_context="Doğal konuş.",
            repo_intel_context="AYEX-IA repo durumu ve aktif faz bilgisi.",
        )
        prompt = packet.render_provider_prompt()

        assert packet.active_project is None
        assert packet.approved_memory == ()
        assert "ACTIVE_PROJECT" not in prompt
        assert "APPROVED_MEMORY" not in prompt
        assert "REPO_INTEL" not in prompt
        assert "AYEX-IA repo durumu" not in prompt


def test_project_work_prompt_preserves_canonical_project_and_repo_context():
    services = _services()
    services.chat_store.model_context = lambda session_id, turns: []

    packet = build_chat_context_packet(
        services,
        current_message="AYEX-IA repo durumunu değerlendir.",
        session_id="s1",
        user_id="ahmet",
        mode="project_work",
        repo_intel_context="Repo doğrulaması: chat route testleri yeşil.",
    )
    prompt = packet.render_provider_prompt()

    assert packet.active_project is not None
    assert packet.active_project.project_id == "p1"
    assert len(packet.approved_memory) == 1
    assert "ACTIVE_PROJECT" in prompt
    assert "APPROVED_MEMORY" in prompt
    assert "REPO_INTEL" in prompt
    assert "Chat Quality v1" in prompt


def test_selected_project_id_does_not_force_context_outside_project_mode():
    services = _services()
    services.projects.get = lambda project_id: (_ for _ in ()).throw(
        AssertionError("selected project lookup must not run for a personal turn")
    )

    packet = build_chat_context_packet(
        services,
        current_message="Seçili bağlamı kullan.",
        session_id="s1",
        user_id="ahmet",
        mode="personal",
        active_project_id="p1",
    )

    assert packet.active_project is None
    assert packet.approved_memory == ()


def test_provider_prompt_preserves_precedence_and_contains_current_message_once():
    current_message = "AYEX-IA ne durumda?"
    packet = build_chat_context_packet(
        _services(),
        current_message=current_message,
        session_id="s1",
        user_id="ahmet",
        mode="operator_status",
        profile_context="Ahmet kısa cevap ister.",
        repo_intel_context="Repo özeti.",
    )

    prompt = packet.render_provider_prompt(
        turn_guidance="Doğrudan cevap ver.",
        supporting_context="Ek doğrulanmış bağlam.",
    )

    assert prompt.count(current_message) == 1
    assert prompt.index("CURRENT_MESSAGE") < prompt.index("RECENT_SESSION")
    assert prompt.index("RECENT_SESSION") < prompt.index("ACTIVE_PROJECT")
    assert prompt.index("ACTIVE_PROJECT") < prompt.index("APPROVED_MEMORY")
    assert prompt.index("APPROVED_MEMORY") < prompt.index("PROFILE")
    assert prompt.index("PROFILE") < prompt.index("REPO_INTEL")
    assert prompt.index("REPO_INTEL") < prompt.index("TURN_GUIDANCE")


def test_cross_session_recall_uses_real_newlines(tmp_path):
    store = ChatStore(SimpleNamespace(chat_dir=str(tmp_path / "chats")))
    session = store.create_session("Önceki sohbet")
    store.append_message(session.id, role="user", text="alpha proje planı", source="user")

    rendered = store.recall_context_text("alpha proje")

    assert "\\n" not in rendered
    assert rendered.startswith("Gecmis sohbetlerden ilgili notlar:\n[1]")
