from __future__ import annotations

import asyncio
import json
import shutil
import sqlite3
from types import SimpleNamespace

import pytest
from fastapi import FastAPI, HTTPException
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse

import backend.src.routes.action as legacy_action_route
import backend.src.routes.chat as chat_route
import backend.src.routes.operator_focus as focus_route
import backend.src.routes.operator_snapshot as snapshot_route
import backend.src.self_observation.repo_scanner as repo_scanner
import backend.src.self_observation.service as repo_observation_service
from backend.src.actions.low_risk import LowRiskActionService
from backend.src.context_engine.candidates import (
    CandidateImportance,
    CandidateSourceKind,
    MemoryCandidateDisposition,
    MemoryCandidateType,
    extract_memory_candidates_from_user_text,
)
from backend.src.context_engine.models import SensitivityLevel
from backend.src.context_engine.review_queue import (
    MemoryReviewQueueItem,
    MemoryReviewStatus,
    enqueue_memory_review_candidates,
    read_memory_review_queue_items,
    write_memory_review_queue_items,
)
from backend.src.memory.migration_inventory import build_legacy_memory_inventory
from backend.src.memory.sqlite_state import SQLiteStateStore
from backend.src.middleware.auth_middleware import AuthMiddleware
from backend.src.personal_state.service import PersonalStateService
from backend.src.routes.action import action as execute_legacy_action
from backend.src.routes.actions import execute_action as execute_generic_action
from backend.src.routes.auth import router as auth_router
from backend.src.routes.low_risk_actions import (
    approve_low_risk_action_proposal,
    create_low_risk_action_proposal,
    execute_low_risk_action_proposal,
    list_low_risk_action_proposals,
    undo_low_risk_action_execution,
)
from backend.src.routes.memory_review import (
    apply_memory_review_item,
    approve_memory_review_item,
    undo_memory_record,
)
from backend.src.schemas import (
    ActionExecuteRequest,
    ActionRequest,
    ChatRequest,
    LowRiskActionApprovalRequest,
    LowRiskActionExecuteRequest,
    LowRiskActionProposalRequest,
    LowRiskActionUndoRequest,
    MemoryApplyRequest,
    MemoryUndoRequest,
    OperatorFocusPinRequest,
)
from backend.src.self_observation.service import RepoObservationService
from backend.src.services.chat_context_packet import build_chat_context_packet
from backend.src.services.chat_store import ChatStore
from backend.src.services.session_repository import SessionRepository
from backend.tests.conftest import make_settings
from scripts.inventory_legacy_memory import main as inventory_memory_main
from scripts.migrate_chat_sessions import APPLY_CONFIRMATION, main as migrate_sessions_main


LOCAL_DATE = "2026-07-15"


async def _allow(_request: Request):
    return JSONResponse({"ok": True})


def _middleware_request(path: str, headers: dict[str, str] | None = None) -> Request:
    app = Starlette()
    app.state.services = SimpleNamespace(
        settings=SimpleNamespace(intel_ingest_token="synthetic-ingest-token"),
        auth=SimpleNamespace(verify_token=lambda _token: {"user_id": "ahmet"}),
    )
    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": path,
            "headers": [
                (key.lower().encode("utf-8"), value.encode("utf-8"))
                for key, value in (headers or {}).items()
            ],
            "app": app,
            "client": ("127.0.0.1", 43100),
            "query_string": b"",
        }
    )


def _route_request(path: str, *, user_id: str = "ahmet", idempotency_key: str = "") -> Request:
    headers = []
    if idempotency_key:
        headers.append((b"x-idempotency-key", idempotency_key.encode("ascii")))
    request = Request({"type": "http", "method": "POST", "path": path, "headers": headers})
    request.state.user_id = user_id
    request.state.request_id = "owner-acceptance-request"
    return request


def _personal_services(tmp_path):
    state = SQLiteStateStore(tmp_path / "state.db")
    return SimpleNamespace(
        settings=SimpleNamespace(data_dir=str(tmp_path), memory_review_queue_path=str(tmp_path / "memory.jsonl")),
        state=state,
        personal_state=PersonalStateService(state),
    )


def _apply_personal_item(service, *, item_type="task", changes=None):
    proposal = service.create_proposal(
        {
            "item_type": item_type,
            "operation": "create",
            "target_id": "",
            "expected_version": None,
            "changes": changes or {"title": "Owner acceptance item"},
            "reason": "Explicit Ahmet owner acceptance setup",
            "source": "user",
        }
    )
    applied = service.apply_proposal(proposal["id"], expected_version=0, actor="ahmet")
    return service.get_item(applied["target_id"])


