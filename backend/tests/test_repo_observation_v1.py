from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from backend.src.memory.sqlite_state import SQLiteStateStore
from backend.src.routes.self_observation import (
    _observation_response,
    create_self_change_proposal,
    create_self_observation,
    latest_self_observation,
)
from backend.src.schemas import RepoObservationRequest, SelfChangeProposalRequest
from backend.src.self_observation.service import RepoObservationError, RepoObservationService


def _repo(tmp_path):
    (tmp_path / "backend" / "src" / "routes").mkdir(parents=True)
    (tmp_path / "frontend" / "src" / "components").mkdir(parents=True)
    (tmp_path / "backend" / "src" / "index.py").write_text("from fastapi import FastAPI\n", encoding="utf-8")
    (tmp_path / "backend" / "src" / "routes" / "chat.py").write_text(
        "from fastapi import APIRouter\nrouter = APIRouter()\n@router.post('/chat')\ndef chat():\n    return {}\n",
        encoding="utf-8",
    )
    (tmp_path / "frontend" / "src" / "components" / "StatusPanel.jsx").write_text(
        "export default function StatusPanel(){ return null }\n",
        encoding="utf-8",
    )
    (tmp_path / "README.md").write_text("# AYEX-IA\n", encoding="utf-8")
    (tmp_path / ".env").write_text("AYEX_JWT_SECRET=sensitive-looking-value\n", encoding="utf-8")
    runtime = tmp_path / ".ayex"
    runtime.mkdir()
    (runtime / "private.json").write_text('{"private":"payload"}', encoding="utf-8")


def _request() -> Request:
    request = Request({"type": "http", "method": "POST", "path": "/self/observations", "headers": []})
    request.state.user_id = "ahmet"
    return request


def test_repo_observation_persists_bounded_safe_metadata(tmp_path):
    _repo(tmp_path)
    store = SQLiteStateStore(tmp_path / "state.db")
    service = RepoObservationService(state_store=store, project_root=tmp_path)

    row = service.observe(max_reader_summaries=4, created_by="ahmet")
    latest = service.latest()
    rendered = str(row)

    assert row["status"] == "completed"
    assert row["result"]["freshness_status"] == "fresh"
    assert row["result"]["fingerprint_matches"] is True
    assert row["result"]["partial"] is False
    assert row["model_mode"] == "deterministic_reader_v1"
    assert latest and latest["id"] == row["id"]
    assert row["result"]["reader_summary_count"] <= 4
    assert "sensitive-looking-value" not in rendered
    assert '"private":"payload"' not in rendered
    assert ".env exists but is not read" in row["result"]["risk_flags"]
    assert store.counts()["repo_observation_jobs"] == 1


def test_repo_observation_routes_and_change_proposal_remain_proposal_only(tmp_path):
    _repo(tmp_path)
    store = SQLiteStateStore(tmp_path / "state.db")
    service = RepoObservationService(state_store=store, project_root=tmp_path)
    services = SimpleNamespace(repo_observation=service)
    request = _request()

    observed = create_self_observation(RepoObservationRequest(max_reader_summaries=3), request, services)
    latest = latest_self_observation(services)
    proposal = create_self_change_proposal(
        SelfChangeProposalRequest(observation_id=observed.observation_id, focus="reader"),
        request,
        services,
    )
    rendered = proposal.model_dump()

    assert observed.read_only is True
    assert observed.freshness_status == "fresh"
    assert observed.fingerprint_matches is True
    assert latest.observation_id == observed.observation_id
    assert latest.freshness_status == "fresh"
    assert proposal.proposal_only is True
    assert proposal.apply_enabled is False
    assert proposal.repo_write_allowed is False
    assert proposal.observation_freshness_status == "fresh"
    assert proposal.requires_user_approval is True
    assert proposal.patch_content_included is False
    assert not ({"diff", "patch_content", "raw_content"} & set(rendered))
    assert store.counts()["self_change_proposals"] == 1


def test_repo_observation_model_assist_uses_only_bounded_metadata(tmp_path):
    _repo(tmp_path)
    prompts = []

    def model(prompt):
        prompts.append(prompt)
        if "proposal-only Architect" in prompt:
            return '{"recommended_change":"Review bounded observation freshness.","why":"Current evidence must stay fresh.","risk_level":"low"}'
        return '{"purpose":"Explain a safe repository surface.","risks":["Metadata can become stale."],"change_sensitivity":"medium","confidence":"high"}'

    store = SQLiteStateStore(tmp_path / "state.db")
    service = RepoObservationService(state_store=store, project_root=tmp_path, model_runner=model)

    row = service.observe(max_reader_summaries=2, use_model=True, created_by="ahmet")
    rendered_prompts = "\n".join(prompts)

    assert row["model_mode"] == "model_assisted_v1"
    assert row["result"]["architect_reasoning_mode"] == "model"
    assert all(item["reasoning_mode"] == "model" for item in row["result"]["reader_items"])
    assert "sensitive-looking-value" not in rendered_prompts
    assert "private.json" not in rendered_prompts
    assert "raw_content" not in rendered_prompts


