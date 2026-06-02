from __future__ import annotations

import json
import hashlib
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from backend.src.actions.approval_store import (
    PATCH_APPLY_PURPOSE,
    approval_signature,
    build_patch_apply_approved_operation,
    build_patch_binding_from_proposal,
    build_revoke_approval_event,
    create_pending_approval,
    load_approval_state,
    mark_approval_used,
)
from backend.src.actions.boundary import CONFIRMATION_REQUIRED, DIRECT, classify_action_boundary
from backend.src.actions.execution_contract import build_agent_execution_contract
from backend.src.actions.patch_apply import parse_patch_apply_request
from backend.src.actions import patch_apply as patch_apply_module
from backend.src.actions.patch_backup import validate_backup_manifest
from backend.src.actions.patch_proposal import build_patch_proposal, write_patch_proposal
from backend.src.routes import action as action_route
from backend.src.schemas import ActionRequest


PATCH_ID = "patch_afffda65a7454b959663f3f86f497c82"


class _FakeCostGuard:
    def __init__(self, services):
        self._services = services

    def check_and_track(self, text):
        self._services.order.append("guard")
        return SimpleNamespace(ok=True, reason="", usage={"text": text})


class _FakeServices:
    def __init__(self):
        self.order = []
        self.cost_guard = _FakeCostGuard(self)
        self.chat_store = SimpleNamespace()
        self.model = SimpleNamespace(calls=[])
        self.agent_mode = SimpleNamespace(calls=[])


class _FakeRequest:
    state = SimpleNamespace(user_id="ayex")


def _proposal(tmp_path, *, patch_id: str = PATCH_ID):
    project = tmp_path / "project"
    target = project / "tmp_patch_test" / "sample.txt"
    target.parent.mkdir(parents=True)
    target.write_text("hello old\n", encoding="utf-8")
    proposal = build_patch_proposal(
        target="tmp_patch_test/sample.txt",
        find="old",
        replace="new",
        project_root=project,
        patch_id=patch_id,
    )
    return proposal, project, target


def _read_jsonl(path):
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _setup_patch_approval(monkeypatch, tmp_path):
    proposal, project, target = _proposal(tmp_path)
    proposal_dir = tmp_path / "patch_proposals"
    proposal_path = write_patch_proposal(proposal, proposal_dir)
    approvals_path = tmp_path / "approvals.jsonl"
    audit_path = tmp_path / "audit.jsonl"
    monkeypatch.setattr(action_route, "PATCH_PROPOSAL_DIR", proposal_dir)
    monkeypatch.setattr(action_route, "PATCH_APPLY_PROJECT_ROOT", project)
    monkeypatch.setattr(action_route, "ACTION_APPROVAL_LOG_PATH", approvals_path)
    monkeypatch.setattr(action_route, "ACTION_AUDIT_LOG_PATH", audit_path)
    monkeypatch.setattr(action_route, "PATCH_BACKUP_ROOT", tmp_path / "patch_backups")
    monkeypatch.setattr(action_route, "PATCH_APPLY_EVENT_PATH", tmp_path / "patch_apply_events.jsonl")
    create = action_route.action(ActionRequest(text=f"approve patch {PATCH_ID} for apply", session_id="s1"), _FakeRequest(), _FakeServices())
    return proposal, project, target, proposal_path, approvals_path, audit_path, tmp_path / "patch_apply_events.jsonl", tmp_path / "patch_backups", create.metrics["approval_id"]


def test_patch_apply_parser_accepts_english_and_turkish_patterns():
    texts = [
        f"apply patch {PATCH_ID}",
        f"apply approved patch {PATCH_ID}",
        f"patch {PATCH_ID} uygula",
        f"patch {PATCH_ID} apply et",
    ]

    for text in texts:
        parsed = parse_patch_apply_request(text)
        assert parsed.matched is True
        assert parsed.patch_id == PATCH_ID


def test_patch_apply_parser_rejects_vague_malformed_multiple_creation_and_shell_like_text():
    assert parse_patch_apply_request("apply this patch").matched is False
    assert parse_patch_apply_request("apply patch patch_nothex").reason == "patch_id_missing_or_malformed"
    assert parse_patch_apply_request(f"apply patch {PATCH_ID} patch patch_1111111111111111").reason == "multiple_patch_ids"
    assert parse_patch_apply_request(f"approve patch {PATCH_ID} for apply").reason == "patch_approval_creation_not_apply"
    assert parse_patch_apply_request(f"git apply {PATCH_ID}.diff").reason == "shell_like_patch_apply_rejected"
    assert parse_patch_apply_request(f"apply patch {PATCH_ID} with approval appr_12345678").reason == "approval_id_in_text_rejected"


