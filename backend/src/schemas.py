from __future__ import annotations

from typing import Any, Dict, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class ChatRequest(BaseModel):
    text: str
    workspace: Optional[str] = None
    model: Optional[str] = None
    session_id: Optional[str] = None
    project_id: Optional[str] = None


class ChatResponse(BaseModel):
    reply: str
    session_id: str = ""
    metrics: Dict[str, Any] = Field(default_factory=dict)


class ChatStreamEvent(BaseModel):
    type: str
    status: Optional[str] = None
    delta: Optional[str] = None
    session_id: str = ""
    metrics: Dict[str, Any] = Field(default_factory=dict)
    error: Optional[str] = None


class TTSRequest(BaseModel):
    text: str
    voice: Optional[str] = None
    model: Optional[str] = None


class EventRequest(BaseModel):
    type: str = "generic"
    payload: Dict[str, Any] = Field(default_factory=dict)


class EventResponse(BaseModel):
    status: str
    accepted: bool
    event_type: str
    note: str


class ActionRequest(BaseModel):
    text: str
    workspace: Optional[str] = None
    model: Optional[str] = None
    session_id: Optional[str] = None
    use_profile: bool = True
    approved: bool = False
    approval_id: Optional[str] = None


class ActionResponse(BaseModel):
    status: str
    source: str
    reply: str
    session_id: str = ""
    metrics: Dict[str, Any] = Field(default_factory=dict)
    raw: Dict[str, Any] = Field(default_factory=dict)


class SessionCreateRequest(BaseModel):
    title: Optional[str] = None


class SessionInfo(BaseModel):
    id: str
    title: str
    created_at: str
    updated_at: str
    last_preview: str = ""
    turn_count: int = 0


class SessionListResponse(BaseModel):
    sessions: list[SessionInfo] = Field(default_factory=list)


class MessageInfo(BaseModel):
    id: str
    session_id: str
    ts: str
    role: str
    text: str
    source: str = "ai"
    latency_ms: Optional[int] = None
    metrics: Dict[str, Any] = Field(default_factory=dict)


class SessionMessagesResponse(BaseModel):
    session: Optional[SessionInfo] = None
    messages: list[MessageInfo] = Field(default_factory=list)


class DecisionFeedbackRequest(BaseModel):
    outcome_status: str
    note: Optional[str] = None


class ProfileState(BaseModel):
    name: str = "Ahmet"
    assistant_name: str = "AYEX"
    communication_tone: str = "net"
    response_style: str = "kisa ve etkili"
    feedback_style: str = "net"
    risk_mode: str = "balanced"
    time_horizon: str = "medium"
    preferences: list[str] = Field(default_factory=list)
    focus_projects: list[str] = Field(default_factory=list)
    preferred_categories: list[str] = Field(default_factory=list)


class ProfileResponse(BaseModel):
    profile: Dict[str, Any] = Field(default_factory=dict)


class ProfileUpdateRequest(BaseModel):
    updates: Dict[str, Any] = Field(default_factory=dict)


