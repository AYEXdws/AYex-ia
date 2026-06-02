from __future__ import annotations

from backend.src.self_observation.repo_scanner import (
    build_architect_review,
    build_improvement_plan,
    build_learning_candidates,
    build_reader_contract,
    build_reader_summaries,
    build_repo_map,
    build_self_edit_proposals,
    build_system_understanding,
    build_verified_apply_loop,
)


def test_repo_scanner_excludes_secret_values_and_classifies_central_files(tmp_path):
    (tmp_path / ".env").write_text("OPENAI_API_KEY=real-looking-secret-value\n", encoding="utf-8")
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

    repo = build_repo_map(tmp_path)
    rendered = str(repo)

    assert repo["ok"] is True
    assert repo["read_only"] is True
    assert "real-looking-secret-value" not in rendered
    assert ".env exists but is not read" in repo["risk_flags"]
    assert any(item["path"] == "backend/src/index.py" for item in repo["central_files"])


def test_self_observation_outputs_planner_contract_and_understanding(tmp_path):
    (tmp_path / "backend" / "src").mkdir(parents=True)
    (tmp_path / "backend" / "src" / "index.py").write_text("", encoding="utf-8")
    (tmp_path / "README.md").write_text("# AYEX-IA\n", encoding="utf-8")

    contract = build_reader_contract(tmp_path)
    understanding = build_system_understanding(tmp_path)
    plan = build_improvement_plan(tmp_path)

    assert contract["model_role"] == "cheap_reader_agent"
    assert ".env" in contract["forbidden_inputs"]
    assert understanding["current_identity"]
    assert plan["priorities"]
    assert all(item["requires_user_approval"] for item in plan["priorities"])


def test_reader_summaries_are_safe_and_metadata_only(tmp_path):
    (tmp_path / ".env").write_text("AYEX_JWT_SECRET=real-looking-secret-value\n", encoding="utf-8")
    (tmp_path / "backend" / "src" / "routes").mkdir(parents=True)
    (tmp_path / "backend" / "src" / "routes" / "chat.py").write_text(
        "import os\nfrom fastapi import APIRouter\nrouter = APIRouter()\n@router.post('/chat')\ndef chat():\n    return {}\n",
        encoding="utf-8",
    )
    (tmp_path / "README.md").write_text("# AYEX-IA\n## Vision\n", encoding="utf-8")

    out = build_reader_summaries(tmp_path)
    rendered = str(out)

    assert out["ok"] is True
    assert out["read_only"] is True
    assert out["summary_count"] >= 1
    assert "real-looking-secret-value" not in rendered
    assert any(item["path"] == "backend/src/routes/chat.py" for item in out["items"])


def test_architect_review_and_agentic_surfaces_are_gated(tmp_path):
    (tmp_path / "backend" / "src" / "routes").mkdir(parents=True)
    (tmp_path / "frontend" / "src" / "components").mkdir(parents=True)
    (tmp_path / "backend" / "src" / "index.py").write_text("from fastapi import FastAPI\n", encoding="utf-8")
    (tmp_path / "backend" / "src" / "routes" / "chat.py").write_text("def chat():\n    return {}\n", encoding="utf-8")
    (tmp_path / "frontend" / "src" / "components" / "StatusPanel.jsx").write_text(
        "export default function StatusPanel(){ return null }\n",
        encoding="utf-8",
    )

    architect = build_architect_review(tmp_path)
    proposals = build_self_edit_proposals(tmp_path)
    apply_loop = build_verified_apply_loop(tmp_path)
    learning = build_learning_candidates(tmp_path)

    assert architect["read_only"] is True
    assert architect["constraints"]
    assert architect["evidence_paths"]
    assert proposals["proposal_only"] is True
    assert proposals["apply_enabled"] is False
    assert all(item["requires_user_approval"] for item in proposals["proposals"])
    assert all(item["apply_allowed"] is False for item in proposals["proposals"])
    assert apply_loop["read_only"] is True
    assert apply_loop["apply_enabled"] is False
    assert "Run targeted tests." in apply_loop["required_steps"]
    assert learning["read_only"] is True
    assert learning["auto_persist_enabled"] is False
    assert learning["review_queue_write_enabled"] is False
