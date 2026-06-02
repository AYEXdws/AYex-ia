from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from backend.src.actions.approval_store import (
    PatchBindingError,
    PATCH_APPLY_PURPOSE,
    approval_signature,
    build_approval_record,
    build_patch_apply_approved_operation,
    build_patch_binding_from_proposal,
    build_revoke_approval_event,
    compare_patch_bindings,
    create_pending_approval,
    load_patch_proposal_for_binding,
    mark_approval_used,
    validate_patch_apply_approval,
    validate_approval,
)
from backend.src.actions.boundary import classify_action_boundary
from backend.src.actions.execution_contract import build_agent_execution_contract
from backend.src.actions.patch_proposal import build_patch_proposal, write_patch_proposal
from scripts.view_action_activity import build_view_data


TEXT = "apply patch patch_test after review"


def _boundary_contract(text: str = TEXT):
    boundary = classify_action_boundary(text=text)
    contract = build_agent_execution_contract(text=text, boundary=boundary)
    return boundary, contract


def _proposal(tmp_path, *, patch_id: str = "patch_test") -> dict:
    target = tmp_path / "docs" / "a.md"
    target.parent.mkdir(parents=True)
    target.write_text("hello old\n", encoding="utf-8")
    return build_patch_proposal(
        target="docs/a.md",
        find="old",
        replace="new",
        project_root=tmp_path,
        patch_id=patch_id,
        now=datetime(2026, 4, 29, tzinfo=timezone.utc),
    )


def _append(path, row):
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, sort_keys=True) + "\n")


def test_build_patch_binding_from_valid_safe_proposal(tmp_path):
    proposal = _proposal(tmp_path)

    binding = build_patch_binding_from_proposal(proposal)

    assert binding["patch_binding_version"] == "v0"
    assert binding["patch_id"] == "patch_test"
    assert binding["proposal_status"] == "proposed"
    assert binding["patch_sha256"] == proposal["patch"]["patch_sha256"]
    assert binding["apply_payload_sha256"] == proposal["apply_payload"]["apply_payload_sha256"]
    assert binding["targets"] == [
        {
            "path": "docs/a.md",
            "base_sha256": proposal["targets"][0]["base_sha256"],
            "after_sha256_expected": proposal["targets"][0]["after_sha256_expected"],
            "operation": "find_replace",
        }
    ]
    assert "base_hash_matches_before_apply" in binding["verification_plan_checks"]


def test_rejects_unsafe_proposal(tmp_path):
    proposal = _proposal(tmp_path)
    proposal["safety"]["secret_path"] = True

    with pytest.raises(PatchBindingError, match="patch_unsafe:secret_path"):
        build_patch_binding_from_proposal(proposal)


def test_rejects_proposal_missing_apply_payload(tmp_path):
    proposal = _proposal(tmp_path)
    proposal.pop("apply_payload")

    with pytest.raises(PatchBindingError, match="patch_apply_payload_missing"):
        build_patch_binding_from_proposal(proposal)


def test_rejects_missing_corrupt_and_invalid_proposal(tmp_path):
    with pytest.raises(PatchBindingError, match="patch_proposal_not_found"):
        load_patch_proposal_for_binding("patch_missing", tmp_path)

    (tmp_path / "patch_bad.json").write_text("{bad-json", encoding="utf-8")
    with pytest.raises(PatchBindingError, match="patch_proposal_corrupt"):
        load_patch_proposal_for_binding("patch_bad", tmp_path)

    invalid = _proposal(tmp_path, patch_id="patch_invalid")
    invalid["patch_proposal_version"] = "old"
    with pytest.raises(PatchBindingError, match="patch_proposal_version_unsupported"):
        build_patch_binding_from_proposal(invalid)


def test_load_patch_proposal_for_binding_reads_matching_file(tmp_path):
    proposal = _proposal(tmp_path)
    proposal_dir = tmp_path / "proposals"
    write_patch_proposal(proposal, proposal_dir)

    loaded = load_patch_proposal_for_binding("patch_test", proposal_dir)

    assert loaded["patch_id"] == "patch_test"


