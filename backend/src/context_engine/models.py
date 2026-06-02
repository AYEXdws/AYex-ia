from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from backend.src.context_engine.validation import (
    ensure_no_absolute_public_path,
    validate_confidence_range,
    validate_workspace_reference_safety,
)


class EvidenceSourceKind(StrEnum):
    CONVERSATION = "conversation"
    PROJECT_DOC = "project_doc"
    OPERATOR_STATE = "operator_state"
    USER_EXPLICIT = "user_explicit"
    SYSTEM_EVENT = "system_event"
    UNKNOWN = "unknown"


class ContextApprovalStatus(StrEnum):
    CANDIDATE = "candidate"
    APPROVED = "approved"
    REJECTED = "rejected"
    DEPRECATED = "deprecated"


class FreshnessState(StrEnum):
    FRESH = "fresh"
    STALE = "stale"
    EXPIRED = "expired"
    UNKNOWN = "unknown"


class DecayMode(StrEnum):
    NONE = "none"
    SLOW = "slow"
    MODERATE = "moderate"
    FAST = "fast"
    SESSION_ONLY = "session_only"


class SensitivityLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class StableIdentityCategory(StrEnum):
    NAMING = "naming"
    COMMUNICATION_STYLE = "communication_style"
    LEARNING_STYLE = "learning_style"
    DURABLE_INTEREST = "durable_interest"
    PRODUCT_PRINCIPLE = "product_principle"


class AdaptivePreferenceCategory(StrEnum):
    RESPONSE_FORMAT = "response_format"
    ACTIVE_INTEREST = "active_interest"
    WORKING_PREFERENCE = "working_preference"
    INTERACTION_PREFERENCE = "interaction_preference"


class BehavioralPatternCategory(StrEnum):
    MOTIVATION_PATTERN = "motivation_pattern"
    FATIGUE_PATTERN = "fatigue_pattern"
    DECISION_PATTERN = "decision_pattern"
    PROJECT_PATTERN = "project_pattern"


class TemporalContextKind(StrEnum):
    LIFE_PHASE = "life_phase"
    PROJECT_SEASON = "project_season"
    PRESSURE = "pressure"
    ACTIVE_FOCUS = "active_focus"


class ProjectMilestoneStatus(StrEnum):
    PLANNED = "planned"
    ACTIVE = "active"
    COMPLETED = "completed"
    BLOCKED = "blocked"


class PriorityLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class RiskSeverity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class RiskStatus(StrEnum):
    OPEN = "open"
    MITIGATED = "mitigated"
    ACCEPTED = "accepted"
    CLOSED = "closed"


class ProjectDecisionStatus(StrEnum):
    ACTIVE = "active"
    SUPERSEDED = "superseded"
    REJECTED = "rejected"


class WorkspaceSourceType(StrEnum):
    LOCAL_REPO = "local_repo"
    REMOTE_REPO = "remote_repo"
    DOCS_ONLY = "docs_only"


class WorkspaceAccessMode(StrEnum):
    READ_ONLY = "read_only"
    PROPOSE_ONLY = "propose_only"
    APPROVAL_BOUND_WRITE = "approval_bound_write"


class WorkspaceHealth(StrEnum):
    OK = "ok"
    DEGRADED = "degraded"
    UNAVAILABLE = "unavailable"
    UNKNOWN = "unknown"


class EvidenceRef(BaseModel):
    source_kind: EvidenceSourceKind = EvidenceSourceKind.UNKNOWN
    source_id: str
    excerpt_ref: str | None = None
    captured_at: str | None = None


class DecayPolicy(BaseModel):
    mode: DecayMode = DecayMode.NONE
    half_life_days: int | None = None
    revalidation_required: bool = False

    @field_validator("half_life_days")
    @classmethod
    def _validate_half_life_days(cls, value: int | None) -> int | None:
        if value is not None and value <= 0:
            raise ValueError("half_life_days_must_be_positive")
        return value


