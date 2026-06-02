#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


DEFAULT_RECOVERY_EVENT_PATH = Path(".ayex/patch_recovery_events.jsonl")


def read_recovery_events(path: str | Path = DEFAULT_RECOVERY_EVENT_PATH) -> tuple[list[dict], int, bool]:
    target = Path(path)
    if not target.exists():
        return [], 0, False
    events: list[dict] = []
    malformed = 0
    for line in target.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            malformed += 1
            continue
        if isinstance(item, dict):
            events.append(item)
        else:
            malformed += 1
    return events, malformed, True


def summarize_recovery_event(event: dict) -> dict:
    return {
        "recovery_event_version": str(event.get("recovery_event_version") or ""),
        "ts": str(event.get("ts") or ""),
        "status": str(event.get("status") or ""),
        "recovery_id": str(event.get("recovery_id") or ""),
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


def filter_recovery_events(
    events: list[dict],
    *,
    patch_id: str = "",
    apply_id: str = "",
    recovery_id: str = "",
    status: str = "",
    target: str = "",
) -> list[dict]:
    out = []
    for item in events:
        if patch_id and item.get("patch_id") != patch_id:
            continue
        if apply_id and item.get("apply_id") != apply_id:
            continue
        if recovery_id and item.get("recovery_id") != recovery_id:
            continue
        if status and item.get("status") != status:
            continue
        if target and item.get("target_path") != target:
            continue
        out.append(item)
    return out


def build_view_data(
    *,
    event_path: str | Path = DEFAULT_RECOVERY_EVENT_PATH,
    patch_id: str = "",
    apply_id: str = "",
    recovery_id: str = "",
    status: str = "",
    target: str = "",
    limit: int = 20,
) -> dict:
    rows, malformed, exists = read_recovery_events(event_path)
    events = [summarize_recovery_event(row) for row in rows]
    events = filter_recovery_events(events, patch_id=patch_id, apply_id=apply_id, recovery_id=recovery_id, status=status, target=target)
    events = sorted(events, key=lambda item: str(item.get("ts") or ""), reverse=True)[: max(0, int(limit))]
    summary = {
        "event_count": len(events),
        "planned_count": sum(1 for item in events if item.get("status") == "planned"),
        "restored_count": sum(1 for item in events if item.get("status") == "restored"),
        "failed_count": sum(1 for item in events if item.get("status") == "failed"),
        "manual_review_required_count": sum(1 for item in events if item.get("status") == "manual_review_required"),
        "malformed_event_count": malformed,
    }
    return {
        "ok": True,
        "read_only": True,
        "event_file_exists": exists,
        "newest_first": True,
        "summary": summary,
        "events": events,
    }


def render_table(data: dict) -> str:
    summary = _dict(data.get("summary"))
    lines = [
        "Patch recovery event viewer is read-only; file content, diffs, payloads, and backup content are never displayed.",
        (
            "Summary: "
            f"events={summary.get('event_count', 0)} "
            f"planned={summary.get('planned_count', 0)} "
            f"restored={summary.get('restored_count', 0)} "
            f"failed={summary.get('failed_count', 0)} "
            f"manual_review={summary.get('manual_review_required_count', 0)} "
            f"malformed={summary.get('malformed_event_count', 0)}"
        ),
    ]
    if data.get("events"):
        lines.extend(["", f"{'TS':19} {'STATUS':22} {'RECOVERY':18} {'PATCH':14} {'APPLY':18} {'TARGET':28} {'DRY':3} {'PM':2} {'AM':2} ERROR"])
        for item in data["events"]:
            lines.append(
                f"{_short_ts(item.get('ts')):19} "
                f"{_clip(item.get('status'), 22):22} "
                f"{_clip(item.get('recovery_id'), 18):18} "
                f"{_clip(item.get('patch_id'), 14):14} "
                f"{_clip(item.get('apply_id'), 18):18} "
                f"{_clip(item.get('target_path'), 28):28} "
                f"{'yes' if item.get('dry_run') else 'no':3} "
                f"{'yes' if item.get('proposal_mutated') else 'no':2} "
                f"{'yes' if item.get('original_apply_event_mutated') else 'no':2} "
                f"{_clip(item.get('error_code'), 28)}"
            )
    return "\n".join(lines)


def render_json(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Read-only viewer for AYEX-IA patch recovery events.")
    parser.add_argument("--event-path", default=str(DEFAULT_RECOVERY_EVENT_PATH))
    parser.add_argument("--patch-id", default="")
    parser.add_argument("--apply-id", default="")
    parser.add_argument("--recovery-id", default="")
    parser.add_argument("--status", choices=("planned", "restored", "failed", "manual_review_required"), default="")
    parser.add_argument("--target", default="")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--json", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    data = build_view_data(
        event_path=args.event_path,
        patch_id=args.patch_id,
        apply_id=args.apply_id,
        recovery_id=args.recovery_id,
        status=args.status,
        target=args.target,
        limit=args.limit,
    )
    print(render_json(data) if args.json else render_table(data))
    return 0


def _dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _short_ts(value: Any) -> str:
    return str(value or "").replace("T", " ").replace("Z", "")[:19]


def _clip(value: Any, limit: int) -> str:
    raw = str(value or "")
    if len(raw) <= limit:
        return raw
    return raw[: max(0, limit - 1)] + "…"


def _display_path(value: Any) -> str:
    raw = str(value or "")
    if Path(raw).is_absolute():
        return "[absolute_path_redacted]"
    return raw


if __name__ == "__main__":
    raise SystemExit(main())
