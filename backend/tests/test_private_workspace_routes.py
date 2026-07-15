from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from backend.src.actions.policy import ActionPolicyService
from backend.src.memory.sqlite_state import SQLiteStateStore
from backend.src.projects.service import ProjectService
from backend.src.routes.actions import execute_action, list_permission_grants
from backend.src.routes.projects import create_project, get_project, list_projects, update_project
from backend.src.routes.self_model import self_overview
from backend.src.schemas import ActionExecuteRequest, ProjectCreateRequest, ProjectUpdateRequest
from backend.src.self_model.service import SelfModelService


class _FakeTools:
    def route_and_run(self, *, intent: str, text: str, max_calls: int = 2):
        _ = max_calls
        return SimpleNamespace(has_data=True, evidence_text=lambda: f"{intent}:{text}")


def _services(tmp_path: Path):
    state = SQLiteStateStore(tmp_path / "state.db")
    state.seed_profile({"name": "Ahmet", "assistant_name": "AYEX"})
    projects = ProjectService(state)
    action_policy = ActionPolicyService(state_store=state, tools=_FakeTools(), execution_enabled=True)
    self_model_service = SelfModelService(
        settings=SimpleNamespace(
            ayex_chat_model="haiku",
            ayex_reasoning_model="sonnet",
            ayex_power_model="gpt-4.1",
            ayex_fast_model="gpt-4o-mini",
        ),
        state_store=state,
    )
    return SimpleNamespace(
        state=state,
        projects=projects,
        action_policy=action_policy,
        self_model=self_model_service,
        settings=SimpleNamespace(web_mvp_only=False),
    )


def test_project_routes_create_update_and_list(tmp_path):
    services = _services(tmp_path)

    created = create_project(
        ProjectCreateRequest(name="Toddy Flow", goal="Launch v1", current_focus="Operator shell"),
        services=services,
    )
    listed = list_projects(include_archived=False, limit=24, services=services)
    loaded = get_project(created.id, services=services)
    updated = update_project(created.id, ProjectUpdateRequest(status="blocked", blocked_by=["Auth hardening"]), services=services)

    assert created.name == "Toddy Flow"
    assert listed.projects
    assert loaded.id == created.id
    assert updated.status == "blocked"
    assert updated.blocked_by == ["Auth hardening"]


def test_action_routes_block_write_without_approval_and_allow_read(tmp_path):
    services = _services(tmp_path)
    target = tmp_path / "note.txt"
    target.write_text("merhaba", encoding="utf-8")

    blocked = execute_action(
        ActionExecuteRequest(action_type="filesystem.write", target=str(tmp_path / "out.txt"), content="x", approved=False),
        services=services,
    )
    still_blocked = execute_action(
        ActionExecuteRequest(action_type="filesystem.write", target=str(tmp_path / "out.txt"), content="x", approved=True),
        services=services,
    )
    allowed = execute_action(
        ActionExecuteRequest(action_type="filesystem.read", target=str(target), approved=False),
        services=services,
    )
    grants = list_permission_grants(services=services)

    assert blocked.status == "blocked"
    assert blocked.requires_approval is True
    assert still_blocked.status == "blocked"
    assert still_blocked.reason == "use_approval_bound_action_proposal"
    assert not (tmp_path / "out.txt").exists()
    assert allowed.status == "ok"
    assert "merhaba" in str(allowed.result.get("data", {}).get("text", ""))
    assert any(row.scope == "filesystem.write" and row.requires_approval for row in grants.grants)


def test_self_overview_returns_counts_and_roles(tmp_path):
    services = _services(tmp_path)
    create_project(ProjectCreateRequest(name="AYEX Reset"), services=services)
    services.state.record_decision(
        session_id="sess-1",
        message_id="msg-1",
        decision_type="project",
        verdict="Ilk odak AYEX Reset olmali.",
        why="Tek aktif proje bu.",
        risks=["Scope dagilabilir."],
        next_step="Repo iskeletini netlestir.",
        confidence=0.66,
        metadata={"session_title": "Operator", "asset": "", "stance": ""},
    )
    overview = self_overview(services=services)

    assert overview.summary
    assert overview.counts["projects"] >= 1
    assert overview.counts["decision_history"] >= 1
    assert overview.model_roles["chat"] == "haiku"
