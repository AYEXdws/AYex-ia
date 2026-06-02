#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.src.actions.patch_recovery_events import append_patch_recovery_event
from backend.src.actions.patch_recovery_events import build_patch_recovery_event
from scripts.plan_patch_restore import build_restore_plan


RESTORE_CLI_VERSION = "v0"
DEFAULT_PROJECT_ROOT = Path(".")
DEFAULT_BACKUP_ROOT = Path(".ayex/patch_backups")
DEFAULT_EVENT_PATH = Path(".ayex/patch_apply_events.jsonl")
DEFAULT_RECOVERY_EVENT_PATH = Path(".ayex/patch_recovery_events.jsonl")
DEFAULT_PRE_RESTORE_BACKUP_ROOT = Path(".ayex/patch_recovery_backups")


def run_restore(
    *,
    patch_id: str = "",
    apply_id: str = "",
    manifest_path: str | Path = "",
    expected_current_hash: str = "",
    reason: str = "",
    apply: bool = False,
    json_output: bool = False,
    project_root: str | Path = DEFAULT_PROJECT_ROOT,
    backup_root: str | Path = DEFAULT_BACKUP_ROOT,
    event_path: str | Path = DEFAULT_EVENT_PATH,
    recovery_event_path: str | Path = DEFAULT_RECOVERY_EVENT_PATH,
    pre_restore_backup_root: str | Path = DEFAULT_PRE_RESTORE_BACKUP_ROOT,
) -> dict:
    project = Path(project_root)
    plan_data = build_restore_plan(
        patch_id=patch_id,
        apply_id=apply_id,
        manifest_path=manifest_path,
        expected_current_hash=expected_current_hash,
        reason=reason,
        project_root=project,
        backup_root=backup_root,
        event_path=event_path,
    )
    plan = _dict(plan_data.get("plan"))
    issues = list(plan_data.get("issues") or [])
    recovery: dict[str, Any] = {
        "recovery_id": "",
        "recovery_event_path": _display_path(_resolve_relative(DEFAULT_RECOVERY_EVENT_PATH if recovery_event_path == DEFAULT_RECOVERY_EVENT_PATH else recovery_event_path, project), project),
        "pre_restore_backup_path": "",
        "pre_restore_backup_sha256": "",
        "before_restore_sha256": str(plan.get("current_target_sha256") or ""),
        "restored_sha256": "",
    }
    result = {
        "ok": False,
        "restore_cli_version": RESTORE_CLI_VERSION,
        "read_only": not bool(apply),
        "dry_run": not bool(apply),
        "restored": False,
        "manual_review_required": False,
        "recovery_event_appended": False,
        "pre_restore_backup_created": False,
        "pre_restore_backup_verified": False,
        "target_write_completed": False,
        "restored_hash_verified": False,
        "plan": plan,
        "recovery": recovery,
        "issues": issues,
    }

    if not apply:
        result["ok"] = bool(plan_data.get("safe_to_restore"))
        result["plan"]["would_write_target"] = False
        result["plan"]["would_create_pre_restore_backup"] = False
        result["plan"]["would_append_recovery_event"] = False
        return result

    if not apply_id:
        _add_issue(result, "critical", "apply_id_required", "Actual restore requires exact --apply-id.")
        return result
    if not expected_current_hash:
        _add_issue(result, "critical", "expected_current_hash_required", "Actual restore requires --expected-current-hash.")
        return result
    if not plan_data.get("safe_to_restore"):
        return result

    target_path = str(plan.get("target_path") or "")
    backup_path = str(plan.get("backup_path") or "")
    target = _safe_project_path(target_path, project)
    backup = _safe_project_path(backup_path, project)
    if target is None or backup is None:
        _add_issue(result, "critical", "path_scope_invalid", "Target or backup path is outside project scope.")
        return result
    if target.is_symlink():
        _add_issue(result, "critical", "target_symlink_rejected", "Target symlink restore is rejected.")
        return result

    try:
        current_bytes = target.read_bytes()
        backup_bytes = backup.read_bytes()
    except OSError as exc:
        _add_issue(result, "critical", "read_failed", f"Restore input read failed: {exc}")
        return result

    if _looks_binary(current_bytes) or _looks_binary(backup_bytes):
        _add_issue(result, "critical", "binary_restore_rejected", "Binary target or backup restore is rejected.")
        return result

    current_sha = _sha256_bytes(current_bytes)
    if current_sha != expected_current_hash:
        _add_issue(result, "critical", "expected_current_hash_mismatch", "Current target hash does not match expected current hash.")
        return result
    recovery["before_restore_sha256"] = current_sha

    restore_to_sha = str(plan.get("restore_to_sha256") or "")
    backup_sha = _sha256_bytes(backup_bytes)
    if backup_sha != restore_to_sha:
        _add_issue(result, "critical", "backup_hash_mismatch", "Backup content hash does not match restore hash.")
        return result

    recovery_id = generate_recovery_id()
    recovery["recovery_id"] = recovery_id
    pre_restore_path = _pre_restore_backup_path(
        project=project,
        root=Path(pre_restore_backup_root),
        patch_id=str(plan.get("patch_id") or ""),
        apply_id=str(plan.get("apply_id") or ""),
        recovery_id=recovery_id,
    )
    recovery["pre_restore_backup_path"] = _display_path(pre_restore_path, project)

    try:
        pre_restore_path.parent.mkdir(parents=True, exist_ok=True)
        _write_bytes_fsync(pre_restore_path, current_bytes)
    except OSError as exc:
        _add_issue(result, "critical", "pre_restore_backup_failed", f"Pre-restore backup failed: {exc}")
        return result

    result["pre_restore_backup_created"] = True
    pre_restore_sha = hash_file(pre_restore_path)
    recovery["pre_restore_backup_sha256"] = pre_restore_sha
    if pre_restore_sha != current_sha:
        _add_issue(result, "critical", "pre_restore_backup_hash_mismatch", "Pre-restore backup hash does not match current target hash.")
        return result
    result["pre_restore_backup_verified"] = True

    temp_path = target.with_name(f".{target.name}.ayex_restore_tmp_{recovery_id}")
    try:
        _write_bytes_fsync(temp_path, backup_bytes)
        try:
            os.chmod(temp_path, target.stat().st_mode & 0o777)
        except OSError:
            pass
        os.replace(temp_path, target)
    except OSError as exc:
        _cleanup_temp(temp_path)
        _add_issue(result, "critical", "atomic_restore_failed", f"Atomic restore failed: {exc}")
        return result

    result["target_write_completed"] = True
    final_sha = hash_file(target)
    recovery["restored_sha256"] = final_sha
    if final_sha != restore_to_sha:
        result["manual_review_required"] = True
        _add_issue(result, "critical", "restored_hash_mismatch", "Restored target hash does not match backup hash.")
        _append_recovery_event_best_effort(result, plan, recovery, reason, recovery_event_path, status="manual_review_required", error_code="restored_hash_mismatch")
        return result

    result["restored_hash_verified"] = True
    appended = _append_recovery_event_best_effort(result, plan, recovery, reason, recovery_event_path, status="restored")
    if not appended:
        result["manual_review_required"] = True
        return result

    result["ok"] = True
    result["restored"] = True
    return result


