from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PATCH_RECOVERY_EVENT_VERSION = "v0"
DEFAULT_PATCH_RECOVERY_EVENT_PATH = Path(".ayex/patch_recovery_events.jsonl")
ALLOWED_RECOVERY_EVENT_STATUSES = {"planned", "restored", "failed", "manual_review_required"}
_SHA256_PATTERN = re.compile(r"^[a-f0-9]{64}$")


class PatchRecoveryEventError(ValueError):
    pass


def patch_recovery_event_path(path: str | Path = DEFAULT_PATCH_RECOVERY_EVENT_PATH) -> Path:
    return Path(path)


def build_patch_recovery_event(
    *,
    recovery_id: str,
    status: str,
    patch_id: str,
    apply_id: str,
    original_approval_id: str,
    target_path: str,
    backup_manifest_path: str,
    backup_path: str,
    backup_sha256: str,
    expected_current_hash: str,
    before_restore_sha256: str,
    restored_sha256: str,
    pre_restore_backup_path: str,
    pre_restore_backup_sha256: str,
    restored_from_apply_event_status: str,
    operator_reason: str = "",
    dry_run: bool = True,
    project_root_confined: bool = True,
    symlink_safe: bool = True,
    secret_path: bool = False,
    single_file: bool = True,
    error_code: str = "",
    error_message: str = "",
    proposal_mutated: bool = False,
    original_apply_event_mutated: bool = False,
    ts: datetime | None = None,
) -> dict:
    if status not in ALLOWED_RECOVERY_EVENT_STATUSES:
        raise PatchRecoveryEventError("recovery_event_status_invalid")
    if proposal_mutated is not False:
        raise PatchRecoveryEventError("proposal_mutated_must_be_false")
    if original_apply_event_mutated is not False:
        raise PatchRecoveryEventError("original_apply_event_mutated_must_be_false")
    _require_id("recovery_id", recovery_id, prefix="recovery_")
    _require_id("patch_id", patch_id, prefix="patch_")
    _require_id("apply_id", apply_id, prefix="apply_")
    _require_id("original_approval_id", original_approval_id, prefix="appr_")
    _require_relative_path(target_path)
    if not str(backup_manifest_path or "") or not str(backup_path or ""):
        raise PatchRecoveryEventError("backup_paths_required")
    for name, value in (
        ("backup_sha256", backup_sha256),
        ("expected_current_hash", expected_current_hash),
        ("before_restore_sha256", before_restore_sha256),
        ("restored_sha256", restored_sha256),
        ("pre_restore_backup_sha256", pre_restore_backup_sha256),
    ):
        _require_sha(name, value)
    return {
        "recovery_event_version": PATCH_RECOVERY_EVENT_VERSION,
        "recovery_id": str(recovery_id),
        "ts": _iso(ts or datetime.now(timezone.utc)),
        "status": str(status),
        "patch_id": str(patch_id),
        "apply_id": str(apply_id),
        "original_approval_id": str(original_approval_id),
        "target_path": str(target_path),
        "backup_manifest_path": str(backup_manifest_path),
        "backup_path": str(backup_path),
        "backup_sha256": str(backup_sha256),
        "expected_current_hash": str(expected_current_hash),
        "before_restore_sha256": str(before_restore_sha256),
        "restored_sha256": str(restored_sha256),
        "pre_restore_backup_path": str(pre_restore_backup_path),
        "pre_restore_backup_sha256": str(pre_restore_backup_sha256),
        "restored_from_apply_event_status": str(restored_from_apply_event_status),
        "operator_reason": str(operator_reason or ""),
        "dry_run": bool(dry_run),
        "project_root_confined": bool(project_root_confined),
        "symlink_safe": bool(symlink_safe),
        "secret_path": bool(secret_path),
        "single_file": bool(single_file),
        "error_code": str(error_code or ""),
        "error_message": str(error_message or ""),
        "proposal_mutated": False,
        "original_apply_event_mutated": False,
    }