def test_patch_apply_boundary_and_approval_create_boundary_are_distinct():
    apply = classify_action_boundary(text=f"apply patch {PATCH_ID}")
    create = classify_action_boundary(text=f"approve patch {PATCH_ID} for apply")

    assert apply.decision == CONFIRMATION_REQUIRED
    assert apply.scope == "patch.apply"
    assert apply.reason == "patch_apply_requires_signed_patch_approval"
    assert create.decision == DIRECT
    assert create.scope == "patch.approval_create"


def test_action_patch_apply_executes_single_file_with_backup_event_and_used_approval(monkeypatch, tmp_path):
    proposal, _project, target, proposal_path, approvals_path, audit_path, apply_events_path, backup_root, approval_id = _setup_patch_approval(monkeypatch, tmp_path)
    proposal_before = proposal_path.read_bytes()

    out = action_route.action(ActionRequest(text=f"apply patch {PATCH_ID}", approval_id=approval_id, session_id="s1"), _FakeRequest(), _FakeServices())
    approval = load_approval_state(approvals_path, approval_id)
    audit_events = _read_jsonl(audit_path)
    apply_events = _read_jsonl(apply_events_path)
    backup_manifest_path = tmp_path / out.metrics["backup_manifest_path"]
    if not backup_manifest_path.exists():
        backup_manifest_path = backup_root / PATCH_ID / out.metrics["apply_id"] / "backup_manifest.json"
    backup_manifest = json.loads(backup_manifest_path.read_text(encoding="utf-8"))
    backup_path = backup_root / PATCH_ID / out.metrics["apply_id"] / "target.backup"

    assert out.status == "ok"
    assert out.source == "patch_apply"
    assert out.reply == "Patch applied successfully."
    assert out.metrics["action_scope"] == "patch.apply"
    assert out.metrics["boundary_decision"] == "confirmation_required"
    assert out.metrics["approval_id"] == approval_id
    assert out.metrics["approval_required"] is True
    assert out.metrics["approval_validated"] is True
    assert out.metrics["approval_purpose"] == "patch.apply"
    assert out.metrics["approved_operation_operation"] == "patch.apply"
    assert out.metrics["patch_apply_preflight"] is True
    assert out.metrics["patch_apply_executed"] is True
    assert out.metrics["patch_apply_dry_run"] is False
    assert out.metrics["proposal_loaded"] is True
    assert out.metrics["apply_payload_validated"] is True
    assert out.metrics["patch_binding_validated"] is True
    assert out.metrics["base_hash_matched"] is True
    assert out.metrics["after_payload_hash_validated"] is True
    assert out.metrics["backup_created"] is True
    assert out.metrics["backup_verified"] is True
    assert out.metrics["atomic_write_completed"] is True
    assert out.metrics["after_hash_verified"] is True
    assert out.metrics["approval_marked_used"] is True
    assert out.metrics["apply_event_appended"] is True
    assert out.metrics["proposal_mutated"] is False
    assert out.metrics["result_outcome"] == "executed"
    assert out.metrics["verification_status"] == "passed"
    assert out.raw["patch_binding"]["patch_id"] == PATCH_ID
    assert out.raw["approved_operation"]["operation"] == "patch.apply"
    assert out.raw["backup_manifest_summary"]["patch_id"] == PATCH_ID
    assert out.raw["patch_apply_event_summary"]["status"] == "applied"
    assert "after_content_b64" not in json.dumps(out.raw)
    assert out.raw["agent_result_report"]["outcome"] == "executed"
    evidence = out.raw["agent_result_report"]["verification"]["evidence"]
    assert "proposal_loaded" in evidence
    assert "apply_payload_validated" in evidence
    assert "patch_binding_validated" in evidence
    assert "approval_validated" in evidence
    assert "target_read" in evidence
    assert "base_hash_matched" in evidence
    assert "after_payload_hash_validated" in evidence
    assert "backup_created" in evidence
    assert "backup_verified" in evidence
    assert "atomic_write_completed" in evidence
    assert "after_hash_verified" in evidence
    assert "approval_marked_used" in evidence
    assert "apply_event_appended" in evidence
    assert approval["status"] == "used"
    assert target.read_text(encoding="utf-8") == "hello new\n"
    assert hashlib.sha256(target.read_bytes()).hexdigest() == proposal["targets"][0]["after_sha256_expected"]
    assert proposal_path.read_bytes() == proposal_before
    assert backup_path.exists()
    assert hashlib.sha256(backup_path.read_bytes()).hexdigest() == proposal["targets"][0]["base_sha256"]
    assert validate_backup_manifest(backup_manifest) == (True, "")
    assert apply_events[-1]["status"] == "applied"
    assert apply_events[-1]["approval"]["marked_used"] is True
    assert apply_events[-1]["proposal_mutated"] is False
    assert audit_events[-1]["patch"]["patch_id"] == PATCH_ID
    assert audit_events[-1]["patch"]["dry_run"] is False
    assert audit_events[-1]["patch"]["backup_created"] is True
    assert audit_events[-1]["patch"]["approval_marked_used"] is True

    reuse = action_route.action(ActionRequest(text=f"apply patch {PATCH_ID}", approval_id=approval_id, session_id="s1"), _FakeRequest(), _FakeServices())
    assert reuse.status == "error"
    assert reuse.metrics["patch_apply_failure_reason"] == "approval_not_pending:used"


