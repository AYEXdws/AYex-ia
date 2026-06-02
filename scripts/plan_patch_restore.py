#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


RESTORE_PLANNER_VERSION = "v0"
DEFAULT_BACKUP_ROOT = Path(".ayex/patch_backups")
DEFAULT_EVENT_PATH = Path(".ayex/patch_apply_events.jsonl")
DEFAULT_PROJECT_ROOT = Path(".")


def build_restore_plan(
    *,
    patch_id: str = "",
    apply_id: str = "",
    manifest_path: str | Path = "",
    expected_current_hash: str = "",
    reason: str = "",
    project_root: str | Path = DEFAULT_PROJECT_ROOT,
    backup_root: str | Path = DEFAULT_BACKUP_ROOT,
    event_path: str | Path = DEFAULT_EVENT_PATH,
) -> dict:
    project = Path(project_root)
    checks: list[dict] = []
    resolved_manifest = _resolve_manifest_path(
        patch_id=patch_id,
        apply_id=apply_id,
        manifest_path=manifest_path,
        project_root=project,
        backup_root=Path(backup_root),
    )
    manifest, manifest_loaded = _load_manifest(resolved_manifest, checks)

    manifest_patch_id = str(manifest.get("patch_id") or patch_id or "")
    manifest_apply_id = str(manifest.get("apply_id") or apply_id or "")
    target = _dict(manifest.get("target"))
    backup = _dict(manifest.get("backup"))
    safety = _dict(manifest.get("safety"))
    target_path = str(target.get("path") or "")
    backup_path = str(backup.get("path") or "")
    backup_sha256 = str(backup.get("sha256") or "")
    current_target_sha256 = ""

    _check(
        checks,
        "manifest_exists",
        manifest_loaded,
        "Backup manifest exists and is valid JSON.",
        "Backup manifest is missing or invalid.",
    )
    if manifest_loaded:
        _check(checks, "project_root_confined", safety.get("project_root_confined") is True, "Manifest is project-root confined.", "Manifest is not project-root confined.")
        _check(checks, "single_file", safety.get("single_file") is True, "Manifest is single-file.", "Manifest is not single-file.")
        _check(checks, "symlink_safe", safety.get("symlink_safe") is True, "Manifest symlink safety is true.", "Manifest symlink safety is false.")
        _check(checks, "secret_path", safety.get("secret_path") is False, "Manifest target is not secret.", "Manifest target is marked secret.")

    backup_file = _safe_project_path(backup_path, project)
    backup_file_exists = bool(backup_file and backup_file.exists())
    _check(checks, "backup_file_exists", backup_file_exists, "Backup file exists.", "Backup file is missing.")
    if backup_file_exists:
        actual_backup_sha = hash_file(backup_file)
        _check(
            checks,
            "backup_hash_matches_manifest",
            bool(backup_sha256 and actual_backup_sha == backup_sha256),
            "Backup file hash matches manifest.",
            "Backup file hash does not match manifest.",
        )

    target_safe = _safe_relative_path(target_path)
    target_file = _safe_project_path(target_path, project) if target_safe else None
    _check(checks, "target_path_safe", target_safe and target_file is not None, "Target path is project-root relative.", "Target path is unsafe or outside project root.")

    target_exists = bool(target_file and target_file.exists())
    _check(checks, "target_exists", target_exists, "Current target exists.", "Current target is missing.")
    if target_exists and target_file is not None:
        current_target_sha256 = hash_file(target_file)
        if expected_current_hash:
            _check(
                checks,
                "expected_current_hash_matches",
                current_target_sha256 == expected_current_hash,
                "Expected current hash matches current target.",
                "Expected current hash does not match current target.",
            )

    events, malformed_events, event_file_exists = _load_apply_events(event_path)
    _check(checks, "apply_event_file_read", event_file_exists, "Apply event file was read.", "Apply event file is missing.")
    if malformed_events:
        _add_check(checks, "apply_event_jsonl_valid", False, "critical", f"{malformed_events} malformed apply event line(s) were skipped.")
    apply_event = _find_apply_event(events, manifest_patch_id, manifest_apply_id)
    _check(checks, "apply_event_exists", apply_event is not None, "Associated apply event exists.", "Associated apply event is missing.")
    if apply_event is not None:
        event_target = _dict(apply_event.get("target"))
        event_backup = _dict(apply_event.get("backup"))
        event_status = str(apply_event.get("status") or "")
        event_manifest_path = str(event_backup.get("manifest_path") or "")
        event_after_sha = str(event_target.get("after_sha256_actual") or "")
        _check(checks, "apply_event_status_applied", event_status == "applied", "Apply event status is applied.", "Apply event status is not applied.")
        _check(
            checks,
            "apply_event_manifest_path_matches",
            _same_path(event_manifest_path, resolved_manifest, project),
            "Apply event manifest path matches backup manifest.",
            "Apply event manifest path does not match backup manifest.",
        )
        if current_target_sha256:
            _check(
                checks,
                "current_hash_matches_apply_event_after",
                bool(event_after_sha and current_target_sha256 == event_after_sha),
                "Current target hash matches apply event after hash.",
                "Current target hash does not match apply event after hash.",
            )

    _check(
        checks,
        "restored_hash_known",
        bool(backup_sha256),
        "Restore hash is available from backup manifest.",
        "Restore hash is missing from backup manifest.",
    )

    issues = [check for check in checks if not check.get("ok")]
    safe_to_restore = not issues
    plan = {
        "patch_id": manifest_patch_id,
        "apply_id": manifest_apply_id,
        "original_approval_id": str(manifest.get("approval_id") or ""),
        "target_path": target_path,
        "backup_manifest_path": _display_path(resolved_manifest, project),
        "backup_path": backup_path,
        "expected_current_hash": expected_current_hash,
        "current_target_sha256": current_target_sha256,
        "restore_to_sha256": backup_sha256,
        "pre_restore_backup_required": True,
        "would_write_target": False,
        "would_create_recovery_event": False,
        "dry_run": True,
    }
    return {
        "ok": safe_to_restore,
        "read_only": True,
        "restore_planner_version": RESTORE_PLANNER_VERSION,
        "safe_to_restore": safe_to_restore,
        "requires_manual_review": bool(issues),
        "reason": reason,
        "plan": plan,
        "checks": checks,
        "issues": issues,
    }


