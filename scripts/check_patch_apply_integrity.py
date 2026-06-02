#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


DEFAULT_EVENT_PATH = Path(".ayex/patch_apply_events.jsonl")
DEFAULT_BACKUP_ROOT = Path(".ayex/patch_backups")
DEFAULT_PROJECT_ROOT = Path(".")
DEFAULT_RECOVERY_EVENT_PATH = Path(".ayex/patch_recovery_events.jsonl")

APPLIED_STATUS = "applied"
MANUAL_REVIEW_STATUS = "manual_review_required"
FAILED_STATUS = "failed"


def read_apply_events(path: str | Path = DEFAULT_EVENT_PATH) -> tuple[list[tuple[dict, int]], int, bool]:
    target = Path(path)
    if not target.exists():
        return [], 0, False
    rows: list[tuple[dict, int]] = []
    malformed = 0
    for index, line in enumerate(target.read_text(encoding="utf-8").splitlines()):
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            malformed += 1
            continue
        if isinstance(item, dict):
            rows.append((item, index))
        else:
            malformed += 1
    return rows, malformed, True


def read_backup_manifests(backup_root: str | Path = DEFAULT_BACKUP_ROOT) -> tuple[list[tuple[dict, Path]], int, bool]:
    root = Path(backup_root)
    if not root.exists():
        return [], 0, False
    rows: list[tuple[dict, Path]] = []
    malformed = 0
    for path in sorted(root.glob("**/backup_manifest.json")):
        try:
            item = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            malformed += 1
            continue
        if isinstance(item, dict):
            rows.append((item, path))
        else:
            malformed += 1
    return rows, malformed, True


def read_recovery_events(path: str | Path = DEFAULT_RECOVERY_EVENT_PATH) -> tuple[list[tuple[dict, int]], int, bool]:
    target = Path(path)
    if not target.exists():
        return [], 0, False
    rows: list[tuple[dict, int]] = []
    malformed = 0
    for index, line in enumerate(target.read_text(encoding="utf-8").splitlines()):
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            malformed += 1
            continue
        if isinstance(item, dict):
            rows.append((item, index))
        else:
            malformed += 1
    return rows, malformed, True