def test_repo_observation_rejects_change_proposal_when_repo_is_stale(tmp_path):
    _repo(tmp_path)
    store = SQLiteStateStore(tmp_path / "state.db")
    service = RepoObservationService(state_store=store, project_root=tmp_path)
    observed = service.observe(created_by="ahmet")

    (tmp_path / "README.md").write_text("# AYEX-IA\n\nRepository state changed.\n", encoding="utf-8")

    latest = service.latest()
    assert latest is not None
    assert latest["result"]["freshness_status"] == "stale"
    assert latest["result"]["freshness_reason"] == "repo_changed_since_observation"
    assert latest["result"]["fingerprint_matches"] is False
    with pytest.raises(RepoObservationError) as exc_info:
        service.propose_change(observation_id=observed["id"], created_by="ahmet")
    assert exc_info.value.code == "repo_observation_stale"
    assert exc_info.value.status_code == 409
    with pytest.raises(HTTPException) as route_error:
        create_self_change_proposal(
            SelfChangeProposalRequest(observation_id=observed["id"]),
            _request(),
            SimpleNamespace(repo_observation=service),
        )
    assert route_error.value.status_code == 409
    assert route_error.value.detail == "repo_observation_stale"
    assert store.counts()["self_change_proposals"] == 0


def test_repo_observation_marks_budget_limited_scan_partial_and_blocks_proposal(tmp_path, monkeypatch):
    _repo(tmp_path)
    store = SQLiteStateStore(tmp_path / "state.db")
    service = RepoObservationService(state_store=store, project_root=tmp_path)

    from backend.src.self_observation import service as service_module

    real_build_repo_map = service_module.build_repo_map

    def partial_repo_map(project_root):
        result = real_build_repo_map(project_root)
        result["partial"] = True
        result["scan"] = {
            "partial": True,
            "partial_reasons": ["file_count_limit"],
            "budget": {"max_files": 2, "max_total_bytes": 4096, "max_duration_ms": 500},
            "usage": {"files_seen": 4, "files_indexed": 2, "bytes_read": 0},
        }
        return result

    monkeypatch.setattr(service_module, "build_repo_map", partial_repo_map)
    observed = service.observe(created_by="ahmet")

    assert observed["status"] == "partial"
    assert observed["result"]["freshness_status"] == "partial"
    assert "file_count_limit" in observed["result"]["partial_reasons"]
    budget = observed["result"]["scan_budget"]
    assert budget["files_seen"] >= 4
    assert budget["files_indexed"] >= 2
    assert budget["max_files"] >= 2
    assert budget["max_bytes"] >= 4096
    assert budget["exhausted"] is True
    assert budget["truncated"] is True
    with pytest.raises(RepoObservationError) as exc_info:
        service.propose_change(observation_id=observed["id"], created_by="ahmet")
    assert exc_info.value.code == "repo_observation_partial"
    assert store.counts()["self_change_proposals"] == 0


def test_partial_repo_observation_still_detects_later_repo_changes(tmp_path, monkeypatch):
    _repo(tmp_path)
    store = SQLiteStateStore(tmp_path / "state.db")
    service = RepoObservationService(state_store=store, project_root=tmp_path)

    from backend.src.self_observation import service as service_module

    real_build_reader_summaries = service_module.build_reader_summaries

    def partial_reader_summaries(project_root, limit=8):
        result = real_build_reader_summaries(project_root, limit=limit)
        result["scan"] = {
            **dict(result.get("scan") or {}),
            "partial": True,
            "partial_reasons": ["bounded_content_limit"],
        }
        return result

    monkeypatch.setattr(service_module, "build_reader_summaries", partial_reader_summaries)
    observed = service.observe(created_by="ahmet")
    assert observed["result"]["freshness_status"] == "partial"

    (tmp_path / "README.md").write_text("# AYEX-IA\n\nChanged after partial observation.\n", encoding="utf-8")
    latest = service.latest()

    assert latest is not None
    assert latest["result"]["freshness_status"] == "stale"
    assert latest["result"]["freshness_reason"] == "repo_changed_since_observation"
    assert latest["result"]["fingerprint_matches"] is False


def test_repo_observation_missing_state_fails_closed_without_implicit_scan(tmp_path, monkeypatch):
    _repo(tmp_path)
    store = SQLiteStateStore(tmp_path / "state.db")
    service = RepoObservationService(state_store=store, project_root=tmp_path)
    services = SimpleNamespace(repo_observation=service)

    monkeypatch.setattr(service, "observe", lambda **_kwargs: pytest.fail("implicit observation is forbidden"))
    with pytest.raises(RepoObservationError) as exc_info:
        service.propose_change(observation_id="obs_missing", created_by="ahmet")
    assert exc_info.value.code == "repo_observation_not_found"
    assert exc_info.value.status_code == 404
    with pytest.raises(HTTPException) as route_error:
        latest_self_observation(services)
    assert route_error.value.status_code == 404
    assert route_error.value.detail == "repo_observation_not_found"