def test_action_patch_apply_rejects_missing_approval_id_and_legacy_approved_true(monkeypatch, tmp_path):
    _proposal_row, _project, _target, _proposal_path, _approvals_path, _audit_path, _apply_events_path, _backup_root, approval_id = _setup_patch_approval(monkeypatch, tmp_path)

    missing = action_route.action(ActionRequest(text=f"apply patch {PATCH_ID}", session_id="s1"), _FakeRequest(), _FakeServices())
    legacy = action_route.action(ActionRequest(text=f"apply patch {PATCH_ID}", approval_id=approval_id, approved=True, session_id="s1"), _FakeRequest(), _FakeServices())

    assert missing.status == "error"
    assert missing.metrics["patch_apply_failure_reason"] == "approval_id_required"
    assert missing.metrics["patch_apply_executed"] is False
    assert legacy.status == "error"
    assert legacy.metrics["patch_apply_failure_reason"] == "legacy_approved_true_rejected_for_patch_apply"


def test_action_patch_apply_rejects_invalid_used_revoked_and_expired_approval(monkeypatch, tmp_path):
    proposal, _project, _target, _proposal_path, approvals_path, _audit_path, _apply_events_path, _backup_root, approval_id = _setup_patch_approval(monkeypatch, tmp_path)
    binding = build_patch_binding_from_proposal(proposal)
    operation = build_patch_apply_approved_operation(binding)
    boundary = classify_action_boundary(text=f"approve patch {PATCH_ID} for apply")
    contract = build_agent_execution_contract(text=f"approve patch {PATCH_ID} for apply", boundary=boundary)

    invalid = action_route.action(ActionRequest(text=f"apply patch {PATCH_ID}", approval_id="appr_missing", session_id="s1"), _FakeRequest(), _FakeServices())
    assert invalid.metrics["patch_apply_failure_reason"] == "approval_not_found"

    record = load_approval_state(approvals_path, approval_id)
    mark_approval_used(approvals_path, record)
    used = action_route.action(ActionRequest(text=f"apply patch {PATCH_ID}", approval_id=approval_id, session_id="s1"), _FakeRequest(), _FakeServices())
    assert used.metrics["patch_apply_failure_reason"] == "approval_not_pending:used"

    revoked_record = create_pending_approval(
        approvals_path,
        text="patch approval",
        user_id="ayex",
        session_id="s1",
        boundary=boundary,
        execution_contract=contract,
        patch_binding=binding,
        approval_purpose=PATCH_APPLY_PURPOSE,
        approved_operation=operation,
    )
    revoked_id = revoked_record["approval_id"]
    from backend.src.actions.approval_store import append_approval_event

    append_approval_event(approvals_path, build_revoke_approval_event(revoked_record))
    revoked = action_route.action(ActionRequest(text=f"apply patch {PATCH_ID}", approval_id=revoked_id, session_id="s1"), _FakeRequest(), _FakeServices())
    assert revoked.metrics["patch_apply_failure_reason"] == "approval_not_pending:revoked"

    expired_record = create_pending_approval(
        approvals_path,
        text="patch approval",
        user_id="ayex",
        session_id="s1",
        boundary=boundary,
        execution_contract=contract,
        patch_binding=binding,
        approval_purpose=PATCH_APPLY_PURPOSE,
        approved_operation=operation,
        now=datetime.now(timezone.utc) - timedelta(minutes=30),
    )
    expired_id = expired_record["approval_id"]
    expired = action_route.action(ActionRequest(text=f"apply patch {PATCH_ID}", approval_id=expired_id, session_id="s1"), _FakeRequest(), _FakeServices())
    assert expired.metrics["patch_apply_failure_reason"] == "approval_expired"