def render_table(data: dict) -> str:
    plan = _dict(data.get("plan"))
    recovery = _dict(data.get("recovery"))
    if data.get("manual_review_required"):
        head = "RESTORE MANUAL REVIEW REQUIRED: target/write state may need inspection."
    elif data.get("restored"):
        head = "RESTORE OK: target restored and recovery event appended."
    elif data.get("dry_run") and data.get("ok"):
        head = "RESTORE DRY-RUN OK: safe plan. No files were changed."
    else:
        head = f"RESTORE BLOCKED: {len(data.get('issues') or [])} issue(s). No files were changed."
    lines = [
        head,
        (
            f"patch_id={plan.get('patch_id') or '-'} "
            f"apply_id={plan.get('apply_id') or '-'} "
            f"target={plan.get('target_path') or '-'} "
            f"before={_short_hash(recovery.get('before_restore_sha256')) or '-'} "
            f"restored={_short_hash(recovery.get('restored_sha256')) or _short_hash(plan.get('restore_to_sha256')) or '-'}"
        ),
    ]
    for issue in data.get("issues") or []:
        lines.append(f"[{issue.get('severity')}] {issue.get('name')} - {issue.get('message')}")
    return "\n".join(lines)


def render_json(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Conservative CLI restore from AYEX-IA patch backup.")
    parser.add_argument("--patch-id", default="")
    parser.add_argument("--apply-id", default="")
    parser.add_argument("--manifest-path", default="")
    parser.add_argument("--expected-current-hash", default="")
    parser.add_argument("--reason", default="")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--project-root", default=str(DEFAULT_PROJECT_ROOT))
    parser.add_argument("--backup-root", default=str(DEFAULT_BACKUP_ROOT))
    parser.add_argument("--event-path", default=str(DEFAULT_EVENT_PATH))
    parser.add_argument("--recovery-event-path", default=str(DEFAULT_RECOVERY_EVENT_PATH))
    parser.add_argument("--pre-restore-backup-root", default=str(DEFAULT_PRE_RESTORE_BACKUP_ROOT))
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    try:
        args = parse_args(argv)
        data = run_restore(
            patch_id=args.patch_id,
            apply_id=args.apply_id,
            manifest_path=args.manifest_path,
            expected_current_hash=args.expected_current_hash,
            reason=args.reason,
            apply=args.apply,
            json_output=args.json,
            project_root=args.project_root,
            backup_root=args.backup_root,
            event_path=args.event_path,
            recovery_event_path=args.recovery_event_path,
            pre_restore_backup_root=args.pre_restore_backup_root,
        )
        print(render_json(data) if args.json else render_table(data))
        if data.get("ok"):
            return 0
        return 1
    except Exception as exc:  # pragma: no cover - defensive CLI guard.
        print(json.dumps({"ok": False, "restore_cli_version": RESTORE_CLI_VERSION, "error": str(exc)}, ensure_ascii=False, sort_keys=True))
        return 2


def generate_recovery_id(now: datetime | None = None) -> str:
    value = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).replace(microsecond=0)
    stamp = value.strftime("%Y%m%dT%H%M%SZ")
    return f"recovery_{stamp}_{secrets.token_hex(4)}"


