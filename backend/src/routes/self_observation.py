from __future__ import annotations

import re
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request

from backend.src.routes.deps import get_services

from backend.src.schemas import (
    ArchitectReviewResponse,
    ArchitectAgentV1PlanResponse,
    BranchPublicationPlanResponse,
    LearningCandidateListResponse,
    NextFivePhasePlanResponse,
    ProposalOnlyPatchSystemPlanResponse,
    ProposalPreviewResponse,
    RepoObservationRequest,
    RepoObservationResponse,
    ReaderAgentContractResponse,
    ReaderAgentV1PlanResponse,
    ReaderAgentSummaryResponse,
    SelfCodeMapResponse,
    SelfChangeProposalRequest,
    SelfChangeProposalResponse,
    SelfEditProposalListResponse,
    SelfFileCatalogResponse,
    SelfImprovementPlanResponse,
    SelfRepoMapResponse,
    SelfStabilizationCheckResponse,
    SelfSystemUnderstandingResponse,
    VerifiedApplyLoopResponse,
)
from backend.src.self_observation.service import RepoObservationError
from backend.src.services.container import BackendServices
from backend.src.self_observation.repo_scanner import (
    build_architect_agent_v1_plan,
    build_architect_review,
    build_branch_publication_plan,
    build_code_map,
    build_file_catalog,
    build_improvement_plan,
    build_learning_candidates,
    build_next_five_phase_plan,
    build_proposal_only_patch_system_plan,
    build_proposal_preview,
    build_reader_agent_v1_plan,
    build_reader_contract,
    build_reader_summaries,
    build_repo_map,
    build_self_edit_proposals,
    build_stabilization_check,
    build_system_understanding,
    build_verified_apply_loop,
)

router = APIRouter()
PROJECT_ROOT = Path(__file__).resolve().parents[3]
_SENSITIVE_VALUE_RE = re.compile(
    r"(?i)(authorization\s*:\s*bearer|api[_-]?key\s*[:=]|token\s*[:=]|"
    r"password\s*[:=]|secret\s*[:=]|credential\s*[:=]|"
    r"-----begin [a-z ]*private key-----)"
)


@router.get("/self/repo-map", response_model=SelfRepoMapResponse)
def self_repo_map() -> SelfRepoMapResponse:
    return SelfRepoMapResponse(**build_repo_map(PROJECT_ROOT))


@router.get("/self/file-catalog", response_model=SelfFileCatalogResponse)
def self_file_catalog() -> SelfFileCatalogResponse:
    return SelfFileCatalogResponse(**build_file_catalog(PROJECT_ROOT))


@router.get("/self/code-map", response_model=SelfCodeMapResponse)
def self_code_map() -> SelfCodeMapResponse:
    return SelfCodeMapResponse(**build_code_map(PROJECT_ROOT))


@router.get("/self/reader-contract", response_model=ReaderAgentContractResponse)
def self_reader_contract() -> ReaderAgentContractResponse:
    return ReaderAgentContractResponse(**build_reader_contract(PROJECT_ROOT))


@router.get("/self/system-understanding", response_model=SelfSystemUnderstandingResponse)
def self_system_understanding() -> SelfSystemUnderstandingResponse:
    return SelfSystemUnderstandingResponse(**build_system_understanding(PROJECT_ROOT))


@router.get("/self/improvement-plan", response_model=SelfImprovementPlanResponse, deprecated=True)
def self_improvement_plan() -> SelfImprovementPlanResponse:
    return SelfImprovementPlanResponse(**build_improvement_plan(PROJECT_ROOT))


@router.get("/self/reader-summaries", response_model=ReaderAgentSummaryResponse)
def self_reader_summaries() -> ReaderAgentSummaryResponse:
    return ReaderAgentSummaryResponse(**build_reader_summaries(PROJECT_ROOT))


@router.get("/self/architect-review", response_model=ArchitectReviewResponse)
def self_architect_review() -> ArchitectReviewResponse:
    return ArchitectReviewResponse(**build_architect_review(PROJECT_ROOT))


@router.get("/self/self-edit-proposals", response_model=SelfEditProposalListResponse)
def self_edit_proposals() -> SelfEditProposalListResponse:
    return SelfEditProposalListResponse(**build_self_edit_proposals(PROJECT_ROOT))


@router.post("/self/observations", response_model=RepoObservationResponse)
def create_self_observation(
    payload: RepoObservationRequest,
    request: Request,
    services: BackendServices = Depends(get_services),
) -> RepoObservationResponse:
    row = services.repo_observation.observe(
        max_reader_summaries=payload.max_reader_summaries,
        use_model=payload.use_model,
        created_by=_user_id(request),
    )
    return _observation_response(row)