def test_approval_signature_changes_when_patch_sha256_changes(tmp_path):
    boundary, contract = _boundary_contract()
    binding = build_patch_binding_from_proposal(_proposal(tmp_path))
    now = datetime(2026, 4, 29, tzinfo=timezone.utc)

    record = build_approval_record(
        text=TEXT,
        user_id="ayex",
        session_id="s1",
        boundary=boundary,
        execution_contract=contract,
        now=now,
        patch_binding=binding,
        approval_id="appr_patch",
    )
    changed = {**record, "patch_binding": {**record["patch_binding"], "patch_sha256": "changed"}}

    assert approval_signature(record) != approval_signature(changed)


def test_patch_apply_approval_signature_covers_purpose_and_approved_operation(tmp_path):
    boundary, contract = _boundary_contract()
    binding = build_patch_binding_from_proposal(_proposal(tmp_path))
    operation = build_patch_apply_approved_operation(binding)
    record = build_approval_record(
        text=TEXT,
        user_id="ayex",
        session_id="s1",
        boundary=boundary,
        execution_contract=contract,
        patch_binding=binding,
        approval_purpose=PATCH_APPLY_PURPOSE,
        approved_operation=operation,
        approval_id="appr_patch",
    )

    changed_purpose = {**record, "approval_purpose": "other"}
    changed_operation = {**record, "approved_operation": {**record["approved_operation"], "patch_id": "patch_other"}}

    assert approval_signature(record) != approval_signature(changed_purpose)
    assert approval_signature(record) != approval_signature(changed_operation)


def test_validation_accepts_matching_patch_binding(tmp_path):
    boundary, contract = _boundary_contract()
    binding = build_patch_binding_from_proposal(_proposal(tmp_path))
    path = tmp_path / "approvals.jsonl"
    now = datetime(2026, 4, 29, tzinfo=timezone.utc)
    record = create_pending_approval(
        path,
        text=TEXT,
        user_id="ayex",
        session_id="s1",
        boundary=boundary,
        execution_contract=contract,
        now=now,
        patch_binding=binding,
    )

    out = validate_approval(
        path,
        approval_id=record["approval_id"],
        text=TEXT,
        user_id="ayex",
        session_id="s1",
        boundary=boundary,
        execution_contract=contract,
        expected_patch_binding=binding,
        now=now + timedelta(minutes=1),
    )

    assert out["ok"] is True


def test_operation_bound_patch_apply_validation_passes_without_exact_text_match(tmp_path):
    boundary, contract = _boundary_contract()
    binding = build_patch_binding_from_proposal(_proposal(tmp_path))
    operation = build_patch_apply_approved_operation(binding)
    path = tmp_path / "approvals.jsonl"
    now = datetime(2026, 4, 29, tzinfo=timezone.utc)
    record = create_pending_approval(
        path,
        text="patch patch_test icin apply approval olustur",
        user_id="ayex",
        session_id="s1",
        boundary=boundary,
        execution_contract=contract,
        now=now,
        patch_binding=binding,
        approval_purpose=PATCH_APPLY_PURPOSE,
        approved_operation=operation,
    )

    out = validate_patch_apply_approval(
        record["approval_id"],
        approval_path=path,
        user_id="ayex",
        session_id="s1",
        expected_patch_binding=binding,
        expected_approved_operation=operation,
        now=now + timedelta(minutes=1),
    )

    assert out["ok"] is True
    assert out["record"]["approval_id"] == record["approval_id"]


@pytest.mark.parametrize(
    ("mutator", "reason"),
    [
        (lambda r: {**r, "approval_purpose": "other"}, "approval_purpose_mismatch"),
        (lambda r: {**r, "approved_operation": {**r["approved_operation"], "operation": "other"}}, "approved_operation_operation_mismatch"),
        (lambda r: {**r, "approved_operation": {**r["approved_operation"], "patch_id": "patch_other"}}, "approved_operation_patch_id_mismatch"),
        (lambda r: {**r, "approved_operation": {**r["approved_operation"], "patch_sha256": "changed"}}, "approved_operation_patch_sha256_mismatch"),
        (lambda r: {**r, "approved_operation": {**r["approved_operation"], "apply_payload_sha256": "changed"}}, "approved_operation_apply_payload_sha256_mismatch"),
        (lambda r: {**r, "approved_operation": {**r["approved_operation"], "targets": [{**r["approved_operation"]["targets"][0], "base_sha256": "changed"}]}}, "approved_operation_base_sha256_mismatch"),
        (lambda r: {**r, "approved_operation": {**r["approved_operation"], "targets": [{**r["approved_operation"]["targets"][0], "after_sha256_expected": "changed"}]}}, "approved_operation_after_sha256_mismatch"),
        (lambda r: {**r, "user_id": "other"}, "approval_user_mismatch"),
        (lambda r: {**r, "session_id": "other"}, "approval_session_mismatch"),
    ],
)
def test_operation_bound_validation_rejects_mismatches(tmp_path, mutator, reason):
    boundary, contract = _boundary_contract()
    binding = build_patch_binding_from_proposal(_proposal(tmp_path))
    operation = build_patch_apply_approved_operation(binding)
    now = datetime(2026, 4, 29, tzinfo=timezone.utc)
    record = build_approval_record(
        text=TEXT,
        user_id="ayex",
        session_id="s1",
        boundary=boundary,
        execution_contract=contract,
        now=now,
        patch_binding=binding,
        approval_purpose=PATCH_APPLY_PURPOSE,
        approved_operation=operation,
    )

    out = validate_patch_apply_approval(
        mutator(record),
        user_id="ayex",
        session_id="s1",
        expected_patch_binding=binding,
        expected_approved_operation=operation,
        now=now + timedelta(minutes=1),
    )

    assert out["ok"] is False
    assert out["reason"] == reason


