from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter

from backend.src.schemas import (
    ReaderAgentContractResponse,
    SelfCodeMapResponse,
    SelfFileCatalogResponse,
    SelfImprovementPlanResponse,
    SelfRepoMapResponse,
    SelfSystemUnderstandingResponse,
)
from backend.src.self_observation.repo_scanner import (
    build_code_map,
    build_file_catalog,
    build_improvement_plan,
    build_reader_contract,
    build_repo_map,
    build_system_understanding,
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