@router.get("/self/observations/latest", response_model=RepoObservationResponse)
def latest_self_observation(
    services: BackendServices = Depends(get_services),
) -> RepoObservationResponse:
    row = services.repo_observation.latest()
    if not row:
        raise HTTPException(status_code=404, detail="repo_observation_not_found")
    return _observation_response(row)


@router.post("/self/change-proposals", response_model=SelfChangeProposalResponse)
def create_self_change_proposal(
    payload: SelfChangeProposalRequest,
    request: Request,
    services: BackendServices = Depends(get_services),
) -> SelfChangeProposalResponse:
    try:
        row = services.repo_observation.propose_change(
            observation_id=payload.observation_id,
            focus=payload.focus,
            created_by=_user_id(request),
        )
    except RepoObservationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.code) from exc
    proposal = dict(row.get("proposal") or {})
    return SelfChangeProposalResponse(
        id=str(row["id"]),
        observation_id=str(row["observation_id"]),
        status=str(row["status"]),
        title=str(row["title"]),
        intent=str(row["intent"]),
        risk_level=str(row["risk_level"]),
        why_now=str(proposal.get("why_now") or ""),
        proposed_change_summary=str(proposal.get("proposed_change_summary") or ""),
        affected_files=list(proposal.get("affected_files") or []),
        verification_plan=list(proposal.get("verification_plan") or []),
        requires_user_approval=bool(proposal.get("requires_user_approval", True)),
        observation_freshness_status=str(proposal.get("observation_freshness_status") or "fresh"),
        repo_write_allowed=False,
        patch_content_included=False,
        created_at=str(row["created_at"]),
    )


@router.get("/self/verified-apply-loop", response_model=VerifiedApplyLoopResponse)
def self_verified_apply_loop() -> VerifiedApplyLoopResponse:
    return VerifiedApplyLoopResponse(**build_verified_apply_loop(PROJECT_ROOT))


@router.get("/self/learning-candidates", response_model=LearningCandidateListResponse)
def self_learning_candidates() -> LearningCandidateListResponse:
    return LearningCandidateListResponse(**build_learning_candidates(PROJECT_ROOT))


@router.get("/self/stabilization-check", response_model=SelfStabilizationCheckResponse)
def self_stabilization_check() -> SelfStabilizationCheckResponse:
    return SelfStabilizationCheckResponse(**build_stabilization_check(PROJECT_ROOT))


@router.get("/self/branch-publication-plan", response_model=BranchPublicationPlanResponse, deprecated=True)
def self_branch_publication_plan() -> BranchPublicationPlanResponse:
    return BranchPublicationPlanResponse(**build_branch_publication_plan(PROJECT_ROOT))


@router.get("/self/reader-agent-v1-plan", response_model=ReaderAgentV1PlanResponse, deprecated=True)
def self_reader_agent_v1_plan() -> ReaderAgentV1PlanResponse:
    return ReaderAgentV1PlanResponse(**build_reader_agent_v1_plan(PROJECT_ROOT))


@router.get("/self/architect-agent-v1-plan", response_model=ArchitectAgentV1PlanResponse, deprecated=True)
def self_architect_agent_v1_plan() -> ArchitectAgentV1PlanResponse:
    return ArchitectAgentV1PlanResponse(**build_architect_agent_v1_plan(PROJECT_ROOT))


@router.get("/self/proposal-only-patch-plan", response_model=ProposalOnlyPatchSystemPlanResponse, deprecated=True)
def self_proposal_only_patch_plan() -> ProposalOnlyPatchSystemPlanResponse:
    return ProposalOnlyPatchSystemPlanResponse(**build_proposal_only_patch_system_plan(PROJECT_ROOT))


@router.get("/self/proposal-preview", response_model=ProposalPreviewResponse)
def self_proposal_preview() -> ProposalPreviewResponse:
    return ProposalPreviewResponse(**build_proposal_preview(PROJECT_ROOT))


@router.get("/self/next-five-phases", response_model=NextFivePhasePlanResponse)
def self_next_five_phases() -> NextFivePhasePlanResponse:
    return NextFivePhasePlanResponse(**build_next_five_phase_plan(PROJECT_ROOT))