def render_table(data: dict) -> str:
    plan = _dict(data.get("plan"))
    current = _short_hash(plan.get("current_target_sha256"))
    restore = _short_hash(plan.get("restore_to_sha256"))
    head = (
        "RESTORE PLAN OK: safe to restore in dry-run only. No files were changed."
        if data.get("safe_to_restore")
        else f"RESTORE PLAN BLOCKED: {len(data.get('issues') or [])} issue(s). No files were changed."
    )
    lines = [
        head,
        (
            f"patch_id={plan.get('patch_id') or '-'} "
            f"apply_id={plan.get('apply_id') or '-'} "
            f"target={plan.get('target_path') or '-'} "
            f"current={current or '-'} "
            f"restore={restore or '-'}"
        ),
    ]
    for issue in data.get("issues") or []:
        lines.append(f"[{issue.get('severity')}] {issue.get('name')} - {issue.get('message')}")
    return "\n".join(lines)


def render_json(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Read-only restore planner for AYEX-IA patch backups.")
    parser.add_argument("--patch-id", default="")
    parser.add_argument("--apply-id", default="")
    parser.add_argument("--manifest-path", default="")
    parser.add_argument("--expected-current-hash", default="")
    parser.add_argument("--reason", default="")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--project-root", default=str(DEFAULT_PROJECT_ROOT))
    parser.add_argument("--backup-root", default=str(DEFAULT_BACKUP_ROOT))
    parser.add_argument("--event-path", default=str(DEFAULT_EVENT_PATH))
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    try:
        args = parse_args(argv)
        data = build_restore_plan(
            patch_id=args.patch_id,
            apply_id=args.apply_id,
            manifest_path=args.manifest_path,
            expected_current_hash=args.expected_current_hash,
            reason=args.reason,
            project_root=args.project_root,
            backup_root=args.backup_root,
            event_path=args.event_path,
        )
        print(render_json(data) if args.json else render_table(data))
        return 0 if data.get("safe_to_restore") else 1
    except Exception as exc:  # pragma: no cover - defensive CLI guard.
        print(json.dumps({"ok": False, "read_only": True, "error": str(exc)}, ensure_ascii=False, sort_keys=True))
        return 2


def _resolve_manifest_path(
    *,
    patch_id: str,
    apply_id: str,
    manifest_path: str | Path,
    project_root: Path,
    backup_root: Path,
) -> Path:
    if manifest_path:
        raw = Path(manifest_path)
        return raw if raw.is_absolute() else project_root / raw
    if patch_id and apply_id:
        root = backup_root if backup_root.is_absolute() else project_root / backup_root
        return root / patch_id / apply_id / "backup_manifest.json"
    return project_root / "__missing_manifest_path__"


def _load_manifest(path: Path, checks: list[dict]) -> tuple[dict, bool]:
    try:
        row = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}, False
    except (OSError, json.JSONDecodeError):
        _add_check(checks, "manifest_json_valid", False, "critical", "Backup manifest is malformed or unreadable.")
        return {}, False
    if not isinstance(row, dict):
        _add_check(checks, "manifest_json_valid", False, "critical", "Backup manifest is not a JSON object.")
        return {}, False
    return row, True


