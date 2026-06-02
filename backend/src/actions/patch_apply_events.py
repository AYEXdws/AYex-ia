from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PATCH_APPLY_EVENT_VERSION = "v0"
DEFAULT_PATCH_APPLY_EVENT_PATH = Path(".ayex/patch_apply_events.jsonl")
ALLOWED_APPLY_EVENT_STATUSES = {"applied", "already_applied", "failed", "manual_review_required"}
_SHA256_PATTERN = re.compile(r"^[a-f0-9]{64}$")


class PatchApplyEventError(ValueError):
    pass


def patch_apply_event_path(path: str | Path = DEFAULT_PATCH_APPLY_EVENT_PATH) -> Path:
    return Path(path)


def build_patch_apply_event(
    *,
    apply_id: str,
    status: str,
    patch_id: str,
    approval_id: str,
    patch_sha256: str,
    apply_payload_sha256: str,
    target_path: str,
    base_sha256: str,
    before_sha256: str,
    after_sha256_expected: str,
    after_sha256_actual: str,
    backup_manifest_path: str,
    backup_path: str,
    backup_sha256: str,
    approval_marked_used: bool,
    dry_run: bool = False,
    ts: datetime | None = None,
    proposal_mutated: bool = False,
) -> dict:
    if status not in ALLOWED_APPLY_EVENT_STATUSES:
        raise PatchApplyEventError("apply_event_status_invalid")
    if proposal_mutated is not False:
        raise PatchApplyEventError("proposal_mutated_must_be_false")
    _require_id("apply_id", apply_id, prefix="apply_")
    _require_id("patch_id", patch_id, prefix="patch_")
    _require_id("approval_id", approval_id, prefix="appr_")
    for name, value in (
        ("patch_sha256", patch_sha256),
        ("apply_payload_sha256", apply_payload_sha256),
        ("base_sha256", base_sha256),
        ("before_sha256", before_sha256),
        ("after_sha256_expected", after_sha256_expected),
        ("after_sha256_actual", after_sha256_actual),
        ("backup_sha256", backup_sha256),
    ):
        _require_sha(name, value)
    _require_relative_path(target_path)
    if not str(backup_manifest_path or "") or not str(backup_path or ""):
        raise PatchApplyEventError("backup_paths_required")
    return {
        "patch_apply_event_version": PATCH_APPLY_EVENT_VERSION,
        "apply_id": str(apply_id),
        "ts": _iso(ts or datetime.now(timezone.utc)),
        "status": str(status),
        "patch_id": str(patch_id),
        "approval_id": str(approval_id),
        "patch_sha256": str(patch_sha256),
        "apply_payload_sha256": str(apply_payload_sha256),
        "target": {
            "path": str(target_path),
            "base_sha256": str(base_sha256),
            "before_sha256": str(before_sha256),
            "after_sha256_expected": str(after_sha256_expected),
            "after_sha256_actual": str(after_sha256_actual),
        },
        "backup": {
            "manifest_path": str(backup_manifest_path),
            "backup_path": str(backup_path),
            "backup_sha256": str(backup_sha256),
        },
        "approval": {
            "marked_used": bool(approval_marked_used),
        },
        "proposal_mutated": False,
        "dry_run": bool(dry_run),
    }


def summarize_patch_apply_event(event: dict) -> dict:
    target = event.get("target") if isinstance(event.get("target"), dict) else {}
    backup = event.get("backup") if isinstance(event.get("backup"), dict) else {}
    approval = event.get("approval") if isinstance(event.get("approval"), dict) else {}
    return {
        "patch_apply_event_version": str(event.get("patch_apply_event_version") or ""),
        "apply_id": str(event.get("apply_id") or ""),
        "status": str(event.get("status") or ""),
        "patch_id": str(event.get("patch_id") or ""),
        "approval_id": str(event.get("approval_id") or ""),
        "patch_sha256": str(event.get("patch_sha256") or ""),
        "apply_payload_sha256": str(event.get("apply_payload_sha256") or ""),
        "target_path": str(target.get("path") or ""),
        "before_sha256": str(target.get("before_sha256") or ""),
        "after_sha256_actual": str(target.get("after_sha256_actual") or ""),
        "backup_manifest_path": str(backup.get("manifest_path") or ""),
        "backup_sha256": str(backup.get("backup_sha256") or ""),
        "approval_marked_used": bool(approval.get("marked_used", False)),
        "proposal_mutated": bool(event.get("proposal_mutated", False)),
        "dry_run": bool(event.get("dry_run", False)),
    }


def append_patch_apply_event(path: str | Path, event: dict) -> None:
    _validate_event(event)
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(_jsonable(event), ensure_ascii=False, sort_keys=True) + "\n")


def read_recent_patch_apply_events(path: str | Path = DEFAULT_PATCH_APPLY_EVENT_PATH, *, limit: int = 20) -> list[dict]:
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


def _validate_event(event: dict) -> None:
    if not isinstance(event, dict):
        raise PatchApplyEventError("apply_event_not_dict")
    if event.get("patch_apply_event_version") != PATCH_APPLY_EVENT_VERSION:
        raise PatchApplyEventError("apply_event_version_invalid")
    if event.get("status") not in ALLOWED_APPLY_EVENT_STATUSES:
        raise PatchApplyEventError("apply_event_status_invalid")
    if event.get("proposal_mutated") is not False:
        raise PatchApplyEventError("proposal_mutated_must_be_false")
    _require_id("apply_id", str(event.get("apply_id") or ""), prefix="apply_")
    _require_id("patch_id", str(event.get("patch_id") or ""), prefix="patch_")
    _require_id("approval_id", str(event.get("approval_id") or ""), prefix="appr_")
    for key in ("patch_sha256", "apply_payload_sha256"):
        _require_sha(key, str(event.get(key) or ""))
    target = event.get("target") if isinstance(event.get("target"), dict) else {}
    backup = event.get("backup") if isinstance(event.get("backup"), dict) else {}
    _require_relative_path(str(target.get("path") or ""))
    for key in ("base_sha256", "before_sha256", "after_sha256_expected", "after_sha256_actual"):
        _require_sha(f"target.{key}", str(target.get(key) or ""))
    _require_sha("backup.backup_sha256", str(backup.get("backup_sha256") or ""))
    if not str(backup.get("manifest_path") or "") or not str(backup.get("backup_path") or ""):
        raise PatchApplyEventError("backup_paths_required")


def _require_id(name: str, value: str, *, prefix: str) -> None:
    if not str(value or "").startswith(prefix):
        raise PatchApplyEventError(f"{name}_invalid")


def _require_sha(name: str, value: str) -> None:
    if not _SHA256_PATTERN.fullmatch(str(value or "")):
        raise PatchApplyEventError(f"{name}_invalid")


def _require_relative_path(path: str) -> None:
    value = str(path or "")
    if not value:
        raise PatchApplyEventError("target_path_missing")
    candidate = Path(value)
    if candidate.is_absolute() or any(part == ".." for part in candidate.parts):
        raise PatchApplyEventError("target_path_not_relative")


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