def build_integrity_data(
    *,
    event_path: str | Path = DEFAULT_EVENT_PATH,
    backup_root: str | Path = DEFAULT_BACKUP_ROOT,
    recovery_event_path: str | Path = DEFAULT_RECOVERY_EVENT_PATH,
    project_root: str | Path = DEFAULT_PROJECT_ROOT,
    patch_id: str = "",
    approval_id: str = "",
    apply_id: str = "",
    target: str = "",
    status: str = "",
    include_current_target_checks: bool = False,
    limit: int = 1000,
) -> dict:
    project = Path(project_root)
    event_rows, malformed_event_count, event_file_exists = read_apply_events(event_path)
    manifest_rows, malformed_manifest_count, backup_root_exists = read_backup_manifests(backup_root)
    recovery_rows, malformed_recovery_event_count, recovery_event_file_exists = read_recovery_events(recovery_event_path)

    events = [_summarize_event(row, index) for row, index in event_rows]
    manifests = [_summarize_manifest(row, path) for row, path in manifest_rows]
    recovery_events = [_summarize_recovery_event(row, index) for row, index in recovery_rows]

    events = _filter_rows(events, patch_id=patch_id, approval_id=approval_id, apply_id=apply_id, target=target, status=status)
    events = sorted(events, key=lambda item: str(item.get("ts") or ""), reverse=True)[: max(0, int(limit))]
    manifests = _filter_rows(manifests, patch_id=patch_id, approval_id=approval_id, apply_id=apply_id, target=target, status="")
    recovery_events = _filter_recovery_rows(recovery_events, patch_id=patch_id, apply_id=apply_id, target=target)

    issues: list[dict] = []
    for _ in range(malformed_event_count):
        issues.append(_issue("warning", "malformed_apply_event", "Malformed apply event JSONL line was skipped."))
    for _ in range(malformed_manifest_count):
        issues.append(_issue("warning", "malformed_backup_manifest", "Malformed backup manifest JSON was skipped."))
    for _ in range(malformed_recovery_event_count):
        issues.append(_issue("warning", "malformed_recovery_event", "Malformed recovery event JSONL line was skipped."))

    manifest_by_path = _index_manifests_by_path(manifests, project)
    event_manifest_paths = set()

    for event in events:
        event_issues, manifest_path = _check_event(event, manifest_by_path, project)
        issues.extend(event_issues)
        if manifest_path:
            event_manifest_paths.add(_canonical_path_key(manifest_path, project))

    event_keys = {(item.get("patch_id"), item.get("apply_id")) for item in events}
    for manifest in manifests:
        manifest_key = (manifest.get("patch_id"), manifest.get("apply_id"))
        manifest_path = _canonical_path_key(manifest.get("manifest_path"), project)
        if manifest_key not in event_keys and manifest_path not in event_manifest_paths:
            issues.append(
                _issue(
                    "warning",
                    "backup_manifest_without_event",
                    "Backup manifest has no corresponding apply event.",
                    manifest=manifest,
                )
            )

    event_by_key = {(item.get("patch_id"), item.get("apply_id")): item for item in events}
    manifest_by_key = {(item.get("patch_id"), item.get("apply_id")): item for item in manifests}
    for recovery in recovery_events:
        issues.extend(_check_recovery_event(recovery, event_by_key, manifest_by_key, project))

    target_checked_count = 0
    target_states: list[dict] = []
    if include_current_target_checks:
        latest_by_target: dict[str, dict] = {}
        for event in events:
            if event.get("status") != APPLIED_STATUS:
                continue
            target_path = str(event.get("target_path") or "")
            if not target_path:
                continue
            previous = latest_by_target.get(target_path)
            if previous is None or str(event.get("ts") or "") > str(previous.get("ts") or ""):
                latest_by_target[target_path] = event
        recovery_by_target = _latest_recovery_by_target(recovery_events)
        for event in latest_by_target.values():
            target_checked_count += 1
            current_issues, target_state = _check_current_target(event, project, recovery_by_target)
            issues.extend(current_issues)
            target_states.append(target_state)

    summary = _build_summary(
        issues,
        malformed_event_count=malformed_event_count,
        malformed_manifest_count=malformed_manifest_count,
        malformed_recovery_event_count=malformed_recovery_event_count,
        recovery_events=recovery_events,
        target_states=target_states,
    )
    return {
        "ok": summary["issue_count"] == 0,
        "read_only": True,
        "restore_aware": True,
        "event_file_exists": event_file_exists,
        "backup_root_exists": backup_root_exists,
        "recovery_event_file_exists": recovery_event_file_exists,
        "include_current_target_checks": bool(include_current_target_checks),
        "checked": {
            "event_count": len(events),
            "backup_count": len(manifests),
            "recovery_event_count": len(recovery_events),
            "target_current_hash_checked_count": target_checked_count,
        },
        "summary": summary,
        "target_states": target_states,
        "issues": issues,
    }


def render_table(data: dict) -> str:
    if data.get("ok"):
        lines = ["OK: no integrity issues found"]
        restored = _dict(data.get("summary")).get("intentionally_restored_count", 0)
        if restored:
            lines.append(f"Restored targets: {restored}")
        return "\n".join(lines)
    summary = _dict(data.get("summary"))
    lines = [
        (
            "Patch apply integrity issues found: "
            f"issues={summary.get('issue_count', 0)} "
            f"critical={summary.get('critical_count', 0)} "
            f"warning={summary.get('warning_count', 0)}"
        )
    ]
    for issue in data.get("issues") or []:
        lines.append(
            f"[{issue.get('severity')}] "
            f"{issue.get('code')} "
            f"{issue.get('patch_id') or '-'} "
            f"{issue.get('apply_id') or '-'} "
            f"{issue.get('target_path') or '-'} - "
            f"{issue.get('message')}"
        )
    return "\n".join(lines)