def _load_apply_events(path: str | Path) -> tuple[list[dict], int, bool]:
    target = Path(path)
    if not target.exists():
        return [], 0, False
    rows: list[dict] = []
    malformed = 0
    for line in target.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            malformed += 1
            continue
        if isinstance(row, dict):
            rows.append(row)
        else:
            malformed += 1
    return rows, malformed, True


def _find_apply_event(events: list[dict], patch_id: str, apply_id: str) -> dict | None:
    for event in events:
        if event.get("patch_id") == patch_id and event.get("apply_id") == apply_id:
            return event
    return None


def _check(checks: list[dict], name: str, ok: bool, ok_message: str, fail_message: str, severity: str = "critical") -> None:
    _add_check(checks, name, ok, severity, ok_message if ok else fail_message)


def _add_check(checks: list[dict], name: str, ok: bool, severity: str, message: str) -> None:
    checks.append({"name": name, "ok": bool(ok), "severity": severity, "message": message})


def hash_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_relative_path(value: str) -> bool:
    path = Path(value)
    return bool(value and not path.is_absolute() and ".." not in path.parts)


def _safe_project_path(value: str, project_root: Path) -> Path | None:
    if not value:
        return None
    path = Path(value)
    candidate = path if path.is_absolute() else project_root / path
    try:
        resolved_root = project_root.resolve()
        resolved = candidate.resolve(strict=False)
    except OSError:
        return None
    if resolved == resolved_root or resolved_root in resolved.parents:
        return resolved
    return None


def _same_path(value: str, expected: Path, project_root: Path) -> bool:
    actual = _safe_project_path(value, project_root)
    try:
        return actual is not None and actual == expected.resolve(strict=False)
    except OSError:
        return False


def _display_path(path: Path, project_root: Path) -> str:
    try:
        return str(path.resolve(strict=False).relative_to(project_root.resolve()))
    except (OSError, ValueError):
        return str(path)


def _short_hash(value: Any) -> str:
    return str(value or "")[:8]


def _dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


if __name__ == "__main__":
    raise SystemExit(main())
