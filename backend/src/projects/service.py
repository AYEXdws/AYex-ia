from __future__ import annotations

from typing import Any


class ProjectService:
    def __init__(self, state_store: Any):
        self.state_store = state_store

    def create(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self.state_store.create_project(
            name=str(payload.get("name") or "").strip(),
            goal=str(payload.get("goal") or "").strip(),
            status=str(payload.get("status") or "active").strip() or "active",
            priority=int(payload.get("priority") or 3),
            current_focus=str(payload.get("current_focus") or "").strip(),
            next_actions=list(payload.get("next_actions") or []),
            blocked_by=list(payload.get("blocked_by") or []),
            metadata=dict(payload.get("metadata") or {}),
        )

    def update(self, project_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        return self.state_store.update_project(project_id, updates)

    def get(self, project_id: str) -> dict[str, Any] | None:
        return self.state_store.get_project(project_id)

    def list(self, *, limit: int = 24, include_archived: bool = False) -> list[dict[str, Any]]:
        return self.state_store.list_projects(limit=limit, include_archived=include_archived)
