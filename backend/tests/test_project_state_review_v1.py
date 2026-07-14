from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import sqlite3
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from backend.src.memory.sqlite_state import ProjectStateProposalError, SQLiteStateStore
from backend.src.projects.service import ProjectService
from backend.src.routes.projects import (
    apply_project_state_proposal,
    create_project_state_proposal,
    list_project_state_proposals,
    reject_project_state_proposal,
    undo_project_state_proposal,
)
from backend.src.schemas import (
    ProjectStateProposalApplyRequest,
    ProjectStateProposalRejectRequest,
    ProjectStateProposalRequest,
    ProjectStateProposalUndoRequest,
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


def _proposal_row(db_path, proposal_id):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        return conn.execute(
            "SELECT * FROM project_state_proposals WHERE id = ?",
            (proposal_id,),
        ).fetchone()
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
    applied_list = list_project_state_proposals(project["id"], services=services)
    assert applied_list.proposals[0].applied_version == 2
    assert applied_list.proposals[0].undo_available is True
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


def test_undo_restores_snapshot_increments_version_syncs_projection_and_audits(tmp_path):
    services = _services(tmp_path)
    project = services.projects.create(
        {
            "name": "AYEX-IA",
            "goal": "Original purpose",
            "current_focus": "Original focus",
            "next_actions": ["Original action"],
            "blocked_by": ["Compatibility risk"],
        }
    )
    proposal = _proposal(
        services,
        project["id"],
        purpose="Applied purpose",
        current_phase="Applied phase",
        current_focus="Applied focus",
        decisions=["Applied decision"],
        risks=["Applied risk"],
        next_actions=["Applied action"],
    )
    apply_project_state_proposal(
        project["id"],
        proposal["id"],
        ProjectStateProposalApplyRequest(confirm=True, expected_version=1),
        services=services,
    )

    response = undo_project_state_proposal(
        project["id"],
        proposal["id"],
        ProjectStateProposalUndoRequest(
            confirm=True,
            expected_version=2,
            reason="Operator restored the verified previous state",
        ),
        services=services,
    )
    state = services.projects.get_state(project["id"])
    compatibility = services.projects.get(project["id"])
    stored_proposal = _proposal_row(services.state.path, proposal["id"])

    assert response.status == "undone"
    assert response.previous_version == 2
    assert response.version == 3
    assert response.undone_at
    assert response.canonical_state is not None
    assert response.canonical_state.version == 3
    assert state["purpose"] == "Original purpose"
    assert state["current_phase"] == ""
    assert state["current_focus"] == "Original focus"
    assert state["decisions"] == []
    assert state["risks"] == ["Compatibility risk"]
    assert state["next_actions"] == ["Original action"]
    assert state["version"] == 3
    assert compatibility["goal"] == "Original purpose"
    assert compatibility["current_focus"] == "Original focus"
    assert compatibility["next_actions"] == ["Original action"]
    assert compatibility["blocked_by"] == ["Compatibility risk"]
    assert stored_proposal["status"] == "undone"
    assert stored_proposal["applied_version"] == 2
    assert stored_proposal["before_state_json"]
    assert stored_proposal["before_state_hash"]
    assert stored_proposal["undo_reason"] == "Operator restored the verified previous state"

    audits = _audit_rows(services.state.path, "project_state_proposal_undone")
    assert len(audits) == 1
    metadata = json.loads(audits[0]["metadata_json"])
    assert metadata == {
        "proposal_id": proposal["id"],
        "changed_fields": [
            "current_focus",
            "current_phase",
            "decisions",
            "next_actions",
            "purpose",
            "risks",
        ],
        "applied_version": 2,
        "previous_version": 2,
        "version": 3,
        "reason_recorded": True,
    }
    serialized_audit = f'{audits[0]["summary"]}\n{audits[0]["metadata_json"]}'
    assert "Applied purpose" not in serialized_audit
    assert "Original purpose" not in serialized_audit
    assert "Operator restored" not in serialized_audit

    proposal_list = list_project_state_proposals(project["id"], services=services)
    assert proposal_list.proposals[0].status == "undone"
    assert proposal_list.proposals[0].undo_available is False


def test_undo_fails_closed_for_wrong_project_stale_version_and_replay(tmp_path):
    services = _services(tmp_path)
    project = services.projects.create({"name": "Primary", "current_focus": "Before"})
    other = services.projects.create({"name": "Other", "current_focus": "Other"})
    proposal = _proposal(services, project["id"], current_focus="After")
    apply_project_state_proposal(
        project["id"],
        proposal["id"],
        ProjectStateProposalApplyRequest(confirm=True, expected_version=1),
        services=services,
    )

    with pytest.raises(HTTPException) as wrong_project:
        undo_project_state_proposal(
            other["id"],
            proposal["id"],
            ProjectStateProposalUndoRequest(confirm=True, expected_version=1, reason="Wrong project check"),
            services=services,
        )
    assert wrong_project.value.status_code == 404

    with pytest.raises(HTTPException) as stale_request:
        undo_project_state_proposal(
            project["id"],
            proposal["id"],
            ProjectStateProposalUndoRequest(confirm=True, expected_version=1, reason="Stale version check"),
            services=services,
        )
    assert stale_request.value.status_code == 409
    assert services.projects.get_state(project["id"])["current_focus"] == "After"

    undo_project_state_proposal(
        project["id"],
        proposal["id"],
        ProjectStateProposalUndoRequest(confirm=True, expected_version=2, reason="Restore prior focus"),
        services=services,
    )
    with pytest.raises(HTTPException) as replay:
        undo_project_state_proposal(
            project["id"],
            proposal["id"],
            ProjectStateProposalUndoRequest(confirm=True, expected_version=3, reason="Replay check"),
            services=services,
        )
    assert replay.value.status_code == 409
    assert services.projects.get_state(project["id"])["version"] == 3
    assert len(_audit_rows(services.state.path, "project_state_proposal_undone")) == 1


def test_undo_is_bound_to_the_proposal_applied_version(tmp_path):
    services = _services(tmp_path)
    project = services.projects.create({"name": "AYEX-IA", "current_focus": "v1"})
    first = _proposal(services, project["id"], current_focus="v2")
    apply_project_state_proposal(
        project["id"],
        first["id"],
        ProjectStateProposalApplyRequest(confirm=True, expected_version=1),
        services=services,
    )
    second = _proposal(services, project["id"], current_focus="v3")
    apply_project_state_proposal(
        project["id"],
        second["id"],
        ProjectStateProposalApplyRequest(confirm=True, expected_version=2),
        services=services,
    )

    with pytest.raises(HTTPException) as stale_proposal:
        undo_project_state_proposal(
            project["id"],
            first["id"],
            ProjectStateProposalUndoRequest(confirm=True, expected_version=3, reason="Restore old proposal"),
            services=services,
        )
    assert stale_proposal.value.status_code == 409
    assert services.projects.get_state(project["id"])["current_focus"] == "v3"
    assert len(_audit_rows(services.state.path, "project_state_proposal_undone")) == 0


def test_undo_fails_closed_without_snapshot_or_with_sensitive_snapshot(tmp_path):
    services = _services(tmp_path)
    project = services.projects.create({"name": "AYEX-IA", "current_focus": "Before"})
    proposal = _proposal(services, project["id"], current_focus="After")
    apply_project_state_proposal(
        project["id"],
        proposal["id"],
        ProjectStateProposalApplyRequest(confirm=True, expected_version=1),
        services=services,
    )

    conn = sqlite3.connect(services.state.path)
    try:
        conn.execute(
            "UPDATE project_state_proposals SET before_state_json = '' WHERE id = ?",
            (proposal["id"],),
        )
        conn.commit()
    finally:
        conn.close()
    with pytest.raises(HTTPException) as missing_snapshot:
        undo_project_state_proposal(
            project["id"],
            proposal["id"],
            ProjectStateProposalUndoRequest(confirm=True, expected_version=2, reason="Legacy undo check"),
            services=services,
        )
    assert missing_snapshot.value.status_code == 409

    conn = sqlite3.connect(services.state.path)
    try:
        conn.execute(
            "UPDATE project_state_proposals SET before_state_json = ? WHERE id = ?",
            (json.dumps({"current_focus": "token=sensitive-marker"}), proposal["id"]),
        )
        conn.commit()
    finally:
        conn.close()
    with pytest.raises(HTTPException) as sensitive_snapshot:
        undo_project_state_proposal(
            project["id"],
            proposal["id"],
            ProjectStateProposalUndoRequest(confirm=True, expected_version=2, reason="Sensitive undo check"),
            services=services,
        )
    assert sensitive_snapshot.value.status_code == 409
    assert services.projects.get_state(project["id"])["current_focus"] == "After"
    assert len(_audit_rows(services.state.path, "project_state_proposal_undone")) == 0


def test_undo_fails_closed_when_snapshot_integrity_hash_does_not_match(tmp_path):
    services = _services(tmp_path)
    project = services.projects.create({"name": "AYEX-IA", "current_focus": "Before"})
    proposal = _proposal(services, project["id"], current_focus="After")
    apply_project_state_proposal(
        project["id"],
        proposal["id"],
        ProjectStateProposalApplyRequest(confirm=True, expected_version=1),
        services=services,
    )
    stored = _proposal_row(services.state.path, proposal["id"])
    tampered_snapshot = json.loads(stored["before_state_json"])
    tampered_snapshot["current_focus"] = "Different but safe state"
    conn = sqlite3.connect(services.state.path)
    try:
        conn.execute(
            "UPDATE project_state_proposals SET before_state_json = ? WHERE id = ?",
            (json.dumps(tampered_snapshot), proposal["id"]),
        )
        conn.commit()
    finally:
        conn.close()

    with pytest.raises(HTTPException) as integrity_failure:
        undo_project_state_proposal(
            project["id"],
            proposal["id"],
            ProjectStateProposalUndoRequest(confirm=True, expected_version=2, reason="Integrity check"),
            services=services,
        )
    assert integrity_failure.value.status_code == 409
    assert services.projects.get_state(project["id"])["current_focus"] == "After"
    assert len(_audit_rows(services.state.path, "project_state_proposal_undone")) == 0


def test_undo_rejects_sensitive_or_private_reason_without_mutation(tmp_path):
    services = _services(tmp_path)
    project = services.projects.create({"name": "AYEX-IA", "current_focus": "Before"})
    proposal = _proposal(services, project["id"], current_focus="After")
    apply_project_state_proposal(
        project["id"],
        proposal["id"],
        ProjectStateProposalApplyRequest(confirm=True, expected_version=1),
        services=services,
    )

    for reason in ("token=sensitive-marker", "Inspect /Users/example/private/file"):
        with pytest.raises(HTTPException) as blocked:
            undo_project_state_proposal(
                project["id"],
                proposal["id"],
                ProjectStateProposalUndoRequest(confirm=True, expected_version=2, reason=reason),
                services=services,
            )
        assert blocked.value.status_code == 422
    assert services.projects.get_state(project["id"])["version"] == 2
    assert _proposal_row(services.state.path, proposal["id"])["status"] == "applied"


def test_undo_request_requires_explicit_confirmation_and_bounded_reason(tmp_path):
    with pytest.raises(ValidationError):
        ProjectStateProposalUndoRequest(confirm=False, expected_version=1, reason="Valid reason")
    with pytest.raises(ValidationError):
        ProjectStateProposalUndoRequest(confirm=True, expected_version=0, reason="Valid reason")
    with pytest.raises(ValidationError):
        ProjectStateProposalUndoRequest(confirm=True, expected_version=1, reason="x" * 501)

    services = _services(tmp_path)
    project = services.projects.create({"name": "AYEX-IA", "current_focus": "Before"})
    proposal = _proposal(services, project["id"], current_focus="After")
    apply_project_state_proposal(
        project["id"],
        proposal["id"],
        ProjectStateProposalApplyRequest(confirm=True, expected_version=1),
        services=services,
    )
    with pytest.raises(HTTPException) as whitespace_reason:
        undo_project_state_proposal(
            project["id"],
            proposal["id"],
            ProjectStateProposalUndoRequest(confirm=True, expected_version=2, reason="   "),
            services=services,
        )
    assert whitespace_reason.value.status_code == 422
    assert services.projects.get_state(project["id"])["version"] == 2


def test_concurrent_undo_allows_one_restore_version_and_one_audit(tmp_path):
    db_path = tmp_path / "state.db"
    first = SQLiteStateStore(db_path)
    project = first.create_project(name="AYEX-IA", current_focus="Before")
    proposal = first.create_project_state_proposal(
        project_id=project["id"],
        proposal={"current_focus": "After"},
    )
    first.apply_project_state_proposal(
        project_id=project["id"],
        proposal_id=proposal["id"],
        expected_version=1,
    )
    stores = [SQLiteStateStore(db_path), SQLiteStateStore(db_path)]

    def undo(store):
        try:
            result = store.undo_project_state_proposal(
                project_id=project["id"],
                proposal_id=proposal["id"],
                expected_version=2,
                reason="Concurrent operator restore",
            )
            return result["status"]
        except ProjectStateProposalError as exc:
            return exc.code

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(undo, stores))

    assert sorted(outcomes) == ["project_state_proposal_already_undone", "undone"]
    state = first.get_project_state(project["id"])
    assert state["current_focus"] == "Before"
    assert state["version"] == 3
    assert len(_audit_rows(db_path, "project_state_proposal_undone")) == 1