class ProjectRecord(BaseModel):
    id: str
    name: str
    goal: str = ""
    status: str
    priority: int = 3
    current_focus: str = ""
    next_actions: list[str] = Field(default_factory=list)
    blocked_by: list[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: str
    updated_at: str


class ProjectCreateRequest(BaseModel):
    name: str
    goal: str = ""
    status: str = "active"
    priority: int = 3
    current_focus: str = ""
    next_actions: list[str] = Field(default_factory=list)
    blocked_by: list[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ProjectUpdateRequest(BaseModel):
    name: Optional[str] = None
    goal: Optional[str] = None
    status: Optional[str] = None
    priority: Optional[int] = None
    current_focus: Optional[str] = None
    next_actions: Optional[list[str]] = None
    blocked_by: Optional[list[str]] = None
    metadata: Optional[Dict[str, Any]] = None


class ProjectListResponse(BaseModel):
    projects: list[ProjectRecord] = Field(default_factory=list)


class ProjectStateResponse(BaseModel):
    ok: bool = True
    read_only: bool = True
    project_id: str
    project_name: str
    status: str
    purpose: str = ""
    current_phase: str = ""
    current_focus: str = ""
    open_loops: list[str] = Field(default_factory=list)
    decisions: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    next_actions: list[str] = Field(default_factory=list)
    source_refs: list[str] = Field(default_factory=list)
    last_reviewed_at: str = ""
    freshness: str = "unknown"
    version: int = 1
    created_at: str
    updated_at: str


class ProjectStateProposalRequest(BaseModel):
    purpose: Optional[str] = Field(default=None, max_length=1000)
    current_phase: Optional[str] = Field(default=None, max_length=240)
    current_focus: Optional[str] = Field(default=None, max_length=500)
    open_loops: Optional[list[str]] = None
    decisions: Optional[list[str]] = None
    risks: Optional[list[str]] = None
    next_actions: Optional[list[str]] = None
    source_refs: Optional[list[str]] = None
    reason: str = Field(default="", max_length=500)
    source: str = Field(default="user", max_length=80)


class ProjectStateProposalResponse(BaseModel):
    ok: bool = True
    read_only: bool = False
    proposal_only: bool = True
    id: str
    project_id: str
    status: str = "pending_review"
    changed_fields: list[str] = Field(default_factory=list)
    summary: str
    created_at: str


class ProjectStateProposalChanges(BaseModel):
    purpose: Optional[str] = None
    current_phase: Optional[str] = None
    current_focus: Optional[str] = None
    open_loops: Optional[list[str]] = None
    decisions: Optional[list[str]] = None
    risks: Optional[list[str]] = None
    next_actions: Optional[list[str]] = None
    source_refs: Optional[list[str]] = None


class ProjectStateProposalListItemResponse(BaseModel):
    id: str
    project_id: str
    status: Literal["pending_review", "applied", "rejected", "undone"]
    changed_fields: list[str] = Field(default_factory=list)
    changes: ProjectStateProposalChanges
    reason: str = ""
    source: str = ""
    created_at: str
    reviewed_at: str = ""
    applied_version: Optional[int] = None
    undo_available: bool = False
    undone_at: str = ""


class ProjectStateProposalListResponse(BaseModel):
    ok: bool = True
    read_only: bool = True
    project_id: str
    canonical_version: int = 1
    proposals: list[ProjectStateProposalListItemResponse] = Field(default_factory=list)


class ProjectStateProposalApplyRequest(BaseModel):
    confirm: Literal[True]
    expected_version: int = Field(ge=1)


class ProjectStateProposalRejectRequest(BaseModel):
    confirm: Literal[True]


class ProjectStateProposalUndoRequest(BaseModel):
    confirm: Literal[True]
    expected_version: int = Field(ge=1)
    reason: str = Field(min_length=3, max_length=500)


class ProjectStateProposalDecisionResponse(BaseModel):
    ok: bool = True
    id: str
    project_id: str
    status: Literal["applied", "rejected", "undone"]
    changed_fields: list[str] = Field(default_factory=list)
    previous_version: Optional[int] = None
    version: int
    reviewed_at: str
    undone_at: Optional[str] = None
    canonical_state: Optional[ProjectStateResponse] = None


class PersonalStateChanges(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Optional[str] = Field(default=None, max_length=240)
    status: Optional[str] = Field(default=None, max_length=40)
    priority: Optional[int] = Field(default=None, ge=1, le=5)
    summary: Optional[str] = Field(default=None, max_length=1000)
    project_id: Optional[str] = Field(default=None, max_length=160)
    goal_id: Optional[str] = Field(default=None, max_length=160)
    horizon: Optional[str] = Field(default=None, max_length=240)
    success_criteria: Optional[str] = Field(default=None, max_length=1000)
    due_at: Optional[str] = Field(default=None, max_length=80)
    blocker: Optional[str] = Field(default=None, max_length=500)
    cadence: Optional[str] = Field(default=None, max_length=240)
    next_occurrence: Optional[str] = Field(default=None, max_length=80)
    completion_count: Optional[int] = Field(default=None, ge=0, le=1_000_000_000)


class PersonalStateProposalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_type: Literal["goal", "task", "routine"]
    operation: Literal["create", "update", "archive"]
    target_id: Optional[str] = Field(default=None, max_length=160)
    expected_version: Optional[int] = Field(default=None, ge=1)
    changes: PersonalStateChanges = Field(default_factory=PersonalStateChanges)
    reason: str = Field(min_length=3, max_length=500)
    source: Literal["user", "chat"]


class PersonalStateProposalApplyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirm: Literal[True]
    expected_version: int = Field(ge=0)


class PersonalStateProposalRejectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirm: Literal[True]


class PersonalStateProposalUndoRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirm: Literal[True]
    expected_version: int = Field(ge=1)
    reason: str = Field(min_length=3, max_length=500)


class PersonalStateItemResponse(BaseModel):
    id: str
    item_type: Literal["goal", "task", "routine"]
    title: str
    status: str
    priority: int = Field(ge=1, le=5)
    summary: str = ""
    project_id: str = ""
    goal_id: str = ""
    horizon: str = ""
    success_criteria: str = ""
    due_at: str = ""
    blocker: str = ""
    cadence: str = ""
    next_occurrence: str = ""
    completion_count: int = Field(default=0, ge=0)
    version: int = Field(ge=1)
    created_at: str
    updated_at: str


class PersonalStateCountsResponse(BaseModel):
    goal: int = 0
    task: int = 0
    routine: int = 0
    due_tasks: int = 0
    due_routines: int = 0


class PersonalStateListResponse(BaseModel):
    ok: bool = True
    items: list[PersonalStateItemResponse] = Field(default_factory=list)
    counts: PersonalStateCountsResponse = Field(default_factory=PersonalStateCountsResponse)


class PersonalStateProposalResponse(BaseModel):
    id: str
    status: Literal["pending_review", "applied", "rejected", "undone"]
    item_type: Literal["goal", "task", "routine"]
    operation: Literal["create", "update", "archive"]
    target_id: Optional[str] = None
    expected_version: Optional[int] = None
    changed_fields: list[str] = Field(default_factory=list)
    changes: Dict[str, Any] = Field(default_factory=dict)
    redacted_summary: str
    risk_level: Literal["low", "medium", "high"]
    reason: str
    source: Literal["user", "chat"]
    created_at: str
    reviewed_at: str = ""
    applied_version: Optional[int] = None
    undo_available: bool = False
    undone_at: str = ""


class PersonalStateProposalListResponse(BaseModel):
    ok: bool = True
    proposals: list[PersonalStateProposalResponse] = Field(default_factory=list)


class ProjectCockpitItemResponse(BaseModel):
    id: str
    name: str
    status: str = "unknown"
    priority: int = 3
    updated_at: str = ""
    purpose: str = ""
    current_phase: str = ""
    current_focus: str = ""
    freshness: Literal["fresh", "aging", "stale", "unknown"] = "unknown"
    next_action: str = ""
    summary: str = ""
    open_loops_count: int = 0
    decisions_count: int = 0
    risks_count: int = 0
    next_actions_count: int = 0
    redacted_note: str = ""


class ProjectCockpitResponse(BaseModel):
    ok: bool = True
    read_only: bool = True
    total_projects: int = 0
    active_project: ProjectCockpitItemResponse | None = None
    projects: list[ProjectCockpitItemResponse] = Field(default_factory=list)
    project_summary: str = ""
    recommended_next_step: str = ""
    risk_level: str = "unknown"


class ActionExecuteRequest(BaseModel):
    action_type: str
    target: str = ""
    content: str = ""
    approved: bool = False


class PermissionGrantResponse(BaseModel):
    scope: str
    level: str
    granted: bool
    revocable: bool
    requires_approval: bool
    metadata: Dict[str, Any] = Field(default_factory=dict)
    updated_at: str


class ActionExecuteResponse(BaseModel):
    status: str
    scope: str
    reason: str
    requires_approval: bool = False
    result: Dict[str, Any] = Field(default_factory=dict)


class LowRiskActionProposalRequest(BaseModel):
    operation: str = "document.create"
    title: str = Field(min_length=1, max_length=120)
    content: str = Field(min_length=1, max_length=8000)


class LowRiskActionProposalResponse(BaseModel):
    id: str
    operation: str
    status: str
    risk_level: str = "low"
    target: str
    redacted_summary: str
    payload_hash: str
    requires_approval: bool = True
    created_at: str
    updated_at: str


class LowRiskActionProposalListItemResponse(BaseModel):
    id: str
    operation: str
    status: str
    risk_level: str = "low"
    redacted_summary: str
    requires_approval: bool = True
    execution_id: str = ""
    execution_status: str = ""
    rollback_status: str = "unavailable"
    reconciliation_status: Literal[
        "unknown",
        "file_write_required",
        "approval_sync_required",
        "consistent",
        "undo_pending",
        "file_missing",
        "content_mismatch",
        "state_sync_required",
    ] = "unknown"
    reconciliation_required: bool = False
    retry_available: bool = False
    undo_available: bool = False
    recovery_action: Literal[
        "none",
        "retry_execution",
        "retry_undo",
        "manual_reconciliation",
    ] = "none"
    created_at: str
    updated_at: str


class LowRiskActionProposalListResponse(BaseModel):
    ok: bool = True
    read_only: bool = True
    total: int = 0
    items: list[LowRiskActionProposalListItemResponse] = Field(default_factory=list)


class LowRiskActionApprovalRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=120)


class LowRiskActionApprovalResponse(BaseModel):
    ok: bool = True
    proposal_id: str
    approval_id: str
    approval_status: str
    expires_at: str
    single_use: bool = True
    redacted_summary: str


class LowRiskActionExecuteRequest(BaseModel):
    approval_id: str = Field(min_length=1, max_length=120)
    session_id: str = Field(min_length=1, max_length=120)
    confirm: bool = False


class LowRiskActionRetryRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=120)
    confirm: bool = False


class LowRiskActionUndoRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=120)
    confirm: bool = False