def _operator_sources():
    return {
        "operator": {
            "ok": True,
            "read_only": True,
            "health_label": "Stabil",
            "health_reason": "Kaynaklar tutarlı.",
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
                "id": "project-owner",
                "name": "AYEX-IA",
                "status": "active",
                "next_action": "Run owner acceptance",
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


class _AllowCostGuard:
    def check_and_track(self, text: str):
        _ = text
        return SimpleNamespace(ok=True, reason="", usage={})


class _NoModel:
    def __init__(self):
        self.calls = 0

    def run_action(self, *_args, **_kwargs):
        self.calls += 1
        raise AssertionError("explicit personal-state commands must not call a model")


def _chat_services(tmp_path):
    state = SQLiteStateStore(tmp_path / "state.db")
    return SimpleNamespace(
        state=state,
        personal_state=PersonalStateService(state),
        chat_store=SessionRepository(state),
        cost_guard=_AllowCostGuard(),
        model=_NoModel(),
        settings=SimpleNamespace(
            memory_review_auto_enqueue_enabled=True,
            memory_review_queue_path=str(tmp_path / "memory-review.jsonl"),
        ),
    )


def _memory_item(item_id: str, *, statement: str = "Ahmet prefers concise owner summaries"):
    return MemoryReviewQueueItem(
        review_item_id=item_id,
        candidate_id=f"candidate-{item_id}",
        candidate_type=MemoryCandidateType.ADAPTIVE_PREFERENCE,
        original_disposition=MemoryCandidateDisposition.REVIEW_REQUIRED,
        statement=statement,
        suggested_normalized_statement=statement,
        confidence=0.84,
        importance=CandidateImportance.MEDIUM,
        sensitivity=SensitivityLevel.LOW,
        requires_user_review=True,
        evidence_excerpt="redacted evidence",
        reason_codes=["explicit_preference"],
        created_from=CandidateSourceKind.USER_MESSAGE,
        created_at="2026-07-15T10:00:00Z",
    )


def _memory_services(tmp_path, items):
    queue_path = tmp_path / "runtime" / "memory_review_queue.jsonl"
    write_memory_review_queue_items(queue_path, list(items))
    return (
        SimpleNamespace(
            state=SQLiteStateStore(tmp_path / "runtime" / "state.db"),
            settings=SimpleNamespace(
                data_dir=str(tmp_path / "runtime"),
                memory_review_queue_path=str(queue_path),
            ),
        ),
        queue_path,
    )


def _action_services(tmp_path):
    state = SQLiteStateStore(tmp_path / "runtime" / "state.db")
    actions = LowRiskActionService(
        state_store=state,
        project_root=tmp_path,
        approval_path=tmp_path / "runtime" / "action_approvals.jsonl",
    )
    return SimpleNamespace(state=state, low_risk_actions=actions)


def _action_proposal(services, *, title="Owner acceptance record", content="Owner acceptance passed."):
    return create_low_risk_action_proposal(
        LowRiskActionProposalRequest(
            operation="document.create",
            title=title,
            content=content,
        ),
        _route_request("/actions/proposals"),
        services=services,
    )


def _tree_bytes(root):
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file()
    }


def _minimal_repo(root):
    source = root / "backend" / "src"
    source.mkdir(parents=True)
    (source / "index.py").write_text("APP_VERSION = 'owner-test'\n", encoding="utf-8")
    (root / "README.md").write_text("# Disposable owner fixture\n", encoding="utf-8")


def test_ahmet_01_login_contract_is_public_metadata_without_real_credentials(monkeypatch):
    monkeypatch.setenv("AYEX_JWT_SECRET", "synthetic-owner-test-secret")
    app = FastAPI()
    app.include_router(auth_router)
    schema = app.openapi()
    operation = schema["paths"]["/auth/login"]["post"]
    request_ref = operation["requestBody"]["content"]["application/json"]["schema"]["$ref"]
    request_schema = schema["components"]["schemas"][request_ref.rsplit("/", 1)[-1]]
    middleware = AuthMiddleware(app)

    assert request_schema["required"] == ["username", "password"]
    assert set(request_schema["properties"]) == {"username", "password"}
    assert all("default" not in field for field in request_schema["properties"].values())
    assert all("example" not in field and "examples" not in field for field in request_schema["properties"].values())
    assert operation["responses"]["200"]["content"]["application/json"]["schema"]["$ref"].endswith(
        "/LoginResponse"
    )
    assert middleware._is_protected("/auth/login") is False


@pytest.mark.parametrize(
    "path",
    (
        pytest.param("/chat", id="ahmet-02-chat-route-protected"),
        pytest.param("/sessions", id="ahmet-03-session-route-protected"),
        pytest.param("/operator/snapshot", id="ahmet-04-operator-route-protected"),
        pytest.param("/personal/state", id="ahmet-05-personal-route-protected"),
        pytest.param("/memory/review", id="ahmet-06-memory-route-protected"),
        pytest.param("/actions/proposals", id="ahmet-07-action-route-protected"),
        pytest.param("/self/observations", id="ahmet-08-self-route-protected"),
    ),
)
def test_ahmet_02_08_owner_routes_require_bearer_without_calling_auth(monkeypatch, path):
    monkeypatch.setenv("AYEX_JWT_SECRET", "synthetic-owner-test-secret")
    request = _middleware_request(path)

    response = asyncio.run(AuthMiddleware(app=request.app).dispatch(request, _allow))

    assert response.status_code == 401
    assert not hasattr(request.state, "user_id")


def test_ahmet_09_synthetic_bearer_sets_only_verified_user_metadata(monkeypatch):
    monkeypatch.setenv("AYEX_JWT_SECRET", "synthetic-owner-test-secret")
    request = _middleware_request("/operator/snapshot", {"Authorization": "Bearer synthetic-token"})

    response = asyncio.run(AuthMiddleware(app=request.app).dispatch(request, _allow))

    assert response.status_code == 200
    assert request.state.user_id == "ahmet"


def test_ahmet_10_state_only_old_session_continues_with_same_id_once(tmp_path):
    settings = make_settings(tmp_path)
    state = SQLiteStateStore(settings.state_db_path)
    state.append_session_memory(session_id="ahmet-old-session", role="user", content="Legacy question")
    state.append_session_memory(session_id="ahmet-old-session", role="assistant", content="Legacy answer")
    repository = SessionRepository(state)

    continued = repository.ensure_session("ahmet-old-session", title_hint="Continue old session")
    repository.append_message(continued.id, role="user", text="Canonical continuation", source="user")

    assert continued.id == "ahmet-old-session"
    assert [row["text"] for row in repository.messages(continued.id)] == [
        "Legacy question",
        "Legacy answer",
        "Canonical continuation",
    ]
    assert [row["id"] for row in repository.list_sessions()].count(continued.id) == 1


def test_ahmet_11_same_request_message_is_not_duplicated(tmp_path):
    state = SQLiteStateStore(tmp_path / "state.db")
    repository = SessionRepository(state)
    session = repository.create_session(title="Idempotent owner session")

    first = repository.append_message(
        session.id,
        role="user",
        text="Run owner acceptance",
        source="user",
        idempotency_key="ahmet-owner-request-1",
    )
    duplicate = repository.append_message(
        session.id,
        role="user",
        text="This conflicting replay must not persist",
        source="user",
        idempotency_key="ahmet-owner-request-1",
    )

    assert duplicate["id"] == first["id"]
    assert [row["text"] for row in repository.messages(session.id)] == ["Run owner acceptance"]
    assert state.counts()["chat_messages"] == 1


def test_ahmet_12_soft_delete_tombstone_blocks_legacy_resurrection(tmp_path):
    settings = make_settings(tmp_path)
    legacy = ChatStore(settings)
    old = legacy.create_session(title="Legacy owner session")
    legacy.append_message(old.id, role="user", text="Legacy payload", source="user")
    state = SQLiteStateStore(settings.state_db_path)
    repository = SessionRepository(state, compatibility_source=legacy)

    assert repository.delete_session(old.id) is True
    replacement = repository.ensure_session(old.id, title_hint="New owner session")

    assert repository.get_session(old.id) is None
    assert repository.messages(old.id) == []
    assert old.id not in {row["id"] for row in repository.list_sessions()}
    assert replacement.id != old.id
    assert state.get_chat_session(old.id, include_deleted=True)["deleted_at"]


def test_ahmet_13_pinned_daily_focus_wins_and_clear_restores_derived_priority(tmp_path, monkeypatch):
    services = _personal_services(tmp_path)
    critical = _apply_personal_item(
        services.personal_state,
        changes={
            "title": "Resolve overdue owner task",
            "priority": 1,
            "due_at": "2020-01-01T00:00:00Z",
        },
    )
    _apply_personal_item(
        services.personal_state,
        item_type="routine",
        changes={"title": "Daily owner review", "next_occurrence": "2020-01-01T00:00:00Z"},
    )
    sources = _operator_sources()
    monkeypatch.setattr(focus_route, "istanbul_local_date", lambda: LOCAL_DATE)
    monkeypatch.setattr(snapshot_route, "istanbul_local_date", lambda: LOCAL_DATE)
    monkeypatch.setattr(snapshot_route, "operator_status", lambda: sources["operator"])
    monkeypatch.setattr(snapshot_route, "operator_today", lambda: sources["today"])
    monkeypatch.setattr(snapshot_route, "projects_cockpit", lambda: sources["projects"])
    monkeypatch.setattr(snapshot_route, "memory_review", lambda _services=None: sources["memory"])
    monkeypatch.setattr(snapshot_route, "review_actions", lambda: sources["actions"])
    monkeypatch.setattr(snapshot_route, "build_chat_performance_summary", lambda: {})

    focus_route.pin_operator_focus(
        OperatorFocusPinRequest(
            focus="Finish explicit owner acceptance",
            why_it_matters="Ahmet selected this as today's priority",
            personal_item_id=critical["id"],
            personal_item_type="task",
        ),
        services,
    )
    pinned = snapshot_route.operator_snapshot(services)
    focus_route.clear_operator_focus(services)
    derived = snapshot_route.operator_snapshot(services)

    assert pinned.focus.source == "user_pinned"
    assert pinned.focus.today_focus == "Finish explicit owner acceptance"
    assert pinned.pending.due_tasks == 1
    assert pinned.pending.due_routines == 1
    assert derived.focus.source == "critical_task"
    assert derived.focus.today_focus == "Resolve overdue owner task"
    assert derived.focus.personal_item_id == critical["id"]


def test_ahmet_14_active_goal_task_routine_project_links_and_due_counts_are_canonical(tmp_path):
    services = _personal_services(tmp_path)
    project = services.state.create_project(name="AYEX-IA", status="active")
    goal = _apply_personal_item(
        services.personal_state,
        item_type="goal",
        changes={"title": "Ship V1", "status": "active", "project_id": project["id"]},
    )
    task = _apply_personal_item(
        services.personal_state,
        changes={
            "title": "Run owner suite",
            "project_id": project["id"],
            "goal_id": goal["id"],
            "due_at": "2020-01-01T00:00:00Z",
        },
    )
    routine = _apply_personal_item(
        services.personal_state,
        item_type="routine",
        changes={
            "title": "Review owner status",
            "project_id": project["id"],
            "goal_id": goal["id"],
            "next_occurrence": "2020-01-01T00:00:00Z",
        },
    )

    result = services.personal_state.list_items(limit=100)

    assert project["status"] == "active"
    assert goal["status"] == "active"
    assert task["project_id"] == routine["project_id"] == goal["project_id"] == project["id"]
    assert task["goal_id"] == routine["goal_id"] == goal["id"]
    assert result["counts"] == {"goal": 1, "task": 1, "routine": 1, "due_tasks": 1, "due_routines": 1}


def test_ahmet_15_chat_cockpit_status_uses_one_read_only_snapshot(monkeypatch):
    calls = []
    snapshot = {
        "ok": True,
        "read_only": True,
        "health": {"label": "Stabil", "reason": "Kaynaklar tutarlı.", "risk_level": "low"},
        "focus": {
            "active_project_name": "AYEX-IA",
            "today_focus": "Owner acceptance suite",
            "project_summary": "V1 hardening",
            "top_risk": "None",
            "next_step": "Run focused tests",
        },
        "pending": {"memory": 1, "approvals": 2, "patch_proposals": 0, "low_risk_action_proposals": 1},
        "freshness": {"stale_sources": [], "degraded_sources": []},
    }

    def one_snapshot(_services=None):
        calls.append("operator_snapshot")
        return snapshot

    monkeypatch.setattr(chat_route, "operator_snapshot", one_snapshot)
    summary = chat_route._build_cockpit_chat_summary()
    reply = chat_route._render_cockpit_chat_reply(summary)

    assert calls == ["operator_snapshot"]
    assert summary.source_status["operator_snapshot"] is True
    assert "Owner acceptance suite" in reply
    assert "1 hafıza adayı, 2 onay" in reply


@pytest.mark.parametrize(
    ("text", "item_type", "title"),
    (
        pytest.param("hedef oluştur: V1 kabulünü tamamla", "goal", "V1 kabulünü tamamla", id="ahmet-16-chat-goal-proposal"),
        pytest.param("görev ekle: Kabul testlerini çalıştır", "task", "Kabul testlerini çalıştır", id="ahmet-17-chat-task-proposal"),
        pytest.param("rutin planla: Her gün durumu gözden geçir", "routine", "Her gün durumu gözden geçir", id="ahmet-18-chat-routine-proposal"),
    ),
)
def test_ahmet_16_18_explicit_chat_commands_create_proposals_only(tmp_path, text, item_type, title):
    services = _chat_services(tmp_path)

    response = asyncio.run(chat_route.chat(ChatRequest(text=text), _route_request("/chat"), services=services))
    proposals = services.personal_state.list_proposals()

    assert len(proposals) == 1
    assert proposals[0]["item_type"] == item_type
    assert proposals[0]["changes"] == {"title": title}
    assert proposals[0]["status"] == "pending_review"
    assert services.personal_state.list_items()["items"] == []
    assert services.model.calls == 0
    assert response.metrics["personal_state_proposal_id"] == proposals[0]["id"]
    assert response.metrics["memory_review_enqueue_attempted"] is False
    assert title not in json.dumps(response.metrics, ensure_ascii=False)


def test_ahmet_19_memory_candidates_exclude_duplicates_and_sensitive_input(tmp_path):
    queue_path = tmp_path / "memory-review.jsonl"
    batch = extract_memory_candidates_from_user_text("Bana kısa ve net cevap ver, bunu tercih ediyorum.")
    sensitive = extract_memory_candidates_from_user_text(
        "Bana kısa ve net cevap ver. authorization: Bearer synthetic-private-value"
    )

    first = enqueue_memory_review_candidates(batch.candidates, queue_path=queue_path)
    second = enqueue_memory_review_candidates(batch.candidates, queue_path=queue_path)
    sensitive_result = enqueue_memory_review_candidates(sensitive.candidates, queue_path=queue_path)
    items, malformed, exists = read_memory_review_queue_items(queue_path)

    assert first["enqueued_count"] == 1
    assert second["enqueued_count"] == 0
    assert second["duplicate_suppressed_count"] == 1
    assert sensitive_result["enqueued_count"] == 0
    assert sensitive.candidates == []
    assert sensitive.discarded_reason_codes == ["sensitive_content_suppressed"]
    assert exists is True and malformed == 0 and len(items) == 1
    assert "synthetic-private-value" not in queue_path.read_text(encoding="utf-8")


def test_ahmet_20_memory_candidate_approve_apply_and_undo_is_explicit(tmp_path):
    services, queue_path = _memory_services(tmp_path, [_memory_item("review-owner")])
    request = _route_request("/memory/review/review-owner/approve")

    approved = approve_memory_review_item("review-owner", request, services=services)
    applied = apply_memory_review_item(
        "review-owner",
        request,
        MemoryApplyRequest(confirm=True),
        services=services,
    )
    undone = undo_memory_record(
        applied.id,
        request,
        MemoryUndoRequest(confirm=True, reason="Owner changed preference"),
        services=services,
    )
    items, malformed, _exists = read_memory_review_queue_items(queue_path)

    assert approved.new_status == MemoryReviewStatus.APPROVED_FOR_PERSISTENCE.value
    assert applied.lifecycle_status == "active"
    assert undone.lifecycle_status == "rolled_back"
    assert services.state.search_canonical_memory_records(query="concise owner") == []
    assert services.state.counts()["memory_records"] == 1
    assert services.state.counts()["memory_record_audit"] == 2
    assert malformed == 0
    assert items[0].review_status == MemoryReviewStatus.ROLLED_BACK


def test_ahmet_21_provider_prompt_uses_active_canonical_memory_only(tmp_path):
    state = SQLiteStateStore(tmp_path / "state.db")
    active, reason = state.apply_memory_record(
        review_item_id="review-active",
        memory_type="decision",
        content="Owner acceptance uses canonical memory",
        confidence=0.9,
    )
    assert reason == "" and active is not None
    state.write_long_term_memory(category="legacy", content="ORPHAN owner acceptance memory")
    rolled_back, reason = state.apply_memory_record(
        review_item_id="review-rolled-back",
        memory_type="decision",
        content="ROLLED_BACK owner acceptance memory",
        confidence=0.8,
    )
    assert reason == "" and rolled_back is not None
    state.undo_memory_record(rolled_back["id"])
    candidate, reason = state.apply_memory_record(
        review_item_id="review-candidate",
        memory_type="behavioral_pattern",
        content="UNAPPROVED owner acceptance memory",
        confidence=0.7,
    )
    assert reason == "" and candidate is not None
    with sqlite3.connect(state.path) as conn:
        conn.execute("UPDATE memory_records SET review_status='candidate' WHERE id=?", (candidate["id"],))

    services = SimpleNamespace(
        state=state,
        chat_store=SimpleNamespace(model_context=lambda *_args, **_kwargs: []),
    )
    packet = build_chat_context_packet(
        services,
        current_message="owner acceptance memory",
        session_id="owner-session",
        user_id="ahmet",
        mode="general",
    )
    prompt = packet.render_provider_prompt()

    assert prompt.count("Owner acceptance uses canonical memory") == 1
    assert "ORPHAN owner acceptance memory" not in prompt
    assert "ROLLED_BACK owner acceptance memory" not in prompt
    assert "UNAPPROVED owner acceptance memory" not in prompt


def test_ahmet_22_document_create_propose_approve_execute_and_undo(tmp_path):
    services = _action_services(tmp_path)
    proposal = _action_proposal(services)
    target = tmp_path / proposal.target

    assert proposal.status == "pending_approval"
    assert not target.exists()
    approval = approve_low_risk_action_proposal(
        proposal.id,
        LowRiskActionApprovalRequest(session_id="owner-session"),
        _route_request("/actions/proposals/approve"),
        services=services,
    )
    assert not target.exists()
    execution = execute_low_risk_action_proposal(
        proposal.id,
        LowRiskActionExecuteRequest(
            approval_id=approval.approval_id,
            session_id="owner-session",
            confirm=True,
        ),
        _route_request("/actions/proposals/execute"),
        services=services,
    )
    assert target.is_file()
    listed = list_low_risk_action_proposals(limit=20, services=services)
    assert proposal.target not in listed.model_dump_json()
    assert approval.approval_id not in listed.model_dump_json()

    undone = undo_low_risk_action_execution(
        execution.id,
        LowRiskActionUndoRequest(session_id="owner-session", confirm=True),
        _route_request("/actions/executions/undo"),
        services=services,
    )

    assert execution.status == "executed"
    assert undone.status == "undone"
    assert not target.exists()


def test_ahmet_23_document_approval_is_bound_to_exact_proposal_and_session(tmp_path):
    services = _action_services(tmp_path)
    approved_proposal = _action_proposal(services, title="Approved owner document")
    other_proposal = _action_proposal(services, title="Different owner document")
    approval = approve_low_risk_action_proposal(
        approved_proposal.id,
        LowRiskActionApprovalRequest(session_id="bound-session"),
        _route_request("/actions/proposals/approve"),
        services=services,
    )

    with pytest.raises(HTTPException) as wrong_proposal:
        execute_low_risk_action_proposal(
            other_proposal.id,
            LowRiskActionExecuteRequest(
                approval_id=approval.approval_id,
                session_id="bound-session",
                confirm=True,
            ),
            _route_request("/actions/proposals/execute"),
            services=services,
        )
    with pytest.raises(HTTPException) as wrong_session:
        execute_low_risk_action_proposal(
            approved_proposal.id,
            LowRiskActionExecuteRequest(
                approval_id=approval.approval_id,
                session_id="other-session",
                confirm=True,
            ),
            _route_request("/actions/proposals/execute"),
            services=services,
        )

    assert wrong_proposal.value.detail in {"approval_text_hash_mismatch", "approval_operation_mismatch"}
    assert wrong_session.value.detail == "approval_session_mismatch"
    assert not (tmp_path / approved_proposal.target).exists()
    assert not (tmp_path / other_proposal.target).exists()


class _V1ExecutionTrap:
    settings = SimpleNamespace(web_mvp_only=True)

    def __getattr__(self, name):
        pytest.fail(f"V1 compatibility route reached execution service: {name}")


@pytest.mark.parametrize(
    "route_name",
    (
        pytest.param("action", id="ahmet-24-legacy-action-fails-closed"),
        pytest.param("actions_execute", id="ahmet-25-generic-actions-execute-fails-closed"),
    ),
)
def test_ahmet_24_25_v1_legacy_action_surfaces_fail_closed_without_echo(monkeypatch, route_name):
    marker = "OWNER_PRIVATE_MARKER"
    services = _V1ExecutionTrap()

    def forbidden(*_args, **_kwargs):
        pytest.fail("legacy compatibility route reached a mutation path")

    if route_name == "action":
        for name in ("create_pending_approval", "execute_patch_apply", "run_bounded_agent_loop", "_record_action_audit"):
            monkeypatch.setattr(legacy_action_route, name, forbidden)
        response = execute_legacy_action(
            ActionRequest(
                text=f"apply patch patch_owner {marker}",
                session_id="owner-session",
                approved=True,
                approval_id="owner-approval",
            ),
            _route_request("/action"),
            services=services,
        )
        rendered = response.model_dump_json()
        assert response.status == "blocked"
        assert response.metrics == {"ok": False, "reason": "action_execution_not_available"}
    else:
        response = execute_generic_action(
            ActionExecuteRequest(
                action_type="filesystem.write",
                target=f"/tmp/{marker}",
                content=f"credential={marker}",
                approved=True,
            ),
            services=services,
        )
        rendered = response.model_dump_json()
        assert response.status == "blocked"
        assert response.reason == "action_execution_not_available"
        assert response.result == {}
    assert marker not in rendered
    assert "owner-approval" not in rendered


def test_ahmet_26_self_observation_preserves_working_tree_bytes(tmp_path, monkeypatch):
    project_root = tmp_path / "disposable-repo"
    _minimal_repo(project_root)
    state = SQLiteStateStore(tmp_path / "runtime" / "state.db")
    service = RepoObservationService(state_store=state, project_root=project_root)
    git_commands = []

    def read_only_git(command, **_kwargs):
        git_commands.append(tuple(str(part) for part in command))
        return SimpleNamespace(returncode=1, stdout=b"")

    monkeypatch.setattr(repo_observation_service.subprocess, "run", read_only_git)
    monkeypatch.setattr(repo_scanner.subprocess, "run", read_only_git)
    before = _tree_bytes(project_root)

    observation = service.observe(created_by="ahmet")
    proposal = service.propose_change(observation_id=observation["id"], created_by="ahmet")

    assert _tree_bytes(project_root) == before
    assert proposal["proposal"]["apply_allowed"] is False
    assert proposal["proposal"]["patch_content_included"] is False
    assert git_commands
    forbidden = {"add", "apply", "checkout", "clean", "commit", "merge", "push", "rebase", "reset", "restore"}
    assert not any(forbidden.intersection(command) for command in git_commands)


def test_ahmet_27_privacy_contract_excludes_raw_owner_material(monkeypatch):
    private_values = {
        "raw_evidence": "RAW_EVIDENCE_MARKER",
        "prompt": "RAW_PROMPT_MARKER",
        "credential": "CREDENTIAL_MARKER",
        "private_path": "/Users/ahmet/private/owner.txt",
        "patch_content": "PATCH_CONTENT_MARKER",
        "raw_notes": "RAW_NOTES_MARKER",
    }
    snapshot = {
        "ok": True,
        "read_only": True,
        "health": {
            "label": "Dikkat",
            "reason": "token=CREDENTIAL_MARKER /Users/ahmet/private/owner.txt",
            "risk_level": "warning",
        },
        "focus": {
            "active_project_name": "AYEX-IA",
            "today_focus": "Owner privacy acceptance",
            "project_summary": "Safe bounded summary",
            "top_risk": "",
            "next_step": "Run privacy checks",
        },
        "pending": {"memory": 0, "approvals": 0, "patch_proposals": 0, "low_risk_action_proposals": 0},
        "freshness": {"stale_sources": [], "degraded_sources": []},
        **private_values,
    }
    monkeypatch.setattr(chat_route, "operator_snapshot", lambda _services=None: snapshot)

    reply = chat_route._render_cockpit_chat_reply(chat_route._build_cockpit_chat_summary())

    for value in private_values.values():
        assert value not in reply
    assert "/Users/" not in reply
    assert "[hassas değer gizlendi]" in reply
    assert "[özel yol gizlendi]" in reply


def test_ahmet_28_session_migration_dry_run_is_values_free_and_non_mutating(tmp_path, capsys):
    settings = make_settings(tmp_path)
    legacy = ChatStore(settings)
    session = legacy.create_session(title="PRIVATE_OWNER_TITLE")
    legacy.append_message(session.id, role="user", text="PRIVATE_OWNER_MESSAGE", source="user")
    state = SQLiteStateStore(settings.state_db_path)
    state.append_session_memory(
        session_id="PRIVATE_OWNER_STATE_ID",
        role="user",
        content="PRIVATE_OWNER_STATE_MESSAGE",
    )
    before = state.counts()

    result = migrate_sessions_main(
        ["--dry-run", "--state-db", settings.state_db_path, "--chat-dir", settings.chat_dir]
    )
    output = capsys.readouterr().out
    report = json.loads(output)

    assert result == 0
    assert report["mode"] == "dry-run"
    assert report["counts"]["migration_candidate_sessions"] == 2
    assert state.counts() == before
    for marker in ("PRIVATE_OWNER_TITLE", "PRIVATE_OWNER_MESSAGE", "PRIVATE_OWNER_STATE_ID"):
        assert marker not in output


def test_ahmet_29_session_migration_apply_uses_copy_backup_and_is_idempotent(tmp_path, capsys):
    fixture_root = tmp_path / "fixture-source"
    settings = make_settings(fixture_root)
    legacy = ChatStore(settings)
    active = legacy.create_session(title="Active legacy session")
    legacy.append_message(active.id, role="user", text="Legacy owner message", source="user")
    deleted = legacy.create_session(title="Deleted legacy session")
    legacy.append_message(deleted.id, role="user", text="Must remain tombstoned", source="user")
    source_state = SQLiteStateStore(settings.state_db_path)
    source_state.append_session_memory(session_id="state-only-owner", role="user", content="State-only message")
    SessionRepository(source_state, compatibility_source=legacy).delete_session(deleted.id)

    disposable = tmp_path / "disposable-copy"
    disposable.mkdir()
    copied_db = disposable / "state.db"
    copied_chats = disposable / "chats"
    shutil.copy2(settings.state_db_path, copied_db)
    shutil.copytree(settings.chat_dir, copied_chats)
    first_backup = disposable / "backup-before-first.db"

    first_result = migrate_sessions_main(
        [
            "--apply",
            "--confirm",
            APPLY_CONFIRMATION,
            "--backup",
            str(first_backup),
            "--state-db",
            str(copied_db),
            "--chat-dir",
            str(copied_chats),
        ]
    )
    first_report = json.loads(capsys.readouterr().out)
    migrated = SQLiteStateStore(copied_db)

    assert first_result == 0
    assert first_report["mode"] == "apply"
    assert first_report["counts"]["sessions_inserted"] == 2
    assert first_report["counts"]["messages_inserted"] == 2
    assert first_report["counts"]["tombstoned_sessions_skipped"] == 1
    assert {row["id"] for row in migrated.list_chat_sessions(limit=20)} == {active.id, "state-only-owner"}
    assert migrated.get_chat_session(deleted.id, include_deleted=True)["deleted_at"]
    assert migrated.list_chat_messages(session_id=deleted.id, limit=20) == []

    restored = disposable / "restored-from-backup.db"
    shutil.copy2(first_backup, restored)
    with sqlite3.connect(restored) as conn:
        active_before_apply = conn.execute(
            "SELECT COUNT(*) FROM chat_sessions WHERE deleted_at = ''"
        ).fetchone()[0]
        legacy_memory_before_apply = conn.execute("SELECT COUNT(*) FROM session_memory").fetchone()[0]
    assert active_before_apply == 0
    assert legacy_memory_before_apply == 1

    second_backup = disposable / "backup-before-second.db"
    second_result = migrate_sessions_main(
        [
            "--apply",
            "--confirm",
            APPLY_CONFIRMATION,
            "--backup",
            str(second_backup),
            "--state-db",
            str(copied_db),
            "--chat-dir",
            str(copied_chats),
        ]
    )
    second_report = json.loads(capsys.readouterr().out)

    assert second_result == 0
    assert second_report["counts"]["sessions_inserted"] == 0
    assert second_report["counts"]["messages_inserted"] == 0
    assert migrated.counts()["chat_messages"] == 2


def test_ahmet_30_memory_migration_inventory_is_read_only_and_has_no_apply_mode(tmp_path, capsys):
    state_path = tmp_path / "state.db"
    state = SQLiteStateStore(state_path)
    state.write_long_term_memory(category="legacy", content="PRIVATE_LEGACY_MEMORY")
    state.apply_memory_record(
        review_item_id="owner-approved",
        memory_type="decision",
        content="PRIVATE_CANONICAL_MEMORY",
        confidence=0.9,
    )
    seed_path = tmp_path / "legacy-seed.json"
    seed_path.write_text(
        json.dumps(
            {
                "identity_items": [{"statement": "PRIVATE_SEED_MEMORY", "approval_status": "candidate"}],
                "preference_items": [],
                "behavioral_patterns": [],
                "temporal_context": [],
                "projects": [{"name": "PRIVATE_PROJECT"}],
                "workspaces": [{"path": "/Users/ahmet/private"}],
                "session_context": {"active_topic": "PRIVATE_SESSION"},
            }
        ),
        encoding="utf-8",
    )
    before = state_path.read_bytes()

    report = build_legacy_memory_inventory(state_db_path=state_path, seed_paths=[seed_path])

    assert report["mode"] == "dry_run"
    assert report["read_only"] is True
    assert state_path.read_bytes() == before
    serialized = json.dumps(report)
    for marker in ("PRIVATE_LEGACY_MEMORY", "PRIVATE_CANONICAL_MEMORY", "PRIVATE_SEED_MEMORY", "PRIVATE_PROJECT"):
        assert marker not in serialized
    with pytest.raises(SystemExit):
        inventory_memory_main(["--apply", "--state-db", str(state_path)])
    assert "unrecognized arguments: --apply" in capsys.readouterr().err
    assert state_path.read_bytes() == before