class BasePersistentContextItem(BaseModel):
    context_id: str
    statement: str
    confidence: float = Field(ge=0.0, le=1.0)
    sensitivity: SensitivityLevel = SensitivityLevel.LOW
    evidence_refs: list[EvidenceRef] = Field(default_factory=list)
    created_at: str
    last_confirmed_at: str | None = None
    approval_status: ContextApprovalStatus = ContextApprovalStatus.CANDIDATE
    freshness_state: FreshnessState = FreshnessState.UNKNOWN
    decay_policy: DecayPolicy = Field(default_factory=DecayPolicy)

    @field_validator("confidence")
    @classmethod
    def _validate_confidence(cls, value: float) -> float:
        return validate_confidence_range(value)


class StableIdentityItem(BasePersistentContextItem):
    memory_type: Literal["stable_identity"] = "stable_identity"
    category: StableIdentityCategory


class AdaptivePreferenceItem(BasePersistentContextItem):
    memory_type: Literal["adaptive_preference"] = "adaptive_preference"
    category: AdaptivePreferenceCategory


class BehavioralPatternItem(BasePersistentContextItem):
    memory_type: Literal["behavioral_pattern"] = "behavioral_pattern"
    category: BehavioralPatternCategory
    requires_review: bool = True

    @model_validator(mode="after")
    def _requires_review_for_behavioral_pattern(self) -> "BehavioralPatternItem":
        if self.requires_review is not True:
            raise ValueError("behavioral_patterns_require_review")
        return self


class TemporalContextItem(BasePersistentContextItem):
    memory_type: Literal["temporal_context"] = "temporal_context"
    temporal_kind: TemporalContextKind
    valid_from: str | None = None
    valid_until: str | None = None


class SessionWorkingContext(BaseModel):
    session_id: str
    active_topic: str = ""
    current_task: str = ""
    last_decision: str = ""
    unresolved_step: str = ""
    summarized_at: str
    relevance_note: str | None = None


class ProjectMilestone(BaseModel):
    milestone_id: str
    title: str
    status: ProjectMilestoneStatus = ProjectMilestoneStatus.PLANNED
    completed_at: str | None = None


class ProjectOpenLoop(BaseModel):
    loop_id: str
    title: str
    description: str | None = None
    priority: PriorityLevel = PriorityLevel.MEDIUM


class ProjectRisk(BaseModel):
    risk_id: str
    title: str
    severity: RiskSeverity = RiskSeverity.MEDIUM
    status: RiskStatus = RiskStatus.OPEN


class ProjectDecision(BaseModel):
    decision_id: str
    title: str
    rationale: str
    decided_at: str | None = None
    status: ProjectDecisionStatus = ProjectDecisionStatus.ACTIVE


class ProjectKnowledgeRecord(BaseModel):
    project_id: str
    display_name: str
    purpose: str
    product_thesis: str | None = None
    current_phase: str
    next_focus: str | None = None
    milestones: list[ProjectMilestone] = Field(default_factory=list)
    open_loops: list[ProjectOpenLoop] = Field(default_factory=list)
    risks: list[ProjectRisk] = Field(default_factory=list)
    decisions: list[ProjectDecision] = Field(default_factory=list)
    evidence_refs: list[EvidenceRef] = Field(default_factory=list)


class WorkspaceRecord(BaseModel):
    workspace_id: str
    project_id: str
    display_name: str
    source_type: WorkspaceSourceType
    reference: str
    access_mode: WorkspaceAccessMode = WorkspaceAccessMode.READ_ONLY
    health: WorkspaceHealth = WorkspaceHealth.UNKNOWN
    last_seen_at: str | None = None

    @field_validator("reference")
    @classmethod
    def _validate_reference(cls, value: str) -> str:
        return validate_workspace_reference_safety(value)

    @field_validator("display_name")
    @classmethod
    def _validate_display_name(cls, value: str) -> str:
        return ensure_no_absolute_public_path(value)


class ContextBundle(BaseModel):
    identity_items: list[StableIdentityItem] = Field(default_factory=list)
    preference_items: list[AdaptivePreferenceItem] = Field(default_factory=list)
    behavioral_patterns: list[BehavioralPatternItem] = Field(default_factory=list)
    temporal_context: list[TemporalContextItem] = Field(default_factory=list)
    session_context: SessionWorkingContext | None = None
    projects: list[ProjectKnowledgeRecord] = Field(default_factory=list)
    workspaces: list[WorkspaceRecord] = Field(default_factory=list)
