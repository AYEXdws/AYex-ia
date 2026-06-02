from __future__ import annotations

import pytest

from scripts.suggest_ayex_project_state_update import suggest_update


def test_suggest_project_state_update_from_summary_only():
    summary = """
current_focus: Answer Specificity v0 stabilization, Memory Relevance v0.2 prep
metadata.current_phase: Answer Specificity v0 stabilization
metadata.current_stage: Live verification complete
metadata.last_technical_work: Answer Specificity v0 added to /chat project_work prompts
metadata.state_confidence: high

next_actions:
- design Memory Relevance v0.2
- improve context ranking

blocked_by:
- project state still manual
"""

    out = suggest_update(summary=summary, last_checkpoint="answer-specificity-v0-live-verification")

    assert out["ok"] is True
    payload = out["proposed_payload"]
    assert payload["current_focus"] == "Answer Specificity v0 stabilization, Memory Relevance v0.2 prep"
    assert payload["next_actions"] == ["design Memory Relevance v0.2", "improve context ranking"]
    assert payload["blocked_by"] == ["project state still manual"]
    assert payload["metadata"]["current_phase"] == "Answer Specificity v0 stabilization"
    assert payload["metadata"]["state_confidence"] == "high"
    assert payload["metadata"]["state_updated_by"] == "suggest_ayex_project_state_update_v0"


def test_suggest_project_state_update_allows_checkpoint_under_docs(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    checkpoint = docs / "sample-checkpoint.md"
    checkpoint.write_text(
        """
# Sample Phase Checkpoint

metadata.current_phase=Sample Phase
metadata.current_stage=Sample stage

What changed:
- Added focused project-state behavior

Current next actions:
- run live validation

Remaining risks:
- state is still manually reviewed
""",
        encoding="utf-8",
    )

    out = suggest_update(checkpoint_path="docs/sample-checkpoint.md", last_checkpoint="sample-checkpoint", root=tmp_path)

    assert out["ok"] is True
    assert out["source"]["checkpoint"] == "docs/sample-checkpoint.md"
    assert out["proposed_payload"]["metadata"]["last_checkpoint"] == "sample-checkpoint"


def test_suggest_project_state_update_rejects_checkpoint_outside_docs(tmp_path):
    outside = tmp_path / "outside.md"
    outside.write_text("# Outside", encoding="utf-8")

    with pytest.raises(SystemExit):
        suggest_update(checkpoint_path="outside.md", root=tmp_path)


def test_suggest_project_state_update_returns_false_for_vague_input():
    out = suggest_update(summary="Bugun biraz ilerledik, sonra devam ederiz.")

    assert out["ok"] is False
    assert "missing" in out
    assert "current_focus" in out["missing"]


def test_suggest_project_state_update_generates_update_script_commands():
    summary = """
current_focus: Memory Relevance v0.2 design
metadata.current_phase: Memory Relevance v0.2
metadata.current_stage: Design proposal
metadata.last_technical_work: Answer Specificity v0 checkpoint documented

next_actions:
- design ranking/filtering

blocked_by:
- ranking rules not implemented
"""

    out = suggest_update(summary=summary, last_checkpoint="memory-relevance-v0-2-design")

    assert out["ok"] is True
    assert ".venv/bin/python scripts/update_ayex_project_state.py" in out["dry_run_command"]
    assert "--apply" not in out["dry_run_command"]
    assert "--apply" in out["apply_command_review_required"]
    assert "--metadata-last-checkpoint memory-relevance-v0-2-design" in out["dry_run_command"]
    assert "--next-action 'design ranking/filtering'" in out["dry_run_command"]
