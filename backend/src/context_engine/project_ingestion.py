from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from backend.src.context_engine.bootstrap import load_default_seed_context_bundle
from backend.src.context_engine.models import (
    ContextBundle,
    EvidenceRef,
    EvidenceSourceKind,
    PriorityLevel,
    ProjectDecision,
    ProjectDecisionStatus,
    ProjectKnowledgeRecord,
    ProjectMilestone,
    ProjectMilestoneStatus,
    ProjectOpenLoop,
    ProjectRisk,
    RiskSeverity,
    RiskStatus,
)


INGESTION_VERSION = "v0"
AYEX_PROJECT_ID = "ayex-ia"


class ProjectIngestionSourceSummary(BaseModel):
    source_kind: str
    source_ref: str
    used: bool = False
    notes: list[str] = Field(default_factory=list)


class ProjectIngestionResult(BaseModel):
    ok: bool
    project_id: str = AYEX_PROJECT_ID
    project_record: ProjectKnowledgeRecord | None = None
    source_summaries: list[ProjectIngestionSourceSummary] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    ingestion_version: str = INGESTION_VERSION


def ingest_ayex_project_knowledge(
    project_root: Path | None = None,
    *,
    canonical_state: Mapping[str, Any] | None = None,
) -> ProjectIngestionResult:
    root = (project_root or Path(__file__).resolve().parents[3]).resolve()
    sources = _collect_sources(root)
    used = [source for source in sources if source.used]
    warnings: list[str] = []
    if not used:
        warnings.append("no_project_ingestion_sources_available")
        return ProjectIngestionResult(ok=False, source_summaries=sources, warnings=warnings)

    source_text = _combined_lower_text(root, used)
    milestones = _derive_milestones(source_text)
    decisions = _derive_decisions(source_text)
    risks = _derive_risks(source_text)
    open_loops = _derive_open_loops(source_text)
    current_phase, next_focus = _canonical_project_position(canonical_state, warnings=warnings)

    project_record = ProjectKnowledgeRecord(
        project_id=AYEX_PROJECT_ID,
        display_name="AYEX-IA",
        purpose="Private personal cognitive and analysis system for Ahmet.",
        product_thesis="Persistent, Ayex-specific context and insight system beyond generic chat.",
        current_phase=current_phase,
        next_focus=next_focus,
        milestones=milestones,
        open_loops=open_loops,
        risks=risks,
        decisions=decisions,
        evidence_refs=[
            EvidenceRef(
                source_kind=EvidenceSourceKind.PROJECT_DOC,
                source_id=source.source_ref,
                excerpt_ref="project_ingestion_source_used",
            )
            for source in used[:8]
        ],
    )
    return ProjectIngestionResult(
        ok=True,
        project_record=project_record,
        source_summaries=sources,
        warnings=warnings,
    )


def merge_project_ingestion_into_bundle(bundle: ContextBundle, result: ProjectIngestionResult) -> ContextBundle:
    if not result.ok or result.project_record is None:
        return bundle.model_copy(deep=True)

    runtime = bundle.model_copy(deep=True)
    projects = [project for project in runtime.projects if project.project_id != result.project_id]
    projects.append(result.project_record)
    runtime.projects = sorted(projects, key=lambda project: project.project_id)
    return runtime


def build_runtime_context_bundle_with_project_ingestion(
    project_root: Path | None = None,
    *,
    canonical_state: Mapping[str, Any] | None = None,
) -> tuple[ContextBundle, ProjectIngestionResult]:
    bundle = load_default_seed_context_bundle(project_root)
    result = ingest_ayex_project_knowledge(project_root, canonical_state=canonical_state)
    return merge_project_ingestion_into_bundle(bundle, result), result


def summarize_project_ingestion(result: ProjectIngestionResult) -> dict[str, Any]:
    record = result.project_record
    return {
        "ok": result.ok,
        "project_id": result.project_id,
        "ingestion_version": result.ingestion_version,
        "source_count": len(result.source_summaries),
        "used_source_count": sum(1 for source in result.source_summaries if source.used),
        "warnings": list(result.warnings),
        "sources": [source.model_dump() for source in result.source_summaries],
        "project": {
            "project_id": record.project_id if record else "",
            "current_phase": record.current_phase if record else "",
            "next_focus": (record.next_focus or "") if record else "",
            "milestone_count": len(record.milestones) if record else 0,
            "open_loop_count": len(record.open_loops) if record else 0,
            "risk_count": len(record.risks) if record else 0,
            "decision_count": len(record.decisions) if record else 0,
            "milestone_ids": [item.milestone_id for item in record.milestones] if record else [],
            "open_loop_ids": [item.loop_id for item in record.open_loops] if record else [],
            "risk_ids": [item.risk_id for item in record.risks] if record else [],
            "decision_ids": [item.decision_id for item in record.decisions] if record else [],
        },
    }


