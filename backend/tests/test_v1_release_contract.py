from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse

import backend.src.routes.chat as chat_route
import backend.src.routes.operator_snapshot as snapshot_route
from backend.src.actions.low_risk import LowRiskActionService
from backend.src.memory.sqlite_state import SQLiteStateStore
from backend.src.middleware.auth_middleware import AuthMiddleware
from backend.src.routes.low_risk_actions import (
    approve_low_risk_action_proposal,
    create_low_risk_action_proposal,
    execute_low_risk_action_proposal,
    retry_low_risk_action_execution,
    undo_low_risk_action_execution,
)
from backend.src.routes.memory_review import apply_memory_review_item, undo_memory_record
from backend.src.routes.projects import create_project_state_proposal, get_project_state
from backend.src.schemas import (
    ChatRequest,
    ChatResponse,
    LowRiskActionApprovalRequest,
    LowRiskActionExecuteRequest,
    LowRiskActionProposalRequest,
    LowRiskActionRetryRequest,
    LowRiskActionUndoRequest,
    MemoryApplyRequest,
    MemoryUndoRequest,
    ProjectStateProposalRequest,
)
from backend.src.self_observation.service import RepoObservationError, RepoObservationService


CRITICAL_V1_PATHS = (
    "/operator/snapshot",
    "/projects/project-1/state",
    "/projects/project-1/state-proposals",
    "/chat",
    "/chat/stream",
    "/memory/review",
    "/memory/review/review-1/approve",
    "/memory/review/review-1/reject",
    "/memory/review/review-1/apply",
    "/memory/memory-1/undo",
    "/actions/proposals",
    "/actions/proposals/proposal-1/approve",
    "/actions/proposals/proposal-1/execute",
    "/actions/executions/execution-1/retry",
    "/actions/executions/execution-1/undo",
    "/self/observations",
    "/self/observations/latest",
    "/self/change-proposals",
)


async def _allow(_request: Request):
    return JSONResponse({"ok": True})


