from __future__ import annotations

from backend.src.self_observation.repo_scanner import (
    build_improvement_plan,
    build_reader_contract,
    build_repo_map,
    build_system_understanding,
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
