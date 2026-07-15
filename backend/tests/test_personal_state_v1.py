from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import sqlite3
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.src.memory.sqlite_state import SQLiteStateStore
from backend.src.personal_state.service import PersonalStateError, PersonalStateService
from backend.src.routes import personal_state as personal_state_route
from backend.src.schemas import (
    PersonalStateProposalApplyRequest,
    PersonalStateProposalRejectRequest,
    PersonalStateProposalUndoRequest,
)


def _services(tmp_path):
    state = SQLiteStateStore(tmp_path / "state.db")
    return SimpleNamespace(state=state, personal_state=PersonalStateService(state))


def _proposal(service, *, item_type="task", operation="create", target_id="", expected_version=None, changes=None):
    return service.create_proposal(
        {
            "item_type": item_type,
            "operation": operation,
            "target_id": target_id,
            "expected_version": expected_version,
            "changes": changes if changes is not None else {"title": "Reviewed item"},
            "reason": "Explicit operator review",
            "source": "user",
        }
    )


def _applied_item(service, *, item_type="task", changes=None):
    proposal = _proposal(service, item_type=item_type, changes=changes)
    applied = service.apply_proposal(proposal["id"], expected_version=0, actor="user")
    return proposal, applied, service.get_item(applied["target_id"])


def _audit_rows(db_path, event_type=""):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        if event_type:
            return conn.execute(
                "SELECT * FROM personal_state_audit WHERE event_type = ? ORDER BY created_at, id",
                (event_type,),
            ).fetchall()
        return conn.execute("SELECT * FROM personal_state_audit ORDER BY created_at, id").fetchall()
    finally:
        conn.close()


def _proposal_row(db_path, proposal_id):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        return conn.execute(
            "SELECT * FROM personal_state_proposals WHERE id = ?",
            (proposal_id,),
        ).fetchone()
    finally:
        conn.close()


def test_tables_are_created_without_raw_payload_or_evidence_columns(tmp_path):
    services = _services(tmp_path)
    conn = sqlite3.connect(services.state.path)
    try:
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name LIKE 'personal_state_%'"
            ).fetchall()
        }
        proposal_columns = {
            row[1] for row in conn.execute("PRAGMA table_info(personal_state_proposals)").fetchall()
        }
        audit_columns = {
            row[1] for row in conn.execute("PRAGMA table_info(personal_state_audit)").fetchall()
        }
    finally:
        conn.close()

    assert tables == {"personal_state_items", "personal_state_proposals", "personal_state_audit"}
    assert not any("payload" in column or "evidence" in column for column in proposal_columns | audit_columns)
    assert services.state.counts()["personal_state_items"] == 0


def test_create_is_pending_only_then_apply_uses_absent_version_zero(tmp_path):
    services = _services(tmp_path)
    proposal = _proposal(
        services.personal_state,
        changes={"title": "Ship state wave", "summary": "Bounded canonical task", "priority": 5},
    )

    assert proposal["status"] == "pending_review"
    assert proposal["expected_version"] is None
    assert proposal["changed_fields"] == ["priority", "summary", "title"]
    assert services.personal_state.list_items()["items"] == []

    with pytest.raises(PersonalStateError) as stale:
        services.personal_state.apply_proposal(proposal["id"], expected_version=1, actor="user")
    assert stale.value.code == "personal_state_version_conflict"
    assert _proposal_row(services.state.path, proposal["id"])["status"] == "pending_review"

    applied = services.personal_state.apply_proposal(proposal["id"], expected_version=0, actor="user")
    item = services.personal_state.get_item(applied["target_id"])

    assert applied["status"] == "applied"
    assert applied["applied_version"] == 1
    assert applied["undo_available"] is True
    assert item["title"] == "Ship state wave"
    assert item["version"] == 1
    assert len(_audit_rows(services.state.path, "personal_state_proposal_applied")) == 1


def test_references_fail_closed_and_valid_project_goal_refs_apply(tmp_path):
    services = _services(tmp_path)
    project = services.state.create_project(name="AYEX-IA")
    _, goal_apply, goal = _applied_item(
        services.personal_state,
        item_type="goal",
        changes={"title": "Release v1", "project_id": project["id"]},
    )

    task = _proposal(
        services.personal_state,
        changes={
            "title": "Run acceptance",
            "project_id": project["id"],
            "goal_id": goal_apply["target_id"],
        },
    )
    applied = services.personal_state.apply_proposal(task["id"], expected_version=0, actor="user")
    item = services.personal_state.get_item(applied["target_id"])
    assert item["project_id"] == project["id"]
    assert item["goal_id"] == goal["id"]

    for changes in (
        {"title": "Missing project", "project_id": "missing"},
        {"title": "Missing goal", "goal_id": "missing"},
    ):
        with pytest.raises(PersonalStateError) as blocked:
            _proposal(services.personal_state, changes=changes)
        assert blocked.value.code in {"personal_state_project_not_found", "personal_state_goal_not_found"}


