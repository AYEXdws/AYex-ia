from __future__ import annotations

import json
from pathlib import Path

from backend.src.context_engine.bootstrap import load_default_seed_context_bundle
from backend.src.context_engine.project_ingestion import (
    ProjectIngestionResult,
    ProjectIngestionSourceSummary,
    build_runtime_context_bundle_with_project_ingestion,
    ingest_ayex_project_knowledge,
    merge_project_ingestion_into_bundle,
    summarize_project_ingestion,
)


def _write_fixture_docs(root: Path) -> None:
    (root / "docs").mkdir(parents=True, exist_ok=True)
    (root / "PROJECT_STATE.md").write_text(
        "# AYEX-IA\nAYEX-IA is Ahmet's personal IA operating core.\n",
        encoding="utf-8",
    )
    (root / "docs/ayex-context-engine-v0-design.md").write_text(
        "The Context Engine is the primary reason AYEX-IA can become more valuable to Ahmet than using ChatGPT alone.\n"
        "It must avoid memory pollution and silent permanent truth.\n",
        encoding="utf-8",
    )
    (root / "docs/ayex-context-engine-v0-phase-c2-live-chat-smoke-checkpoint.md").write_text(
        "Phase C2 /chat context packet integration live-smoked.\n"
        "context_packet_used=true\n"
        "read-only and fail-soft.\n",
        encoding="utf-8",
    )
    (root / "docs/operator-mode-v0-phase-0d-live-smoke-checkpoint.md").write_text(
        "Operator Mode v0 Phase 0D git/docs checkpoint summarizer completed. Working tree dirty changed files.\n",
        encoding="utf-8",
    )
    (root / "docs/repo-hygiene-v0-phase-0c-live-commit-plan-checkpoint.md").write_text(
        "Repo Hygiene 0C commit grouping planner and changed-file inventory completed.\n",
        encoding="utf-8",
    )
    (root / "docs/patch-apply-v0-phase-3c3e-live-restore-aware-integrity-checkpoint.md").write_text(
        "Patch/apply/backup/restore/integrity v0 can now be considered a closed core. restore-aware integrity.\n",
        encoding="utf-8",
    )


def test_ingestion_result_models_validate():
    source = ProjectIngestionSourceSummary(source_kind="project_doc", source_ref="docs/a.md", used=True, notes=["present"])
    result = ProjectIngestionResult(ok=False, source_summaries=[source], warnings=["missing"])

    assert result.ingestion_version == "v0"
    assert result.project_id == "ayex-ia"
    assert result.source_summaries[0].source_ref == "docs/a.md"


def test_ingest_real_repo_sources_safely():
    result = ingest_ayex_project_knowledge()

    assert result.ok is True
    assert result.project_record is not None
    assert result.project_record.project_id == "ayex-ia"
    assert result.project_record.current_phase == "unknown"
    assert result.project_record.next_focus is None
    assert "canonical_project_state_unavailable" in result.warnings
    assert any(item.milestone_id == "ayex-ms-chat-context-packet-c2-v0" for item in result.project_record.milestones)


def test_missing_project_state_and_docs_fail_soft(tmp_path):
    result = ingest_ayex_project_knowledge(tmp_path)

    assert result.ok is False
    assert result.project_record is None
    assert "no_project_ingestion_sources_available" in result.warnings
    assert all(source.used is False for source in result.source_summaries)


def test_fixture_docs_do_not_promote_historical_context_engine_phase_to_current(tmp_path):
    _write_fixture_docs(tmp_path)

    result = ingest_ayex_project_knowledge(tmp_path)

    assert result.ok is True
    assert result.project_record is not None
    assert result.project_record.current_phase == "unknown"
    assert result.project_record.next_focus is None
    milestone_ids = {item.milestone_id for item in result.project_record.milestones}
    assert "ayex-ms-context-engine-architecture-v0" in milestone_ids
    assert "ayex-ms-chat-context-packet-c2-v0" in milestone_ids


def test_canonical_state_supplies_current_phase_and_focus(tmp_path):
    _write_fixture_docs(tmp_path)

    result = ingest_ayex_project_knowledge(
        tmp_path,
        canonical_state={
            "project_id": "ayex-ia",
            "current_phase": "v1_quality_acceptance",
            "current_focus": "Evaluate Daily Operator answer quality",
        },
    )

    assert result.ok is True
    assert result.project_record is not None
    assert result.project_record.current_phase == "v1_quality_acceptance"
    assert result.project_record.next_focus == "Evaluate Daily Operator answer quality"
    assert "canonical_project_state_unavailable" not in result.warnings


def test_extraction_is_conservative_when_sources_are_partial(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs/ayex-context-engine-v0-design.md").write_text("Context Engine architecture only.\n", encoding="utf-8")

    result = ingest_ayex_project_knowledge(tmp_path)

    assert result.ok is True
    assert result.project_record is not None
    milestone_ids = {item.milestone_id for item in result.project_record.milestones}
    assert "ayex-ms-context-engine-architecture-v0" in milestone_ids
    assert "ayex-ms-patch-restore-integrity-closed-core-v0" not in milestone_ids


def test_merge_helper_enriches_runtime_bundle_without_mutating_seed():
    seed = load_default_seed_context_bundle()
    before = seed.model_dump(mode="json")
    result = ingest_ayex_project_knowledge()

    merged = merge_project_ingestion_into_bundle(seed, result)

    assert seed.model_dump(mode="json") == before
    assert merged is not seed
    seed_project = next(project for project in seed.projects if project.project_id == "ayex-ia")
    merged_project = next(project for project in merged.projects if project.project_id == "ayex-ia")
    assert merged_project.milestones != seed_project.milestones
    assert any(item.milestone_id == "ayex-ms-chat-context-packet-c2-v0" for item in merged_project.milestones)


def test_build_runtime_context_bundle_with_project_ingestion_uses_runtime_merge():
    bundle, result = build_runtime_context_bundle_with_project_ingestion(
        canonical_state={
            "project_id": "ayex-ia",
            "current_phase": "v1_local_operator_candidate",
            "next_actions": ["Run quality acceptance scenarios"],
        }
    )

    assert result.ok is True
    project = next(project for project in bundle.projects if project.project_id == "ayex-ia")
    assert project.current_phase == "v1_local_operator_candidate"
    assert project.next_focus == "Run quality acceptance scenarios"
    assert any(loop.loop_id == "ayex-loop-project-knowledge-ingestion-d1-v0" for loop in project.open_loops)


def test_summary_excludes_absolute_paths_and_raw_large_file_bodies(tmp_path):
    _write_fixture_docs(tmp_path)
    result = ingest_ayex_project_knowledge(tmp_path)

    summary = summarize_project_ingestion(result)
    blob = json.dumps(summary, ensure_ascii=False)

    assert str(tmp_path) not in blob
    assert "AYEX-IA is Ahmet's personal IA operating core" not in blob
    assert "The Context Engine is the primary reason" not in blob
    assert "source_count" in summary
    assert summary["project"]["current_phase"] == "unknown"
    assert summary["project"]["next_focus"] == ""


def test_ingestion_does_not_mutate_fixture_files(tmp_path):
    _write_fixture_docs(tmp_path)
    before = {path.relative_to(tmp_path).as_posix(): path.read_text(encoding="utf-8") for path in tmp_path.rglob("*.md")}

    ingest_ayex_project_knowledge(tmp_path)

    after = {path.relative_to(tmp_path).as_posix(): path.read_text(encoding="utf-8") for path in tmp_path.rglob("*.md")}
    assert after == before
