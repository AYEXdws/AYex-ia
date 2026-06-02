from __future__ import annotations

import base64
import hashlib
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

from backend.src.actions.patch_approval import PATCH_ID_PATTERN, is_patch_approval_create_intent
from backend.src.actions.patch_proposal import PatchProposalError, safe_resolve_target
from backend.src.actions.patch_apply_events import (
    append_patch_apply_event,
    build_patch_apply_event,
    summarize_patch_apply_event,
)
from backend.src.actions.patch_backup import (
    backup_file_path,
    backup_manifest_path,
    build_backup_manifest,
    generate_apply_id,
    hash_file,
    summarize_backup_manifest,
    validate_backup_manifest,
)


PATCH_APPLY_SCOPE = "patch.apply"
APPROVAL_ID_PATTERN = re.compile(r"\bappr_[a-fA-F0-9]{8,64}\b")


class PatchApplyPreflightError(ValueError):
    pass


@dataclass(frozen=True)
class PatchApplyRequest:
    matched: bool
    patch_id: str = ""
    reason: str = ""


@dataclass(frozen=True)
class PatchApplyPreflight:
    ok: bool
    status: str
    reason: str
    patch_id: str
    patch_binding: dict
    approved_operation: dict
    metrics: dict


@dataclass(frozen=True)
class PatchApplyExecution:
    ok: bool
    status: str
    reason: str
    patch_id: str
    outcome: str
    reply: str
    patch_binding: dict
    approved_operation: dict
    backup_manifest_summary: dict
    patch_apply_event_summary: dict
    metrics: dict


def parse_patch_apply_request(text: str) -> PatchApplyRequest:
    raw = str(text or "").strip()
    low = _normalize(raw)
    patch_ids = PATCH_ID_PATTERN.findall(raw)
    if len(patch_ids) > 1:
        return PatchApplyRequest(False, reason="multiple_patch_ids")
    if is_patch_approval_create_intent(raw):
        return PatchApplyRequest(False, reason="patch_approval_creation_not_apply")
    if _looks_like_shell_apply(low):
        return PatchApplyRequest(False, reason="shell_like_patch_apply_rejected")
    if APPROVAL_ID_PATTERN.search(raw):
        return PatchApplyRequest(False, reason="approval_id_in_text_rejected")
    if not _has_patch_apply_intent(low):
        return PatchApplyRequest(False, reason="missing_patch_apply_intent")
    if len(patch_ids) != 1:
        if "patch" in low:
            return PatchApplyRequest(False, reason="patch_id_missing_or_malformed")
        return PatchApplyRequest(False, reason="patch_id_missing")
    return PatchApplyRequest(True, patch_id=patch_ids[0], reason="explicit_patch_apply")


def is_patch_apply_request(text: str) -> bool:
    return parse_patch_apply_request(text).matched


def is_patch_apply_intent(text: str) -> bool:
    low = _normalize(str(text or ""))
    return _has_patch_apply_intent(low) and not is_patch_approval_create_intent(text) and not _looks_like_shell_apply(low)