def test_action_patch_apply_rejects_stale_base_hash_and_keeps_file_unchanged(monkeypatch, tmp_path):
    _proposal, _project, target, _proposal_path, _approvals_path, _audit_path, apply_events_path, backup_root, approval_id = _setup_patch_approval(monkeypatch, tmp_path)
    target.write_text("hello changed\n", encoding="utf-8")
    before = target.read_bytes()

    out = action_route.action(ActionRequest(text=f"apply patch {PATCH_ID}", approval_id=approval_id, session_id="s1"), _FakeRequest(), _FakeServices())

    assert out.status == "error"
    assert out.metrics["patch_apply_failure_reason"] == "stale_base_hash"
    assert out.metrics["approval_validated"] is True
    assert out.metrics["base_hash_matched"] is False
    assert out.metrics["backup_created"] is False
    assert out.metrics["approval_marked_used"] is False
    assert out.metrics["apply_event_appended"] is False
    assert target.read_bytes() == before
    assert not apply_events_path.exists()
    assert not backup_root.exists()


def test_action_patch_apply_rejects_missing_payload_and_payload_hash_mismatch(monkeypatch, tmp_path):
    proposal, project, _target = _proposal(tmp_path)
    binding = build_patch_binding_from_proposal(proposal)
    operation = build_patch_apply_approved_operation(binding)
    proposal_dir = tmp_path / "patch_proposals"
    approvals_path = tmp_path / "approvals.jsonl"
    audit_path = tmp_path / "audit.jsonl"
    boundary = classify_action_boundary(text=f"approve patch {PATCH_ID} for apply")
    contract = build_agent_execution_contract(text=f"approve patch {PATCH_ID} for apply", boundary=boundary)
    approval = create_pending_approval(
        approvals_path,
        text="patch approval",
        user_id="ayex",
        session_id="s1",
        boundary=boundary,
        execution_contract=contract,
        patch_binding=binding,
        approval_purpose=PATCH_APPLY_PURPOSE,
        approved_operation=operation,
    )
    monkeypatch.setattr(action_route, "PATCH_PROPOSAL_DIR", proposal_dir)
    monkeypatch.setattr(action_route, "PATCH_APPLY_PROJECT_ROOT", project)
    monkeypatch.setattr(action_route, "ACTION_APPROVAL_LOG_PATH", approvals_path)
    monkeypatch.setattr(action_route, "ACTION_AUDIT_LOG_PATH", audit_path)

    no_payload = dict(proposal)
    no_payload.pop("apply_payload")
    write_patch_proposal(no_payload, proposal_dir)
    missing = action_route.action(ActionRequest(text=f"apply patch {PATCH_ID}", approval_id=approval["approval_id"], session_id="s1"), _FakeRequest(), _FakeServices())
    assert missing.metrics["patch_apply_failure_reason"] == "patch_apply_payload_missing"

    bad_payload = dict(proposal)
    bad_payload["apply_payload"] = {**proposal["apply_payload"], "after_content_b64": "YmFkCg=="}
    write_patch_proposal(bad_payload, proposal_dir)
    mismatch = action_route.action(ActionRequest(text=f"apply patch {PATCH_ID}", approval_id=approval["approval_id"], session_id="s1"), _FakeRequest(), _FakeServices())
    assert mismatch.metrics["patch_apply_failure_reason"] == "patch_apply_payload_after_hash_mismatch"