def render_json(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Read-only integrity checker for AYEX-IA patch apply state.")
    parser.add_argument("--event-path", default=str(DEFAULT_EVENT_PATH))
    parser.add_argument("--backup-root", default=str(DEFAULT_BACKUP_ROOT))
    parser.add_argument("--recovery-event-path", default=str(DEFAULT_RECOVERY_EVENT_PATH))
    parser.add_argument("--project-root", default=str(DEFAULT_PROJECT_ROOT))
    parser.add_argument("--patch-id", default="")
    parser.add_argument("--approval-id", default="")
    parser.add_argument("--apply-id", default="")
    parser.add_argument("--target", default="")
    parser.add_argument("--status", choices=("applied", "already_applied", "failed", "manual_review_required"), default="")
    parser.add_argument("--include-current-target-checks", action="store_true")
    parser.add_argument("--limit", type=int, default=1000)
    parser.add_argument("--json", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    try:
        args = parse_args(argv)
        data = build_integrity_data(
            event_path=args.event_path,
            backup_root=args.backup_root,
            recovery_event_path=args.recovery_event_path,
            project_root=args.project_root,
            patch_id=args.patch_id,
            approval_id=args.approval_id,
            apply_id=args.apply_id,
            target=args.target,
            status=args.status,
            include_current_target_checks=args.include_current_target_checks,
            limit=args.limit,
        )
        print(render_json(data) if args.json else render_table(data))
        return 0 if data.get("ok") else 1
    except Exception as exc:  # pragma: no cover - defensive CLI guard.
        print(json.dumps({"ok": False, "read_only": True, "error": str(exc)}, ensure_ascii=False, sort_keys=True))
        return 2


def _check_event(event: dict, manifest_by_path: dict[str, dict], project_root: Path) -> tuple[list[dict], str]:
    issues: list[dict] = []
    status = str(event.get("status") or "")
    backup_manifest_path = str(event.get("backup_manifest_path") or "")
    manifest: dict | None = None

    if status == APPLIED_STATUS and not backup_manifest_path:
        issues.append(_issue("critical", "missing_backup_manifest_path", "Applied event is missing backup manifest path.", event=event))
    elif backup_manifest_path:
        manifest = manifest_by_path.get(_canonical_path_key(backup_manifest_path, project_root))
        if status == APPLIED_STATUS and manifest is None:
            issues.append(_issue("critical", "missing_backup_manifest", "Applied event references a missing backup manifest.", event=event))

    if status == APPLIED_STATUS and manifest is not None:
        issues.extend(_check_event_against_manifest(event, manifest, project_root))

    if event.get("after_sha256_actual") and event.get("after_sha256_expected"):
        if event.get("after_sha256_actual") != event.get("after_sha256_expected"):
            issues.append(_issue("critical", "after_hash_mismatch", "Event after hash does not match expected after hash.", event=event))

    if status == APPLIED_STATUS and event.get("approval_marked_used") is not True:
        issues.append(_issue("critical", "approval_not_marked_used", "Applied event has approval_marked_used=false.", event=event))

    if event.get("proposal_mutated") is True:
        issues.append(_issue("warning", "proposal_mutated", "Apply event reports proposal_mutated=true.", event=event))

    if status == APPLIED_STATUS and event.get("dry_run") is True:
        issues.append(_issue("warning", "applied_event_marked_dry_run", "Applied event has dry_run=true.", event=event))

    if status == MANUAL_REVIEW_STATUS:
        issues.append(_issue("critical", "manual_review_required", "Apply event requires manual review.", event=event))

    if status == FAILED_STATUS and event.get("patch_apply_executed") is True:
        issues.append(_issue("critical", "failed_after_execution", "Failed event reports patch_apply_executed=true.", event=event))

    return issues, backup_manifest_path


def _check_event_against_manifest(event: dict, manifest: dict, project_root: Path) -> list[dict]:
    issues: list[dict] = []
    backup_path = str(event.get("backup_path") or manifest.get("backup_path") or "")
    event_backup_sha = str(event.get("backup_sha256") or "")
    manifest_backup_sha = str(manifest.get("backup_sha256") or "")

    if event_backup_sha and manifest_backup_sha and event_backup_sha != manifest_backup_sha:
        issues.append(_issue("critical", "backup_sha256_mismatch", "Event backup hash does not match backup manifest.", event=event, manifest=manifest))

    if backup_path:
        backup_file = _safe_path(backup_path, project_root)
        if backup_file is None or not backup_file.exists():
            issues.append(_issue("critical", "missing_backup_file", "Applied event references a missing backup file.", event=event, manifest=manifest))
        else:
            actual_backup_sha = hash_file(backup_file)
            if manifest_backup_sha and actual_backup_sha != manifest_backup_sha:
                issues.append(_issue("critical", "backup_file_hash_mismatch", "Backup file hash does not match backup manifest.", event=event, manifest=manifest))

    before_sha = str(event.get("before_sha256") or "")
    manifest_current = str(manifest.get("current_sha256") or "")
    manifest_base = str(manifest.get("base_sha256") or "")
    if before_sha and (manifest_current or manifest_base):
        if before_sha != manifest_current or before_sha != manifest_base:
            issues.append(_issue("critical", "before_hash_manifest_mismatch", "Event before hash does not match manifest current/base hash.", event=event, manifest=manifest))

    return issues


def _check_current_target(event: dict, project_root: Path, recovery_by_target: dict[tuple[Any, Any, Any], dict]) -> tuple[list[dict], dict]:
    target_path = str(event.get("target_path") or "")
    expected = str(event.get("after_sha256_actual") or event.get("after_sha256_expected") or "")
    state = {
        "patch_id": str(event.get("patch_id") or ""),
        "apply_id": str(event.get("apply_id") or ""),
        "target_path": target_path,
        "state": "unknown",
        "current_sha256": "",
        "expected_apply_after_sha256": expected,
        "expected_restored_sha256": "",
        "recovery_id": "",
    }
    target = _safe_project_target(target_path, project_root)
    if target is None or not target.exists():
        return [_issue("critical", "current_target_missing", "Current target file is missing.", event=event)], state
    current = hash_file(target)
    state["current_sha256"] = current
    if expected and current != expected:
        recovery = recovery_by_target.get((event.get("patch_id"), event.get("apply_id"), target_path))
        if _valid_restored_recovery(recovery, current):
            state["state"] = "restored"
            state["expected_restored_sha256"] = str(recovery.get("restored_sha256") or "")
            state["recovery_id"] = str(recovery.get("recovery_id") or "")
            return [], state
        state["state"] = "drift"
        return [_issue("critical", "target_hash_drift", "Current target hash differs from recorded after hash.", event=event)], state
    state["state"] = "applied"
    return [], state


def _check_recovery_event(recovery: dict, event_by_key: dict[tuple[Any, Any], dict], manifest_by_key: dict[tuple[Any, Any], dict], project_root: Path) -> list[dict]:
    issues: list[dict] = []
    status = str(recovery.get("status") or "")
    key = (recovery.get("patch_id"), recovery.get("apply_id"))
    event = event_by_key.get(key)
    manifest = manifest_by_key.get(key)

    if status == MANUAL_REVIEW_STATUS:
        issues.append(_issue("critical", "recovery_manual_review_required", "Recovery event requires manual review.", recovery=recovery))
    if status == FAILED_STATUS:
        issues.append(_issue("warning", "recovery_failed", "Recovery event status is failed.", recovery=recovery))
    if recovery.get("proposal_mutated") is True:
        issues.append(_issue("warning", "recovery_proposal_mutated", "Recovery event reports proposal_mutated=true.", recovery=recovery))
    if recovery.get("original_apply_event_mutated") is True:
        issues.append(_issue("critical", "recovery_original_apply_event_mutated", "Recovery event reports original_apply_event_mutated=true.", recovery=recovery))
    if status == "restored" and recovery.get("dry_run") is True:
        issues.append(_issue("warning", "recovery_restored_marked_dry_run", "Restored recovery event has dry_run=true.", recovery=recovery))
    if recovery.get("restored_sha256") and recovery.get("backup_sha256") and recovery.get("restored_sha256") != recovery.get("backup_sha256"):
        issues.append(_issue("critical", "recovery_restored_hash_mismatch", "Recovery restored hash does not match backup hash.", recovery=recovery))

    if event is not None:
        if recovery.get("target_path") and recovery.get("target_path") != event.get("target_path"):
            issues.append(_issue("critical", "recovery_target_mismatch", "Recovery target path does not match referenced apply event.", recovery=recovery))
        if recovery.get("patch_id") != event.get("patch_id") or recovery.get("apply_id") != event.get("apply_id"):
            issues.append(_issue("critical", "recovery_apply_event_mismatch", "Recovery patch/apply id does not match referenced apply event.", recovery=recovery))

    if manifest is not None:
        if recovery.get("target_path") and recovery.get("target_path") != manifest.get("target_path"):
            issues.append(_issue("critical", "recovery_manifest_target_mismatch", "Recovery target path does not match backup manifest.", recovery=recovery, manifest=manifest))
        if recovery.get("backup_manifest_path"):
            expected = _canonical_path_key(manifest.get("manifest_path"), project_root)
            actual = _canonical_path_key(recovery.get("backup_manifest_path"), project_root)
            if expected and actual and expected != actual:
                issues.append(_issue("critical", "recovery_manifest_path_mismatch", "Recovery backup manifest path does not match backup manifest.", recovery=recovery, manifest=manifest))

    return issues


def _summarize_event(event: dict, index: int) -> dict:
    target = _dict(event.get("target"))
    backup = _dict(event.get("backup"))
    approval = _dict(event.get("approval"))
    return {
        "event_index": index,
        "ts": str(event.get("ts") or ""),
        "status": str(event.get("status") or ""),
        "apply_id": str(event.get("apply_id") or ""),
        "patch_id": str(event.get("patch_id") or ""),
        "approval_id": str(event.get("approval_id") or ""),
        "patch_sha256": str(event.get("patch_sha256") or ""),
        "apply_payload_sha256": str(event.get("apply_payload_sha256") or ""),
        "target_path": str(target.get("path") or ""),
        "base_sha256": str(target.get("base_sha256") or ""),
        "before_sha256": str(target.get("before_sha256") or ""),
        "after_sha256_expected": str(target.get("after_sha256_expected") or ""),
        "after_sha256_actual": str(target.get("after_sha256_actual") or ""),
        "backup_manifest_path": str(backup.get("manifest_path") or ""),
        "backup_path": str(backup.get("backup_path") or ""),
        "backup_sha256": str(backup.get("backup_sha256") or ""),
        "approval_marked_used": bool(approval.get("marked_used", False)),
        "proposal_mutated": bool(event.get("proposal_mutated", False)),
        "dry_run": bool(event.get("dry_run", False)),
        "patch_apply_executed": bool(event.get("patch_apply_executed", False)),
    }


def _summarize_manifest(manifest: dict, path: Path) -> dict:
    target = _dict(manifest.get("target"))
    backup = _dict(manifest.get("backup"))
    safety = _dict(manifest.get("safety"))
    return {
        "manifest_path": str(path),
        "backup_manifest_version": str(manifest.get("backup_manifest_version") or ""),
        "apply_id": str(manifest.get("apply_id") or ""),
        "created_at": str(manifest.get("created_at") or ""),
        "patch_id": str(manifest.get("patch_id") or ""),
        "approval_id": str(manifest.get("approval_id") or ""),
        "target_path": str(target.get("path") or ""),
        "base_sha256": str(target.get("base_sha256") or ""),
        "current_sha256": str(target.get("current_sha256") or ""),
        "after_sha256_expected": str(target.get("after_sha256_expected") or ""),
        "backup_path": str(backup.get("path") or ""),
        "backup_sha256": str(backup.get("sha256") or ""),
        "safety": {
            "project_root_confined": bool(safety.get("project_root_confined", False)),
            "secret_path": bool(safety.get("secret_path", False)),
            "symlink_safe": bool(safety.get("symlink_safe", False)),
            "single_file": bool(safety.get("single_file", False)),
        },
    }


def _summarize_recovery_event(event: dict, index: int) -> dict:
    return {
        "recovery_event_index": index,
        "ts": str(event.get("ts") or ""),
        "status": str(event.get("status") or ""),
        "recovery_id": str(event.get("recovery_id") or ""),
        "patch_id": str(event.get("patch_id") or ""),
        "apply_id": str(event.get("apply_id") or ""),
        "approval_id": str(event.get("original_approval_id") or ""),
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
        "dry_run": bool(event.get("dry_run", False)),
        "proposal_mutated": bool(event.get("proposal_mutated", False)),
        "original_apply_event_mutated": bool(event.get("original_apply_event_mutated", False)),
    }


def _filter_rows(
    rows: list[dict],
    *,
    patch_id: str = "",
    approval_id: str = "",
    apply_id: str = "",
    target: str = "",
    status: str = "",
) -> list[dict]:
    out = []
    for row in rows:
        if patch_id and row.get("patch_id") != patch_id:
            continue
        if approval_id and row.get("approval_id") != approval_id:
            continue
        if apply_id and row.get("apply_id") != apply_id:
            continue
        if target and row.get("target_path") != target:
            continue
        if status and row.get("status") != status:
            continue
        out.append(row)
    return out


def _filter_recovery_rows(
    rows: list[dict],
    *,
    patch_id: str = "",
    apply_id: str = "",
    target: str = "",
) -> list[dict]:
    out = []
    for row in rows:
        if patch_id and row.get("patch_id") != patch_id:
            continue
        if apply_id and row.get("apply_id") != apply_id:
            continue
        if target and row.get("target_path") != target:
            continue
        out.append(row)
    return out


def _latest_recovery_by_target(recovery_events: list[dict]) -> dict[tuple[Any, Any, Any], dict]:
    out: dict[tuple[Any, Any, Any], dict] = {}
    for recovery in recovery_events:
        key = (recovery.get("patch_id"), recovery.get("apply_id"), recovery.get("target_path"))
        previous = out.get(key)
        if previous is None or str(recovery.get("ts") or "") > str(previous.get("ts") or ""):
            out[key] = recovery
    return out


def _valid_restored_recovery(recovery: dict | None, current_sha256: str) -> bool:
    if not recovery:
        return False
    if recovery.get("status") != "restored":
        return False
    if recovery.get("dry_run") is not False:
        return False
    if recovery.get("proposal_mutated") is not False:
        return False
    if recovery.get("original_apply_event_mutated") is not False:
        return False
    restored_sha = str(recovery.get("restored_sha256") or "")
    backup_sha = str(recovery.get("backup_sha256") or "")
    if not restored_sha or restored_sha != current_sha256:
        return False
    if backup_sha and backup_sha != restored_sha:
        return False
    return True


def _index_manifests_by_path(manifests: list[dict], project_root: Path) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for manifest in manifests:
        key = _canonical_path_key(manifest.get("manifest_path"), project_root)
        if key:
            out[key] = manifest
    return out


def _build_summary(
    issues: list[dict],
    *,
    malformed_event_count: int,
    malformed_manifest_count: int,
    malformed_recovery_event_count: int,
    recovery_events: list[dict],
    target_states: list[dict] | None = None,
) -> dict:
    target_states = target_states or []
    return {
        "issue_count": len(issues),
        "critical_count": sum(1 for item in issues if item.get("severity") == "critical"),
        "warning_count": sum(1 for item in issues if item.get("severity") == "warning"),
        "manual_review_required_count": sum(1 for item in issues if item.get("code") == "manual_review_required"),
        "malformed_event_count": malformed_event_count,
        "malformed_manifest_count": malformed_manifest_count,
        "recovery_event_count": len(recovery_events),
        "recovery_failed_count": sum(1 for item in recovery_events if item.get("status") == "failed"),
        "recovery_manual_review_required_count": sum(1 for item in recovery_events if item.get("status") == "manual_review_required"),
        "malformed_recovery_event_count": malformed_recovery_event_count,
        "intentionally_restored_count": sum(1 for item in target_states if item.get("state") == "restored"),
        "missing_backup_manifest_count": sum(1 for item in issues if item.get("code") in {"missing_backup_manifest", "missing_backup_manifest_path"}),
        "missing_backup_file_count": sum(1 for item in issues if item.get("code") == "missing_backup_file"),
        "target_hash_drift_count": sum(1 for item in issues if item.get("code") == "target_hash_drift"),
    }


def _issue(
    severity: str,
    code: str,
    message: str,
    *,
    event: dict | None = None,
    manifest: dict | None = None,
    recovery: dict | None = None,
) -> dict:
    event = event or {}
    manifest = manifest or {}
    recovery = recovery or {}
    return {
        "severity": severity,
        "code": code,
        "message": message,
        "patch_id": event.get("patch_id") or manifest.get("patch_id") or recovery.get("patch_id") or "",
        "apply_id": event.get("apply_id") or manifest.get("apply_id") or recovery.get("apply_id") or "",
        "approval_id": event.get("approval_id") or manifest.get("approval_id") or recovery.get("approval_id") or "",
        "target_path": event.get("target_path") or manifest.get("target_path") or recovery.get("target_path") or "",
        "event_index": event.get("event_index", ""),
        "recovery_event_index": recovery.get("recovery_event_index", ""),
        "manifest_path": manifest.get("manifest_path") or event.get("backup_manifest_path") or recovery.get("backup_manifest_path") or "",
    }


def hash_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_project_target(value: str, project_root: Path) -> Path | None:
    if not value or Path(value).is_absolute() or ".." in Path(value).parts:
        return None
    return _safe_path(value, project_root)


def _safe_path(value: str, project_root: Path) -> Path | None:
    if not value:
        return None
    path = Path(value)
    candidate = path if path.is_absolute() else project_root / path
    try:
        resolved_project = project_root.resolve()
        resolved = candidate.resolve(strict=False)
    except OSError:
        return None
    if resolved == resolved_project or resolved_project in resolved.parents:
        return resolved
    return None


def _canonical_path_key(value: Any, project_root: Path) -> str:
    raw = str(value or "")
    if not raw:
        return ""
    safe = _safe_path(raw, project_root)
    if safe is not None:
        return str(safe)
    return raw


def _dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _display_path(value: Any) -> str:
    raw = str(value or "")
    if Path(raw).is_absolute():
        return "[absolute_path_redacted]"
    return raw


if __name__ == "__main__":
    raise SystemExit(main())
