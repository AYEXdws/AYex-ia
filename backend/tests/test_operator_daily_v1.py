from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

import backend.src.routes.operator_focus as focus_route
import backend.src.routes.operator_snapshot as snapshot_route
import backend.src.routes.operator_today as today_route
from backend.src.memory.sqlite_state import SQLiteStateStore
from backend.src.middleware.auth_middleware import AuthMiddleware
from backend.src.operator.daily_focus import istanbul_local_date
from backend.src.operator.snapshot import build_system_snapshot
from backend.src.personal_state.service import PersonalStateService
from backend.src.schemas import OperatorFocusPinRequest


LOCAL_DATE = "2026-07-15"
NOW = datetime(2026, 7, 15, 9, 0, tzinfo=timezone.utc)


def _services(tmp_path):
    state = SQLiteStateStore(tmp_path / "state.db")
    return SimpleNamespace(
        settings=SimpleNamespace(intel_ingest_token=""),
        state=state,
        personal_state=PersonalStateService(state),
        auth=SimpleNamespace(verify_token=lambda _token: {"user_id": "ahmet"}),
    )


def _applied_item(service, *, item_type="task", changes=None):
    proposal = service.create_proposal(
        {
            "item_type": item_type,
            "operation": "create",
            "target_id": "",
            "expected_version": None,
            "changes": changes or {"title": "Daily item"},
            "reason": "Explicit daily operator setup",
            "source": "user",
        }
    )
    applied = service.apply_proposal(proposal["id"], expected_version=0, actor="user")
    return service.get_item(applied["target_id"])


def _base_sources():
    return {
        "operator": {
            "ok": True,
            "read_only": True,
            "health_label": "Stabil",
            "health_reason": "Kaynaklar tutarli.",
            "risk_level": "low",
            "system_health_verdict": "stable",
            "changed_entries": 0,
            "git": {"working_tree_state": "clean"},
        },
        "today": {"ok": True, "read_only": True},
        "projects": {
            "ok": True,
            "read_only": True,
            "active_project": {
                "id": "project-1",
                "name": "AYEX-IA",
                "status": "active",
                "next_action": "Run project acceptance",
                "freshness": "fresh",
                "updated_at": "2026-07-15T08:00:00Z",
            },
        },
        "memory": {"ok": True, "read_only": True, "total_pending": 0},
        "actions": {
            "ok": True,
            "read_only": True,
            "approvals_count": 0,
            "patch_proposals_count": 0,
            "low_risk_proposals_count": 0,
        },
    }


def test_pin_wins_clear_restores_derived_focus_and_counts_are_canonical(tmp_path, monkeypatch):
    services = _services(tmp_path)
    critical = _applied_item(
        services.personal_state,
        changes={
            "title": "Resolve overdue critical task",
            "priority": 1,
            "due_at": "2020-01-01T00:00:00Z",
        },
    )
    _applied_item(
        services.personal_state,
        item_type="routine",
        changes={"title": "Daily review", "next_occurrence": "2020-01-01T00:00:00Z"},
    )
    services.personal_state.create_proposal(
        {
            "item_type": "task",
            "operation": "create",
            "target_id": "",
            "expected_version": None,
            "changes": {"title": "Pending reviewed task"},
            "reason": "Keep pending for snapshot count",
            "source": "user",
        }
    )

    monkeypatch.setattr(focus_route, "istanbul_local_date", lambda: LOCAL_DATE)
    monkeypatch.setattr(snapshot_route, "istanbul_local_date", lambda: LOCAL_DATE)
    sources = _base_sources()
    monkeypatch.setattr(snapshot_route, "operator_status", lambda: sources["operator"])
    monkeypatch.setattr(snapshot_route, "operator_today", lambda: sources["today"])
    monkeypatch.setattr(snapshot_route, "projects_cockpit", lambda: sources["projects"])
    monkeypatch.setattr(snapshot_route, "memory_review", lambda _services=None: sources["memory"])
    monkeypatch.setattr(snapshot_route, "review_actions", lambda: sources["actions"])
    monkeypatch.setattr(snapshot_route, "build_chat_performance_summary", lambda: {})

    pinned = focus_route.pin_operator_focus(
        OperatorFocusPinRequest(
            focus="Finish the daily operator contract",
            why_it_matters="This is the explicit user decision for today",
            personal_item_id=critical["id"],
            personal_item_type="task",
        ),
        services,
    )
    snapshot = snapshot_route.operator_snapshot(services)

    conn = sqlite3.connect(services.state.path)
    try:
        audit_count_after_read = conn.execute(
            "SELECT COUNT(*) FROM operator_daily_focus_audit"
        ).fetchone()[0]
    finally:
        conn.close()

    assert pinned.source == "user_pinned"
    assert audit_count_after_read == 1
    assert snapshot.focus.source == "user_pinned"
    assert snapshot.focus.today_focus == "Finish the daily operator contract"
    assert snapshot.focus.personal_item_id == critical["id"]
    assert snapshot.pending.due_tasks == 1
    assert snapshot.pending.due_routines == 1
    assert snapshot.pending.personal_proposals == 1

    cleared = focus_route.clear_operator_focus(services)
    derived = snapshot_route.operator_snapshot(services)

    assert cleared.pinned is False
    assert services.state.get_operator_daily_focus(local_date=LOCAL_DATE) is None
    assert derived.focus.source == "critical_task"
    assert derived.focus.today_focus == "Resolve overdue critical task"
    assert derived.focus.personal_item_id == critical["id"]

    conn = sqlite3.connect(services.state.path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT * FROM operator_daily_focus_audit ORDER BY created_at, id"
        ).fetchall()
    finally:
        conn.close()
    by_event = {row["event_type"]: row for row in rows}
    assert set(by_event) == {"focus_pinned", "focus_cleared"}
    rendered_audit = json.dumps([dict(row) for row in rows], ensure_ascii=False)
    assert "Finish the daily operator contract" not in rendered_audit
    assert "explicit user decision" not in rendered_audit
    assert len(by_event["focus_pinned"]["focus_hash"]) == 64
    assert len(by_event["focus_cleared"]["previous_focus_hash"]) == 64
    assert by_event["focus_cleared"]["focus_hash"] == ""


