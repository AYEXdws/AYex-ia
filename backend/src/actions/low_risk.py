from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
from typing import Any
from uuid import uuid4

from backend.src.actions.approval_store import (
    compare_approved_operations,
    create_pending_approval,
    mark_approval_used,
    validate_approval,
)
from backend.src.actions.boundary import CONFIRMATION_REQUIRED, ActionBoundaryDecision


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
        self.state_store.update_low_risk_action_proposal_status(proposal_id, "approval_pending")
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
        if proposal["status"] != "approval_pending":
            raise LowRiskActionError("action_proposal_not_executable")
        text, boundary, contract, operation = self._approval_inputs(proposal)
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
        if str(record.get("approval_purpose") or "") != APPROVAL_PURPOSE:
            raise LowRiskActionError("approval_purpose_mismatch")
        operation_ok, operation_reason = compare_approved_operations(
            operation,
            record.get("approved_operation") if isinstance(record.get("approved_operation"), dict) else None,
        )
        if not operation_ok:
            raise LowRiskActionError(operation_reason)

        target = self._safe_target(proposal["target"])
        payload = dict(proposal["payload"])
        if _payload_hash(payload) != proposal["payload_hash"]:
            raise LowRiskActionError("action_payload_hash_mismatch")
        document = _render_document(payload["title"], payload["content"])
        result_hash = hashlib.sha256(document.encode("utf-8")).hexdigest()
        self._exclusive_write(target, document)
        try:
            verified = hashlib.sha256(target.read_bytes()).hexdigest()
            if verified != result_hash:
                raise LowRiskActionError("action_result_hash_mismatch")
            mark_approval_used(self.approval_path, record)
            execution = self.state_store.create_low_risk_action_execution(
                proposal_id=proposal_id,
                approval_id=approval_id,
                operation=DOCUMENT_CREATE,
                target=proposal["target"],
                result_hash=result_hash,
            )
            self.state_store.update_low_risk_action_proposal_status(proposal_id, "executed")
            self.state_store.append_action_audit(
                action_type=DOCUMENT_CREATE,
                target=proposal["target"],
                scope="docs/operator-output",
                status="ok",
                approval_state="used",
                summary="Approved operator document created.",
                metadata={"proposal_id": proposal_id, "execution_id": execution["id"]},
            )
            return execution
        except Exception:
            if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest() == result_hash:
                target.unlink()
            raise

    def undo(self, *, execution_id: str, user_id: str) -> dict[str, Any]:
        execution = self.state_store.get_low_risk_action_execution(execution_id)
        if not execution:
            raise LowRiskActionError("action_execution_not_found")
        if execution["status"] != "executed" or execution["rollback_status"] != "available":
            raise LowRiskActionError("action_rollback_not_available")
        target = self._safe_target(execution["target"])
        if not target.exists():
            raise LowRiskActionError("action_rollback_target_missing")
        if hashlib.sha256(target.read_bytes()).hexdigest() != execution["result_hash"]:
            raise LowRiskActionError("action_rollback_hash_mismatch")
        target.unlink()
        updated = self.state_store.mark_low_risk_action_undone(execution_id)
        self.state_store.update_low_risk_action_proposal_status(execution["proposal_id"], "undone")
        self.state_store.append_action_audit(
            action_type="document.undo",
            target=execution["target"],
            scope="docs/operator-output",
            status="ok",
            approval_state="operator_confirmed",
            summary="Operator-created document rolled back.",
            metadata={"execution_id": execution_id, "actor": str(user_id or "ayex")[:80]},
        )
        return updated or execution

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


def _slug(value: str) -> str:
    text = str(value or "").lower()
    text = text.translate(str.maketrans("çğıöşü", "cgiosu"))
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text[:48] or "operator-note"


def _render_document(title: str, content: str) -> str:
    return f"# {str(title).strip()}\n\n{str(content).strip()}\n"