def test_undo_rolls_back_state_projection_proposal_and_audit_atomically(tmp_path):
    services = _services(tmp_path)
    project = services.projects.create(
        {
            "name": "AYEX-IA",
            "goal": "Before purpose",
            "current_focus": "Before focus",
            "next_actions": ["Before action"],
        }
    )
    proposal = _proposal(
        services,
        project["id"],
        purpose="After purpose",
        current_focus="After focus",
        next_actions=["After action"],
    )
    apply_project_state_proposal(
        project["id"],
        proposal["id"],
        ProjectStateProposalApplyRequest(confirm=True, expected_version=1),
        services=services,
    )
    state_before_failure = services.projects.get_state(project["id"])
    compatibility_before_failure = services.projects.get(project["id"])

    conn = sqlite3.connect(services.state.path)
    try:
        conn.execute(
            """
            CREATE TRIGGER fail_project_state_undo
            BEFORE UPDATE OF status ON project_state_proposals
            WHEN NEW.status = 'undone'
            BEGIN
                SELECT RAISE(ABORT, 'forced undo failure');
            END
            """
        )
        conn.commit()
    finally:
        conn.close()

    with pytest.raises(sqlite3.DatabaseError):
        services.state.undo_project_state_proposal(
            project_id=project["id"],
            proposal_id=proposal["id"],
            expected_version=2,
            reason="Atomic rollback verification",
        )

    assert services.projects.get_state(project["id"]) == state_before_failure
    assert services.projects.get(project["id"]) == compatibility_before_failure
    stored_proposal = _proposal_row(services.state.path, proposal["id"])
    assert stored_proposal["status"] == "applied"
    assert stored_proposal["undo_reason"] == ""
    assert len(_audit_rows(services.state.path, "project_state_proposal_undone")) == 0


