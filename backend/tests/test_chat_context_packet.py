from __future__ import annotations

from types import SimpleNamespace

from backend.src.services.chat_context_packet import (
    CONTEXT_PRECEDENCE,
    CONTEXT_PRECEDENCE_POLICY,
    build_chat_context_packet,
)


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
            search_long_term_memory=lambda **kwargs: [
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
    services.state.search_long_term_memory = search_memory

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
    services.state.search_long_term_memory = lambda **kwargs: memory_projects.append(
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
        state=SimpleNamespace(search_long_term_memory=fail),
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
    assert packet.degraded_sources == ("recent_session", "active_project", "approved_memory")
    assert "CURRENT_MESSAGE" in packet.render()
    assert "PROFILE" in packet.render()