def test_action_patch_apply_already_applied_does_not_consume_approval_or_write(monkeypatch, tmp_path):
    proposal, _project, target, proposal_path, approvals_path, _audit_path, apply_events_path, backup_root, approval_id = _setup_patch_approval(monkeypatch, tmp_path)
    target.write_text("hello new\n", encoding="utf-8")
    proposal_before = proposal_path.read_bytes()

    out = action_route.action(ActionRequest(text=f"apply patch {PATCH_ID}", approval_id=approval_id, session_id="s1"), _FakeRequest(), _FakeServices())
    approval = load_approval_state(approvals_path, approval_id)

    assert out.status == "ok"
    assert out.reply == "Patch already appears applied. No patch was written."
    assert out.metrics["already_applied"] is True
    assert out.metrics["patch_apply_executed"] is False
    assert out.metrics["approval_marked_used"] is False
    assert out.metrics["backup_created"] is False
    assert out.metrics["apply_event_appended"] is False
    assert out.raw["agent_result_report"]["outcome"] == "already_applied"
    assert approval["status"] == "pending"
    assert target.read_text(encoding="utf-8") == "hello new\n"
    assert proposal_path.read_bytes() == proposal_before
    assert not apply_events_path.exists()
    assert not backup_root.exists()
    assert out.metrics["after_sha256_expected"] == proposal["targets"][0]["after_sha256_expected"]


def test_action_patch_apply_rejects_approval_id_in_text_only(monkeypatch, tmp_path):
    _proposal, _project, target, _proposal_path, _approvals_path, _audit_path, _apply_events_path, _backup_root, approval_id = _setup_patch_approval(monkeypatch, tmp_path)
    before = target.read_bytes()

    out = action_route.action(ActionRequest(text=f"apply patch {PATCH_ID} with approval {approval_id}", session_id="s1"), _FakeRequest(), _FakeServices())

    assert out.status == "error"
    assert out.metrics["patch_apply_failure_reason"] == "approval_id_in_text_rejected"
    assert out.metrics["patch_apply_executed"] is False
    assert target.read_bytes() == before


def test_action_patch_apply_rejects_symlink_and_binary_targets(monkeypatch, tmp_path):
    _proposal, _project, target, _proposal_path, _approvals_path, _audit_path, _apply_events_path, _backup_root, approval_id = _setup_patch_approval(monkeypatch, tmp_path)
    target.unlink()
    outside = tmp_path / "outside.txt"
    outside.write_text("hello old\n", encoding="utf-8")
    target.symlink_to(outside)

    symlink = action_route.action(ActionRequest(text=f"apply patch {PATCH_ID}", approval_id=approval_id, session_id="s1"), _FakeRequest(), _FakeServices())
    assert symlink.status == "error"
    assert symlink.metrics["patch_apply_failure_reason"] == "symlink_target_rejected"
    assert symlink.metrics["patch_apply_executed"] is False

    proposal, project, target2, _proposal_path, _approvals_path, _audit_path, _apply_events_path, _backup_root, approval_id2 = _setup_patch_approval(monkeypatch, tmp_path / "binary")
    target2.write_bytes(b"\x00binary")
    binary = action_route.action(ActionRequest(text=f"apply patch {PATCH_ID}", approval_id=approval_id2, session_id="s1"), _FakeRequest(), _FakeServices())
    assert binary.status == "error"
    assert binary.metrics["patch_apply_failure_reason"] == "binary_target_rejected"
    assert binary.metrics["patch_apply_executed"] is False


def test_action_patch_apply_backup_failure_prevents_write_and_mark_used(monkeypatch, tmp_path):
    _proposal, _project, target, _proposal_path, approvals_path, _audit_path, apply_events_path, backup_root, approval_id = _setup_patch_approval(monkeypatch, tmp_path)
    before = target.read_bytes()

    original = patch_apply_module._write_bytes_fsync

    def fail_backup(path, raw, *, mode=None):
        if str(path).endswith("target.backup"):
            raise OSError("backup write failed")
        return original(path, raw, mode=mode)

    monkeypatch.setattr(patch_apply_module, "_write_bytes_fsync", fail_backup)
    out = action_route.action(ActionRequest(text=f"apply patch {PATCH_ID}", approval_id=approval_id, session_id="s1"), _FakeRequest(), _FakeServices())

    assert out.status == "error"
    assert "backup write failed" in out.metrics["patch_apply_failure_reason"]
    assert out.metrics["patch_apply_executed"] is False
    assert out.metrics["approval_marked_used"] is False
    assert target.read_bytes() == before
    assert load_approval_state(approvals_path, approval_id)["status"] == "pending"
    assert not apply_events_path.exists()