def test_due_counts_are_bounded_and_ignore_done_or_paused_items(tmp_path):
    services = _services(tmp_path)
    _applied_item(
        services.personal_state,
        changes={"title": "Due task", "due_at": "2020-01-01T00:00:00Z"},
    )
    _applied_item(
        services.personal_state,
        changes={"title": "Done task", "due_at": "2020-01-01T00:00:00Z", "status": "done"},
    )
    _applied_item(
        services.personal_state,
        item_type="routine",
        changes={"title": "Due routine", "next_occurrence": "2020-01-01T00:00:00Z"},
    )
    _applied_item(
        services.personal_state,
        item_type="routine",
        changes={
            "title": "Paused routine",
            "next_occurrence": "2020-01-01T00:00:00Z",
            "status": "paused",
        },
    )

    result = services.personal_state.list_items(limit=100)
    assert len(result["items"]) == 4
    assert result["counts"] == {
        "goal": 0,
        "task": 2,
        "routine": 2,
        "due_tasks": 1,
        "due_routines": 1,
    }


def test_two_version_bound_updates_allow_only_one_apply(tmp_path):
    services = _services(tmp_path)
    _, _, item = _applied_item(services.personal_state, changes={"title": "Before"})
    first = _proposal(
        services.personal_state,
        operation="update",
        target_id=item["id"],
        expected_version=1,
        changes={"title": "First"},
    )
    second = _proposal(
        services.personal_state,
        operation="update",
        target_id=item["id"],
        expected_version=1,
        changes={"title": "Second"},
    )

    services.personal_state.apply_proposal(first["id"], expected_version=1, actor="user")
    with pytest.raises(PersonalStateError) as stale:
        services.personal_state.apply_proposal(second["id"], expected_version=1, actor="user")

    assert stale.value.code == "personal_state_version_conflict"
    assert services.personal_state.get_item(item["id"])["title"] == "First"
    assert _proposal_row(services.state.path, second["id"])["status"] == "pending_review"


def test_archive_is_soft_and_undo_restores_with_new_version(tmp_path):
    services = _services(tmp_path)
    _, _, item = _applied_item(
        services.personal_state,
        changes={"title": "Keep record", "status": "in_progress"},
    )
    archive = _proposal(
        services.personal_state,
        operation="archive",
        target_id=item["id"],
        expected_version=1,
        changes={},
    )

    applied = services.personal_state.apply_proposal(archive["id"], expected_version=1, actor="user")
    archived = services.personal_state.get_item(item["id"])
    assert applied["operation"] == "archive"
    assert archived["status"] == "archived"
    assert archived["version"] == 2
    assert services.personal_state.list_items()["items"] == []

    undone = services.personal_state.undo_proposal(
        archive["id"], expected_version=2, reason="Restore reviewed task", actor="user"
    )
    restored = services.personal_state.get_item(item["id"])
    assert undone["status"] == "undone"
    assert restored["status"] == "in_progress"
    assert restored["version"] == 3

    with pytest.raises(PersonalStateError) as bypass:
        _proposal(
            services.personal_state,
            operation="update",
            target_id=item["id"],
            expected_version=3,
            changes={"status": "archived"},
        )
    assert bypass.value.code == "personal_state_archive_operation_required"


def test_undo_create_archives_instead_of_hard_delete(tmp_path):
    services = _services(tmp_path)
    proposal, applied, item = _applied_item(services.personal_state, changes={"title": "Temporary task"})

    services.personal_state.undo_proposal(
        proposal["id"], expected_version=1, reason="Undo reviewed create", actor="user"
    )
    archived = services.personal_state.get_item(applied["target_id"])

    assert item["version"] == 1
    assert archived is not None
    assert archived["status"] == "archived"
    assert archived["version"] == 2
    assert services.state.counts()["personal_state_items"] == 1


def test_undo_is_stale_after_later_update(tmp_path):
    services = _services(tmp_path)
    _, _, item = _applied_item(services.personal_state, changes={"title": "v1"})
    first = _proposal(
        services.personal_state,
        operation="update",
        target_id=item["id"],
        expected_version=1,
        changes={"title": "v2"},
    )
    services.personal_state.apply_proposal(first["id"], expected_version=1, actor="user")
    second = _proposal(
        services.personal_state,
        operation="update",
        target_id=item["id"],
        expected_version=2,
        changes={"title": "v3"},
    )
    services.personal_state.apply_proposal(second["id"], expected_version=2, actor="user")

    with pytest.raises(PersonalStateError) as stale:
        services.personal_state.undo_proposal(
            first["id"], expected_version=3, reason="Stale undo attempt", actor="user"
        )
    assert stale.value.code == "personal_state_undo_stale"
    assert services.personal_state.get_item(item["id"])["title"] == "v3"


