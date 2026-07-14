from __future__ import annotations

import sqlite3
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from backend.src.memory.sqlite_state import SQLiteStateStore
from backend.src.projects.service import ProjectService
from backend.src.routes.projects import create_project_state_proposal, get_project_state
from backend.src.routes.projects_cockpit import projects_cockpit
from backend.src.schemas import ProjectStateProposalRequest


def _services(tmp_path):
    state = SQLiteStateStore(tmp_path / "state.db")
    return SimpleNamespace(state=state, projects=ProjectService(state))


def test_project_create_also_creates_canonical_state(tmp_path):
    services = _services(tmp_path)
    project = services.projects.create(
        {
            "name": "AYEX-IA",
            "goal": "Build a personal operating system",
            "current_focus": "Project State v1",
            "next_actions": ["Freeze the contract"],
            "blocked_by": ["State drift"],
            "metadata": {"current_phase": "v0.4", "open_loops": ["Define review flow"]},
        }
    )

    state = get_project_state(project["id"], services=services)

    assert state.project_name == "AYEX-IA"
    assert state.purpose == "Build a personal operating system"
    assert state.current_phase == "v0.4"
    assert state.current_focus == "Project State v1"
    assert state.open_loops == ["Define review flow"]
    assert state.risks == ["State drift"]
    assert state.next_actions == ["Freeze the contract"]
    assert services.state.counts()["project_state"] == 1
    assert services.state.counts()["project_state_audit"] == 1


def test_migration_bootstraps_legacy_project_once(tmp_path):
    db_path = tmp_path / "legacy.db"
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        CREATE TABLE projects (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            goal TEXT DEFAULT '',
            status TEXT NOT NULL,
            priority INTEGER DEFAULT 3,
            current_focus TEXT DEFAULT '',
            next_actions_json TEXT DEFAULT '[]',
            blocked_by_json TEXT DEFAULT '[]',
            metadata_json TEXT DEFAULT '{}',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        INSERT INTO projects VALUES(
            'legacy-project', 'Legacy', 'Purpose', 'active', 3, 'Focus',
            '["Next"]', '["Risk"]', '{"current_phase":"baseline"}',
            '2026-06-01T00:00:00', '2026-06-02T00:00:00'
        )
        """
    )
    conn.commit()
    conn.close()

    first = SQLiteStateStore(db_path)
    second = SQLiteStateStore(db_path)

    state = second.get_project_state("legacy-project")
    assert state is not None
    assert state["current_phase"] == "baseline"
    assert state["next_actions"] == ["Next"]
    assert first.counts()["project_state"] == 1
    assert second.counts()["project_state_audit"] == 1


def test_state_proposal_is_pending_and_does_not_mutate_state(tmp_path):
    services = _services(tmp_path)
    project = services.projects.create({"name": "AYEX-IA", "current_focus": "Before"})
    before = services.projects.get_state(project["id"])

    response = create_project_state_proposal(
        project["id"],
        ProjectStateProposalRequest(
            current_phase="v0.4",
            current_focus="After review",
            reason="Bring the canonical state up to date",
            source="chat",
        ),
        services=services,
    )
    after = services.projects.get_state(project["id"])

    assert response.proposal_only is True
    assert response.status == "pending_review"
    assert response.changed_fields == ["current_focus", "current_phase"]
    assert before == after
    assert services.state.counts()["project_state_proposals"] == 1


def test_state_proposal_rejects_sensitive_looking_value(tmp_path):
    services = _services(tmp_path)
    project = services.projects.create({"name": "AYEX-IA"})

    with pytest.raises(HTTPException) as error:
        create_project_state_proposal(
            project["id"],
            ProjectStateProposalRequest(current_focus="token=not-a-real-value"),
            services=services,
        )

    assert error.value.status_code == 422
    assert services.state.counts()["project_state_proposals"] == 0


def test_missing_project_state_is_404(tmp_path):
    services = _services(tmp_path)

    with pytest.raises(HTTPException) as error:
        get_project_state("missing", services=services)

    assert error.value.status_code == 404


def test_project_cockpit_reads_canonical_state_counts(tmp_path, monkeypatch):
    db_path = tmp_path / "state.db"
    state = SQLiteStateStore(db_path)
    project = state.create_project(
        name="AYEX-IA",
        goal="Canonical purpose",
        current_focus="Canonical focus",
        next_actions=["One action"],
        blocked_by=["One risk"],
        metadata={
            "current_phase": "v0.4 Project State",
            "open_loops": ["One loop"],
            "decisions": ["One decision"],
        },
    )
    monkeypatch.setenv("AYEX_STATE_DB_PATH", str(db_path))

    response = projects_cockpit()

    assert response.active_project is not None
    assert response.active_project.id == project["id"]
    assert response.active_project.purpose == "Canonical purpose"
    assert response.active_project.current_phase == "v0.4 Project State"
    assert response.active_project.current_focus == "Canonical focus"
    assert response.active_project.freshness == "fresh"
    assert response.active_project.next_action == "One action"
    assert response.active_project.open_loops_count == 1
    assert response.active_project.decisions_count == 1
    assert response.active_project.risks_count == 1
    assert response.active_project.next_actions_count == 1
    assert "Canonical focus" in response.active_project.summary


def test_project_cockpit_uses_bounded_redacted_state_without_private_fields(tmp_path, monkeypatch):
    db_path = tmp_path / "state.db"
    state = SQLiteStateStore(db_path)
    state.create_project(
        name="Private project",
        goal="token=example-sensitive-marker",
        current_focus="/Users/example/private/project",
        next_actions=["Inspect .ayex/private.json"],
        metadata={"current_phase": "review"},
    )
    monkeypatch.setenv("AYEX_STATE_DB_PATH", str(db_path))

    item = projects_cockpit().active_project

    assert item is not None
    payload = item.model_dump()
    serialized = str(payload)
    assert "example-sensitive-marker" not in serialized
    assert "/Users/example" not in serialized
    assert ".ayex/private.json" not in serialized
    assert "source_refs" not in payload
    assert "raw_note" not in payload
    assert "raw_payload" not in payload


def test_project_cockpit_keeps_legacy_record_as_unknown_fallback(tmp_path, monkeypatch):
    db_path = tmp_path / "state.db"
    state = SQLiteStateStore(db_path)
    project = state.create_project(
        name="Legacy project",
        goal="Legacy purpose",
        current_focus="Legacy focus",
        next_actions=["Legacy next action"],
        metadata={"current_phase": "must-not-leak-as-canonical"},
    )
    conn = sqlite3.connect(db_path)
    conn.execute("DELETE FROM project_state WHERE project_id = ?", (project["id"],))
    conn.commit()
    conn.close()
    monkeypatch.setenv("AYEX_STATE_DB_PATH", str(db_path))

    item = projects_cockpit().active_project

    assert item is not None
    assert item.purpose == "Legacy purpose"
    assert item.current_phase == ""
    assert item.current_focus == "Legacy focus"
    assert item.freshness == "unknown"
    assert item.next_action == "Legacy next action"
