#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


DEFAULT_EVENT_PATH = Path(".ayex/patch_apply_events.jsonl")


def read_apply_events(path: str | Path = DEFAULT_EVENT_PATH) -> tuple[list[dict], int, bool]:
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


def summarize_apply_event(event: dict, *, correlate_backups: bool = False) -> dict:
    target = _dict(event.get("target"))
    backup = _dict(event.get("backup"))
    approval = _dict(event.get("approval"))
    manifest_path = str(backup.get("manifest_path") or "")
    backup_exists = None
    if correlate_backups:
        backup_exists = bool(manifest_path and Path(manifest_path).exists())
    out = {
        "patch_apply_event_version": str(event.get("patch_apply_event_version") or ""),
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
        "backup_manifest_path": manifest_path,
        "backup_path": str(backup.get("backup_path") or ""),
        "backup_sha256": str(backup.get("backup_sha256") or ""),
        "backup_manifest_exists": backup_exists,
        "approval_marked_used": bool(approval.get("marked_used", False)),
        "proposal_mutated": bool(event.get("proposal_mutated", False)),
        "dry_run": bool(event.get("dry_run", False)),
    }
    return out


def filter_events(
    events: list[dict],
    *,
    patch_id: str = "",
    approval_id: str = "",
    apply_id: str = "",
    target: str = "",
    status: str = "",
) -> list[dict]:
    out = []
    for item in events:
        if patch_id and item.get("patch_id") != patch_id:
            continue
        if approval_id and item.get("approval_id") != approval_id:
            continue
        if apply_id and item.get("apply_id") != apply_id:
            continue
        if target and item.get("target_path") != target:
            continue
        if status and item.get("status") != status:
            continue
        out.append(item)
    return out


def build_view_data(
    *,
    event_path: str | Path = DEFAULT_EVENT_PATH,
    patch_id: str = "",
    approval_id: str = "",
    apply_id: str = "",
    target: str = "",
    status: str = "",
    limit: int = 20,
    correlate_backups: bool = False,
) -> dict:
    rows, malformed, exists = read_apply_events(event_path)
    events = [summarize_apply_event(row, correlate_backups=correlate_backups) for row in rows]
    events = filter_events(events, patch_id=patch_id, approval_id=approval_id, apply_id=apply_id, target=target, status=status)
    events = sorted(events, key=lambda item: str(item.get("ts") or ""), reverse=True)[: max(0, int(limit))]
    summary = {
        "event_count": len(events),
        "applied_count": sum(1 for item in events if item.get("status") == "applied"),
        "already_applied_count": sum(1 for item in events if item.get("status") == "already_applied"),
        "failed_count": sum(1 for item in events if item.get("status") == "failed"),
        "manual_review_required_count": sum(1 for item in events if item.get("status") == "manual_review_required"),
        "malformed_event_count": malformed,
    }
    if correlate_backups:
        summary["missing_backup_manifest_count"] = sum(1 for item in events if item.get("backup_manifest_exists") is False)
    return {
        "ok": True,
        "read_only": True,
        "newest_first": True,
        "event_file_exists": exists,
        "correlate_backups": bool(correlate_backups),
        "summary": summary,
        "events": events,
    }


def render_table(data: dict) -> str:
    summary = _dict(data.get("summary"))
    lines = [
        "Patch apply event viewer is read-only; file content, diffs, and payloads are never displayed.",
        (
            "Summary: "
            f"events={summary.get('event_count', 0)} "
            f"applied={summary.get('applied_count', 0)} "
            f"already_applied={summary.get('already_applied_count', 0)} "
            f"failed={summary.get('failed_count', 0)} "
            f"manual_review={summary.get('manual_review_required_count', 0)} "
            f"malformed={summary.get('malformed_event_count', 0)}"
        ),
    ]
    if data.get("events"):
        lines.extend(
            [
                "",
                f"{'TS':19} {'STATUS':22} {'APPLY':18} {'PATCH':14} {'APPROVAL':14} {'TARGET':28} {'BEFORE':8} {'AFTER':8} {'USED':4} {'DRY':3} BACKUP",
            ]
        )
        for item in data["events"]:
            backup = item.get("backup_manifest_path") or ""
            if data.get("correlate_backups"):
                backup = f"{backup} exists={item.get('backup_manifest_exists')}"
            lines.append(
                f"{_short_ts(item.get('ts')):19} "
                f"{_clip(item.get('status'), 22):22} "
                f"{_clip(item.get('apply_id'), 18):18} "
                f"{_clip(item.get('patch_id'), 14):14} "
                f"{_clip(item.get('approval_id'), 14):14} "
                f"{_clip(item.get('target_path'), 28):28} "
                f"{_short_hash(item.get('before_sha256')):8} "
                f"{_short_hash(item.get('after_sha256_actual')):8} "
                f"{'yes' if item.get('approval_marked_used') else 'no':4} "
                f"{'yes' if item.get('dry_run') else 'no':3} "
                f"{_clip(backup, 90)}"
            )
    return "\n".join(lines)


def render_json(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Read-only viewer for AYEX-IA patch apply events.")
    parser.add_argument("--event-path", default=str(DEFAULT_EVENT_PATH))
    parser.add_argument("--patch-id", default="")
    parser.add_argument("--approval-id", default="")
    parser.add_argument("--apply-id", default="")
    parser.add_argument("--target", default="")
    parser.add_argument("--status", choices=("applied", "already_applied", "failed", "manual_review_required"), default="")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--correlate-backups", action="store_true")
    parser.add_argument("--json", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    data = build_view_data(
        event_path=args.event_path,
        patch_id=args.patch_id,
        approval_id=args.approval_id,
        apply_id=args.apply_id,
        target=args.target,
        status=args.status,
        limit=args.limit,
        correlate_backups=args.correlate_backups,
    )
    print(render_json(data) if args.json else render_table(data))
    return 0


def _dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _short_ts(value: Any) -> str:
    return str(value or "").replace("T", " ").replace("Z", "")[:19]


def _short_hash(value: Any) -> str:
    return str(value or "")[:8]


def _clip(value: Any, limit: int) -> str:
    raw = str(value or "")
    if len(raw) <= limit:
        return raw
    return raw[: max(0, limit - 1)] + "…"


if __name__ == "__main__":
    raise SystemExit(main())