def test_operation_bound_validation_rejects_used_revoked_expired_and_bad_signature(tmp_path):
    boundary, contract = _boundary_contract()
    binding = build_patch_binding_from_proposal(_proposal(tmp_path))
    operation = build_patch_apply_approved_operation(binding)
    path = tmp_path / "approvals.jsonl"
    now = datetime(2026, 4, 29, tzinfo=timezone.utc)
    record = create_pending_approval(
        path,
        text=TEXT,
        user_id="ayex",
        session_id="s1",
        boundary=boundary,
        execution_contract=contract,
        now=now,
        patch_binding=binding,
        approval_purpose=PATCH_APPLY_PURPOSE,
        approved_operation=operation,
    )
    used = mark_approval_used(path, record, now=now + timedelta(minutes=1))
    revoked = build_revoke_approval_event({**record, "approval_id": "appr_revoked"}, now=now + timedelta(minutes=1))
    expired = {**record, "approval_id": "appr_expired", "expires_at": "2026-04-29T00:01:00Z"}
    expired["approval_signature"] = approval_signature(expired)
    bad_signature = {**record, "approval_id": "appr_bad", "approval_signature": "bad"}

    assert validate_patch_apply_approval(used, user_id="ayex", session_id="s1", expected_patch_binding=binding, expected_approved_operation=operation, now=now + timedelta(minutes=2))["reason"] == "approval_not_pending:used"
    assert validate_patch_apply_approval(revoked, user_id="ayex", session_id="s1", expected_patch_binding=binding, expected_approved_operation=operation, now=now + timedelta(minutes=2))["reason"] == "approval_not_pending:revoked"
    assert validate_patch_apply_approval(expired, user_id="ayex", session_id="s1", expected_patch_binding=binding, expected_approved_operation=operation, now=now + timedelta(minutes=2))["reason"] == "approval_expired"
    assert validate_patch_apply_approval(bad_signature, user_id="ayex", session_id="s1", expected_patch_binding=binding, expected_approved_operation=operation, now=now + timedelta(minutes=2))["reason"] == "approval_signature_mismatch"


@pytest.mark.parametrize(
    ("mutator", "reason"),
    [
        (lambda b: {**b, "patch_id": "patch_other"}, "patch_id_mismatch"),
        (lambda b: {**b, "patch_sha256": "changed"}, "patch_sha256_mismatch"),
        (lambda b: {**b, "apply_payload_sha256": "changed"}, "patch_apply_payload_sha256_mismatch"),
        (lambda b: {**b, "targets": [{**b["targets"][0], "path": "docs/b.md"}]}, "patch_target_mismatch"),
        (lambda b: {**b, "targets": [{**b["targets"][0], "base_sha256": "changed"}]}, "patch_base_sha256_mismatch"),
        (lambda b: {**b, "targets": [{**b["targets"][0], "after_sha256_expected": "changed"}]}, "patch_after_sha256_mismatch"),
        (lambda b: {**b, "safety": {**b["safety"], "target_size_ok": False}}, "patch_safety_mismatch"),
        (lambda b: {**b, "verification_plan_checks": ["other_check"]}, "patch_verification_plan_mismatch"),
    ],
)
def test_compare_patch_bindings_reports_specific_mismatch(tmp_path, mutator, reason):
    binding = build_patch_binding_from_proposal(_proposal(tmp_path))

    ok, out_reason = compare_patch_bindings(mutator(binding), binding)

    assert ok is False
    assert out_reason == reason