class LowRiskActionExecutionResponse(BaseModel):
    ok: bool = True
    id: str
    proposal_id: str
    approval_id: str
    operation: str
    status: str
    target: str
    rollback_status: str
    operation_id: str = ""
    audit_event_id: str = ""
    reconciliation_status: Literal[
        "unknown",
        "file_write_required",
        "approval_sync_required",
        "consistent",
        "undo_pending",
        "file_missing",
        "content_mismatch",
        "state_sync_required",
    ] = "unknown"
    reconciliation_required: bool = False
    created_at: str
    updated_at: str


class LowRiskActionRecoveryResponse(BaseModel):
    ok: bool = True
    id: str
    proposal_id: str
    operation: str
    status: str
    rollback_status: str
    reconciliation_status: Literal[
        "unknown",
        "file_write_required",
        "approval_sync_required",
        "consistent",
        "undo_pending",
        "file_missing",
        "content_mismatch",
        "state_sync_required",
    ] = "unknown"
    reconciliation_required: bool = False
    created_at: str
    updated_at: str


class PermissionGrantListResponse(BaseModel):
    grants: list[PermissionGrantResponse] = Field(default_factory=list)


class SelfOverviewResponse(BaseModel):
    summary: str
    model_roles: Dict[str, Any] = Field(default_factory=dict)
    counts: Dict[str, int] = Field(default_factory=dict)
    stale_project_count: int = 0
    recent_actions: list[Dict[str, Any]] = Field(default_factory=list)
    recent_decisions: list[Dict[str, Any]] = Field(default_factory=list)


