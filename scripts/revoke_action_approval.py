#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.src.actions.approval_store import (  # noqa: E402
    append_approval_event,
    approval_is_expired,
    build_revoke_approval_event,
    load_approval_state,
)


DEFAULT_APPROVAL_PATH = Path(".ayex/action_approvals.jsonl")
DEFAULT_REASON = "manual_local_revoke"


def build_revoke_summary(
    *,
    approval_path: str | Path,
    approval_id: str,
    reason: str = DEFAULT_REASON,
    apply: bool = False,
    now: datetime | None = None,
) -> dict:
    path = Path(approval_path)
    corrupt_line_count = _count_corrupt_lines(path)
    record = load_approval_state(path, approval_id)
    if not record:
        return {
            "ok": False,
            "dry_run": not apply,
            "approval_id": str(approval_id or ""),
            "status": "not_found",
            "revoke_allowed": False,
            "appended": False,
            "would_append": False,
            "revoke_reason": str(reason or DEFAULT_REASON),
            "corrupt_line_count": corrupt_line_count,
        }

    status = str(record.get("status") or "")
    expired = status == "pending" and approval_is_expired(record, now=now)
    if expired:
        status = "expired"
    text_preview = str(record.get("request", {}).get("text_preview") or "")
    base = {
        "dry_run": not apply,
        "approval_id": str(record.get("approval_id") or approval_id),
        "status": status,
        "revoke_allowed": False,
        "appended": False,
        "would_append": False,
        "revoke_reason": str(reason or DEFAULT_REASON),
        "expires_at": str(record.get("expires_at") or ""),
        "text_preview": text_preview,
        "corrupt_line_count": corrupt_line_count,
    }
    if status != "pending":
        return {"ok": False, **base}

    revoke_event = build_revoke_approval_event(record, reason=reason, now=now)
    summary = {
        "ok": True,
        **base,
        "revoke_allowed": True,
        "would_append": True,
        "revoked_at": revoke_event["revoked_at"],
    }
    if apply:
        append_approval_event(path, revoke_event)
        summary.update({"dry_run": False, "status": "revoked", "appended": True, "would_append": False})
    return summary


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Append-only local revocation for AYEX-IA action approvals.")
    parser.add_argument("--approval-id", required=True)
    parser.add_argument("--reason", default=DEFAULT_REASON)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--approval-path", default=str(DEFAULT_APPROVAL_PATH))
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    summary = build_revoke_summary(
        approval_path=args.approval_path,
        approval_id=args.approval_id,
        reason=args.reason,
        apply=bool(args.apply),
    )
    print(render_summary(summary))
    return 0 if summary.get("ok") else 1


def render_summary(summary: dict) -> str:
    return json.dumps(_public_summary(summary), ensure_ascii=False, indent=2, sort_keys=True)


def _public_summary(summary: dict) -> dict:
    return {key: value for key, value in summary.items() if key != "approval_signature"}


def _count_corrupt_lines(path: Path) -> int:
    if not path.exists():
        return 0
    corrupt = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            json.loads(line)
        except json.JSONDecodeError:
            corrupt += 1
    return corrupt


if __name__ == "__main__":
    raise SystemExit(main())