def run_patch_apply_preflight(
    *,
    text: str,
    approval_id: str,
    approved: bool,
    user_id: str,
    session_id: str,
    proposal_dir: str | Path,
    approval_path: str | Path,
    project_root: str | Path = ".",
) -> PatchApplyPreflight:
    base_metrics = _base_metrics()
    parsed = parse_patch_apply_request(text)
    patch_id = parsed.patch_id
    if not parsed.matched:
        return _failed(parsed.reason or "patch_apply_parse_failed", patch_id=patch_id, metrics=base_metrics)
    if approved:
        return _failed("legacy_approved_true_rejected_for_patch_apply", patch_id=patch_id, metrics=base_metrics)
    if not str(approval_id or "").strip():
        return _failed("approval_id_required", patch_id=patch_id, metrics=base_metrics)

    patch_binding: dict = {}
    approved_operation: dict = {}
    try:
        from backend.src.actions.approval_store import (
            PatchBindingError,
            build_patch_apply_approved_operation,
            build_patch_binding_from_proposal,
            load_patch_proposal_for_binding,
            validate_patch_apply_approval,
        )

        proposal = load_patch_proposal_for_binding(patch_id, proposal_dir)
        patch_binding = build_patch_binding_from_proposal(proposal)
        approved_operation = build_patch_apply_approved_operation(patch_binding)
        validation = validate_patch_apply_approval(
            approval_id,
            approval_path=approval_path,
            user_id=user_id,
            session_id=session_id,
            expected_patch_binding=patch_binding,
            expected_approved_operation=approved_operation,
        )
        if not validation.get("ok"):
            return _failed(str(validation.get("reason") or "approval_invalid"), patch_id=patch_id, metrics={**base_metrics, **_patch_metrics(patch_binding), "proposal_loaded": True, "apply_payload_validated": True, "patch_binding_validated": True})

        target = patch_binding["targets"][0]
        target_path, relative = safe_resolve_target(target["path"], project_root)
        if relative != target["path"]:
            raise PatchBindingError("target_path_mismatch")
        current_bytes = target_path.read_bytes()
        _reject_binary_or_non_utf8(current_bytes)
        current_sha = hashlib.sha256(current_bytes).hexdigest()
        if current_sha != target["base_sha256"]:
            return _failed(
                "stale_base_hash",
                patch_id=patch_id,
                metrics={
                    **base_metrics,
                    **_patch_metrics(patch_binding),
                    "proposal_loaded": True,
                    "apply_payload_validated": True,
                    "patch_binding_validated": True,
                    "approval_validated": True,
                    "target_read": True,
                    "current_sha256": current_sha,
                    "base_sha256": target["base_sha256"],
                    "after_sha256_expected": target["after_sha256_expected"],
                },
            )
        _validate_after_payload(proposal.get("apply_payload") if isinstance(proposal.get("apply_payload"), dict) else {}, target)
        metrics = {
            **base_metrics,
            **_patch_metrics(patch_binding),
            "patch_apply_preflight": True,
            "proposal_loaded": True,
            "apply_payload_validated": True,
            "patch_binding_validated": True,
            "approval_validated": True,
            "target_read": True,
            "base_hash_matched": True,
            "after_payload_hash_validated": True,
            "current_sha256": current_sha,
            "base_sha256": target["base_sha256"],
            "after_sha256_expected": target["after_sha256_expected"],
        }
        return PatchApplyPreflight(True, "ok", "", patch_id, patch_binding, approved_operation, metrics)
    except (PatchApplyPreflightError, PatchBindingError, PatchProposalError, OSError, ValueError) as exc:
        return _failed(str(exc) or exc.__class__.__name__, patch_id=patch_id, metrics={**base_metrics, **_patch_metrics(patch_binding)})


