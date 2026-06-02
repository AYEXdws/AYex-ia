from __future__ import annotations

from backend.src.core.context import CoreContextBuilder


class _FakeStateStore:
    def load_profile_state(self):
        return {"assistant_name": "AYEX", "name": "Ahmet", "communication_tone": "net"}

    def search_long_term_memory(self, *, query, project_id="", limit=4):
        _ = (query, project_id, limit)
        return []

    def list_projects(self, *, limit=6, include_archived=False):
        _ = (limit, include_archived)
        return [
            {
                "id": "p1",
                "name": "AYEX-IA",
                "goal": "Ahmet icin personal cognitive OS",
                "status": "active",
                "priority": 5,
                "current_focus": "intel-free chat ve project-state awareness",
                "next_actions": ["project-state context layer", "manual runtime test later"],
                "blocked_by": ["structured project state seed eksik"],
                "metadata": {
                    "current_phase": "Phase 1 - Core Cognitive System",
                    "current_stage": "project-state awareness",
                    "last_technical_work": "intel-free /chat mode and stale duplicate guard",
                    "last_checkpoint": "chat/action checkpoint tests passed",
                    "state_confidence": "manual",
                },
                "created_at": "2026-04-26T00:00:00",
                "updated_at": "2026-04-26T00:00:00",
            }
        ]

    def recent_decisions(self, *, limit=4):
        _ = limit
        return []


def test_core_context_formats_top_project_state():
    out = CoreContextBuilder(state_store=_FakeStateStore()).build(query="AYEX-IA su an hangi asamada?")

    assert "Proje durumu" in out.prompt_text
    assert "AYEX-IA" in out.prompt_text
    assert "Phase 1 - Core Cognitive System" in out.prompt_text
    assert "project-state awareness" in out.prompt_text
    assert "intel-free /chat mode and stale duplicate guard" in out.prompt_text
    assert "project-state context layer" in out.prompt_text
    assert "Aktif projeler" in out.prompt_text
