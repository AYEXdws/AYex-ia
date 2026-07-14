from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import sqlite3
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from backend.src.memory.sqlite_state import ProjectStateProposalError, SQLiteStateStore
from backend.src.projects.service import ProjectService
from backend.src.routes.projects import (
    apply_project_state_proposal,
    create_project_state_proposal,
    list_project_state_proposals,
    reject_project_state_proposal,
)
from backend.src.schemas import (
    ProjectStateProposalApplyRequest,
    ProjectStateProposalRejectRequest,
    ProjectStateProposalRequest,
)


def _services(tmp_path):
    state = SQLiteStateStore(tmp_path / "state.db")
    return SimpleNamespace(state=state, projects=ProjectService(state))


def _proposal(services, project_id, **changes):
    return services.projects.create_state_proposal(
        project_id,
        proposal=changes or {"current_focus": "Reviewed focus"},
        reason="Review /Users/example/private and .ayex/state.db",
        source="project_workspace",
    )


def _audit_rows(db_path, event_type):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        return conn.execute(
            "SELECT * FROM project_state_audit WHERE event_type = ? ORDER BY created_at, id",
            (event_type,),
        ).fetchall()
    finally:
        conn.close()


def test_proposal_list_is_read_only_and_returns_only_redacted_safe_fields(tmp_path):
    services = _services(tmp_path)
    project = services.projects.create({"name": "AYEX-IA"})
    services.state.create_project_state_proposal(
        project_id=project["id"],
        proposal={
            "current_focus": "/Users/example/private/project",
            "next_actions": ["Inspect .ayex/private.json"],
            "private_payload": "must-not-be-returned",
            "purpose": "token=must-not-be-returned",
        },
        reason="Read /home/example/secret and .env",
        source="test",
    )

    response = list_project_state_proposals(project["id"], services=services)
    payload = response.model_dump(exclude_none=True)

    assert payload["read_only"] is True
    assert payload["canonical_version"] == 1
    assert len(payload["proposals"]) == 1
    item = payload["proposals"][0]
    assert item["changed_fields"] == ["current_focus", "next_actions", "purpose"]
    assert item["changes"]["current_focus"] == "[private_path]"
    assert item["changes"]["next_actions"] == ["Inspect [private_data]"]
    assert item["changes"]["purpose"] == "[sensitive-looking value detected]"
    assert item["reason"] == "Read [private_path] and [private_data]"
    serialized = json.dumps(payload, sort_keys=True)
    assert "private_payload" not in serialized
    assert "must-not-be-returned" not in serialized
    assert "/Users/example" not in serialized
    assert ".ayex" not in serialized
    assert ".env" not in serialized


def test_apply_updates_canonical_state_version_compatibility_and_audit_atomically(tmp_path):
    services = _services(tmp_path)
    project = services.projects.create(
        {
            "name": "AYEX-IA",
            "goal": "Before purpose",
            "current_focus": "Before focus",
            "next_actions": ["Before action"],
            "blocked_by": ["Compatibility risk stays controlled"],
        }
    )
    proposal = _proposal(
        services,
        project["id"],
        purpose="After purpose",
        current_phase="Review",
        current_focus="After focus",
        next_actions=["After action"],
        risks=["Canonical risk"],
    )

    response = apply_project_state_proposal(
        project["id"],
        proposal["id"],
        ProjectStateProposalApplyRequest(confirm=True, expected_version=1),
        services=services,
    )
    state = services.projects.get_state(project["id"])
    compatibility = services.projects.get(project["id"])

    assert response.status == "applied"
    assert response.previous_version == 1
    assert response.version == 2
    assert response.canonical_state is not None
    assert response.canonical_state.version == 2
    assert state["purpose"] == "After purpose"
    assert state["current_phase"] == "Review"
    assert state["current_focus"] == "After focus"
    assert state["next_actions"] == ["After action"]
    assert state["risks"] == ["Canonical risk"]
    assert state["last_reviewed_at"] == state["updated_at"]
    assert compatibility["goal"] == "After purpose"
    assert compatibility["current_focus"] == "After focus"
    assert compatibility["next_actions"] == ["After action"]
    assert compatibility["blocked_by"] == ["Compatibility risk stays controlled"]
    audits = _audit_rows(services.state.path, "project_state_proposal_applied")
    assert len(audits) == 1
    metadata = json.loads(audits[0]["metadata_json"])
    assert metadata == {
        "proposal_id": proposal["id"],
        "changed_fields": ["current_focus", "current_phase", "next_actions", "purpose", "risks"],
        "previous_version": 1,
        "version": 2,
    }
    assert "After purpose" not in audits[0]["summary"]
    assert "After focus" not in audits[0]["metadata_json"]