def test_sensitive_and_private_values_are_rejected_and_legacy_apply_is_revalidated(tmp_path):
    services = _services(tmp_path)
    for changes in (
        {"title": "token=unsafe"},
        {"title": "Inspect /Users/example/private/file"},
        {"title": "Inspect .ayex/private.json"},
    ):
        with pytest.raises(PersonalStateError) as blocked:
            _proposal(services.personal_state, changes=changes)
        assert blocked.value.code == "personal_state_sensitive"

    conn = sqlite3.connect(services.state.path)
    try:
        conn.execute(
            """
            INSERT INTO personal_state_proposals(
                id, status, item_type, operation, target_id, expected_version,
                changed_fields_json, changes_json, redacted_summary, risk_level,
                reason, source, created_at, reviewed_at
            ) VALUES(?, 'pending_review', 'task', 'create', '', NULL, ?, ?, ?, 'low', ?, 'user', ?, '')
            """,
            (
                "legacy-sensitive",
                json.dumps(["title"]),
                json.dumps({"title": "token=legacy-secret"}),
                "Pending task create proposal.",
                "Legacy review",
                "2026-07-15T00:00:00",
            ),
        )
        conn.commit()
    finally:
        conn.close()

    listed = personal_state_route.list_personal_state_proposals(limit=50, status=None, services=services)
    legacy = next(row for row in listed.proposals if row.id == "legacy-sensitive")
    assert legacy.changes["title"] == "[sensitive-looking value detected]"
    with pytest.raises(PersonalStateError) as blocked_apply:
        services.personal_state.apply_proposal("legacy-sensitive", expected_version=0, actor="user")
    assert blocked_apply.value.code == "personal_state_sensitive"
    assert services.state.counts()["personal_state_items"] == 0


def test_undo_snapshot_integrity_tampering_is_blocked(tmp_path):
    services = _services(tmp_path)
    _, _, item = _applied_item(services.personal_state, changes={"title": "Before"})
    update = _proposal(
        services.personal_state,
        operation="update",
        target_id=item["id"],
        expected_version=1,
        changes={"title": "After"},
    )
    services.personal_state.apply_proposal(update["id"], expected_version=1, actor="user")

    conn = sqlite3.connect(services.state.path)
    try:
        snapshot = json.loads(
            conn.execute(
                "SELECT before_state_json FROM personal_state_proposals WHERE id = ?",
                (update["id"],),
            ).fetchone()[0]
        )
        snapshot["item"]["title"] = "Tampered"
        conn.execute(
            "UPDATE personal_state_proposals SET before_state_json = ? WHERE id = ?",
            (json.dumps(snapshot), update["id"]),
        )
        conn.commit()
    finally:
        conn.close()

    with pytest.raises(PersonalStateError) as integrity:
        services.personal_state.undo_proposal(
            update["id"], expected_version=2, reason="Integrity verification", actor="user"
        )
    assert integrity.value.code == "personal_state_snapshot_integrity"
    assert services.personal_state.get_item(item["id"])["title"] == "After"


def test_concurrent_apply_commits_one_item_and_one_apply_audit(tmp_path):
    db_path = tmp_path / "state.db"
    first = PersonalStateService(SQLiteStateStore(db_path))
    proposal = _proposal(first, changes={"title": "Concurrent create"})
    services = [PersonalStateService(SQLiteStateStore(db_path)), PersonalStateService(SQLiteStateStore(db_path))]

    def apply(service):
        try:
            return service.apply_proposal(proposal["id"], expected_version=0, actor="user")["status"]
        except PersonalStateError as exc:
            return exc.code

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(apply, services))

    assert sorted(outcomes) == ["applied", "personal_state_proposal_not_pending"]
    state = first.list_items()
    assert len(state["items"]) == 1
    assert len(_audit_rows(db_path, "personal_state_proposal_applied")) == 1


def test_apply_rolls_back_item_proposal_and_audit_atomically(tmp_path):
    services = _services(tmp_path)
    proposal = _proposal(services.personal_state, changes={"title": "Atomic create"})
    audit_count = len(_audit_rows(services.state.path))
    conn = sqlite3.connect(services.state.path)
    try:
        conn.executescript(
            """
            CREATE TRIGGER fail_personal_state_apply
            BEFORE UPDATE OF status ON personal_state_proposals
            WHEN NEW.status = 'applied'
            BEGIN
                SELECT RAISE(ABORT, 'forced apply failure');
            END;
            """
        )
        conn.commit()
    finally:
        conn.close()

    with pytest.raises(sqlite3.DatabaseError):
        services.personal_state.apply_proposal(proposal["id"], expected_version=0, actor="user")

    assert services.state.counts()["personal_state_items"] == 0
    assert _proposal_row(services.state.path, proposal["id"])["status"] == "pending_review"
    assert len(_audit_rows(services.state.path)) == audit_count