class PersonalDomainCardResponse(BaseModel):
    id: str
    title: str
    status: str = "not_started"
    summary: str = ""
    current_count: int = 0
    next_step: str = ""


class PersonalDomainsResponse(BaseModel):
    ok: bool = True
    read_only: bool = True
    summary: str = ""
    domains: list[PersonalDomainCardResponse] = Field(default_factory=list)


class SelfRepoMapResponse(BaseModel):
    ok: bool = True
    read_only: bool = True
    total_files_indexed: int = 0
    area_counts: Dict[str, int] = Field(default_factory=dict)
    kind_counts: Dict[str, int] = Field(default_factory=dict)
    central_files: list[Dict[str, Any]] = Field(default_factory=list)
    risk_flags: list[str] = Field(default_factory=list)
    git: Dict[str, Any] = Field(default_factory=dict)
    summary: str = ""


class SelfFileCatalogResponse(BaseModel):
    ok: bool = True
    read_only: bool = True
    total_files_indexed: int = 0
    items: list[Dict[str, Any]] = Field(default_factory=list)
    excluded: list[str] = Field(default_factory=list)


class SelfCodeMapResponse(BaseModel):
    ok: bool = True
    read_only: bool = True
    backend_modules: list[Dict[str, Any]] = Field(default_factory=list)
    routes: list[Dict[str, Any]] = Field(default_factory=list)
    frontend_files: list[Dict[str, Any]] = Field(default_factory=list)
    summary: str = ""


class ReaderAgentContractResponse(BaseModel):
    ok: bool = True
    read_only: bool = True
    model_role: str = ""
    objective: str = ""
    allowed_inputs: list[str] = Field(default_factory=list)
    forbidden_inputs: list[str] = Field(default_factory=list)
    max_chars_per_file: int = 0
    required_output_fields: list[str] = Field(default_factory=list)
    handoff_target: str = ""
    safety_rules: list[str] = Field(default_factory=list)


class SelfSystemUnderstandingResponse(BaseModel):
    ok: bool = True
    read_only: bool = True
    current_identity: str = ""
    implemented_capabilities: list[str] = Field(default_factory=list)
    designed_not_implemented: list[str] = Field(default_factory=list)
    repo_shape: Dict[str, int] = Field(default_factory=dict)
    code_summary: str = ""
    biggest_risk: str = ""
    next_best_step: str = ""
    confidence: str = "unknown"


class SelfImprovementPlanResponse(BaseModel):
    ok: bool = True
    read_only: bool = True
    summary: str = ""
    priorities: list[Dict[str, Any]] = Field(default_factory=list)


class ReaderAgentSummaryItemResponse(BaseModel):
    path: str
    purpose: str = ""
    public_interfaces: list[str] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    change_sensitivity: str = "unknown"
    recommended_reader_confidence: str = "unknown"


class ReaderAgentSummaryResponse(BaseModel):
    ok: bool = True
    read_only: bool = True
    model_role: str = ""
    summary_count: int = 0
    items: list[ReaderAgentSummaryItemResponse] = Field(default_factory=list)
    safety_rules_applied: list[str] = Field(default_factory=list)


class ArchitectReviewResponse(BaseModel):
    ok: bool = True
    read_only: bool = True
    architecture_label: str = ""
    architecture_summary: str = ""
    strongest_layer: str = ""
    weakest_layer: str = ""
    next_architecture_move: str = ""
    risk_level: str = "unknown"
    constraints: list[str] = Field(default_factory=list)
    evidence_paths: list[str] = Field(default_factory=list)
    reader_summary_count: int = 0
    improvement_priority_count: int = 0
    biggest_risk: str = ""