def execute_patch_apply(
    *,
    text: str,
    approval_id: str,
    approved: bool,
    user_id: str,
    session_id: str,
    proposal_dir: str | Path,
    approval_path: str | Path,
    project_root: str | Path = ".",
    backup_root: str | Path = ".ayex/patch_backups",
    apply_event_path: str | Path = ".ayex/patch_apply_events.jsonl",
) -> PatchApplyExecution:
    base_metrics = {**_base_metrics(), "patch_apply_dry_run": False, "proposal_mutated": False}
    parsed = parse_patch_apply_request(text)
    patch_id = parsed.patch_id
    if not parsed.matched:
        return _execution_failed(parsed.reason or "patch_apply_parse_failed", patch_id=patch_id, metrics=base_metrics)
    if approved:
        return _execution_failed("legacy_approved_true_rejected_for_patch_apply", patch_id=patch_id, metrics=base_metrics)
    if not str(approval_id or "").strip():
        return _execution_failed("approval_id_required", patch_id=patch_id, metrics=base_metrics)

    patch_binding: dict = {}
    approved_operation: dict = {}
    backup_summary: dict = {}
    event_summary: dict = {}
    temp_path: Path | None = None
    apply_id = ""
    target = {}
    target_path: Path | None = None
    current_sha = ""
    after_sha = ""
    try:
        from backend.src.actions.approval_store import (
            PatchBindingError,
            build_patch_apply_approved_operation,
            build_patch_binding_from_proposal,
            load_patch_proposal_for_binding,
            mark_approval_used,
            validate_patch_apply_approval,
        )

        proposal = load_patch_proposal_for_binding(patch_id, proposal_dir)
        patch_binding = build_patch_binding_from_proposal(proposal)
        approved_operation = build_patch_apply_approved_operation(patch_binding)
        validation = validate_patch_apply_approval(
            approval_id,
            approval_path=approval_path,
            user_id=user_id,
            session_id=session_id,
            expected_patch_binding=patch_binding,
            expected_approved_operation=approved_operation,
        )
        loaded_metrics = {
            **base_metrics,
            **_patch_metrics(patch_binding),
            "proposal_loaded": True,
            "apply_payload_validated": True,
            "patch_binding_validated": True,
        }
        if not validation.get("ok"):
            return _execution_failed(str(validation.get("reason") or "approval_invalid"), patch_id=patch_id, metrics=loaded_metrics, patch_binding=patch_binding, approved_operation=approved_operation)

        target = patch_binding["targets"][0]
        after_sha = str(target["after_sha256_expected"])
        target_path, relative = safe_resolve_target(target["path"], project_root)
        if relative != target["path"]:
            raise PatchBindingError("target_path_mismatch")
        current_bytes = target_path.read_bytes()
        _reject_binary_or_non_utf8(current_bytes)
        current_sha = hashlib.sha256(current_bytes).hexdigest()
        common_metrics = {
            **loaded_metrics,
            "approval_validated": True,
            "target_read": True,
            "current_sha256": current_sha,
            "base_sha256": target["base_sha256"],
            "after_sha256_expected": after_sha,
        }
        if current_sha == after_sha:
            return PatchApplyExecution(
                True,
                "ok",
                "",
                patch_id,
                "already_applied",
                "Patch already appears applied. No patch was written.",
                patch_binding,
                approved_operation,
                {},
                {},
                {
                    **common_metrics,
                    "patch_apply_preflight": True,
                    "already_applied": True,
                    "base_hash_matched": False,
                    "after_hash_verified": True,
                    "patch_apply_executed": False,
                    "approval_marked_used": False,
                    "apply_event_appended": False,
                    "backup_created": False,
                    "backup_verified": False,
                    "atomic_write_completed": False,
                },
            )
        if current_sha != target["base_sha256"]:
            return _execution_failed("stale_base_hash", patch_id=patch_id, metrics=common_metrics, patch_binding=patch_binding, approved_operation=approved_operation)

        after_bytes = _decode_after_payload(proposal.get("apply_payload") if isinstance(proposal.get("apply_payload"), dict) else {}, target)
        apply_id = generate_apply_id()
        backup_path = backup_file_path(patch_id=patch_id, apply_id=apply_id, backup_root=backup_root)
        manifest_path = backup_manifest_path(patch_id=patch_id, apply_id=apply_id, backup_root=backup_root)
        backup_path.parent.mkdir(parents=True, exist_ok=True)
        _write_bytes_fsync(backup_path, current_bytes)
        backup_sha = hash_file(backup_path)
        if backup_sha != current_sha:
            return _execution_failed("backup_hash_mismatch", patch_id=patch_id, metrics={**common_metrics, "after_payload_hash_validated": True, "backup_created": True}, patch_binding=patch_binding, approved_operation=approved_operation)
        mode_int = target_path.stat().st_mode & 0o777
        manifest = build_backup_manifest(
            apply_id=apply_id,
            patch_id=patch_id,
            approval_id=str(approval_id),
            target_path=target["path"],
            absolute_target_path=target_path,
            base_sha256=target["base_sha256"],
            current_sha256=current_sha,
            after_sha256_expected=after_sha,
            target_size_bytes=len(current_bytes),
            target_mode=f"{mode_int:04o}",
            backup_path=backup_path,
            backup_sha256=backup_sha,
            backup_size_bytes=backup_path.stat().st_size,
        )
        manifest_ok, manifest_reason = validate_backup_manifest(manifest)
        if not manifest_ok:
            return _execution_failed(manifest_reason, patch_id=patch_id, metrics={**common_metrics, "after_payload_hash_validated": True, "backup_created": True}, patch_binding=patch_binding, approved_operation=approved_operation)
        _write_json_fsync(manifest_path, manifest)
        backup_summary = summarize_backup_manifest(manifest)
        temp_path = target_path.with_name(f".{target_path.name}.ayex_tmp_{apply_id}")
        _write_bytes_fsync(temp_path, after_bytes, mode=mode_int)
        _atomic_replace(temp_path, target_path)
        temp_path = None
        final_sha = hash_file(target_path)
        if final_sha != after_sha:
            return _manual_review(
                "after_hash_mismatch",
                patch_id=patch_id,
                metrics={
                    **common_metrics,
                    "apply_id": apply_id,
                    "backup_manifest_path": str(manifest_path),
                    "after_payload_hash_validated": True,
                    "base_hash_matched": True,
                    "backup_created": True,
                    "backup_verified": True,
                    "atomic_write_completed": True,
                    "patch_apply_executed": True,
                    "after_hash_verified": False,
                    "after_sha256_actual": final_sha,
                },
                patch_binding=patch_binding,
                approved_operation=approved_operation,
                backup_summary=backup_summary,
            )
        used_record = {}
        try:
            used_record = mark_approval_used(approval_path, validation["record"])
        except Exception as exc:
            reason = f"approval_mark_used_failed:{str(exc)[:160]}"
            metrics = {
                **common_metrics,
                "apply_id": apply_id,
                "backup_manifest_path": str(manifest_path),
                "after_payload_hash_validated": True,
                "base_hash_matched": True,
                "backup_created": True,
                "backup_verified": True,
                "atomic_write_completed": True,
                "patch_apply_executed": True,
                "after_hash_verified": True,
                "after_sha256_actual": final_sha,
                "approval_marked_used": False,
                "manual_review_required": True,
            }
            event_summary = _append_apply_event_best_effort(
                apply_event_path=apply_event_path,
                status="manual_review_required",
                apply_id=apply_id,
                patch_binding=patch_binding,
                approval_id=str(approval_id),
                target=target,
                before_sha=current_sha,
                after_sha_actual=final_sha,
                backup_manifest_path=str(manifest_path),
                backup_path=str(backup_path),
                backup_sha=backup_sha,
                approval_marked_used=False,
            )
            metrics = {**metrics, **event_summary.pop("_metrics", {})}
            return _manual_review(reason, patch_id=patch_id, metrics=metrics, patch_binding=patch_binding, approved_operation=approved_operation, backup_summary=backup_summary, event_summary=event_summary)

        event_summary = _append_apply_event_best_effort(
            apply_event_path=apply_event_path,
            status="applied",
            apply_id=apply_id,
            patch_binding=patch_binding,
            approval_id=str(used_record.get("approval_id") or approval_id),
            target=target,
            before_sha=current_sha,
            after_sha_actual=final_sha,
            backup_manifest_path=str(manifest_path),
            backup_path=str(backup_path),
            backup_sha=backup_sha,
            approval_marked_used=True,
        )
        event_metrics = event_summary.pop("_metrics", {})
        metrics = {
            **common_metrics,
            **event_metrics,
            "patch_apply_preflight": True,
            "patch_apply_dry_run": False,
            "patch_apply_executed": True,
            "base_hash_matched": True,
            "after_payload_hash_validated": True,
            "backup_created": True,
            "backup_verified": True,
            "atomic_write_completed": True,
            "after_hash_verified": True,
            "approval_marked_used": True,
            "proposal_mutated": False,
            "apply_id": apply_id,
            "backup_manifest_path": str(manifest_path),
            "after_sha256_actual": final_sha,
        }
        return PatchApplyExecution(True, "ok", "", patch_id, "executed", "Patch applied successfully.", patch_binding, approved_operation, backup_summary, event_summary, metrics)
    except (PatchApplyPreflightError, PatchBindingError, PatchProposalError, OSError, ValueError) as exc:
        if temp_path is not None:
            _remove_temp_safely(temp_path)
        return _execution_failed(str(exc) or exc.__class__.__name__, patch_id=patch_id, metrics={**base_metrics, **_patch_metrics(patch_binding)}, patch_binding=patch_binding, approved_operation=approved_operation, backup_summary=backup_summary, event_summary=event_summary)