def test_daily_focus_date_uses_istanbul_day_boundary():
    assert istanbul_local_date(datetime(2026, 7, 14, 20, 59, tzinfo=timezone.utc)) == "2026-07-14"
    assert istanbul_local_date(datetime(2026, 7, 14, 21, 0, tzinfo=timezone.utc)) == "2026-07-15"


def test_priority_ladder_is_deterministic_across_task_goal_project_review_and_repo():
    sources = _base_sources()
    personal = {
        "items": [
            {
                "id": "blocked-critical",
                "item_type": "task",
                "title": "Unblock critical task",
                "status": "blocked",
                "priority": 1,
                "blocker": "Waiting on a decision",
            },
            {
                "id": "overdue-critical",
                "item_type": "task",
                "title": "Finish overdue task",
                "status": "pending",
                "priority": 2,
                "due_at": "2020-01-01T00:00:00Z",
            },
            {
                "id": "goal-1",
                "item_type": "goal",
                "title": "Ship V1",
                "status": "active",
                "priority": 1,
            },
            {
                "id": "goal-task",
                "item_type": "task",
                "title": "Run goal acceptance",
                "status": "pending",
                "priority": 3,
                "goal_id": "goal-1",
            },
            {
                "id": "project-task",
                "item_type": "task",
                "title": "Complete project task",
                "status": "pending",
                "priority": 3,
                "project_id": "project-1",
            },
        ],
        "counts": {"due_tasks": 1, "due_routines": 0},
        "pending_proposals": 0,
    }

    critical = build_system_snapshot(**sources, personal=personal, now=NOW)
    assert critical["focus"]["source"] == "critical_task"
    assert critical["focus"]["personal_item_id"] == "blocked-critical"

    without_critical = {
        **personal,
        "items": [item for item in personal["items"] if "critical" not in item["id"]],
    }
    goal = build_system_snapshot(**sources, personal=without_critical, now=NOW)
    assert goal["focus"]["source"] == "goal_task"
    assert goal["focus"]["personal_item_id"] == "goal-task"

    project_items = {
        **personal,
        "items": [item for item in personal["items"] if item["id"] == "project-task"],
    }
    project_task = build_system_snapshot(**sources, personal=project_items, now=NOW)
    assert project_task["focus"]["source"] == "project_task"
    assert project_task["focus"]["personal_item_id"] == "project-task"

    project_action = build_system_snapshot(**sources, personal={"items": []}, now=NOW)
    assert project_action["focus"]["source"] == "project_next_action"
    assert project_action["focus"]["today_focus"] == "Run project acceptance"

    no_project = {**sources, "projects": {"ok": True, "read_only": True}}
    memory_review = build_system_snapshot(
        **{**no_project, "memory": {"total_pending": 1}},
        personal={"items": []},
        now=NOW,
    )
    assert memory_review["focus"]["source"] == "memory_review"

    action_review = build_system_snapshot(
        **{
            **no_project,
            "actions": {"approvals_count": 1},
        },
        personal={"items": []},
        now=NOW,
    )
    assert action_review["focus"]["source"] == "action_review"

    dirty_only = build_system_snapshot(
        **{
            **no_project,
            "operator": {
                **sources["operator"],
                "changed_entries": 999,
                "git": {"working_tree_state": "dirty"},
            },
        },
        personal={"items": []},
        now=NOW,
    )
    assert dirty_only["focus"]["source"] == "none"
    assert dirty_only["focus"]["today_focus"] == ""

    release_blocked = build_system_snapshot(
        **{
            **no_project,
            "operator": {
                **sources["operator"],
                "changed_entries": 1,
                "git": {
                    "working_tree_state": "dirty",
                    "release_blocker": True,
                    "release_blocker_reason": "Merge conflict blocks release",
                },
            },
        },
        personal={"items": []},
        now=NOW,
    )
    assert release_blocked["focus"]["source"] == "repo_release_blocker"


