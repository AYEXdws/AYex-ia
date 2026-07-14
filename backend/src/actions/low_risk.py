from __future__ import annotations

import hashlib
import hmac
import json
import os
from pathlib import Path
import re
from typing import Any
from uuid import uuid4

from backend.src.actions.approval_store import (
    append_approval_event,
    approval_signature,
    build_revoke_approval_event,
    compare_approved_operations,
    create_pending_approval,
    load_approval_state,
    mark_approval_used,
    text_sha256,
    validate_approval,
)
from backend.src.actions.boundary import CONFIRMATION_REQUIRED, ActionBoundaryDecision
from backend.src.actions.execution_contract import summarize_agent_execution_contract


DOCUMENT_CREATE = "document.create"
APPROVAL_PURPOSE = "low_risk.document.create"
MAX_DOCUMENT_CHARS = 8_000
SENSITIVE_VALUE_RE = re.compile(
    r"(?i)(authorization\s*:\s*bearer|api[_-]?key\s*[:=]|token\s*[:=]|password\s*[:=]|secret\s*[:=]|credential\s*[:=]|-----begin [a-z ]*private key-----)"
)


class LowRiskActionError(ValueError):
    pass


class LowRiskActionService:
    def __init__(self, *, state_store: Any, project_root: str | Path, approval_path: str | Path):
        self.state_store = state_store
        self.project_root = Path(project_root).expanduser().resolve()
        self.output_root = (self.project_root / "docs" / "operator-output").resolve()
        self.approval_path = Path(approval_path)

    def propose_document(self, *, title: str, content: str, user_id: str) -> dict[str, Any]:
        clean_title = " ".join(str(title or "").split()).strip()
        clean_content = str(content or "").strip()
        if not clean_title or not clean_content:
            raise LowRiskActionError("document_title_and_content_required")
        if len(clean_title) > 120 or len(clean_content) > MAX_DOCUMENT_CHARS:
            raise LowRiskActionError("document_payload_too_large")
        if SENSITIVE_VALUE_RE.search(f"{clean_title}\n{clean_content}"):
            raise LowRiskActionError("sensitive_looking_document_rejected")

        target = f"docs/operator-output/{_slug(clean_title)}-{uuid4().hex[:8]}.md"
        payload = {"title": clean_title, "content": clean_content, "target": target}
        payload_hash = _payload_hash(payload)
        return self.state_store.create_low_risk_action_proposal(
            operation=DOCUMENT_CREATE,
            target=target,
            redacted_summary=f"Belge oluştur: {clean_title[:80]}",
            payload=payload,
            payload_hash=payload_hash,
            created_by=str(user_id or "ayex")[:80],
        )

    def list_proposals(self, *, limit: int = 20) -> list[dict[str, Any]]:
        return self.state_store.list_low_risk_action_proposals(limit=limit)

    def create_approval(self, *, proposal_id: str, user_id: str, session_id: str) -> dict[str, Any]:
        proposal = self._proposal(proposal_id)
        if proposal["status"] != "pending_approval":
            raise LowRiskActionError("action_proposal_not_approvable")
        text, boundary, contract, operation = self._approval_inputs(proposal)
        approval = create_pending_approval(
            self.approval_path,
            text=text,
            user_id=user_id,
            session_id=session_id,
            boundary=boundary,
            execution_contract=contract,
            approval_purpose=APPROVAL_PURPOSE,
            approved_operation=operation,
        )
        try:
            updated = self.state_store.update_low_risk_action_proposal_status(proposal_id, "approval_pending")
            if not updated or str(updated.get("status") or "") != "approval_pending":
                raise RuntimeError("proposal_status_not_updated")
        except Exception as exc:
            try:
                append_approval_event(
                    self.approval_path,
                    build_revoke_approval_event(approval, reason="low_risk_proposal_state_sync_failed"),
                )
            except Exception as revoke_exc:
                raise LowRiskActionError("action_approval_reconciliation_required") from revoke_exc
            raise LowRiskActionError("action_approval_state_update_failed") from exc
        return approval

    def execute(
        self,
        *,
        proposal_id: str,
        approval_id: str,
        user_id: str,
        session_id: str,
    ) -> dict[str, Any]:
        proposal = self._proposal(proposal_id)
        text, boundary, contract, operation = self._approval_inputs(proposal)
        target = self._safe_target(proposal["target"])
        payload = dict(proposal["payload"])
        if _payload_hash(payload) != proposal["payload_hash"]:
            raise LowRiskActionError("action_payload_hash_mismatch")
        document = _render_document(payload["title"], payload["content"])
        result_hash = hashlib.sha256(document.encode("utf-8")).hexdigest()
        operation_id, execution_id, audit_event_id = _execution_ids(
            proposal_id=proposal_id,
            approval_id=approval_id,
            payload_hash=proposal["payload_hash"],
        )
        execution = self.state_store.get_low_risk_action_execution_by_operation(operation_id)
        recovering = execution is not None
        record = self._validated_approval_record(
            approval_id=approval_id,
            text=text,
            user_id=user_id,
            session_id=session_id,
            boundary=boundary,
            contract=contract,
            operation=operation,
            recovering=recovering,
        )

        if execution is None:
            if proposal["status"] != "approval_pending":
                raise LowRiskActionError("action_proposal_not_executable")
            if target.exists():
                raise LowRiskActionError("action_target_already_exists")
            try:
                execution = self.state_store.prepare_low_risk_action_execution(
                    execution_id=execution_id,
                    operation_id=operation_id,
                    audit_event_id=audit_event_id,
                    proposal_id=proposal_id,
                    approval_id=approval_id,
                    operation=DOCUMENT_CREATE,
                    target=proposal["target"],
                    result_hash=result_hash,
                )
            except ValueError as exc:
                raise LowRiskActionError(str(exc)) from exc
            except Exception as exc:
                raise LowRiskActionError("action_state_prepare_failed") from exc

        self._assert_execution_binding(
            execution,
            proposal_id=proposal_id,
            approval_id=approval_id,
            operation_id=operation_id,
            result_hash=result_hash,
            target=proposal["target"],
        )
        reconciliation = str(execution.get("reconciliation_status") or "unknown")
        if reconciliation in {"file_missing", "content_mismatch", "state_sync_required", "undo_pending"}:
            raise LowRiskActionError("action_reconciliation_required")

        if str(execution.get("status") or "") == "preparing":
            if target.exists():
                if _file_hash(target) != result_hash:
                    self._mark_reconciliation(execution_id, "content_mismatch")
                    raise LowRiskActionError("action_result_hash_mismatch")
            else:
                try:
                    self._exclusive_write(target, document)
                except Exception as exc:
                    raise LowRiskActionError("action_file_write_failed") from exc
            if _file_hash(target) != result_hash:
                self._mark_reconciliation(execution_id, "content_mismatch")
                raise LowRiskActionError("action_result_hash_mismatch")
            try:
                execution = self.state_store.record_low_risk_action_file_result(execution_id)
            except Exception as exc:
                raise LowRiskActionError("action_reconciliation_required") from exc
        elif str(execution.get("status") or "") == "executed":
            if not target.exists():
                self._mark_reconciliation(execution_id, "file_missing")
                raise LowRiskActionError("action_result_missing")
            if _file_hash(target) != result_hash:
                self._mark_reconciliation(execution_id, "content_mismatch")
                raise LowRiskActionError("action_result_hash_mismatch")
        else:
            raise LowRiskActionError("action_execution_state_invalid")

        if str(record.get("status") or "") == "pending":
            try:
                mark_approval_used(self.approval_path, record)
            except Exception as exc:
                raise LowRiskActionError("action_reconciliation_required") from exc
        try:
            return self.state_store.mark_low_risk_action_consistent(execution_id)
        except Exception as exc:
            raise LowRiskActionError("action_reconciliation_required") from exc

    def retry_execution(self, *, execution_id: str, user_id: str, session_id: str) -> dict[str, Any]:
        execution = self.state_store.get_low_risk_action_execution(execution_id)
        if not execution:
            raise LowRiskActionError("action_execution_not_found")
        execution_status = str(execution.get("status") or "")
        reconciliation_status = str(execution.get("reconciliation_status") or "unknown")
        retryable = (
            execution_status == "preparing" and reconciliation_status == "file_write_required"
        ) or (
            execution_status == "executed" and reconciliation_status == "approval_sync_required"
        )
        if not retryable:
            raise LowRiskActionError("action_execution_retry_not_available")
        return self.execute(
            proposal_id=str(execution.get("proposal_id") or ""),
            approval_id=str(execution.get("approval_id") or ""),
            user_id=user_id,
            session_id=session_id,
        )

    def undo(self, *, execution_id: str, user_id: str, session_id: str) -> dict[str, Any]:
        execution = self.state_store.get_low_risk_action_execution(execution_id)
        if not execution:
            raise LowRiskActionError("action_execution_not_found")
        proposal = self._proposal(str(execution.get("proposal_id") or ""))
        payload = dict(proposal["payload"])
        if _payload_hash(payload) != proposal["payload_hash"]:
            raise LowRiskActionError("action_payload_hash_mismatch")
        text, boundary, contract, operation = self._approval_inputs(proposal)
        approval_id = str(execution.get("approval_id") or "")
        self._validated_approval_record(
            approval_id=approval_id,
            text=text,
            user_id=user_id,
            session_id=session_id,
            boundary=boundary,
            contract=contract,
            operation=operation,
            recovering=True,
        )
        result_hash = hashlib.sha256(
            _render_document(payload["title"], payload["content"]).encode("utf-8")
        ).hexdigest()
        operation_id = _execution_ids(
            proposal_id=proposal["id"],
            approval_id=approval_id,
            payload_hash=proposal["payload_hash"],
        )[0]
        self._assert_execution_binding(
            execution,
            proposal_id=proposal["id"],
            approval_id=approval_id,
            operation_id=operation_id,
            result_hash=result_hash,
            target=proposal["target"],
        )
        target = self._safe_target(execution["target"])
        if execution["status"] == "undone":
            if target.exists():
                self._mark_reconciliation(execution_id, "content_mismatch")
                raise LowRiskActionError("action_rollback_target_reappeared")
            return execution
        if execution["status"] != "executed" or execution["rollback_status"] != "available":
            raise LowRiskActionError("action_rollback_not_available")

        reconciliation = str(execution.get("reconciliation_status") or "unknown")
        if reconciliation != "undo_pending":
            if reconciliation != "consistent":
                raise LowRiskActionError("action_reconciliation_required")
            if not target.exists():
                self._mark_reconciliation(execution_id, "file_missing")
                raise LowRiskActionError("action_rollback_target_missing")
            if _file_hash(target) != execution["result_hash"]:
                self._mark_reconciliation(execution_id, "content_mismatch")
                raise LowRiskActionError("action_rollback_hash_mismatch")
            undo_operation_id, undo_audit_event_id = _undo_ids(execution_id)
            try:
                execution = self.state_store.prepare_low_risk_action_undo(
                    execution_id,
                    undo_operation_id=undo_operation_id,
                    undo_audit_event_id=undo_audit_event_id,
                    actor=user_id,
                )
            except ValueError as exc:
                raise LowRiskActionError(str(exc)) from exc
            except Exception as exc:
                raise LowRiskActionError("action_undo_state_prepare_failed") from exc
        else:
            undo_operation_id = str(execution.get("undo_operation_id") or _undo_ids(execution_id)[0])
            undo_audit_event_id = _undo_ids(execution_id)[1]

        if target.exists() and _file_hash(target) != execution["result_hash"]:
            self._mark_reconciliation(execution_id, "content_mismatch")
            raise LowRiskActionError("action_rollback_hash_mismatch")
        if target.exists():
            try:
                target.unlink()
            except Exception as exc:
                raise LowRiskActionError("action_rollback_delete_failed") from exc
        try:
            return self.state_store.complete_low_risk_action_undo(
                execution_id,
                undo_audit_event_id=undo_audit_event_id,
                actor=user_id,
            )
        except Exception as exc:
            raise LowRiskActionError("action_reconciliation_required") from exc

    def _validated_approval_record(
        self,
        *,
        approval_id: str,
        text: str,
        user_id: str,
        session_id: str,
        boundary: ActionBoundaryDecision,
        contract: dict[str, Any],
        operation: dict[str, Any],
        recovering: bool,
    ) -> dict[str, Any]:
        if not recovering:
            validation = validate_approval(
                self.approval_path,
                approval_id=approval_id,
                text=text,
                user_id=user_id,
                session_id=session_id,
                boundary=boundary,
                execution_contract=contract,
            )
            if not validation.get("ok"):
                raise LowRiskActionError(str(validation.get("reason") or "approval_invalid"))
            record = validation.get("record") if isinstance(validation.get("record"), dict) else {}
        else:
            record = load_approval_state(self.approval_path, approval_id) or {}
            if not record:
                raise LowRiskActionError("approval_not_found")
            if str(record.get("status") or "") not in {"pending", "used"}:
                raise LowRiskActionError("approval_recovery_state_invalid")
            if not hmac.compare_digest(
                str(record.get("approval_signature") or ""),
                approval_signature(record),
            ):
                raise LowRiskActionError("approval_signature_mismatch")
            if str(record.get("user_id") or "") != str(user_id or "default"):
                raise LowRiskActionError("approval_user_mismatch")
            if str(record.get("session_id") or "") != str(session_id or ""):
                raise LowRiskActionError("approval_session_mismatch")
            request = record.get("request") if isinstance(record.get("request"), dict) else {}
            if str(request.get("text_sha256") or "") != text_sha256(text):
                raise LowRiskActionError("approval_text_hash_mismatch")
            if record.get("boundary") != {
                "decision": "confirmation_required",
                "scope": boundary.scope,
                "risk": boundary.risk,
                "reason": boundary.reason,
            }:
                raise LowRiskActionError("approval_boundary_mismatch")
            if record.get("execution_contract") != summarize_agent_execution_contract(contract):
                raise LowRiskActionError("approval_execution_contract_mismatch")

        if str(record.get("approval_purpose") or "") != APPROVAL_PURPOSE:
            raise LowRiskActionError("approval_purpose_mismatch")
        approved = record.get("approved_operation") if isinstance(record.get("approved_operation"), dict) else None
        operation_ok, operation_reason = compare_approved_operations(operation, approved)
        if not operation_ok:
            raise LowRiskActionError(operation_reason)
        return record

    def _assert_execution_binding(
        self,
        execution: dict[str, Any],
        *,
        proposal_id: str,
        approval_id: str,
        operation_id: str,
        result_hash: str,
        target: str,
    ) -> None:
        expected = {
            "proposal_id": proposal_id,
            "approval_id": approval_id,
            "operation_id": operation_id,
            "operation": DOCUMENT_CREATE,
            "result_hash": result_hash,
            "target": target,
        }
        if any(str(execution.get(key) or "") != str(value) for key, value in expected.items()):
            raise LowRiskActionError("action_execution_binding_mismatch")

    def _mark_reconciliation(self, execution_id: str, status: str) -> None:
        try:
            self.state_store.set_low_risk_action_reconciliation_status(execution_id, status)
        except Exception:
            pass

    def _proposal(self, proposal_id: str) -> dict[str, Any]:
        proposal = self.state_store.get_low_risk_action_proposal(proposal_id)
        if not proposal:
            raise LowRiskActionError("action_proposal_not_found")
        if proposal["operation"] != DOCUMENT_CREATE:
            raise LowRiskActionError("action_operation_not_allowed")
        return proposal

    def _approval_inputs(self, proposal: dict[str, Any]):
        operation = {
            "operation": DOCUMENT_CREATE,
            "patch_id": proposal["id"],
            "patch_sha256": proposal["payload_hash"],
            "apply_payload_sha256": proposal["payload_hash"],
            "targets": [
                {
                    "path": proposal["target"],
                    "base_sha256": "new_file",
                    "after_sha256_expected": proposal["payload_hash"],
                    "operation": "create",
                }
            ],
        }
        text = json.dumps(
            {
                "proposal_id": proposal["id"],
                "operation": DOCUMENT_CREATE,
                "target": proposal["target"],
                "payload_hash": proposal["payload_hash"],
            },
            ensure_ascii=True,
            sort_keys=True,
            separators=(",", ":"),
        )
        boundary = ActionBoundaryDecision(
            CONFIRMATION_REQUIRED,
            DOCUMENT_CREATE,
            "low",
            True,
            "operator_document_create_requires_exact_approval",
        )
        contract = {
            "agent_contract_version": "v1",
            "execution_mode": "approval_required",
            "task_type": DOCUMENT_CREATE,
            "touches": {"files": [proposal["target"]], "state_domains": ["action_execution"]},
        }
        return text, boundary, contract, operation

    def _safe_target(self, relative_target: str) -> Path:
        target = (self.project_root / str(relative_target or "")).resolve()
        if target.parent != self.output_root or target.suffix.lower() != ".md":
            raise LowRiskActionError("action_target_outside_allowlist")
        if target.is_symlink() or target.parent.is_symlink():
            raise LowRiskActionError("action_target_symlink_rejected")
        return target

    def _exclusive_write(self, target: Path, content: str) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        try:
            descriptor = os.open(target, flags, 0o600)
        except FileExistsError as exc:
            raise LowRiskActionError("action_target_already_exists") from exc
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())


def _payload_hash(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _execution_ids(*, proposal_id: str, approval_id: str, payload_hash: str) -> tuple[str, str, str]:
    digest = hashlib.sha256(
        f"execute|{proposal_id}|{approval_id}|{payload_hash}".encode("utf-8")
    ).hexdigest()
    return (
        f"actop_{digest[:24]}",
        f"actexec_{digest[:20]}",
        f"actaudit_{digest[:20]}",
    )


def _undo_ids(execution_id: str) -> tuple[str, str]:
    digest = hashlib.sha256(f"undo|{execution_id}".encode("utf-8")).hexdigest()
    return f"actundo_{digest[:24]}", f"actaudit_undo_{digest[:16]}"


def _file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _slug(value: str) -> str:
    text = str(value or "").lower()
    text = text.translate(str.maketrans("çğıöşü", "cgiosu"))
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text[:48] or "operator-note"


def _render_document(title: str, content: str) -> str:
    return f"# {str(title).strip()}\n\n{str(content).strip()}\n"
