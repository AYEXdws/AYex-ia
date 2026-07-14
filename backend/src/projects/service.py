from __future__ import annotations

from typing import Any

from backend.src.memory.sqlite_state import ProjectStateProposalError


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

    def get_state(self, project_id: str) -> dict[str, Any] | None:
        project = self.get(project_id)
        state = self.state_store.get_project_state(project_id)
        if not project or not state:
            return None
        return {**state, "project_name": project["name"], "status": project["status"]}

    def create_state_proposal(
        self,
        project_id: str,
        *,
        proposal: dict[str, Any],
        reason: str = "",
        source: str = "user",
    ) -> dict[str, Any] | None:
        return self.state_store.create_project_state_proposal(
            project_id=project_id,
            proposal=proposal,
            reason=reason,
            source=source,
        )

    def list_state_proposals(self, project_id: str, *, limit: int = 50) -> dict[str, Any] | None:
        return self.state_store.list_project_state_proposals(project_id, limit=limit)

    def apply_state_proposal(
        self,
        project_id: str,
        proposal_id: str,
        *,
        expected_version: int,
        actor: str = "user",
    ) -> dict[str, Any]:
        return self.state_store.apply_project_state_proposal(
            project_id=project_id,
            proposal_id=proposal_id,
            expected_version=expected_version,
            actor=actor,
        )

    def reject_state_proposal(
        self,
        project_id: str,
        proposal_id: str,
        *,
        actor: str = "user",
    ) -> dict[str, Any]:
        return self.state_store.reject_project_state_proposal(
            project_id=project_id,
            proposal_id=proposal_id,
            actor=actor,
        )

    def undo_state_proposal(
        self,
        project_id: str,
        proposal_id: str,
        *,
        expected_version: int,
        reason: str,
        actor: str = "user",
    ) -> dict[str, Any]:
        return self.state_store.undo_project_state_proposal(
            project_id=project_id,
            proposal_id=proposal_id,
            expected_version=expected_version,
            reason=reason,
            actor=actor,
        )


__all__ = ["ProjectService", "ProjectStateProposalError"]
