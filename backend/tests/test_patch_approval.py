from __future__ import annotations

import hashlib
import json
from types import SimpleNamespace

from backend.src.actions.approval_store import (
    build_patch_binding_from_proposal,
    load_approval_state,
    validate_approval,
)
from backend.src.actions.boundary import CONFIRMATION_REQUIRED, DIRECT, classify_action_boundary
from backend.src.actions.execution_contract import build_agent_execution_contract
from backend.src.actions.patch_approval import parse_patch_approval_request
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


def _proposal(tmp_path, *, patch_id: str = PATCH_ID, status: str = "proposed") -> tuple[dict, object]:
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
    proposal["status"] = status
    return proposal, target


def _write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _read_jsonl(path):
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_parser_accepts_english_and_turkish_trigger_phrases():
    texts = [
        f"approve patch {PATCH_ID} for apply",
        f"create apply approval for patch {PATCH_ID}",
        f"patch {PATCH_ID} için apply approval oluştur",
        f"patch {PATCH_ID} icin apply approval olustur",
    ]

    for text in texts:
        parsed = parse_patch_approval_request(text)
        assert parsed.matched is True
        assert parsed.patch_id == PATCH_ID


def test_parser_rejects_missing_malformed_multiple_vague_and_direct_apply():
    assert parse_patch_approval_request("approve patch for apply").matched is False
    assert parse_patch_approval_request("approve patch patch_nothex for apply").matched is False
    assert parse_patch_approval_request(f"approve patch {PATCH_ID} and patch patch_1111111111111111 for apply").reason == "multiple_patch_ids"
    assert parse_patch_approval_request("apply this patch").matched is False
    assert parse_patch_approval_request(f"apply patch {PATCH_ID}").reason == "direct_patch_apply_not_approval_create"


def test_boundary_patch_approval_create_is_direct_and_direct_apply_is_not():
    create = classify_action_boundary(text=f"approve patch {PATCH_ID} for apply")
    apply = classify_action_boundary(text=f"apply patch {PATCH_ID}")

    assert create.decision == DIRECT
    assert create.scope == "patch.approval_create"
    assert create.reason == "explicit_patch_apply_approval_creation"
    assert apply.scope != "patch.approval_create"
    assert apply.decision == CONFIRMATION_REQUIRED


def test_action_creates_pending_patch_bound_approval(monkeypatch, tmp_path):
    proposal, target = _proposal(tmp_path)
    proposal_dir = tmp_path / "patch_proposals"
    proposal_path = write_patch_proposal(proposal, proposal_dir)
    proposal_before = proposal_path.read_bytes()
    target_before = target.read_bytes()
    approvals_path = tmp_path / "approvals.jsonl"
    audit_path = tmp_path / "audit.jsonl"
    monkeypatch.setattr(action_route, "PATCH_PROPOSAL_DIR", proposal_dir)
    monkeypatch.setattr(action_route, "ACTION_APPROVAL_LOG_PATH", approvals_path)
    monkeypatch.setattr(action_route, "ACTION_AUDIT_LOG_PATH", audit_path)
    monkeypatch.setattr(
        action_route,
        "build_query_context",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("model context should not build")),
    )

    text = f"approve patch {PATCH_ID} for apply"
    out = action_route.action(ActionRequest(text=text, session_id="s1"), _FakeRequest(), _FakeServices())
    binding = build_patch_binding_from_proposal(proposal)
    record = load_approval_state(approvals_path, out.metrics["approval_id"])
    boundary = classify_action_boundary(text=text)
    contract = build_agent_execution_contract(text=text, boundary=boundary)
    validation = validate_approval(
        approvals_path,
        approval_id=out.metrics["approval_id"],
        text=text,
        user_id="ayex",
        session_id="s1",
        boundary=boundary,
        execution_contract=contract,
        expected_patch_binding=binding,
    )
    audit_events = _read_jsonl(audit_path)

    assert out.status == "ok"
    assert out.source == "patch_approval"
    assert "Patch apply approval created" in out.reply
    assert "No patch was applied" in out.reply
    assert out.metrics["action_scope"] == "patch.approval_create"
    assert out.metrics["boundary_decision"] == "direct"
    assert out.metrics["approval_contract_version"] == "v1"
    assert out.metrics["approval_id"].startswith("appr_")
    assert out.metrics["approval_status"] == "pending"
    assert out.metrics["approval_purpose"] == "patch.apply"
    assert out.metrics["approved_operation_operation"] == "patch.apply"
    assert out.metrics["approval_required"] is True
    assert out.metrics["approval_method"] == "resubmit_exact_request_with_approval_id"
    assert out.metrics["approval_expires_at"]
    assert out.metrics["approval_single_use"] is True
    assert out.metrics["approval_patch_id"] == PATCH_ID
    assert out.metrics["approval_patch_sha256"] == proposal["patch"]["patch_sha256"]
    assert out.metrics["approval_apply_payload_sha256"] == proposal["apply_payload"]["apply_payload_sha256"]
    assert out.metrics["approval_patch_targets"] == ["tmp_patch_test/sample.txt"]
    assert out.metrics["patch_binding_version"] == "v0"
    assert out.metrics["patch_binding_validated"] is True
    assert out.metrics["patch_approval_create"] is True
    assert out.metrics["patch_apply_executed"] is False
    assert out.metrics["proposal_loaded"] is True
    assert out.metrics["approval_created"] is True
    assert out.raw["patch_binding"] == binding
    assert out.raw["approval_contract"]["approval_patch_id"] == PATCH_ID
    assert out.raw["approval_contract"]["approval_purpose"] == "patch.apply"
    assert out.raw["approval_contract"]["approved_operation"]["operation"] == "patch.apply"
    assert out.raw["agent_result_report"]["task_type"] == "patch.approval_create"
    assert out.raw["agent_result_report"]["outcome"] == "executed"
    assert out.raw["agent_result_report"]["verification"]["verification_status"] == "passed"
    assert "patch_apply_executed=false" in out.raw["agent_result_report"]["verification"]["evidence"]
    assert record["patch_binding"] == binding
    assert record["approval_purpose"] == "patch.apply"
    assert record["approved_operation"]["patch_id"] == PATCH_ID
    assert record["approved_operation"]["patch_sha256"] == proposal["patch"]["patch_sha256"]
    assert record["approved_operation"]["apply_payload_sha256"] == proposal["apply_payload"]["apply_payload_sha256"]
    assert record["approved_operation"]["targets"][0]["path"] == "tmp_patch_test/sample.txt"
    assert validation["ok"] is True
    assert audit_events[0]["boundary"]["scope"] == "patch.approval_create"
    assert audit_events[0]["approval"]["approval_id"] == out.metrics["approval_id"]
    assert audit_events[0]["approval"]["approval_purpose"] == "patch.apply"
    assert audit_events[0]["approval"]["approved_operation"] == "patch.apply"
    assert audit_events[0]["patch"]["patch_id"] == PATCH_ID
    assert audit_events[0]["patch"]["apply_payload_sha256"] == proposal["apply_payload"]["apply_payload_sha256"]
    assert audit_events[0]["patch"]["targets"] == ["tmp_patch_test/sample.txt"]
    assert proposal_path.read_bytes() == proposal_before
    assert target.read_bytes() == target_before
    assert hashlib.sha256(target.read_bytes()).hexdigest() == hashlib.sha256(target_before).hexdigest()