def _base_metrics() -> dict:
    return {
        "patch_apply_preflight": False,
        "patch_apply_executed": False,
        "patch_apply_dry_run": True,
        "proposal_loaded": False,
        "apply_payload_validated": False,
        "patch_binding_validated": False,
        "approval_validated": False,
        "target_read": False,
        "base_hash_matched": False,
        "after_payload_hash_validated": False,
        "backup_created": False,
        "backup_verified": False,
        "atomic_write_completed": False,
        "after_hash_verified": False,
        "approval_marked_used": False,
        "apply_event_appended": False,
        "proposal_mutated": False,
    }


def _patch_metrics(binding: dict) -> dict:
    if not binding:
        return {}
    targets = binding.get("targets") if isinstance(binding.get("targets"), list) else []
    return {
        "approval_patch_id": str(binding.get("patch_id") or ""),
        "approval_patch_sha256": str(binding.get("patch_sha256") or ""),
        "approval_apply_payload_sha256": str(binding.get("apply_payload_sha256") or ""),
        "approval_patch_targets": [str((target if isinstance(target, dict) else {}).get("path") or "") for target in targets],
    }


def _failed(reason: str, *, patch_id: str, metrics: dict) -> PatchApplyPreflight:
    return PatchApplyPreflight(
        False,
        "error",
        str(reason or "patch_apply_preflight_failed"),
        patch_id,
        {},
        {},
        {**metrics, "patch_apply_failure_reason": str(reason or "patch_apply_preflight_failed"), "approval_created": False},
    )