def hash_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _append_recovery_event_best_effort(
    result: dict,
    plan: dict,
    recovery: dict,
    reason: str,
    recovery_event_path: str | Path,
    *,
    status: str,
    error_code: str = "",
) -> bool:
    try:
        event = build_patch_recovery_event(
            recovery_id=str(recovery.get("recovery_id") or ""),
            status=status,
            patch_id=str(plan.get("patch_id") or ""),
            apply_id=str(plan.get("apply_id") or ""),
            original_approval_id=str(plan.get("original_approval_id") or ""),
            target_path=str(plan.get("target_path") or ""),
            backup_manifest_path=str(plan.get("backup_manifest_path") or ""),
            backup_path=str(plan.get("backup_path") or ""),
            backup_sha256=str(plan.get("restore_to_sha256") or ""),
            expected_current_hash=str(plan.get("expected_current_hash") or ""),
            before_restore_sha256=str(recovery.get("before_restore_sha256") or ""),
            restored_sha256=str(recovery.get("restored_sha256") or ""),
            pre_restore_backup_path=str(recovery.get("pre_restore_backup_path") or ""),
            pre_restore_backup_sha256=str(recovery.get("pre_restore_backup_sha256") or ""),
            restored_from_apply_event_status="applied",
            operator_reason=reason,
            dry_run=False,
            project_root_confined=True,
            symlink_safe=True,
            secret_path=False,
            single_file=True,
            error_code=error_code,
            error_message="",
        )
        append_patch_recovery_event(recovery_event_path, event)
    except Exception as exc:
        result["recovery_event_appended"] = False
        _add_issue(result, "critical", "recovery_event_append_failed", f"Recovery event append failed: {exc}")
        return False
    result["recovery_event_appended"] = True
    return True


def _pre_restore_backup_path(*, project: Path, root: Path, patch_id: str, apply_id: str, recovery_id: str) -> Path:
    base = root if root.is_absolute() else project / root
    return base / patch_id / apply_id / recovery_id / "pre_restore_target.backup"


def _write_bytes_fsync(path: Path, data: bytes) -> None:
    with path.open("wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _looks_binary(data: bytes) -> bool:
    return b"\x00" in data


def _safe_project_path(value: str, project_root: Path) -> Path | None:
    if not value:
        return None
    path = Path(value)
    if path.is_absolute() or ".." in path.parts:
        return None
    candidate = project_root / path
    try:
        resolved_root = project_root.resolve()
        resolved = candidate.resolve(strict=False)
    except OSError:
        return None
    if resolved == resolved_root or resolved_root in resolved.parents:
        return resolved
    return None


def _resolve_relative(value: str | Path, project_root: Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else project_root / path


def _display_path(path: str | Path, project_root: Path) -> str:
    try:
        return str(Path(path).resolve(strict=False).relative_to(project_root.resolve()))
    except (OSError, ValueError):
        return "[path_redacted]"


def _add_issue(result: dict, severity: str, name: str, message: str) -> None:
    result.setdefault("issues", []).append({"severity": severity, "name": name, "message": message})
    result["ok"] = False


def _cleanup_temp(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


def _short_hash(value: Any) -> str:
    return str(value or "")[:8]


def _dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


if __name__ == "__main__":
    raise SystemExit(main())
