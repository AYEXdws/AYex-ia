from __future__ import annotations

import hashlib
import json

import pytest

from backend.src.context_engine.models import ContextBundle
from backend.src.context_engine.store import (
    ContextStoreError,
    empty_context_bundle,
    load_context_bundle_from_dict,
    load_context_bundle_from_json_path,
    summarize_context_bundle,
)


def _bundle_dict() -> dict:
    return {
        "identity_items": [
            {
                "context_id": "identity_1",
                "statement": "This statement should not be echoed by summaries.",
                "confidence": 0.95,
                "sensitivity": "low",
                "evidence_refs": [
                    {
                        "source_kind": "project_doc",
                        "source_id": "docs/ayex-context-engine-v0-design.md",
                        "excerpt_ref": "raw evidence excerpt should not leak",
                        "captured_at": "2026-05-20T00:00:00Z",
                    }
                ],
                "created_at": "2026-05-20T00:00:00Z",
                "approval_status": "approved",
                "freshness_state": "fresh",
                "decay_policy": {"mode": "slow", "half_life_days": 365, "revalidation_required": False},
                "category": "communication_style",
            }
        ],
        "preference_items": [
            {
                "context_id": "pref_1",
                "statement": "Prefers architecture-first planning.",
                "confidence": 0.8,
                "sensitivity": "medium",
                "evidence_refs": [],
                "created_at": "2026-05-20T00:00:00Z",
                "approval_status": "candidate",
                "freshness_state": "fresh",
                "decay_policy": {"mode": "moderate", "half_life_days": 30, "revalidation_required": True},
                "category": "working_preference",
            }
        ],
        "behavioral_patterns": [
            {
                "context_id": "pattern_1",
                "statement": "Repeated infrastructure phases may reduce motivation.",
                "confidence": 0.6,
                "sensitivity": "high",
                "evidence_refs": [],
                "created_at": "2026-05-20T00:00:00Z",
                "approval_status": "candidate",
                "freshness_state": "unknown",
                "decay_policy": {"mode": "moderate", "half_life_days": 45, "revalidation_required": True},
                "category": "motivation_pattern",
            }
        ],
        "temporal_context": [
            {
                "context_id": "temporal_1",
                "statement": "Currently focused on Context Engine architecture.",
                "confidence": 0.75,
                "sensitivity": "medium",
                "evidence_refs": [],
                "created_at": "2026-05-20T00:00:00Z",
                "approval_status": "candidate",
                "freshness_state": "fresh",
                "decay_policy": {"mode": "fast", "half_life_days": 7, "revalidation_required": True},
                "temporal_kind": "active_focus",
            }
        ],
        "session_context": {
            "session_id": "sess_1",
            "active_topic": "Context Engine",
            "current_task": "Phase B1",
            "last_decision": "read-only first",
            "unresolved_step": "retrieval integration",
            "summarized_at": "2026-05-20T00:00:00Z",
        },
        "projects": [
            {
                "project_id": "ayex-ia",
                "display_name": "AYEX-IA",
                "purpose": "Personal cognitive OS",
                "product_thesis": "Context-aware system",
                "current_phase": "context_engine_phase_b1",
                "next_focus": "read-only retrieval",
                "milestones": [{"milestone_id": "ms_1", "title": "Design doc", "status": "completed"}],
                "open_loops": [{"loop_id": "loop_1", "title": "Implement retrieval", "priority": "high"}],
                "risks": [{"risk_id": "risk_1", "title": "memory pollution", "severity": "high", "status": "open"}],
                "decisions": [{"decision_id": "dec_1", "title": "candidate first", "rationale": "safety"}],
                "evidence_refs": [],
            }
        ],
        "workspaces": [
            {
                "workspace_id": "ws_1",
                "project_id": "ayex-ia",
                "display_name": "AYEX repo",
                "source_type": "local_repo",
                "reference": "ayex-ia",
                "access_mode": "read_only",
                "health": "ok",
                "last_seen_at": "2026-05-20T00:00:00Z",
            }
        ],
    }


def test_load_context_bundle_from_dict():
    bundle = load_context_bundle_from_dict(_bundle_dict())

    assert isinstance(bundle, ContextBundle)
    assert bundle.identity_items[0].context_id == "identity_1"
    assert bundle.projects[0].project_id == "ayex-ia"
    assert bundle.workspaces[0].access_mode == "read_only"


def test_load_context_bundle_from_json_path(tmp_path):
    path = tmp_path / "bundle.json"
    path.write_text(json.dumps(_bundle_dict()), encoding="utf-8")

    bundle = load_context_bundle_from_json_path("bundle.json", project_root=tmp_path)

    assert bundle.session_context is not None
    assert bundle.session_context.session_id == "sess_1"


def test_malformed_json_fails_safely(tmp_path):
    path = tmp_path / "bundle.json"
    path.write_text("{bad json", encoding="utf-8")

    with pytest.raises(ContextStoreError, match="context_bundle_json_malformed"):
        load_context_bundle_from_json_path(path)


def test_malformed_shape_fails_safely(tmp_path):
    path = tmp_path / "bundle.json"
    path.write_text(json.dumps({"identity_items": [{"confidence": 2}]}), encoding="utf-8")

    with pytest.raises(ContextStoreError, match="context_bundle_schema_invalid"):
        load_context_bundle_from_json_path(path)


def test_json_loader_rejects_path_outside_project_root(tmp_path):
    outside = tmp_path.parent / "outside_context_bundle.json"
    outside.write_text(json.dumps(_bundle_dict()), encoding="utf-8")
    try:
        with pytest.raises(ContextStoreError, match="context_bundle_path_outside_project_root"):
            load_context_bundle_from_json_path(outside, project_root=tmp_path)
    finally:
        outside.unlink(missing_ok=True)


def test_summary_excludes_raw_statements_evidence_and_absolute_paths(tmp_path):
    bundle = load_context_bundle_from_dict(_bundle_dict())
    summary = summarize_context_bundle(bundle)
    rendered = json.dumps(summary, ensure_ascii=False)

    assert summary["identity_count"] == 1
    assert summary["project_ids"] == ["ayex-ia"]
    assert summary["workspace_ids"] == ["ws_1"]
    assert "This statement should not be echoed" not in rendered
    assert "raw evidence excerpt should not leak" not in rendered
    assert str(tmp_path) not in rendered
    assert "/Users/" not in rendered


def test_empty_context_bundle_helper():
    bundle = empty_context_bundle()
    summary = summarize_context_bundle(bundle)

    assert isinstance(bundle, ContextBundle)
    assert summary["identity_count"] == 0
    assert summary["has_session_context"] is False
    assert summary["project_count"] == 0


def test_loader_does_not_mutate_fixture_file(tmp_path):
    path = tmp_path / "bundle.json"
    path.write_text(json.dumps(_bundle_dict()), encoding="utf-8")
    before = hashlib.sha256(path.read_bytes()).hexdigest()

    load_context_bundle_from_json_path(path)

    after = hashlib.sha256(path.read_bytes()).hexdigest()
    assert after == before