def test_apply_fails_closed_for_wrong_project_stale_version_and_replay(tmp_path):
    services = _services(tmp_path)
    project = services.projects.create({"name": "Primary", "current_focus": "Before"})
    other = services.projects.create({"name": "Other", "current_focus": "Other"})
    proposal = _proposal(services, project["id"], current_focus="After")

    with pytest.raises(HTTPException) as wrong_project:
        apply_project_state_proposal(
            other["id"],
            proposal["id"],
            ProjectStateProposalApplyRequest(confirm=True, expected_version=1),
            services=services,
        )
    assert wrong_project.value.status_code == 404

    with pytest.raises(HTTPException) as stale:
        apply_project_state_proposal(
            project["id"],
            proposal["id"],
            ProjectStateProposalApplyRequest(confirm=True, expected_version=2),
            services=services,
        )
    assert stale.value.status_code == 409
    assert services.projects.get_state(project["id"])["current_focus"] == "Before"

    apply_project_state_proposal(
        project["id"],
        proposal["id"],
        ProjectStateProposalApplyRequest(confirm=True, expected_version=1),
        services=services,
    )
    with pytest.raises(HTTPException) as replay:
        apply_project_state_proposal(
            project["id"],
            proposal["id"],
            ProjectStateProposalApplyRequest(confirm=True, expected_version=2),
            services=services,
        )
    assert replay.value.status_code == 409
    assert services.projects.get_state(project["id"])["version"] == 2
    assert len(_audit_rows(services.state.path, "project_state_proposal_applied")) == 1


def test_apply_revalidates_legacy_sensitive_proposal_before_canonical_mutation(tmp_path):
    services = _services(tmp_path)
    project = services.projects.create({"name": "AYEX-IA", "current_focus": "Safe focus"})
    proposal = services.state.create_project_state_proposal(
        project_id=project["id"],
        proposal={"current_focus": "token=legacy-sensitive-marker"},
        reason="legacy import",
    )

    with pytest.raises(HTTPException) as blocked:
        apply_project_state_proposal(
            project["id"],
            proposal["id"],
            ProjectStateProposalApplyRequest(confirm=True, expected_version=1),
            services=services,
        )

    assert blocked.value.status_code == 409
    assert services.projects.get_state(project["id"])["current_focus"] == "Safe focus"
    assert len(_audit_rows(services.state.path, "project_state_proposal_applied")) == 0


def test_create_and_apply_reject_private_local_references(tmp_path):
    services = _services(tmp_path)
    project = services.projects.create({"name": "AYEX-IA", "current_focus": "Safe focus"})

    with pytest.raises(HTTPException) as create_blocked:
        create_project_state_proposal(
            project["id"],
            ProjectStateProposalRequest(current_focus="Inspect /Users/example/private/file"),
            services=services,
        )
    assert create_blocked.value.status_code == 422

    legacy = services.state.create_project_state_proposal(
        project_id=project["id"],
        proposal={"current_focus": "Inspect .ayex/private.json"},
        reason="legacy import",
    )
    with pytest.raises(HTTPException) as apply_blocked:
        apply_project_state_proposal(
            project["id"],
            legacy["id"],
            ProjectStateProposalApplyRequest(confirm=True, expected_version=1),
            services=services,
        )
    assert apply_blocked.value.status_code == 409
    assert services.projects.get_state(project["id"])["current_focus"] == "Safe focus"
    assert len(_audit_rows(services.state.path, "project_state_proposal_applied")) == 0


def test_reject_is_explicit_audited_and_idempotent_without_state_mutation(tmp_path):
    services = _services(tmp_path)
    project = services.projects.create({"name": "AYEX-IA", "current_focus": "Canonical"})
    proposal = _proposal(services, project["id"], current_focus="Discarded")
    before = services.projects.get_state(project["id"])

    response = reject_project_state_proposal(
        project["id"],
        proposal["id"],
        ProjectStateProposalRejectRequest(confirm=True),
        services=services,
    )
    assert response.status == "rejected"
    assert response.version == 1
    assert services.projects.get_state(project["id"]) == before

    with pytest.raises(HTTPException) as replay:
        reject_project_state_proposal(
            project["id"],
            proposal["id"],
            ProjectStateProposalRejectRequest(confirm=True),
            services=services,
        )
    assert replay.value.status_code == 409
    assert len(_audit_rows(services.state.path, "project_state_proposal_rejected")) == 1


def test_concurrent_apply_allows_one_version_increment_and_one_audit(tmp_path):
    db_path = tmp_path / "state.db"
    first = SQLiteStateStore(db_path)
    project = first.create_project(name="AYEX-IA", current_focus="Before")
    proposal = first.create_project_state_proposal(
        project_id=project["id"],
        proposal={"current_focus": "After"},
    )
    stores = [SQLiteStateStore(db_path), SQLiteStateStore(db_path)]

    def apply(store):
        try:
            result = store.apply_project_state_proposal(
                project_id=project["id"],
                proposal_id=proposal["id"],
                expected_version=1,
            )
            return result["status"]
        except ProjectStateProposalError as exc:
            return exc.code

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(apply, stores))

    assert sorted(outcomes) == ["applied", "project_state_proposal_not_pending"]
    state = first.get_project_state(project["id"])
    assert state["current_focus"] == "After"
    assert state["version"] == 2
    assert len(_audit_rows(db_path, "project_state_proposal_applied")) == 1