def test_project_state_undo_migration_is_idempotent_for_legacy_database(tmp_path):
    db_path = tmp_path / "legacy-state.db"
    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(
            """
            CREATE TABLE schema_migrations (
                version TEXT PRIMARY KEY,
                applied_at TEXT NOT NULL
            );
            INSERT INTO schema_migrations(version, applied_at)
            VALUES('0001_project_state_v1', '2026-01-01T00:00:00');
            CREATE TABLE project_state_proposals (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending_review',
                proposal_json TEXT NOT NULL,
                reason TEXT DEFAULT '',
                source TEXT DEFAULT 'user',
                created_at TEXT NOT NULL,
                reviewed_at TEXT DEFAULT ''
            );
            """
        )
        conn.commit()
    finally:
        conn.close()

    SQLiteStateStore(db_path)
    SQLiteStateStore(db_path)

    conn = sqlite3.connect(db_path)
    try:
        columns = {
            row[1]
            for row in conn.execute("PRAGMA table_info(project_state_proposals)").fetchall()
        }
        migration_count = conn.execute(
            "SELECT COUNT(*) FROM schema_migrations WHERE version = ?",
            ("0007_project_state_undo_v1",),
        ).fetchone()[0]
    finally:
        conn.close()
    assert {
        "before_state_json",
        "before_state_hash",
        "applied_version",
        "undone_at",
        "undo_reason",
    }.issubset(columns)
    assert migration_count == 1