def test_validation_rejects_expected_binding_when_approval_has_none(tmp_path):
    boundary, contract = _boundary_contract()
    binding = build_patch_binding_from_proposal(_proposal(tmp_path))
    path = tmp_path / "approvals.jsonl"
    record = create_pending_approval(path, text=TEXT, user_id="ayex", session_id="s1", boundary=boundary, execution_contract=contract)

    out = validate_approval(
        path,
        approval_id=record["approval_id"],
        text=TEXT,
        user_id="ayex",
        session_id="s1",
        boundary=boundary,
        execution_contract=contract,
        expected_patch_binding=binding,
    )

    assert out["ok"] is False
    assert out["reason"] == "patch_binding_missing"


def test_validation_rejects_stored_binding_when_expected_missing(tmp_path):
    boundary, contract = _boundary_contract()
    binding = build_patch_binding_from_proposal(_proposal(tmp_path))
    path = tmp_path / "approvals.jsonl"
    record = create_pending_approval(
        path,
        text=TEXT,
        user_id="ayex",
        session_id="s1",
        boundary=boundary,
        execution_contract=contract,
        patch_binding=binding,
    )

    out = validate_approval(
        path,
        approval_id=record["approval_id"],
        text=TEXT,
        user_id="ayex",
        session_id="s1",
        boundary=boundary,
        execution_contract=contract,
    )

    assert out["ok"] is False
    assert out["reason"] == "patch_binding_expected_missing"


def test_non_patch_approvals_still_validate_unchanged(tmp_path):
    boundary, contract = _boundary_contract()
    path = tmp_path / "approvals.jsonl"
    now = datetime(2026, 4, 29, tzinfo=timezone.utc)
    record = create_pending_approval(
        path,
        text=TEXT,
        user_id="ayex",
        session_id="s1",
        boundary=boundary,
        execution_contract=contract,
        now=now,
    )

    out = validate_approval(
        path,
        approval_id=record["approval_id"],
        text=TEXT,
        user_id="ayex",
        session_id="s1",
        boundary=boundary,
        execution_contract=contract,
        now=now + timedelta(minutes=1),
    )

    assert out["ok"] is True


def test_revoke_preserves_patch_binding(tmp_path):
    binding = build_patch_binding_from_proposal(_proposal(tmp_path))
    boundary, contract = _boundary_contract()
    record = build_approval_record(
        text=TEXT,
        user_id="ayex",
        session_id="s1",
        boundary=boundary,
        execution_contract=contract,
        patch_binding=binding,
        approval_purpose=PATCH_APPLY_PURPOSE,
        approved_operation=build_patch_apply_approved_operation(binding),
    )

    event = build_revoke_approval_event(record)

    assert event["patch_binding"] == binding
    assert event["approval_purpose"] == PATCH_APPLY_PURPOSE
    assert event["approved_operation"]["operation"] == PATCH_APPLY_PURPOSE
    assert event["approval_signature"] == approval_signature(event)


def test_viewer_summary_includes_patch_binding(tmp_path):
    binding = build_patch_binding_from_proposal(_proposal(tmp_path))
    boundary, contract = _boundary_contract()
    approval_path = tmp_path / "approvals.jsonl"
    record = build_approval_record(
        text=TEXT,
        user_id="ayex",
        session_id="s1",
        boundary=boundary,
        execution_contract=contract,
        patch_binding=binding,
        approval_purpose=PATCH_APPLY_PURPOSE,
        approved_operation=build_patch_apply_approved_operation(binding),
        approval_id="appr_patch",
    )
    _append(approval_path, record)

    data = build_view_data(audit_path=tmp_path / "audit.jsonl", approval_path=approval_path)
    approval = data["approvals"][0]

    assert approval["approval_patch_id"] == "patch_test"
    assert approval["approval_patch_sha256"] == binding["patch_sha256"]
    assert approval["approval_apply_payload_sha256"] == binding["apply_payload_sha256"]
    assert approval["approval_patch_targets"] == ["docs/a.md"]
    assert approval["approval_purpose"] == PATCH_APPLY_PURPOSE
    assert approval["approved_operation"] == PATCH_APPLY_PURPOSE
