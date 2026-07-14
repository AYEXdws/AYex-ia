from __future__ import annotations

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


@router.get("/self/improvement-plan", response_model=SelfImprovementPlanResponse)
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
        raise HTTPException(status_code=409, detail=str(exc)) from exc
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


@router.get("/self/branch-publication-plan", response_model=BranchPublicationPlanResponse)
def self_branch_publication_plan() -> BranchPublicationPlanResponse:
    return BranchPublicationPlanResponse(**build_branch_publication_plan(PROJECT_ROOT))


@router.get("/self/reader-agent-v1-plan", response_model=ReaderAgentV1PlanResponse)
def self_reader_agent_v1_plan() -> ReaderAgentV1PlanResponse:
    return ReaderAgentV1PlanResponse(**build_reader_agent_v1_plan(PROJECT_ROOT))


@router.get("/self/architect-agent-v1-plan", response_model=ArchitectAgentV1PlanResponse)
def self_architect_agent_v1_plan() -> ArchitectAgentV1PlanResponse:
    return ArchitectAgentV1PlanResponse(**build_architect_agent_v1_plan(PROJECT_ROOT))


@router.get("/self/proposal-only-patch-plan", response_model=ProposalOnlyPatchSystemPlanResponse)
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
    return RepoObservationResponse(
        observation_id=str(row["id"]),
        status=str(row["status"]),
        repo_fingerprint=str(row["repo_fingerprint"]),
        model_mode=str(row["model_mode"]),
        summary=str(row["summary"]),
        created_at=str(row["created_at"]),
        **result,
    )


def _user_id(request: Request) -> str:
    return str(getattr(getattr(request, "state", None), "user_id", "ayex"))