def test_reject_rolls_back_proposal_when_audit_insert_fails(tmp_path):
    services = _services(tmp_path)
    proposal = _proposal(services.personal_state, changes={"title": "Reject atomically"})
    conn = sqlite3.connect(services.state.path)
    try:
        conn.executescript(
            """
            CREATE TRIGGER fail_personal_state_reject_audit
            BEFORE INSERT ON personal_state_audit
            WHEN NEW.event_type = 'personal_state_proposal_rejected'
            BEGIN
                SELECT RAISE(ABORT, 'forced reject audit failure');
            END;
            """
        )
        conn.commit()
    finally:
        conn.close()

    with pytest.raises(sqlite3.DatabaseError):
        services.personal_state.reject_proposal(proposal["id"], actor="user")

    assert _proposal_row(services.state.path, proposal["id"])["status"] == "pending_review"
    assert len(_audit_rows(services.state.path, "personal_state_proposal_rejected")) == 0


def test_undo_rolls_back_item_and_proposal_atomically(tmp_path):
    services = _services(tmp_path)
    proposal, applied, before = _applied_item(
        services.personal_state,
        changes={"title": "Undo atomically", "status": "in_progress"},
    )
    conn = sqlite3.connect(services.state.path)
    try:
        conn.executescript(
            """
            CREATE TRIGGER fail_personal_state_undo
            BEFORE UPDATE OF status ON personal_state_proposals
            WHEN NEW.status = 'undone'
            BEGIN
                SELECT RAISE(ABORT, 'forced undo failure');
            END;
            """
        )
        conn.commit()
    finally:
        conn.close()

    with pytest.raises(sqlite3.DatabaseError):
        services.personal_state.undo_proposal(
            proposal["id"], expected_version=1, reason="Atomic undo verification", actor="user"
        )

    assert services.personal_state.get_item(applied["target_id"]) == before
    assert _proposal_row(services.state.path, proposal["id"])["status"] == "applied"
    assert len(_audit_rows(services.state.path, "personal_state_proposal_undone")) == 0


def test_routes_expose_frozen_shapes_and_require_explicit_confirmation(tmp_path):
    services = _services(tmp_path)
    app = FastAPI()
    app.state.services = services
    app.include_router(personal_state_route.router)

    with TestClient(app) as client:
        created = client.post(
            "/personal/state-proposals",
            json={
                "item_type": "routine",
                "operation": "create",
                "changes": {"title": "Daily review", "cadence": "daily"},
                "reason": "Create reviewed routine",
                "source": "chat",
            },
        )
        before = client.get("/personal/state")
        unconfirmed = client.post(
            f"/personal/state-proposals/{created.json()['id']}/apply",
            json={"confirm": False, "expected_version": 0},
        )
        applied = client.post(
            f"/personal/state-proposals/{created.json()['id']}/apply",
            json={"confirm": True, "expected_version": 0},
        )
        item = client.get(f"/personal/state/{applied.json()['target_id']}")
        proposals = client.get("/personal/state-proposals?status=applied&limit=100")

    assert created.status_code == 200
    assert created.json()["status"] == "pending_review"
    assert set(created.json()) == {
        "id",
        "status",
        "item_type",
        "operation",
        "target_id",
        "expected_version",
        "changed_fields",
        "changes",
        "redacted_summary",
        "risk_level",
        "reason",
        "source",
        "created_at",
        "reviewed_at",
        "applied_version",
        "undo_available",
        "undone_at",
    }
    assert before.json() == {
        "ok": True,
        "items": [],
        "counts": {"goal": 0, "task": 0, "routine": 0, "due_tasks": 0, "due_routines": 0},
    }
    assert unconfirmed.status_code == 422
    assert applied.status_code == 200
    assert item.status_code == 200
    assert item.json()["item_type"] == "routine"
    assert proposals.json()["ok"] is True
    assert len(proposals.json()["proposals"]) == 1


def test_review_requests_require_literal_confirmation_and_versions():
    with pytest.raises(ValidationError):
        PersonalStateProposalApplyRequest(confirm=False, expected_version=0)
    with pytest.raises(ValidationError):
        PersonalStateProposalRejectRequest(confirm=False)
    with pytest.raises(ValidationError):
        PersonalStateProposalUndoRequest(confirm=True, expected_version=0, reason="Valid reason")