def _collect_sources(root: Path) -> list[ProjectIngestionSourceSummary]:
    candidates = [
        ("project_state", Path("PROJECT_STATE.md")),
        ("project_doc", Path("README.md")),
        ("project_doc", Path("IMPLEMENTATION_PLAN.md")),
        ("project_doc", Path("docs/ayex-context-engine-v0-design.md")),
        ("checkpoint", Path("docs/ayex-context-engine-v0-phase-c2-live-chat-smoke-checkpoint.md")),
        ("checkpoint", Path("docs/operator-mode-v0-phase-0d-live-smoke-checkpoint.md")),
        ("checkpoint", Path("docs/repo-hygiene-v0-phase-0c-live-commit-plan-checkpoint.md")),
        ("checkpoint", Path("docs/patch-apply-v0-phase-3c3e-live-restore-aware-integrity-checkpoint.md")),
    ]
    summaries: list[ProjectIngestionSourceSummary] = []
    for kind, rel in candidates:
        path = root / rel
        used = path.is_file()
        notes = ["present"] if used else ["missing"]
        summaries.append(ProjectIngestionSourceSummary(source_kind=kind, source_ref=str(rel), used=used, notes=notes))
    return summaries


def _combined_lower_text(root: Path, sources: list[ProjectIngestionSourceSummary]) -> str:
    parts: list[str] = []
    for source in sources:
        rel = Path(source.source_ref)
        try:
            target = (root / rel).resolve()
            target.relative_to(root)
            parts.append(target.read_text(encoding="utf-8")[:24000].lower())
            parts.append(source.source_ref.lower())
        except Exception:
            source.used = False
            source.notes.append("read_failed")
    return "\n".join(parts)


def _canonical_project_position(
    canonical_state: Mapping[str, Any] | None,
    *,
    warnings: list[str],
) -> tuple[str, str | None]:
    if not canonical_state:
        warnings.append("canonical_project_state_unavailable")
        return "unknown", None

    project_id = _compact_metadata(canonical_state.get("project_id") or canonical_state.get("id"), limit=120)
    if project_id and project_id != AYEX_PROJECT_ID:
        warnings.append("canonical_project_state_project_mismatch")
        return "unknown", None

    current_phase = _compact_metadata(canonical_state.get("current_phase"), limit=240)
    next_focus = _compact_metadata(
        canonical_state.get("current_focus") or canonical_state.get("next_focus"),
        limit=600,
    )
    if not next_focus:
        next_actions = canonical_state.get("next_actions")
        if isinstance(next_actions, (list, tuple)):
            actions = [_compact_metadata(item, limit=240) for item in next_actions[:3]]
            next_focus = " | ".join(action for action in actions if action) or None

    if not current_phase:
        warnings.append("canonical_project_phase_unknown")
    if not next_focus:
        warnings.append("canonical_project_focus_unknown")
    return current_phase or "unknown", next_focus


def _compact_metadata(value: Any, *, limit: int) -> str:
    return " ".join(str(value or "").split())[:limit]


def _derive_milestones(text: str) -> list[ProjectMilestone]:
    milestones: list[ProjectMilestone] = []
    if _has_any(text, ("patch/apply/backup/restore/integrity v0", "patch apply v0 phase 3c3e", "restore-aware integrity")):
        milestones.append(
            ProjectMilestone(
                milestone_id="ayex-ms-patch-restore-integrity-closed-core-v0",
                title="Patch/apply/backup/restore/integrity core completed",
                status=ProjectMilestoneStatus.COMPLETED,
            )
        )
    if _has_any(text, ("operator mode v0 phase 0d", "operator status", "git/docs checkpoint summarizer")):
        milestones.append(
            ProjectMilestone(
                milestone_id="ayex-ms-operator-status-foundation-v0",
                title="Operator status and git/docs summarizer completed",
                status=ProjectMilestoneStatus.COMPLETED,
            )
        )
    if _has_any(text, ("repo hygiene", "commit grouping planner", "changed-file inventory")):
        milestones.append(
            ProjectMilestone(
                milestone_id="ayex-ms-repo-hygiene-foundation-v0",
                title="Repo hygiene inventory and commit planning completed",
                status=ProjectMilestoneStatus.COMPLETED,
            )
        )
    if _has_any(text, ("context engine architecture", "ayex context engine v0", "primary reason ayex-ia")):
        milestones.append(
            ProjectMilestone(
                milestone_id="ayex-ms-context-engine-architecture-v0",
                title="Context Engine architecture completed",
                status=ProjectMilestoneStatus.COMPLETED,
            )
        )
    if _has_any(text, ("phase c2", "context packet integration", "context_packet_used=true")):
        milestones.append(
            ProjectMilestone(
                milestone_id="ayex-ms-chat-context-packet-c2-v0",
                title="/chat read-only context packet integration smoke-verified",
                status=ProjectMilestoneStatus.COMPLETED,
            )
        )
    return milestones