def test_personal_priority_one_is_highest_and_only_one_two_are_critical():
    sources = {**_base_sources(), "projects": {"ok": True, "read_only": True}}
    items = [
        {
            "id": "priority-2",
            "item_type": "task",
            "title": "Priority two overdue",
            "status": "pending",
            "priority": 2,
            "due_at": "2020-01-01T00:00:00Z",
        },
        {
            "id": "priority-1",
            "item_type": "task",
            "title": "Priority one blocked",
            "status": "blocked",
            "priority": 1,
            "blocker": "Explicit blocker",
        },
        {
            "id": "priority-4",
            "item_type": "task",
            "title": "Priority four blocked",
            "status": "blocked",
            "priority": 4,
            "blocker": "Not critical by contract",
        },
    ]

    first = build_system_snapshot(**sources, personal={"items": items}, now=NOW)
    second = build_system_snapshot(**sources, personal={"items": [items[0], items[2]]}, now=NOW)
    noncritical_only = build_system_snapshot(**sources, personal={"items": [items[2]]}, now=NOW)

    assert first["focus"]["personal_item_id"] == "priority-1"
    assert second["focus"]["personal_item_id"] == "priority-2"
    assert noncritical_only["focus"]["source"] == "none"


def test_operator_today_never_uses_repo_dirt_as_focus(monkeypatch):
    monkeypatch.setattr(
        today_route,
        "insights_overview",
        lambda: SimpleNamespace(
            decision_label="Repo warning",
            decision_reason="Many changed entries",
            today_focus="Clean the dirty worktree",
        ),
    )
    monkeypatch.setattr(
        today_route,
        "operator_status",
        lambda: {
            "changed_entries": 999,
            "health_reason": "Worktree is dirty",
            "git": {"working_tree_state": "dirty"},
        },
    )
    monkeypatch.setattr(today_route, "projects_cockpit", lambda: {"active_project": None})
    monkeypatch.setattr(today_route, "memory_review", lambda _services=None: {"total_pending": 0})
    monkeypatch.setattr(today_route, "review_actions", lambda: {"approvals_count": 0})

    response = today_route.operator_today(SimpleNamespace(settings=SimpleNamespace()))

    assert response.focus_items == ["Bugün için açık bir kişisel veya proje odağı belirle."]
    assert all("dirty" not in item.lower() and "worktree" not in item.lower() for item in response.focus_items)


def test_focus_route_requires_auth_and_rejects_extra_sensitive_or_private_input(tmp_path, monkeypatch):
    services = _services(tmp_path)
    monkeypatch.setenv("AYEX_JWT_SECRET", "daily-focus-test-secret")
    monkeypatch.setattr(focus_route, "istanbul_local_date", lambda: LOCAL_DATE)
    app = FastAPI()
    app.state.services = services
    app.add_middleware(AuthMiddleware)
    app.include_router(focus_route.router)
    headers = {"Authorization": "Bearer valid-test-token"}

    with TestClient(app) as client:
        unauthorized = client.post(
            "/operator/focus",
            json={"focus": "Daily focus", "why_it_matters": "Explicit choice"},
        )
        extra = client.post(
            "/operator/focus",
            headers=headers,
            json={
                "focus": "Daily focus",
                "why_it_matters": "Explicit choice",
                "unexpected": True,
            },
        )
        private_path = client.post(
            "/operator/focus",
            headers=headers,
            json={
                "focus": "Inspect /Users/example/private.txt",
                "why_it_matters": "Explicit choice",
            },
        )
        sensitive = client.post(
            "/operator/focus",
            headers=headers,
            json={
                "focus": "Daily focus",
                "why_it_matters": "token=do-not-store",
            },
        )
        accepted = client.post(
            "/operator/focus",
            headers=headers,
            json={
                "focus": "Complete daily acceptance",
                "why_it_matters": "This is the explicit daily choice",
            },
        )

    assert unauthorized.status_code == 401
    assert extra.status_code == 422
    assert private_path.status_code == 422
    assert sensitive.status_code == 422
    assert accepted.status_code == 200
    assert set(accepted.json()) == {
        "ok",
        "read_only",
        "pinned",
        "local_date",
        "timezone",
        "source",
        "focus",
        "why_it_matters",
        "personal_item_id",
        "personal_item_type",
        "version",
        "created_at",
        "updated_at",
    }