class SelfEditProposalResponse(BaseModel):
    id: str
    title: str = ""
    intent: str = ""
    affected_files: list[str] = Field(default_factory=list)
    risk_level: str = "unknown"
    why_now: str = ""
    proposed_change_summary: str = ""
    verification_plan: list[str] = Field(default_factory=list)
    requires_user_approval: bool = True
    apply_allowed: bool = False


class SelfEditProposalListResponse(BaseModel):
    ok: bool = True
    read_only: bool = True
    proposal_only: bool = True
    apply_enabled: bool = False
    proposals: list[SelfEditProposalResponse] = Field(default_factory=list)
    safety_note: str = ""


class RepoObservationRequest(BaseModel):
    max_reader_summaries: int = Field(default=8, ge=1, le=12)
    use_model: bool = False


class RepoObservationReaderItemResponse(BaseModel):
    path: str
    purpose: str = ""
    risks: list[str] = Field(default_factory=list)
    change_sensitivity: str = "unknown"
    confidence: str = "unknown"
    reasoning_mode: str = "deterministic_fallback"


class RepoObservationScanBudgetResponse(BaseModel):
    files_seen: int = 0
    files_indexed: int = 0
    bytes_read: int = 0
    max_files: int = 0
    max_bytes: int = 0
    elapsed_ms: int = 0
    max_duration_ms: int = 0
    exhausted: bool = False
    truncated: bool = False


class RepoObservationResponse(BaseModel):
    ok: bool = True
    read_only: bool = True
    observation_id: str
    status: str
    repo_fingerprint: str
    freshness_status: str = "unknown"
    freshness_reason: str = "freshness_not_checked"
    freshness_checked_at: str = ""
    fingerprint_matches: Optional[bool] = None
    partial: bool = False
    partial_reasons: list[str] = Field(default_factory=list)
    scan_budget: RepoObservationScanBudgetResponse = Field(default_factory=RepoObservationScanBudgetResponse)
    model_mode: str = "deterministic_reader_v1"
    summary: str = ""
    total_files_indexed: int = 0
    central_files_count: int = 0
    reader_summary_count: int = 0
    risk_count: int = 0
    area_counts: Dict[str, int] = Field(default_factory=dict)
    risk_flags: list[str] = Field(default_factory=list)
    architecture_label: str = "unknown"
    strongest_layer: str = ""
    weakest_layer: str = ""
    next_architecture_move: str = ""
    risk_level: str = "unknown"
    architect_reasoning_mode: str = "deterministic_fallback"
    architect_why: str = ""
    reader_items: list[RepoObservationReaderItemResponse] = Field(default_factory=list)
    created_at: str


class SelfChangeProposalRequest(BaseModel):
    observation_id: str = Field(default="", max_length=80)
    focus: str = Field(default="", max_length=160)


class SelfChangeProposalResponse(BaseModel):
    ok: bool = True
    read_only: bool = True
    proposal_only: bool = True
    apply_enabled: bool = False
    id: str
    observation_id: str
    status: str
    title: str
    intent: str
    risk_level: str
    why_now: str = ""
    proposed_change_summary: str = ""
    affected_files: list[str] = Field(default_factory=list)
    verification_plan: list[str] = Field(default_factory=list)
    requires_user_approval: bool = True
    observation_freshness_status: str = "fresh"
    repo_write_allowed: bool = False
    patch_content_included: bool = False
    created_at: str


class VerifiedApplyLoopResponse(BaseModel):
    ok: bool = True
    read_only: bool = True
    apply_enabled: bool = False
    current_gate: str = ""
    required_steps: list[str] = Field(default_factory=list)
    blocked_until: list[str] = Field(default_factory=list)
    verification_commands: list[str] = Field(default_factory=list)
    safety_note: str = ""


class LearningCandidateResponse(BaseModel):
    id: str
    candidate_type: str = ""
    summary: str = ""
    reason: str = ""
    requires_review: bool = True


class LearningCandidateListResponse(BaseModel):
    ok: bool = True
    read_only: bool = True
    auto_persist_enabled: bool = False
    review_queue_write_enabled: bool = False
    candidates: list[LearningCandidateResponse] = Field(default_factory=list)
    source_summary: Dict[str, Any] = Field(default_factory=dict)
    safety_note: str = ""


class SelfStabilizationCheckResponse(BaseModel):
    ok: bool = True
    read_only: bool = True
    phase: str = ""
    verdict: str = ""
    summary: str = ""
    checks: list[Dict[str, Any]] = Field(default_factory=list)
    recommended_next_step: str = ""
    manual_chat_checks: list[str] = Field(default_factory=list)