def summarize_patch_recovery_event(event: dict) -> dict:
    return {
        "recovery_event_version": str(event.get("recovery_event_version") or ""),
        "recovery_id": str(event.get("recovery_id") or ""),
        "ts": str(event.get("ts") or ""),
        "status": str(event.get("status") or ""),
        "patch_id": str(event.get("patch_id") or ""),
        "apply_id": str(event.get("apply_id") or ""),
        "original_approval_id": str(event.get("original_approval_id") or ""),
        "target_path": _display_path(event.get("target_path")),
        "backup_manifest_path": _display_path(event.get("backup_manifest_path")),
        "backup_path": _display_path(event.get("backup_path")),
        "backup_sha256": str(event.get("backup_sha256") or ""),
        "expected_current_hash": str(event.get("expected_current_hash") or ""),
        "before_restore_sha256": str(event.get("before_restore_sha256") or ""),
        "restored_sha256": str(event.get("restored_sha256") or ""),
        "pre_restore_backup_path": _display_path(event.get("pre_restore_backup_path")),
        "pre_restore_backup_sha256": str(event.get("pre_restore_backup_sha256") or ""),
        "restored_from_apply_event_status": str(event.get("restored_from_apply_event_status") or ""),
        "operator_reason": str(event.get("operator_reason") or ""),
        "dry_run": bool(event.get("dry_run", False)),
        "project_root_confined": bool(event.get("project_root_confined", False)),
        "symlink_safe": bool(event.get("symlink_safe", False)),
        "secret_path": bool(event.get("secret_path", False)),
        "single_file": bool(event.get("single_file", False)),
        "error_code": str(event.get("error_code") or ""),
        "error_message": str(event.get("error_message") or ""),
        "proposal_mutated": bool(event.get("proposal_mutated", False)),
        "original_apply_event_mutated": bool(event.get("original_apply_event_mutated", False)),
    }


def validate_patch_recovery_event(event: dict) -> None:
    if not isinstance(event, dict):
        raise PatchRecoveryEventError("recovery_event_not_dict")
    if event.get("recovery_event_version") != PATCH_RECOVERY_EVENT_VERSION:
        raise PatchRecoveryEventError("recovery_event_version_invalid")
    if event.get("status") not in ALLOWED_RECOVERY_EVENT_STATUSES:
        raise PatchRecoveryEventError("recovery_event_status_invalid")
    if event.get("proposal_mutated") is not False:
        raise PatchRecoveryEventError("proposal_mutated_must_be_false")
    if event.get("original_apply_event_mutated") is not False:
        raise PatchRecoveryEventError("original_apply_event_mutated_must_be_false")
    _require_id("recovery_id", str(event.get("recovery_id") or ""), prefix="recovery_")
    _require_id("patch_id", str(event.get("patch_id") or ""), prefix="patch_")
    _require_id("apply_id", str(event.get("apply_id") or ""), prefix="apply_")
    _require_id("original_approval_id", str(event.get("original_approval_id") or ""), prefix="appr_")
    _require_relative_path(str(event.get("target_path") or ""))
    if not str(event.get("backup_manifest_path") or "") or not str(event.get("backup_path") or ""):
        raise PatchRecoveryEventError("backup_paths_required")
    for key in (
        "backup_sha256",
        "expected_current_hash",
        "before_restore_sha256",
        "restored_sha256",
        "pre_restore_backup_sha256",
    ):
        _require_sha(key, str(event.get(key) or ""))


def append_patch_recovery_event(path: str | Path, event: dict) -> None:
    validate_patch_recovery_event(event)
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(_jsonable(event), ensure_ascii=False, sort_keys=True) + "\n")


def read_recent_patch_recovery_events(path: str | Path = DEFAULT_PATCH_RECOVERY_EVENT_PATH, *, limit: int = 20) -> list[dict]:
    target = Path(path)
    if not target.exists():
        return []
    events: list[dict] = []
    for line in target.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict):
            events.append(event)
    return list(reversed(events[-max(0, int(limit)) :]))


def _require_id(name: str, value: str, *, prefix: str) -> None:
    if not str(value or "").startswith(prefix):
        raise PatchRecoveryEventError(f"{name}_invalid")


def _require_sha(name: str, value: str) -> None:
    if not _SHA256_PATTERN.fullmatch(str(value or "")):
        raise PatchRecoveryEventError(f"{name}_invalid")


def _require_relative_path(path: str) -> None:
    value = str(path or "")
    if not value:
        raise PatchRecoveryEventError("target_path_missing")
    candidate = Path(value)
    if candidate.is_absolute() or any(part == ".." for part in candidate.parts):
        raise PatchRecoveryEventError("target_path_not_relative")


def _display_path(value: Any) -> str:
    raw = str(value or "")
    if Path(raw).is_absolute():
        return "[absolute_path_redacted]"
    return raw


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, Path):
        return str(value)
    return value