def test_action_patch_apply_replace_failure_removes_temp_and_prevents_mark_used(monkeypatch, tmp_path):
    _proposal, _project, target, _proposal_path, approvals_path, _audit_path, _apply_events_path, _backup_root, approval_id = _setup_patch_approval(monkeypatch, tmp_path)
    before = target.read_bytes()

    def fail_replace(temp_path, target_path):
        raise OSError("replace failed")

    monkeypatch.setattr(patch_apply_module, "_atomic_replace", fail_replace)
    out = action_route.action(ActionRequest(text=f"apply patch {PATCH_ID}", approval_id=approval_id, session_id="s1"), _FakeRequest(), _FakeServices())

    assert out.status == "error"
    assert "replace failed" in out.metrics["patch_apply_failure_reason"]
    assert out.metrics["patch_apply_executed"] is False
    assert out.metrics["approval_marked_used"] is False
    assert target.read_bytes() == before
    assert not list(target.parent.glob("*.ayex_tmp_*"))
    assert load_approval_state(approvals_path, approval_id)["status"] == "pending"


def test_action_patch_apply_after_hash_mismatch_requires_manual_review(monkeypatch, tmp_path):
    _proposal, _project, target, _proposal_path, approvals_path, _audit_path, _apply_events_path, _backup_root, approval_id = _setup_patch_approval(monkeypatch, tmp_path)
    original_hash_file = patch_apply_module.hash_file

    def wrong_final_hash(path):
        if path == target:
            return "0" * 64
        return original_hash_file(path)

    monkeypatch.setattr(patch_apply_module, "hash_file", wrong_final_hash)
    out = action_route.action(ActionRequest(text=f"apply patch {PATCH_ID}", approval_id=approval_id, session_id="s1"), _FakeRequest(), _FakeServices())

    assert out.status == "error"
    assert out.metrics["patch_apply_failure_reason"] == "after_hash_mismatch"
    assert out.metrics["manual_review_required"] is True
    assert out.metrics["patch_apply_executed"] is True
    assert out.metrics["approval_marked_used"] is False
    assert load_approval_state(approvals_path, approval_id)["status"] == "pending"


def test_action_patch_apply_mark_used_failure_requires_manual_review_and_event(monkeypatch, tmp_path):
    _proposal, _project, target, _proposal_path, approvals_path, _audit_path, apply_events_path, _backup_root, approval_id = _setup_patch_approval(monkeypatch, tmp_path)

    def fail_mark_used(*args, **kwargs):
        raise OSError("mark used failed")

    import backend.src.actions.approval_store as approval_store

    monkeypatch.setattr(approval_store, "mark_approval_used", fail_mark_used)
    out = action_route.action(ActionRequest(text=f"apply patch {PATCH_ID}", approval_id=approval_id, session_id="s1"), _FakeRequest(), _FakeServices())
    events = _read_jsonl(apply_events_path)

    assert out.status == "error"
    assert "approval_mark_used_failed" in out.metrics["patch_apply_failure_reason"]
    assert out.metrics["manual_review_required"] is True
    assert out.metrics["patch_apply_executed"] is True
    assert out.metrics["approval_marked_used"] is False
    assert out.metrics["apply_event_appended"] is True
    assert events[-1]["status"] == "manual_review_required"
    assert target.read_text(encoding="utf-8") == "hello new\n"
    assert load_approval_state(approvals_path, approval_id)["status"] == "pending"


def test_action_patch_apply_event_append_failure_still_returns_ok_after_mark_used(monkeypatch, tmp_path):
    _proposal, _project, target, _proposal_path, approvals_path, _audit_path, apply_events_path, _backup_root, approval_id = _setup_patch_approval(monkeypatch, tmp_path)

    def fail_append(*args, **kwargs):
        raise OSError("event append failed")

    monkeypatch.setattr(patch_apply_module, "append_patch_apply_event", fail_append)
    out = action_route.action(ActionRequest(text=f"apply patch {PATCH_ID}", approval_id=approval_id, session_id="s1"), _FakeRequest(), _FakeServices())

    assert out.status == "ok"
    assert out.metrics["patch_apply_executed"] is True
    assert out.metrics["approval_marked_used"] is True
    assert out.metrics["apply_event_appended"] is False
    assert "event append failed" in out.metrics["apply_event_error"]
    assert target.read_text(encoding="utf-8") == "hello new\n"
    assert load_approval_state(approvals_path, approval_id)["status"] == "used"
    assert not apply_events_path.exists()