class BranchPublicationPlanResponse(BaseModel):
    ok: bool = True
    read_only: bool = True
    phase: str = ""
    branch: str = ""
    upstream: str = ""
    ahead: int = 0
    behind: int = 0
    changed_entries: int = 0
    untracked_entries: int = 0
    push_ready: bool = False
    risk_level: str = "unknown"
    summary: str = ""
    recommended_next_step: str = ""
    manual_commands: list[str] = Field(default_factory=list)
    safety_rules: list[str] = Field(default_factory=list)


class ReaderAgentV1PlanResponse(BaseModel):
    ok: bool = True
    read_only: bool = True
    phase: str = ""
    model_calls_enabled: bool = False
    status: str = ""
    summary: str = ""
    allowed_inputs: list[str] = Field(default_factory=list)
    forbidden_inputs: list[str] = Field(default_factory=list)
    current_summary_count: int = 0
    handoff_fields: list[str] = Field(default_factory=list)
    orchestration_steps: list[str] = Field(default_factory=list)
    recommended_next_step: str = ""


class ArchitectAgentV1PlanResponse(BaseModel):
    ok: bool = True
    read_only: bool = True
    phase: str = ""
    model_calls_enabled: bool = False
    status: str = ""
    summary: str = ""
    input_sources: list[str] = Field(default_factory=list)
    output_contract: list[str] = Field(default_factory=list)
    decision_rules: list[str] = Field(default_factory=list)
    current_architecture_label: str = ""
    available_proposal_count: int = 0
    recommended_next_step: str = ""


class ProposalOnlyPatchSystemPlanResponse(BaseModel):
    ok: bool = True
    read_only: bool = True
    phase: str = ""
    write_enabled: bool = False
    apply_enabled: bool = False
    status: str = ""
    summary: str = ""
    existing_surfaces: list[str] = Field(default_factory=list)
    missing_surfaces: list[str] = Field(default_factory=list)
    proposed_user_flow: list[str] = Field(default_factory=list)
    hard_blocks: list[str] = Field(default_factory=list)
    repo_state: Dict[str, Any] = Field(default_factory=dict)
    recommended_next_step: str = ""


class ProposalPreviewResponse(BaseModel):
    ok: bool = True
    read_only: bool = True
    phase: str = ""
    status: str = ""
    proposal_id: str = ""
    title: str = ""
    intent: str = ""
    why_now: str = ""
    affected_files: list[str] = Field(default_factory=list)
    risk_level: str = "unknown"
    proposed_change_summary: str = ""
    verification_plan: list[str] = Field(default_factory=list)
    approval_required: bool = True
    write_enabled: bool = False
    apply_enabled: bool = False
    patch_proposal_enabled: bool = False
    readiness_label: str = ""
    readiness_reasons: list[str] = Field(default_factory=list)
    blocked_by: list[str] = Field(default_factory=list)
    safety_boundaries: list[str] = Field(default_factory=list)
    evidence: Dict[str, Any] = Field(default_factory=dict)
    next_step: str = ""


class NextFivePhasePlanResponse(BaseModel):
    ok: bool = True
    read_only: bool = True
    title: str = ""
    summary: str = ""
    phases: list[Dict[str, Any]] = Field(default_factory=list)
    final_guardrail: str = ""


class VoiceStatusResponse(BaseModel):
    ok: bool = True
    read_only: bool = True
    physical_axis_status: str = "unknown"
    voice_backend_status: str = "unknown"
    esp32_files_count: int = 0
    available_surfaces: list[str] = Field(default_factory=list)
    missing_pieces: list[str] = Field(default_factory=list)
    recommended_next_step: str = ""


class PublicInsightPreviewCardResponse(BaseModel):
    id: str
    title: str = ""
    status: str = "draft"
    summary: str = ""
    source_type: str = "internal"
    publish_ready: bool = False
    blocker: str = ""


class PublicInsightPreviewResponse(BaseModel):
    ok: bool = True
    read_only: bool = True
    publish_enabled: bool = False
    public_axis_status: str = "not_ready"
    summary: str = ""
    cards: list[PublicInsightPreviewCardResponse] = Field(default_factory=list)
    recommended_next_step: str = ""


class OperatorStatusResponse(BaseModel):
    ok: bool = True
    read_only: bool = True
    branch: str = ""
    changed_entries: int = 0
    backend_files: int = 0
    frontend_files: int = 0
    docs_count: int = 0
    test_count: int = 0
    ayex_metadata_count: int = 0
    memory_review_queue_count: int = 0
    memory_review_pending_count: int = 0
    action_approval_count: int = 0
    action_audit_count: int = 0
    patch_proposal_count: int = 0
    patch_apply_event_count: int = 0
    patch_recovery_event_count: int = 0
    system_health_verdict: str = "unknown"
    health_label: str = "Bilinmiyor"
    health_reason: str = ""
    recommended_next_step: str = ""
    risk_level: str = "unknown"
    pending_summary: str = ""
    git: Dict[str, Any] = Field(default_factory=dict)
    docs: Dict[str, Any] = Field(default_factory=dict)
    operator: Dict[str, Any] = Field(default_factory=dict)
    runtime: Dict[str, Any] = Field(default_factory=dict)