def _execution_failed(
    reason: str,
    *,
    patch_id: str,
    metrics: dict,
    patch_binding: dict | None = None,
    approved_operation: dict | None = None,
    backup_summary: dict | None = None,
    event_summary: dict | None = None,
) -> PatchApplyExecution:
    return PatchApplyExecution(
        False,
        "error",
        str(reason or "patch_apply_failed"),
        patch_id,
        "failed",
        f"Patch apply failed: {str(reason or 'patch_apply_failed')}",
        patch_binding or {},
        approved_operation or {},
        backup_summary or {},
        event_summary or {},
        {
            **metrics,
            "patch_apply_failure_reason": str(reason or "patch_apply_failed"),
            "patch_apply_executed": bool(metrics.get("patch_apply_executed", False)),
            "approval_marked_used": bool(metrics.get("approval_marked_used", False)),
            "apply_event_appended": bool(metrics.get("apply_event_appended", False)),
            "approval_created": False,
        },
    )


def _manual_review(
    reason: str,
    *,
    patch_id: str,
    metrics: dict,
    patch_binding: dict,
    approved_operation: dict,
    backup_summary: dict,
    event_summary: dict | None = None,
) -> PatchApplyExecution:
    return PatchApplyExecution(
        False,
        "error",
        reason,
        patch_id,
        "manual_review_required",
        f"Patch apply failed: {reason}",
        patch_binding,
        approved_operation,
        backup_summary,
        event_summary or {},
        {**metrics, "patch_apply_failure_reason": reason, "manual_review_required": True},
    )