def _middleware_request(path: str, headers: dict[str, str] | None = None) -> Request:
    app = Starlette()
    app.state.services = SimpleNamespace(
        settings=SimpleNamespace(intel_ingest_token="test-ingest-token"),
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


def _route_request(path: str, *, user_id: str = "ahmet") -> Request:
    request = Request({"type": "http", "method": "POST", "path": path, "headers": []})
    request.state.user_id = user_id
    return request


def test_all_critical_v1_surfaces_require_bearer_auth(monkeypatch):
    monkeypatch.setenv("AYEX_JWT_SECRET", "release-contract-test-secret")

    for path in CRITICAL_V1_PATHS:
        request = _middleware_request(path)
        response = asyncio.run(AuthMiddleware(app=request.app).dispatch(request, _allow))
        assert response.status_code == 401, path


def test_ingest_token_cannot_bypass_non_ingest_v1_surfaces(monkeypatch):
    monkeypatch.setenv("AYEX_JWT_SECRET", "release-contract-test-secret")
    request = _middleware_request(
        "/self/observations",
        {"x-ayex-ingest-token": "test-ingest-token"},
    )

    response = asyncio.run(AuthMiddleware(app=request.app).dispatch(request, _allow))

    assert response.status_code == 401


def test_operator_snapshot_is_read_only_fail_soft_and_excludes_private_payloads(monkeypatch):
    sensitive_marker = "release-secret-marker"
    monkeypatch.setattr(
        snapshot_route,
        "operator_status",
        lambda: {
            "ok": True,
            "read_only": True,
            "health_label": "Dikkat",
            "health_reason": f"token={sensitive_marker}",
            "risk_level": "warning",
            "system_health_verdict": "warning",
            "recommended_next_step": f"Read /Users/example/{sensitive_marker}.txt",
            "branch": "codex/release",
            "changed_entries": 2,
            "git": {"working_tree_state": "dirty"},
        },
    )
    monkeypatch.setattr(snapshot_route, "operator_today", lambda: (_ for _ in ()).throw(RuntimeError("hidden")))
    monkeypatch.setattr(
        snapshot_route,
        "projects_cockpit",
        lambda: {
            "ok": True,
            "read_only": True,
            "project_summary": f"password={sensitive_marker}",
            "active_project": {
                "id": "project-1",
                "name": "AYEX-IA",
                "status": "active",
                "purpose": "Daily operator",
                "current_phase": "v1 hardening",
                "current_focus": "Release contract",
                "next_action": "Run release gate",
                "updated_at": "2026-07-14T10:00:00Z",
            },
        },
    )
    monkeypatch.setattr(
        snapshot_route,
        "memory_review",
        lambda: {
            "ok": True,
            "read_only": True,
            "total_pending": 1,
            "items": [{"raw_evidence": sensitive_marker}],
        },
    )
    monkeypatch.setattr(
        snapshot_route,
        "review_actions",
        lambda: {
            "ok": True,
            "read_only": True,
            "approvals_count": 1,
            "raw_payload": {"diff": sensitive_marker},
        },
    )
    monkeypatch.setattr(snapshot_route, "build_chat_performance_summary", lambda: None)

    response = snapshot_route.operator_snapshot()
    rendered = json.dumps(response.model_dump(), ensure_ascii=False).lower()

    assert response.read_only is True
    assert response.ok is False
    assert "today" in response.freshness.degraded_sources
    assert "raw_evidence" not in rendered
    assert "raw_payload" not in rendered
    assert "diff" not in rendered
    assert sensitive_marker not in rendered
    assert "/users/example" not in rendered


class _ProjectService:
    def __init__(self):
        self.proposals: list[dict[str, object]] = []

    def get_state(self, project_id: str):
        return {
            "project_id": project_id,
            "project_name": "AYEX-IA",
            "status": "active",
            "purpose": "token=release-secret-marker",
            "current_phase": "/Users/example/private-phase",
            "current_focus": "Inspect .ayex/private.json",
            "open_loops": ["Keep the release contract bounded"],
            "decisions": [],
            "risks": [],
            "next_actions": ["Run focused tests"],
            "source_refs": ["backend/tests/test_v1_release_contract.py"],
            "last_reviewed_at": "2026-07-14T10:00:00Z",
            "version": 1,
            "created_at": "2026-07-14T10:00:00Z",
            "updated_at": "2026-07-14T10:00:00Z",
        }

    def create_state_proposal(self, project_id: str, *, proposal, reason, source):
        self.proposals.append(dict(proposal))
        return {
            "id": "proposal-1",
            "project_id": project_id,
            "status": "pending_review",
            "created_at": "2026-07-14T10:00:00Z",
        }


def test_project_state_is_redacted_and_state_mutation_remains_proposal_only():
    projects = _ProjectService()
    services = SimpleNamespace(projects=projects)

    state = get_project_state("project-1", services=services)
    proposal = create_project_state_proposal(
        "project-1",
        ProjectStateProposalRequest(current_focus="Finish the release contract", reason="operator review"),
        services=services,
    )
    rendered = json.dumps(state.model_dump(), ensure_ascii=False).lower()

    assert state.read_only is True
    assert "release-secret-marker" not in rendered
    assert "/users/example" not in rendered
    assert ".ayex/private.json" not in rendered
    assert proposal.read_only is False
    assert proposal.proposal_only is True
    assert proposal.status == "pending_review"
    assert not ({"purpose", "current_focus", "raw_payload"} & set(proposal.model_dump()))
    assert projects.proposals == [{"current_focus": "Finish the release contract"}]

    with pytest.raises(HTTPException) as error:
        create_project_state_proposal(
            "project-1",
            ProjectStateProposalRequest(current_focus="secret=release-secret-marker"),
            services=services,
        )
    assert error.value.status_code == 422


async def _stream_events(response) -> list[dict]:
    events: list[dict] = []
    async for chunk in response.body_iterator:
        text = chunk.decode("utf-8") if isinstance(chunk, bytes) else str(chunk)
        events.extend(json.loads(line) for line in text.splitlines() if line.strip())
    return events


def test_buffered_chat_stream_has_a_bounded_public_contract(monkeypatch):
    async def fake_chat(_payload, _request, _services):
        return ChatResponse(
            reply="Release contract hazır.",
            session_id="session-release",
            metrics={
                "message_id": "message-1",
                "latency_ms": 38,
                "source": "local",
                "private_payload": "release-secret-marker",
                "raw_context": {"token": "release-secret-marker"},
            },
        )

    monkeypatch.setattr(chat_route, "chat", fake_chat)

    async def run():
        response = await chat_route.chat_stream(
            ChatRequest(text="Sistem ne durumda?"),
            _route_request("/chat/stream"),
            services=object(),
        )
        return await _stream_events(response)

    events = asyncio.run(run())
    rendered = json.dumps(events, ensure_ascii=False).lower()

    assert [event["type"] for event in events] == ["status", "delta", "done"]
    assert events[0]["mode"] == "buffered"
    assert events[-1]["metrics"]["transport_mode"] == "buffered"
    assert "private_payload" not in rendered
    assert "raw_context" not in rendered
    assert "release-secret-marker" not in rendered


class _MutationTrap:
    def __getattr__(self, name):
        def fail(*_args, **_kwargs):
            pytest.fail(f"mutation service called without confirmation: {name}")

        return fail


def test_memory_and_action_execution_mutations_require_explicit_confirmation():
    services = SimpleNamespace(state=_MutationTrap(), low_risk_actions=_MutationTrap())

    with pytest.raises(HTTPException) as memory_apply:
        apply_memory_review_item(
            "review-1",
            _route_request("/memory/review/review-1/apply"),
            MemoryApplyRequest(confirm=False),
            services=services,
        )
    with pytest.raises(HTTPException) as memory_undo:
        undo_memory_record(
            "memory-1",
            _route_request("/memory/memory-1/undo"),
            MemoryUndoRequest(confirm=False),
            services=services,
        )
    with pytest.raises(HTTPException) as action_execute:
        execute_low_risk_action_proposal(
            "proposal-1",
            LowRiskActionExecuteRequest(approval_id="approval-1", session_id="session-1", confirm=False),
            _route_request("/actions/proposals/proposal-1/execute"),
            services=services,
        )
    with pytest.raises(HTTPException) as action_undo:
        undo_low_risk_action_execution(
            "execution-1",
            LowRiskActionUndoRequest(session_id="session-1", confirm=False),
            _route_request("/actions/executions/execution-1/undo"),
            services=services,
        )
    with pytest.raises(HTTPException) as action_retry:
        retry_low_risk_action_execution(
            "execution-1",
            LowRiskActionRetryRequest(session_id="session-1", confirm=False),
            _route_request("/actions/executions/execution-1/retry"),
            services=services,
        )

    assert {memory_apply.value.status_code, memory_undo.value.status_code} == {409}
    assert {action_execute.value.status_code, action_retry.value.status_code, action_undo.value.status_code} == {409}


def test_low_risk_action_approval_is_exact_single_use_and_session_bound(tmp_path):
    state = SQLiteStateStore(tmp_path / "state.db")
    service = LowRiskActionService(
        state_store=state,
        project_root=tmp_path,
        approval_path=tmp_path / "runtime" / "action_approvals.jsonl",
    )
    services = SimpleNamespace(state=state, low_risk_actions=service)
    request = _route_request("/actions/proposals", user_id="ahmet")
    proposal = create_low_risk_action_proposal(
        LowRiskActionProposalRequest(
            title="Release gate",
            content="Record the deterministic v1 release gate result.",
        ),
        request,
        services=services,
    )
    approval = approve_low_risk_action_proposal(
        proposal.id,
        LowRiskActionApprovalRequest(session_id="session-bound"),
        request,
        services=services,
    )

    with pytest.raises(HTTPException) as wrong_session:
        execute_low_risk_action_proposal(
            proposal.id,
            LowRiskActionExecuteRequest(
                approval_id=approval.approval_id,
                session_id="session-other",
                confirm=True,
            ),
            request,
            services=services,
        )
    assert wrong_session.value.detail == "approval_session_mismatch"
    assert not (tmp_path / proposal.target).exists()

    with pytest.raises(ValidationError):
        LowRiskActionApprovalRequest()


def _minimal_repo(path):
    source = path / "backend" / "src"
    source.mkdir(parents=True)
    (source / "index.py").write_text("APP_VERSION = 'test'\n", encoding="utf-8")
    (path / "README.md").write_text("# Test repository\n", encoding="utf-8")


def test_repo_change_proposal_fails_closed_when_observation_is_stale(tmp_path):
    _minimal_repo(tmp_path)
    state = SQLiteStateStore(tmp_path / "state.db")
    service = RepoObservationService(state_store=state, project_root=tmp_path)
    observation = service.observe(created_by="ahmet")

    (tmp_path / "README.md").write_text("# Test repository\n\nChanged after observation.\n", encoding="utf-8")

    with pytest.raises(RepoObservationError) as error:
        service.propose_change(observation_id=observation["id"], created_by="ahmet")

    assert error.value.code == "repo_observation_stale"
    assert error.value.status_code == 409
    assert state.counts()["self_change_proposals"] == 0