class OperatorTodayResponse(BaseModel):
    ok: bool = True
    read_only: bool = True
    date_label: str = ""
    title: str = ""
    summary: str = ""
    focus_items: list[str] = Field(default_factory=list)
    blockers: list[str] = Field(default_factory=list)
    recommended_sequence: list[str] = Field(default_factory=list)


class OperatorFocusPinRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    focus: str = Field(min_length=1, max_length=240)
    why_it_matters: str = Field(min_length=1, max_length=500)
    personal_item_id: str = Field(default="", max_length=160)
    personal_item_type: Literal["goal", "task", "routine"] | None = None


class OperatorFocusResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ok: bool = True
    read_only: Literal[False] = False
    pinned: bool
    local_date: str
    timezone: Literal["Europe/Istanbul"] = "Europe/Istanbul"
    source: Literal["user_pinned", "none"]
    focus: str = ""
    why_it_matters: str = ""
    personal_item_id: str = ""
    personal_item_type: Literal["goal", "task", "routine"] | None = None
    version: int = Field(default=0, ge=0)
    created_at: str = ""
    updated_at: str = ""


class SystemSnapshotHealthResponse(BaseModel):
    label: str = "Bilinmiyor"
    reason: str = ""
    risk_level: str = "unknown"
    verdict: str = "unknown"


class SystemSnapshotFocusResponse(BaseModel):
    source: Literal[
        "user_pinned",
        "critical_task",
        "goal_task",
        "project_task",
        "project_next_action",
        "memory_review",
        "action_review",
        "repo_release_blocker",
        "none",
    ] = "none"
    why_it_matters: str = ""
    personal_item_id: str = ""
    personal_item_type: Literal["goal", "task", "routine"] | None = None
    personal_next_step: str = ""
    active_project_id: str = ""
    active_project_name: str = ""
    project_status: str = "unknown"
    purpose: str = ""
    current_phase: str = ""
    current_focus: str = ""
    project_freshness: Literal["fresh", "aging", "stale", "unknown"] = "unknown"
    next_action: str = ""
    today_focus: str = ""
    top_risk: str = ""
    next_step: str = ""
    project_summary: str = ""


class SystemSnapshotPendingResponse(BaseModel):
    due_tasks: int = 0
    due_routines: int = 0
    personal_proposals: int = 0
    memory: int = 0
    approvals: int = 0
    patch_proposals: int = 0
    audit_events: int = 0
    patch_apply_events: int = 0
    patch_recovery_events: int = 0
    low_risk_action_proposals: int = 0


class SystemSnapshotRepoResponse(BaseModel):
    branch: str = ""
    changed_entries: int = 0
    working_tree_state: str = "unknown"


class SystemSnapshotFreshnessResponse(BaseModel):
    generated_at: str = ""
    project_updated_at: str = ""
    project_age_days: int | None = None
    stale_sources: list[str] = Field(default_factory=list)
    degraded_sources: list[str] = Field(default_factory=list)


class SystemSnapshotPerformanceResponse(BaseModel):
    sample_count: int = 0
    average_latency_ms: int = 0
    p50_latency_ms: int = 0
    p95_latency_ms: int = 0
    slow_response_count: int = 0
    local_response_count: int = 0
    model_response_count: int = 0
    latest_response_at: str = ""
    status: str = "unavailable"


class SystemSnapshotSourceResponse(BaseModel):
    name: str
    available: bool = False
    read_only: bool = True
    state: Literal["fresh", "stale", "degraded", "unavailable"] = "unavailable"
    observed_at: str = ""


class SystemSnapshotResponse(BaseModel):
    ok: bool = True
    read_only: bool = True
    version: str = "v0.5"
    health: SystemSnapshotHealthResponse = Field(default_factory=SystemSnapshotHealthResponse)
    focus: SystemSnapshotFocusResponse = Field(default_factory=SystemSnapshotFocusResponse)
    pending: SystemSnapshotPendingResponse = Field(default_factory=SystemSnapshotPendingResponse)
    repo: SystemSnapshotRepoResponse = Field(default_factory=SystemSnapshotRepoResponse)
    performance: SystemSnapshotPerformanceResponse = Field(default_factory=SystemSnapshotPerformanceResponse)
    sources: list[SystemSnapshotSourceResponse] = Field(default_factory=list)
    freshness: SystemSnapshotFreshnessResponse = Field(default_factory=SystemSnapshotFreshnessResponse)