def _decode_after_payload(payload: dict, target: dict) -> bytes:
    try:
        raw = base64.b64decode(str(payload.get("after_content_b64") or "").encode("ascii"), validate=True)
    except Exception as exc:
        raise PatchApplyPreflightError("patch_apply_payload_content_invalid") from exc
    if len(raw) != int(payload.get("after_size_bytes", -1) or -1):
        raise PatchApplyPreflightError("patch_apply_payload_size_invalid")
    if hashlib.sha256(raw).hexdigest() != str(target.get("after_sha256_expected") or ""):
        raise PatchApplyPreflightError("patch_apply_payload_after_hash_mismatch")
    return raw


def _validate_after_payload(payload: dict, target: dict) -> None:
    _decode_after_payload(payload, target)


def _write_bytes_fsync(path: str | Path, raw: bytes, *, mode: int | None = None) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("wb") as fh:
        fh.write(raw)
        fh.flush()
        os.fsync(fh.fileno())
    if mode is not None:
        os.chmod(target, mode)


def _write_json_fsync(path: str | Path, data: dict) -> None:
    raw = (json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    _write_bytes_fsync(path, raw)


def _atomic_replace(temp_path: str | Path, target_path: str | Path) -> None:
    os.replace(Path(temp_path), Path(target_path))


def _remove_temp_safely(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except Exception:
        pass


def _append_apply_event_best_effort(
    *,
    apply_event_path: str | Path,
    status: str,
    apply_id: str,
    patch_binding: dict,
    approval_id: str,
    target: dict,
    before_sha: str,
    after_sha_actual: str,
    backup_manifest_path: str,
    backup_path: str,
    backup_sha: str,
    approval_marked_used: bool,
) -> dict:
    try:
        event = build_patch_apply_event(
            apply_id=apply_id,
            status=status,
            patch_id=str(patch_binding.get("patch_id") or ""),
            approval_id=approval_id,
            patch_sha256=str(patch_binding.get("patch_sha256") or ""),
            apply_payload_sha256=str(patch_binding.get("apply_payload_sha256") or ""),
            target_path=str(target.get("path") or ""),
            base_sha256=str(target.get("base_sha256") or ""),
            before_sha256=before_sha,
            after_sha256_expected=str(target.get("after_sha256_expected") or ""),
            after_sha256_actual=after_sha_actual,
            backup_manifest_path=backup_manifest_path,
            backup_path=backup_path,
            backup_sha256=backup_sha,
            approval_marked_used=approval_marked_used,
            dry_run=False,
        )
        append_patch_apply_event(apply_event_path, event)
        summary = summarize_patch_apply_event(event)
        summary["_metrics"] = {"apply_event_appended": True}
        return summary
    except Exception as exc:
        return {"_metrics": {"apply_event_appended": False, "apply_event_error": str(exc)[:200]}}


def _reject_binary_or_non_utf8(raw: bytes) -> None:
    if b"\x00" in raw:
        raise PatchApplyPreflightError("binary_target_rejected")
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise PatchApplyPreflightError("binary_target_rejected") from exc


def _has_patch_apply_intent(low: str) -> bool:
    if "patch" not in low:
        return False
    return (
        "apply patch" in low
        or "apply approved patch" in low
        or "patch uygula" in low
        or "patch apply et" in low
        or ("patch_" in low and "apply et" in low)
        or "uygula" in low
    )


def _looks_like_shell_apply(low: str) -> bool:
    return any(marker in low for marker in ("git apply", "patch -p", "apply_patch", "sh ", "bash ", "python "))


def _normalize(text: str) -> str:
    out = str(text or "").lower().strip()
    repl = {
        "ı": "i",
        "ğ": "g",
        "ü": "u",
        "ş": "s",
        "ö": "o",
        "ç": "c",
    }
    for src, dst in repl.items():
        out = out.replace(src, dst)
    out = re.sub(r"[^a-z0-9_./~-]+", " ", out)
    return " ".join(out.split())
