from __future__ import annotations

import hashlib

from backend.src.actions.boundary import (
    BLOCKED,
    CONFIRMATION_REQUIRED,
    DIRECT,
    build_approval_contract,
    classify_action_boundary,
)


def test_boundary_read_and_list_are_direct():
    read = classify_action_boundary(text="read file README.md")
    listed = classify_action_boundary(text="list files in docs")

    assert read.decision == DIRECT
    assert read.scope == "filesystem.read"
    assert listed.decision == DIRECT
    assert listed.scope == "filesystem.list"


def test_boundary_write_requires_confirmation():
    out = classify_action_boundary(text="write file docs/new.md")

    assert out.decision == CONFIRMATION_REQUIRED
    assert out.scope == "filesystem.write"
    assert out.requires_confirmation is True


def test_boundary_project_state_suggestion_is_direct():
    out = classify_action_boundary(text=".venv/bin/python scripts/suggest_ayex_project_state_update.py --summary test")

    assert out.decision == DIRECT
    assert out.scope == "project_state.suggest"


def test_boundary_project_state_update_dry_run_is_direct():
    out = classify_action_boundary(text=".venv/bin/python scripts/update_ayex_project_state.py --current-focus test")

    assert out.decision == DIRECT
    assert out.scope == "project_state.update"


def test_boundary_project_state_update_apply_requires_confirmation():
    out = classify_action_boundary(text=".venv/bin/python scripts/update_ayex_project_state.py --apply --current-focus test")

    assert out.decision == CONFIRMATION_REQUIRED
    assert out.scope == "project_state.update"


def test_boundary_patch_approval_create_is_direct():
    out = classify_action_boundary(text="approve patch patch_afffda65a7454b959663f3f86f497c82 for apply")

    assert out.decision == DIRECT
    assert out.scope == "patch.approval_create"
    assert out.risk == "direct"
    assert out.reason == "explicit_patch_apply_approval_creation"


def test_boundary_direct_patch_apply_is_not_approval_create():
    out = classify_action_boundary(text="apply patch patch_afffda65a7454b959663f3f86f497c82")

    assert out.scope != "patch.approval_create"
    assert out.decision == CONFIRMATION_REQUIRED


def test_boundary_approval_contract_includes_exact_text_hash():
    text = ".venv/bin/python scripts/update_ayex_project_state.py --apply --current-focus test"
    boundary = classify_action_boundary(text=text)

    contract = build_approval_contract(text, boundary)

    assert contract["approval_contract_version"] == "v0"
    assert contract["approval_required"] is True
    assert contract["approval_method"] == "repeat_exact_request_with_approved_true"
    assert contract["approval_text"] == text
    assert contract["approval_text_sha256"] == hashlib.sha256(text.encode("utf-8")).hexdigest()
    assert contract["approval_scope"] == "project_state.update"
    assert contract["approval_risk"] == "approval"
    assert contract["approval_reason"] == "project_state_apply_requires_confirmation"
    assert contract["approval_warning"]


def test_boundary_destructive_shell_is_blocked():
    out = classify_action_boundary(text="rm -rf .ayex")

    assert out.decision == BLOCKED
    assert out.scope == "shell.destructive"
    assert out.metrics()["approval_possible"] is False


def test_boundary_approved_true_does_not_bypass_blocked_action():
    out = classify_action_boundary(text="rm -rf .ayex", approved=True)

    assert out.decision == BLOCKED
    assert out.scope == "shell.destructive"


def test_boundary_social_post_is_blocked():
    out = classify_action_boundary(text="post to social: AYEX update")

    assert out.decision == BLOCKED
    assert out.scope == "social.post"


def test_boundary_financial_trade_is_blocked():
    out = classify_action_boundary(text="buy crypto with my account")

    assert out.decision == BLOCKED
    assert out.scope == "financial.trade"


def test_boundary_secret_file_read_requires_confirmation():
    out = classify_action_boundary(text="cat .env")

    assert out.decision == CONFIRMATION_REQUIRED
    assert out.scope == "secrets.read"


def test_boundary_ambiguous_mutation_requires_confirmation():
    out = classify_action_boundary(text="fix it and apply the changes")

    assert out.decision == CONFIRMATION_REQUIRED
    assert out.scope == "unknown.mutation"