class MemoryReviewItemResponse(BaseModel):
    id: str
    status: str = "unknown"
    created_at: str = ""
    source_type: str = "unknown"
    suggested_memory_type: str = "unknown"
    confidence: float = 0.0
    redacted_summary: str = ""
    reason: str = ""


class MemoryReviewResponse(BaseModel):
    ok: bool = True
    read_only: bool = True
    total_pending: int = 0
    total_approved_pending_apply: int = 0
    items: list[MemoryReviewItemResponse] = Field(default_factory=list)
    approved_items: list[MemoryReviewItemResponse] = Field(default_factory=list)


class MemoryReviewDecisionRequest(BaseModel):
    reviewer_note: str = ""


class MemoryReviewDecisionResponse(BaseModel):
    ok: bool = True
    read_only: bool = False
    id: str
    previous_status: str = ""
    new_status: str = ""
    audit_event_id: str = ""
    redacted_summary: str = ""
    reason: str = ""


class MemoryApplyRequest(BaseModel):
    confirm: bool = False


class MemoryUndoRequest(BaseModel):
    confirm: bool = False
    reason: str = Field(default="operator_undo", max_length=240)


class MemoryLifecycleResponse(BaseModel):
    ok: bool = True
    read_only: bool = False
    id: str
    review_item_id: str
    lifecycle_status: str
    memory_type: str
    redacted_summary: str = ""
    applied_version: int = 1
    audit_event_type: str
    operation_id: str = ""
    audit_event_id: str = ""
    queue_synchronized: bool = True
    reconciliation_required: bool = False
    reconciliation_status: Literal[
        "synchronized", "queue_sync_required", "state_sync_required"
    ] = "synchronized"
    reason: str = ""


class MemoryRecordItemResponse(BaseModel):
    id: str
    review_item_id: str
    memory_type: str
    project_id: str = ""
    confidence: float = 0.0
    lifecycle_status: str
    reconciliation_status: str = "unknown"
    applied_version: int = 1
    redacted_summary: str = ""
    created_at: str = ""
    updated_at: str = ""


class MemoryRecordListResponse(BaseModel):
    ok: bool = True
    read_only: bool = True
    total: int = 0
    items: list[MemoryRecordItemResponse] = Field(default_factory=list)


class ActionReviewApprovalItemResponse(BaseModel):
    id: str
    created_at: str = ""
    expires_at: str = ""
    status: str = "unknown"
    action_type: str = "unknown"
    risk_level: str = "unknown"
    redacted_summary: str = ""
    reason: str = ""


class ActionReviewPatchProposalItemResponse(BaseModel):
    id: str
    created_at: str = ""
    status: str = "unknown"
    files_count: int = 0
    risk_level: str = "unknown"
    redacted_summary: str = ""
    reason: str = ""


class ActionReviewLowRiskProposalItemResponse(BaseModel):
    id: str
    created_at: str = ""
    status: str = "unknown"
    operation: str = "unknown"
    target: str = ""
    risk_level: str = "low"
    redacted_summary: str = ""
    reason: str = ""


class ActionReviewAuditEventResponse(BaseModel):
    created_at: str = ""
    event_type: str = "unknown"
    action_type: str = "unknown"
    status: str = "unknown"
    risk_level: str = "unknown"
    redacted_summary: str = ""


class ActionsReviewResponse(BaseModel):
    ok: bool = True
    read_only: bool = True
    approvals_count: int = 0
    audit_events_count: int = 0
    patch_proposals_count: int = 0
    patch_apply_events_count: int = 0
    patch_recovery_events_count: int = 0
    low_risk_proposals_count: int = 0
    approvals: list[ActionReviewApprovalItemResponse] = Field(default_factory=list)
    patch_proposals: list[ActionReviewPatchProposalItemResponse] = Field(default_factory=list)
    low_risk_proposals: list[ActionReviewLowRiskProposalItemResponse] = Field(default_factory=list)
    recent_audit_events: list[ActionReviewAuditEventResponse] = Field(default_factory=list)


class ActionReviewDecisionRequest(BaseModel):
    reason: str = "operator_rejected"


class ActionReviewDecisionResponse(BaseModel):
    ok: bool = True
    read_only: bool = False
    id: str
    previous_status: str = ""
    new_status: str = ""
    redacted_summary: str = ""
    reason: str = ""


class InsightCardResponse(BaseModel):
    id: str
    type: str = "system"
    title: str = ""
    severity: str = "info"
    summary: str = ""
    why_it_matters: str = ""
    suggested_direction: str = ""


class InsightsOverviewResponse(BaseModel):
    ok: bool = True
    read_only: bool = True
    system_state: str = ""
    primary_focus: str = ""
    top_risk: str = ""
    next_best_step: str = ""
    pending_attention: str = ""
    decision_label: str = ""
    decision_reason: str = ""
    today_focus: str = ""
    avoid_now: str = ""
    insight_cards: list[InsightCardResponse] = Field(default_factory=list)
