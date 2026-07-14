from __future__ import annotations

from backend.src.self_observation.repo_scanner import (
    build_architect_review,
    build_architect_agent_v1_plan,
    build_branch_publication_plan,
    build_improvement_plan,
    build_learning_candidates,
    build_next_five_phase_plan,
    build_proposal_only_patch_system_plan,
    build_proposal_preview,
    build_reader_contract,
    build_reader_agent_v1_plan,
    build_reader_summaries,
    build_repo_map,
    build_self_edit_proposals,
    build_stabilization_check,
    build_system_understanding,
    build_verified_apply_loop,
)


def test_repo_scanner_excludes_secret_values_and_classifies_central_files(tmp_path):
    (tmp_path / ".env").write_text("OPENAI_API_KEY=real-looking-secret-value\n", encoding="utf-8")
    (tmp_path / ".env.local").write_text("AYEX_PASS=another-sensitive-value\n", encoding="utf-8")
    (tmp_path / ".ayex").mkdir()
    (tmp_path / ".ayex" / "private-session.json").write_text('{"private":"runtime"}', encoding="utf-8")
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
    assert "another-sensitive-value" not in rendered
    assert "private-session.json" not in rendered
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
    assert "kişisel işletim sistemi" in understanding["current_identity"]
    assert "bounded repo observation with reader and architect agents" in understanding["implemented_capabilities"]
    assert "full repo reader agent with model summarization" not in understanding["designed_not_implemented"]
    assert "kayıtlı proje durumu" in understanding["biggest_risk"]
    assert plan["priorities"]
    assert plan["priorities"][0]["title"] == "Refresh canonical Project State through review"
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


def test_next_five_phase_plan_keeps_agentic_work_gated(tmp_path):
    (tmp_path / "backend" / "src" / "routes").mkdir(parents=True)
    (tmp_path / "frontend" / "src" / "components").mkdir(parents=True)
    (tmp_path / "backend" / "src" / "index.py").write_text("from fastapi import FastAPI\n", encoding="utf-8")
    (tmp_path / "backend" / "src" / "routes" / "chat.py").write_text("def chat():\n    return {}\n", encoding="utf-8")
    (tmp_path / "frontend" / "src" / "components" / "StatusPanel.jsx").write_text(
        "export default function StatusPanel(){ return null }\n",
        encoding="utf-8",
    )

    stabilization = build_stabilization_check(tmp_path)
    publication = build_branch_publication_plan(tmp_path)
    reader_v1 = build_reader_agent_v1_plan(tmp_path)
    architect_v1 = build_architect_agent_v1_plan(tmp_path)
    patch_plan = build_proposal_only_patch_system_plan(tmp_path)
    next_five = build_next_five_phase_plan(tmp_path)

    assert stabilization["read_only"] is True
    assert stabilization["manual_chat_checks"]
    assert publication["read_only"] is True
    assert "git push" in publication["manual_commands"]
    assert reader_v1["model_calls_enabled"] is False
    assert reader_v1["handoff_fields"]
    assert architect_v1["model_calls_enabled"] is False
    assert "recommended_change" in architect_v1["output_contract"]
    assert patch_plan["write_enabled"] is False
    assert patch_plan["apply_enabled"] is False
    assert next_five["read_only"] is True
    assert len(next_five["phases"]) == 5
    assert "may not apply" in next_five["final_guardrail"]


def test_proposal_preview_bridge_is_visible_but_not_write_capable(tmp_path):
    (tmp_path / "backend" / "src" / "routes").mkdir(parents=True)
    (tmp_path / "frontend" / "src" / "components").mkdir(parents=True)
    (tmp_path / "backend" / "src" / "index.py").write_text("from fastapi import FastAPI\n", encoding="utf-8")
    (tmp_path / "backend" / "src" / "routes" / "chat.py").write_text("def chat():\n    return {}\n", encoding="utf-8")
    (tmp_path / "frontend" / "src" / "components" / "StatusPanel.jsx").write_text(
        "export default function StatusPanel(){ return null }\n",
        encoding="utf-8",
    )

    preview = build_proposal_preview(tmp_path)
    rendered = str(preview)

    assert preview["ok"] is True
    assert preview["read_only"] is True
    assert preview["phase"] == "phase_16_proposal_preview_bridge_v0"
    assert preview["proposal_id"] == "proposal-preview-bridge-v0"
    assert preview["approval_required"] is True
    assert preview["write_enabled"] is False
    assert preview["apply_enabled"] is False
    assert preview["patch_proposal_enabled"] is False
    assert "frontend/src/components/StatusPanel.jsx" in preview["affected_files"]
    assert preview["verification_plan"]
    assert preview["blocked_by"]
    assert "No patch proposal file is written." in preview["safety_boundaries"]
    assert ".env/" not in rendered
    assert "raw .ayex runtime payload" in rendered
