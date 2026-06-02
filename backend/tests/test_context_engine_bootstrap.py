from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from backend.src.context_engine.bootstrap import (
    DEFAULT_SEED_CONTEXT_RELATIVE_PATH,
    default_seed_context_path,
    load_default_seed_context_bundle,
    summarize_default_seed_context,
    validate_default_seed_context_exists,
)
from backend.src.context_engine.models import ContextBundle
from backend.src.context_engine.store import ContextStoreError


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def test_seed_file_validates_into_context_bundle():
    bundle = load_default_seed_context_bundle(PROJECT_ROOT)

    assert isinstance(bundle, ContextBundle)
    assert bundle.identity_items
    assert bundle.projects[0].project_id == "ayex-ia"


def test_default_seed_path_resolves_safely():
    path = default_seed_context_path(PROJECT_ROOT)

    assert path == PROJECT_ROOT / DEFAULT_SEED_CONTEXT_RELATIVE_PATH
    assert path.exists()


def test_load_default_seed_context_bundle_loads_real_seed():
    bundle = load_default_seed_context_bundle(PROJECT_ROOT)

    assert len(bundle.identity_items) >= 4
    assert len(bundle.preference_items) >= 2
    assert len(bundle.behavioral_patterns) == 1
    assert bundle.session_context is None


def test_summarize_default_seed_context_is_safe():
    summary = summarize_default_seed_context(PROJECT_ROOT)
    rendered = json.dumps(summary, ensure_ascii=False)

    assert summary["seed_path"] == str(DEFAULT_SEED_CONTEXT_RELATIVE_PATH)
    assert summary["seed_version"] == "v0"
    assert summary["project_ids"] == ["ayex-ia"]
    assert summary["workspace_ids"] == ["workspace-ayex-ia"]
    assert "AYEX-IA Repository" not in rendered
    assert "Ahmet prefers" not in rendered
    assert "excerpt_ref" not in rendered
    assert str(PROJECT_ROOT) not in rendered


def test_behavioral_pattern_seed_is_candidate_and_review_required():
    bundle = load_default_seed_context_bundle(PROJECT_ROOT)
    pattern = bundle.behavioral_patterns[0]

    assert pattern.approval_status == "candidate"
    assert pattern.requires_review is True
    assert pattern.confidence < 0.7


def test_ayex_project_record_contains_expected_phase_and_open_loops():
    bundle = load_default_seed_context_bundle(PROJECT_ROOT)
    project = bundle.projects[0]

    assert project.project_id == "ayex-ia"
    assert project.current_phase == "context_engine_v0"
    assert project.next_focus == "seed context -> retrieval -> /chat integration"
    loop_ids = {loop.loop_id for loop in project.open_loops}
    assert "ayex-loop-context-seed-bootstrap-v0" in loop_ids
    assert "ayex-loop-chat-context-packet-v0" in loop_ids


def test_workspace_registry_entry_validates():
    bundle = load_default_seed_context_bundle(PROJECT_ROOT)
    workspace = bundle.workspaces[0]

    assert workspace.workspace_id == "workspace-ayex-ia"
    assert workspace.project_id == "ayex-ia"
    assert workspace.reference == "ayex-ia"
    assert workspace.access_mode == "approval_bound_write"


def test_missing_seed_path_fails_safely(tmp_path):
    assert validate_default_seed_context_exists(tmp_path) is False
    with pytest.raises(ContextStoreError, match="default_seed_context_missing"):
        load_default_seed_context_bundle(tmp_path)


def test_malformed_seed_content_fails_safely(tmp_path):
    seed_path = tmp_path / DEFAULT_SEED_CONTEXT_RELATIVE_PATH
    seed_path.parent.mkdir(parents=True)
    seed_path.write_text("{bad json", encoding="utf-8")

    with pytest.raises(ContextStoreError, match="context_bundle_json_malformed"):
        load_default_seed_context_bundle(tmp_path)


def test_seed_load_does_not_mutate_seed_file():
    path = default_seed_context_path(PROJECT_ROOT)
    before = hashlib.sha256(path.read_bytes()).hexdigest()

    load_default_seed_context_bundle(PROJECT_ROOT)

    after = hashlib.sha256(path.read_bytes()).hexdigest()
    assert after == before