def test_action_patch_approval_unsafe_proposal_blocks_and_creates_no_approval(monkeypatch, tmp_path):
    proposal, _target = _proposal(tmp_path)
    proposal["safety"]["secret_path"] = True
    proposal_dir = tmp_path / "patch_proposals"
    write_patch_proposal(proposal, proposal_dir)
    approvals_path = tmp_path / "approvals.jsonl"
    monkeypatch.setattr(action_route, "PATCH_PROPOSAL_DIR", proposal_dir)
    monkeypatch.setattr(action_route, "ACTION_APPROVAL_LOG_PATH", approvals_path)
    monkeypatch.setattr(action_route, "ACTION_AUDIT_LOG_PATH", tmp_path / "audit.jsonl")

    out = action_route.action(ActionRequest(text=f"approve patch {PATCH_ID} for apply"), _FakeRequest(), _FakeServices())

    assert out.status == "blocked"
    assert out.metrics["patch_binding_validated"] is False
    assert out.metrics["approval_created"] is False
    assert out.metrics["approval_possible"] is False
    assert out.metrics["patch_approval_failure_reason"] == "patch_unsafe:secret_path"
    assert not approvals_path.exists()


def test_action_patch_approval_missing_corrupt_and_non_proposed_fail_without_approval(monkeypatch, tmp_path):
    approvals_path = tmp_path / "approvals.jsonl"
    proposal_dir = tmp_path / "patch_proposals"
    monkeypatch.setattr(action_route, "PATCH_PROPOSAL_DIR", proposal_dir)
    monkeypatch.setattr(action_route, "ACTION_APPROVAL_LOG_PATH", approvals_path)
    monkeypatch.setattr(action_route, "ACTION_AUDIT_LOG_PATH", tmp_path / "audit.jsonl")

    missing = action_route.action(ActionRequest(text=f"approve patch {PATCH_ID} for apply"), _FakeRequest(), _FakeServices())
    assert missing.status == "error"
    assert missing.metrics["patch_approval_failure_reason"] == "patch_proposal_not_found"

    corrupt_path = proposal_dir / f"{PATCH_ID}.json"
    corrupt_path.parent.mkdir(parents=True)
    corrupt_path.write_text("{bad-json", encoding="utf-8")
    corrupt = action_route.action(ActionRequest(text=f"approve patch {PATCH_ID} for apply"), _FakeRequest(), _FakeServices())
    assert corrupt.status == "error"
    assert corrupt.metrics["patch_approval_failure_reason"] == "patch_proposal_corrupt"

    proposal, _target = _proposal(tmp_path, status="applied")
    _write_json(corrupt_path, proposal)
    non_proposed = action_route.action(ActionRequest(text=f"approve patch {PATCH_ID} for apply"), _FakeRequest(), _FakeServices())
    assert non_proposed.status == "error"
    assert non_proposed.metrics["patch_approval_failure_reason"] == "patch_proposal_status_not_proposed"
    assert not approvals_path.exists()


def test_action_patch_approval_missing_apply_payload_fails_without_approval(monkeypatch, tmp_path):
    proposal, _target = _proposal(tmp_path)
    proposal.pop("apply_payload")
    proposal_dir = tmp_path / "patch_proposals"
    write_patch_proposal(proposal, proposal_dir)
    approvals_path = tmp_path / "approvals.jsonl"
    monkeypatch.setattr(action_route, "PATCH_PROPOSAL_DIR", proposal_dir)
    monkeypatch.setattr(action_route, "ACTION_APPROVAL_LOG_PATH", approvals_path)
    monkeypatch.setattr(action_route, "ACTION_AUDIT_LOG_PATH", tmp_path / "audit.jsonl")

    out = action_route.action(ActionRequest(text=f"approve patch {PATCH_ID} for apply"), _FakeRequest(), _FakeServices())

    assert out.status == "error"
    assert out.metrics["patch_binding_validated"] is False
    assert out.metrics["approval_created"] is False
    assert out.metrics["patch_approval_failure_reason"] == "patch_apply_payload_missing"
    assert not approvals_path.exists()