def _derive_open_loops(text: str) -> list[ProjectOpenLoop]:
    loops = [
        ProjectOpenLoop(
            loop_id="ayex-loop-project-knowledge-ingestion-d1-v0",
            title="Read-only AYEX-IA project knowledge ingestion",
            description="Derive compact project knowledge from repository artifacts without mutating seed or runtime state.",
            priority=PriorityLevel.HIGH,
        ),
        ProjectOpenLoop(
            loop_id="ayex-loop-memory-candidate-pipeline-v0",
            title="Memory candidate review pipeline",
            description="Introduce reviewed memory candidates without silent permanent self-model mutation.",
            priority=PriorityLevel.HIGH,
        ),
    ]
    if _has_any(text, ("workspace registry", "vadetakip", "toolyflow")):
        loops.append(
            ProjectOpenLoop(
                loop_id="ayex-loop-multi-project-registry-v0",
                title="Multi-project workspace registry expansion",
                description="Add project graph entries only when source references are clear.",
                priority=PriorityLevel.MEDIUM,
            )
        )
    return loops


def _derive_risks(text: str) -> list[ProjectRisk]:
    risks = [
        ProjectRisk(
            risk_id="ayex-risk-memory-pollution-v0",
            title="Memory pollution if write policy is too loose",
            severity=RiskSeverity.HIGH,
            status=RiskStatus.OPEN,
        ),
        ProjectRisk(
            risk_id="ayex-risk-generic-chatbot-drift-v0",
            title="Product drift if AYEX-IA becomes a generic chatbot clone",
            severity=RiskSeverity.HIGH,
            status=RiskStatus.OPEN,
        ),
    ]
    if _has_any(text, ("large_working_tree_change_set", "changed files", "working tree dirty")):
        risks.append(
            ProjectRisk(
                risk_id="ayex-risk-large-working-tree-v0",
                title="Large working tree requires deliberate hygiene before broad implementation",
                severity=RiskSeverity.MEDIUM,
                status=RiskStatus.OPEN,
            )
        )
    return risks


def _derive_decisions(text: str) -> list[ProjectDecision]:
    decisions = []
    if _has_any(text, ("context engine is the primary reason", "more valuable to ahmet than using chatgpt")):
        decisions.append(
            ProjectDecision(
                decision_id="ayex-decision-context-engine-product-differentiator-v0",
                title="Context Engine is the main product differentiator from ChatGPT",
                rationale="Repository docs define AYEX-IA's value as persistent, selective, evidence-aware understanding of Ahmet and his projects.",
                status=ProjectDecisionStatus.ACTIVE,
            )
        )
    if _has_any(text, ("candidate", "approval", "silent permanent truth", "memory pollution")):
        decisions.append(
            ProjectDecision(
                decision_id="ayex-decision-no-silent-memory-mutation-v0",
                title="Durable identity and behavioral memory updates must not silently auto-write",
                rationale="The Context Engine write policy keeps sensitive long-term self-model changes in candidate/review flows.",
                status=ProjectDecisionStatus.ACTIVE,
            )
        )
    if _has_any(text, ("read-only", "fail-soft", "context_packet_used")):
        decisions.append(
            ProjectDecision(
                decision_id="ayex-decision-chat-context-read-only-fail-soft-v0",
                title="/chat context packet integration is read-only and fail-soft",
                rationale="Context should improve prompt grounding while preserving chat availability when seed or ingestion sources are unavailable.",
                status=ProjectDecisionStatus.ACTIVE,
            )
        )
    return decisions


def _has_any(text: str, needles: tuple[str, ...]) -> bool:
    return any(needle.lower() in text for needle in needles)
