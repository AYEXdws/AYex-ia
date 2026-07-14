from __future__ import annotations

from datetime import UTC, datetime
from typing import Any


class SelfModelService:
    def __init__(self, *, settings: Any, state_store: Any):
        self.settings = settings
        self.state_store = state_store

    def overview(self) -> dict[str, Any]:
        counts = self.state_store.counts()
        projects = self.state_store.list_projects(limit=50, include_archived=True)
        stale_projects = 0
        now = datetime.now(UTC).replace(tzinfo=None)
        for row in projects:
            ts = str(row.get("updated_at") or "").strip()
            try:
                age_hours = max(0.0, (now - datetime.fromisoformat(ts)).total_seconds() / 3600.0)
            except ValueError:
                age_hours = 0.0
            if row.get("status") in {"active", "blocked"} and age_hours >= 72:
                stale_projects += 1
        return {
            "summary": f"{counts.get('projects', 0)} proje, {counts.get('decision_history', 0)} karar, {counts.get('action_audit', 0)} action kaydi var.",
            "model_roles": {
                "chat": self.settings.ayex_chat_model,
                "reasoning": self.settings.ayex_reasoning_model,
                "power": self.settings.ayex_power_model,
                "fast": self.settings.ayex_fast_model,
            },
            "counts": counts,
            "stale_project_count": stale_projects,
            "recent_actions": self.state_store.recent_action_audit(limit=6),
            "recent_decisions": self.state_store.recent_decisions(limit=6),
        }