def _observation_response(row: dict) -> RepoObservationResponse:
    result = dict(row.get("result") or {})
    fingerprint = str(row.get("repo_fingerprint") or "")
    if not re.fullmatch(r"[a-f0-9]{64}", fingerprint):
        fingerprint = "0" * 64
    return RepoObservationResponse(
        observation_id=str(row["id"]),
        status=_safe_public_text(row.get("status"), 24, "partial"),
        repo_fingerprint=fingerprint,
        model_mode=_safe_public_text(row.get("model_mode"), 40, "deterministic_reader_v1"),
        summary=_safe_public_text(row.get("summary"), 500, "Repository observation metadata is unavailable."),
        created_at=str(row["created_at"]),
        freshness_status=_safe_reason(result.get("freshness_status"), "unknown"),
        freshness_reason=_safe_reason(result.get("freshness_reason"), "freshness_not_checked"),
        freshness_checked_at=str(result.get("freshness_checked_at") or ""),
        fingerprint_matches=(
            bool(result.get("fingerprint_matches"))
            if result.get("fingerprint_matches") is not None
            else None
        ),
        partial=bool(result.get("partial")),
        partial_reasons=[_safe_reason(item, "") for item in list(result.get("partial_reasons") or [])[:12] if _safe_reason(item, "")],
        scan_budget=_safe_scan_budget(result.get("scan_budget")),
        total_files_indexed=_safe_int(result.get("total_files_indexed")),
        central_files_count=_safe_int(result.get("central_files_count")),
        reader_summary_count=_safe_int(result.get("reader_summary_count")),
        risk_count=_safe_int(result.get("risk_count")),
        area_counts=_safe_counts(result.get("area_counts")),
        risk_flags=_safe_text_list(result.get("risk_flags"), limit=10, max_chars=240),
        architecture_label=_safe_public_text(result.get("architecture_label"), 80, "unknown"),
        strongest_layer=_safe_public_text(result.get("strongest_layer"), 240),
        weakest_layer=_safe_public_text(result.get("weakest_layer"), 240),
        next_architecture_move=_safe_public_text(result.get("next_architecture_move"), 320),
        risk_level=_safe_public_text(result.get("risk_level"), 24, "unknown"),
        architect_reasoning_mode=_safe_public_text(
            result.get("architect_reasoning_mode"), 40, "deterministic_fallback"
        ),
        architect_why=_safe_public_text(result.get("architect_why"), 320),
        reader_items=_safe_reader_items(result.get("reader_items")),
    )


def _safe_scan_budget(value: object) -> dict[str, int | bool]:
    source = dict(value) if isinstance(value, dict) else {}
    return {
        "files_seen": _safe_int(source.get("files_seen")),
        "files_indexed": _safe_int(source.get("files_indexed")),
        "bytes_read": _safe_int(source.get("bytes_read")),
        "max_files": _safe_int(source.get("max_files")),
        "max_bytes": _safe_int(source.get("max_bytes")),
        "elapsed_ms": _safe_int(source.get("elapsed_ms")),
        "max_duration_ms": _safe_int(source.get("max_duration_ms")),
        "exhausted": bool(source.get("exhausted")),
        "truncated": bool(source.get("truncated")),
    }


def _safe_counts(value: object) -> dict[str, int]:
    source = dict(value) if isinstance(value, dict) else {}
    return {
        re.sub(r"[^a-zA-Z0-9_.-]", "_", str(key or ""))[:40]: _safe_int(count)
        for key, count in list(source.items())[:40]
        if str(key or "").strip()
    }


def _safe_int(value: object) -> int:
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def _safe_reader_items(value: object) -> list[dict[str, object]]:
    items = list(value or []) if isinstance(value, list) else []
    output: list[dict[str, object]] = []
    for item in items[:12]:
        if not isinstance(item, dict):
            continue
        path = _safe_relative_path(item.get("path"))
        if not path:
            continue
        output.append(
            {
                "path": path,
                "purpose": _safe_public_text(item.get("purpose"), 320),
                "risks": _safe_text_list(item.get("risks"), limit=6, max_chars=160),
                "change_sensitivity": _safe_public_text(item.get("change_sensitivity"), 24, "unknown"),
                "confidence": _safe_public_text(item.get("confidence"), 24, "unknown"),
                "reasoning_mode": _safe_public_text(
                    item.get("reasoning_mode"), 40, "deterministic_fallback"
                ),
            }
        )
    return output


def _safe_relative_path(value: object) -> str:
    raw = str(value or "").strip().replace("\\", "/")
    if not raw or raw.startswith("/"):
        return ""
    path = Path(raw)
    if ".." in path.parts or any(part in {".ayex", ".git", ".venv", "node_modules"} for part in path.parts):
        return ""
    if path.name == ".env" or path.name.startswith(".env."):
        return ""
    return path.as_posix()[:240]


def _safe_text_list(value: object, *, limit: int, max_chars: int) -> list[str]:
    values = list(value or []) if isinstance(value, list) else []
    output = []
    for item in values[:limit]:
        clean = _safe_public_text(item, max_chars)
        if clean:
            output.append(clean)
    return output


def _safe_public_text(value: object, max_chars: int, default: str = "") -> str:
    text = " ".join(str(value or "").split())[:max_chars]
    if not text:
        return default
    if _SENSITIVE_VALUE_RE.search(text):
        return "sensitive-looking value detected"
    return text


def _safe_reason(value: object, default: str) -> str:
    clean = re.sub(r"[^a-z0-9_]+", "_", str(value or "").strip().lower()).strip("_")[:80]
    return clean or default


def _user_id(request: Request) -> str:
    return str(getattr(getattr(request, "state", None), "user_id", "ayex"))
