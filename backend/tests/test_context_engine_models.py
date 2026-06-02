from __future__ import annotations

import pytest
from pydantic import ValidationError

from backend.src.context_engine.models import (
    AdaptivePreferenceItem,
    BehavioralPatternItem,
    ContextApprovalStatus,
    DecayMode,
    DecayPolicy,
    EvidenceRef,
    ProjectDecision,
    ProjectKnowledgeRecord,
    ProjectMilestone,
    ProjectOpenLoop,
    ProjectRisk,
    SessionWorkingContext,
    StableIdentityItem,
    TemporalContextItem,
    WorkspaceRecord,
)


def _evidence() -> EvidenceRef:
    return EvidenceRef(source_kind="user_explicit", source_id="conversation:1", excerpt_ref="ref:1", captured_at="2026-05-20T00:00:00Z")


def _base_fields() -> dict:
    return {
        "context_id": "ctx_1",
        "statement": "Ahmet prefers direct answers.",
        "confidence": 0.9,
        "sensitivity": "low",
        "evidence_refs": [_evidence()],
        "created_at": "2026-05-20T00:00:00Z",
        "approval_status": "approved",
        "freshness_state": "fresh",
        "decay_policy": {"mode": "slow", "half_life_days": 365, "revalidation_required": False},
    }


def test_stable_identity_item_constructs():
    item = StableIdentityItem(**_base_fields(), category="communication_style")

    assert item.memory_type == "stable_identity"
    assert item.category == "communication_style"
    assert item.approval_status == ContextApprovalStatus.APPROVED


def test_adaptive_preference_item_constructs():
    item = AdaptivePreferenceItem(**_base_fields(), category="response_format")

    assert item.memory_type == "adaptive_preference"
    assert item.category == "response_format"


def test_behavioral_pattern_requires_review_by_default_and_enforces_true():
    item = BehavioralPatternItem(**_base_fields(), category="motivation_pattern")

    assert item.memory_type == "behavioral_pattern"
    assert item.requires_review is True
    with pytest.raises(ValidationError):
        BehavioralPatternItem(**_base_fields(), category="motivation_pattern", requires_review=False)


def test_temporal_context_item_constructs():
    item = TemporalContextItem(
        **_base_fields(),
        temporal_kind="active_focus",
        valid_from="2026-05-01T00:00:00Z",
        valid_until="2026-06-01T00:00:00Z",
    )

    assert item.memory_type == "temporal_context"
    assert item.temporal_kind == "active_focus"


def test_confidence_rejects_out_of_range_values():
    with pytest.raises(ValidationError):
        StableIdentityItem(**{**_base_fields(), "confidence": -0.1}, category="naming")
    with pytest.raises(ValidationError):
        StableIdentityItem(**{**_base_fields(), "confidence": 1.1}, category="naming")


def test_enums_reject_invalid_values():
    with pytest.raises(ValidationError):
        EvidenceRef(source_kind="bad_source", source_id="x")
    with pytest.raises(ValidationError):
        StableIdentityItem(**{**_base_fields(), "approval_status": "pending"}, category="naming")
    with pytest.raises(ValidationError):
        StableIdentityItem(**{**_base_fields(), "freshness_state": "recent"}, category="naming")
    with pytest.raises(ValidationError):
        WorkspaceRecord(
            workspace_id="ws_1",
            project_id="ayex",
            display_name="AYEX",
            source_type="local_repo",
            reference="ayex-ia",
            access_mode="write_anywhere",
            health="ok",
        )


def test_decay_policy_validates_half_life():
    assert DecayPolicy(mode=DecayMode.MODERATE, half_life_days=30).half_life_days == 30
    with pytest.raises(ValidationError):
        DecayPolicy(mode="slow", half_life_days=0)


def test_session_working_context_constructs():
    session = SessionWorkingContext(
        session_id="sess_1",
        active_topic="Context Engine",
        current_task="schema design",
        last_decision="keep read-only",
        unresolved_step="retrieval design",
        summarized_at="2026-05-20T00:00:00Z",
        relevance_note="current implementation phase",
    )

    assert session.session_id == "sess_1"
    assert session.current_task == "schema design"


def test_project_knowledge_nested_models_validate():
    project = ProjectKnowledgeRecord(
        project_id="ayex-ia",
        display_name="AYEX-IA",
        purpose="Personal cognitive OS",
        product_thesis="Context-aware system for Ahmet",
        current_phase="context_engine_design",
        next_focus="Phase B1",
        milestones=[ProjectMilestone(milestone_id="ms_1", title="Context doc", status="completed")],
        open_loops=[ProjectOpenLoop(loop_id="loop_1", title="Implement read-only retrieval", priority="high")],
        risks=[ProjectRisk(risk_id="risk_1", title="Memory pollution", severity="high", status="open")],
        decisions=[ProjectDecision(decision_id="dec_1", title="Evidence required", rationale="Avoid vague fiction")],
        evidence_refs=[_evidence()],
    )

    assert project.milestones[0].status == "completed"
    assert project.open_loops[0].priority == "high"
    assert project.risks[0].severity == "high"
    assert project.decisions[0].status == "active"


def test_workspace_record_validates_reference_safety():
    workspace = WorkspaceRecord(
        workspace_id="ws_ayex",
        project_id="ayex-ia",
        display_name="AYEX repo",
        source_type="local_repo",
        reference="ayex-ia",
        access_mode="read_only",
        health="ok",
    )

    assert workspace.reference == "ayex-ia"
    with pytest.raises(ValidationError):
        WorkspaceRecord(
            workspace_id="ws_bad",
            project_id="ayex-ia",
            display_name="bad",
            source_type="local_repo",
            reference="/Users/ayexdws/ayex-ia",
            access_mode="read_only",
            health="ok",
        )
    with pytest.raises(ValidationError):
        WorkspaceRecord(
            workspace_id="ws_bad2",
            project_id="ayex-ia",
            display_name="bad",
            source_type="local_repo",
            reference="../outside",
            access_mode="read_only",
            health="ok",
        )
