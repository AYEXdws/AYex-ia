from __future__ import annotations

from types import SimpleNamespace

from starlette.requests import Request

from backend.src.memory.sqlite_state import SQLiteStateStore
from backend.src.routes.self_observation import (
    create_self_change_proposal,
    create_self_observation,
    latest_self_observation,
)
from backend.src.schemas import RepoObservationRequest, SelfChangeProposalRequest
from backend.src.self_observation.service import RepoObservationService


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
    assert latest.observation_id == observed.observation_id
    assert proposal.proposal_only is True
    assert proposal.apply_enabled is False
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