def test_repo_observation_fail_soft_scan_returns_safe_partial_metadata(tmp_path, monkeypatch):
    _repo(tmp_path)
    store = SQLiteStateStore(tmp_path / "state.db")
    service = RepoObservationService(state_store=store, project_root=tmp_path)

    from backend.src.self_observation import service as service_module

    monkeypatch.setattr(service_module, "build_repo_map", lambda _root: (_ for _ in ()).throw(OSError("private path")))
    observed = service.observe(created_by="ahmet")
    rendered = str(observed)

    assert observed["status"] == "partial"
    assert observed["result"]["freshness_status"] == "partial"
    assert "repo_metadata_unavailable" in observed["result"]["partial_reasons"]
    assert "private path" not in rendered
    assert observed["result"]["reader_items"]


def test_latest_observation_fails_soft_when_current_fingerprint_cannot_be_checked(tmp_path, monkeypatch):
    _repo(tmp_path)
    store = SQLiteStateStore(tmp_path / "state.db")
    service = RepoObservationService(state_store=store, project_root=tmp_path)
    observed = service.observe(created_by="ahmet")

    from backend.src.self_observation import service as service_module

    monkeypatch.setattr(service_module, "build_repo_map", lambda _root: (_ for _ in ()).throw(OSError("hidden")))
    latest = latest_self_observation(SimpleNamespace(repo_observation=service))

    assert latest.observation_id == observed["id"]
    assert latest.freshness_status == "unknown"
    assert latest.freshness_reason == "current_repo_metadata_unavailable"
    assert latest.fingerprint_matches is None


def test_change_proposal_filters_private_and_traversal_paths(tmp_path, monkeypatch):
    _repo(tmp_path)
    store = SQLiteStateStore(tmp_path / "state.db")
    service = RepoObservationService(state_store=store, project_root=tmp_path)
    observed = service.observe(created_by="ahmet")

    from backend.src.self_observation import service as service_module

    monkeypatch.setattr(
        service_module,
        "build_self_edit_proposals",
        lambda _root: {
            "proposals": [
                {
                    "title": "Review freshness boundary",
                    "intent": "repo_stabilization",
                    "risk_level": "low",
                    "why_now": "Fresh metadata is available.",
                    "proposed_change_summary": "Keep the proposal review-only.",
                    "affected_files": [
                        "backend/src/self_observation/service.py",
                        ".env",
                        ".ayex/private.json",
                        "../outside.txt",
                    ],
                    "verification_plan": ["Run focused tests."],
                }
            ]
        },
    )
    proposal = service.propose_change(observation_id=observed["id"], created_by="ahmet")
    public = create_self_change_proposal(
        SelfChangeProposalRequest(observation_id=observed["id"]),
        _request(),
        SimpleNamespace(repo_observation=service),
    )

    assert proposal["proposal"]["affected_files"] == ["backend/src/self_observation/service.py"]
    assert proposal["proposal"]["proposed_change_summary"] == observed["result"]["next_architecture_move"]
    assert proposal["proposal"]["why_now"] == observed["result"]["architect_why"]
    assert public.repo_write_allowed is False
    assert public.patch_content_included is False
    assert not ({"diff", "patch", "raw_content", "private_payload"} & set(public.model_dump()))


def test_change_proposal_ranks_candidates_from_observed_architecture_direction():
    candidates = [
        {
            "title": "Frontend polish",
            "intent": "product_polish",
            "proposed_change_summary": "Adjust visual details.",
        },
        {
            "title": "Project state freshness",
            "intent": "project_state_stabilization",
            "proposed_change_summary": "Refresh the canonical project state contract.",
        },
    ]

    selected = RepoObservationService._select_candidate(
        candidates,
        focus="",
        observation_result={
            "next_architecture_move": "Refresh canonical project state before the next operator decision.",
            "weakest_layer": "project state freshness",
        },
    )

    assert selected["intent"] == "project_state_stabilization"


def test_observation_response_redacts_legacy_sensitive_metadata_and_private_paths():
    response = _observation_response(
        {
            "id": "obs_legacy",
            "status": "completed",
            "repo_fingerprint": "a" * 64,
            "model_mode": "deterministic_reader_v1",
            "summary": "token=legacy-sensitive-value",
            "created_at": "2026-07-14T00:00:00",
            "result": {
                "freshness_status": "fresh",
                "risk_flags": ["authorization: Bearer legacy-sensitive-value"],
                "reader_items": [
                    {"path": ".env", "purpose": "private"},
                    {"path": ".ayex/private.json", "purpose": "private"},
                    {"path": "backend/src/index.py", "purpose": "Safe application entrypoint."},
                ],
            },
        }
    )
    rendered = str(response.model_dump())

    assert "legacy-sensitive-value" not in rendered
    assert [item.path for item in response.reader_items] == ["backend/src/index.py"]
    assert response.read_only is True
