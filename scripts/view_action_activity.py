#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from backend.src.actions.audit_log import REDACTED_PREVIEW, redact_action_text_preview
except Exception:  # pragma: no cover - fallback for standalone local use.
    REDACTED_PREVIEW = "[redacted sensitive action text]"

    def redact_action_text_preview(text: str, max_chars: int = 300) -> dict:
        raw = str(text or "")
        low = raw.lower()
        markers = (
            (".env", "env_file"),
            ("secret", "secret_marker"),
            ("token", "token_marker"),
            ("api_key", "api_key_marker"),
            ("password", "password_marker"),
            ("private key", "private_key_marker"),
            ("authorization:", "authorization_header"),
            ("bearer", "bearer_token"),
            ("credentials", "credentials_marker"),
        )
        reasons = tuple(reason for marker, reason in markers if marker in low)
        if reasons:
            return {"text_preview": REDACTED_PREVIEW, "applied": True, "reasons": reasons}
        return {"text_preview": raw[:max_chars], "applied": False, "reasons": ()}


AUDIT_PATH = Path(".ayex/action_audit.jsonl")
APPROVAL_PATH = Path(".ayex/action_approvals.jsonl")


def read_jsonl(path: str | Path) -> tuple[list[dict], int, bool]:
    target = Path(path)
    if not target.exists():
        return [], 0, False
    rows: list[dict] = []
    corrupt = 0
    for line in target.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            corrupt += 1
            continue
        if isinstance(item, dict):
            rows.append(item)
        else:
            corrupt += 1
    return rows, corrupt, True


def summarize_audit_event(event: dict) -> dict:
    request = _dict(event.get("request"))
    boundary = _dict(event.get("boundary"))
    approval = _dict(event.get("approval"))
    contract = _dict(event.get("execution_contract"))
    result = _dict(event.get("result"))
    redaction = _dict(event.get("redaction"))
    text_preview = _safe_preview(str(request.get("text_preview") or ""), limit=300)
    return {
        "ts": str(event.get("ts") or ""),
        "event_id": str(event.get("event_id") or ""),
        "session_id": str(event.get("session_id") or ""),
        "user_id": str(event.get("user_id") or ""),
        "status": str(result.get("status") or ""),
        "source": str(result.get("source") or ""),
        "boundary_decision": str(boundary.get("decision") or ""),
        "scope": str(boundary.get("scope") or ""),
        "risk": str(boundary.get("risk") or ""),
        "outcome": _result_outcome(str(result.get("status") or ""), str(boundary.get("decision") or ""), bool(result.get("ok", False))),
        "task_type": str(contract.get("task_type") or ""),
        "execution_mode": str(contract.get("execution_mode") or ""),
        "approval_id": str(approval.get("approval_id") or ""),
        "approval_status": str(approval.get("approval_status") or ""),
        "approval_validated": bool(approval.get("approval_validated", False)),
        "text_preview": text_preview,
        "text_sha256": str(request.get("text_sha256") or ""),
        "redaction": {
            "applied": bool(redaction.get("applied", False)),
            "reasons": list(redaction.get("reasons") or []),
        },
        "executor": _dict(event.get("executor")),
        "artifact_evidence": _dict(event.get("artifact_evidence")),
    }


def group_approvals(events: list[dict], now: datetime | None = None) -> list[dict]:
    current_time = now or datetime.now(timezone.utc)
    grouped: dict[str, list[dict]] = {}
    for event in events:
        approval_id = str(event.get("approval_id") or "")
        if not approval_id:
            continue
        grouped.setdefault(approval_id, []).append(event)

    approvals: list[dict] = []
    for approval_id, rows in grouped.items():
        latest = rows[-1]
        request = _dict(latest.get("request"))
        boundary = _dict(latest.get("boundary"))
        contract = _dict(latest.get("execution_contract"))
        patch_binding = _patch_binding_summary(_dict(latest.get("patch_binding")))
        approved_operation = _dict(latest.get("approved_operation"))
        redaction = _dict(latest.get("redaction"))
        expires_at = str(latest.get("expires_at") or "")
        status = str(latest.get("status") or "")
        expired = status == "pending" and _is_before(expires_at, current_time)
        if expired:
            status = "expired"
        approvals.append(
            {
                "approval_id": approval_id,
                "status": status,
                "created_at": str(latest.get("created_at") or rows[0].get("created_at") or ""),
                "expires_at": expires_at,
                "expired": expired,
                "used_at": str(latest.get("used_at") or ""),
                "user_id": str(latest.get("user_id") or ""),
                "session_id": str(latest.get("session_id") or ""),
                "scope": str(boundary.get("scope") or ""),
                "risk": str(boundary.get("risk") or ""),
                "reason": str(boundary.get("reason") or ""),
                "approval_purpose": str(latest.get("approval_purpose") or ""),
                "approved_operation": str(approved_operation.get("operation") or ""),
                "task_type": str(contract.get("task_type") or ""),
                "execution_mode": str(contract.get("execution_mode") or ""),
                "touched_files": list(contract.get("touched_files") or []),
                "state_domains_touched": list(contract.get("state_domains_touched") or []),
                "text_preview": _safe_preview(str(request.get("text_preview") or ""), limit=300),
                "text_sha256": str(request.get("text_sha256") or ""),
                "approval_patch_id": patch_binding["approval_patch_id"],
                "approval_patch_sha256": patch_binding["approval_patch_sha256"],
                "approval_apply_payload_sha256": patch_binding["approval_apply_payload_sha256"],
                "approval_patch_targets": patch_binding["approval_patch_targets"],
                "event_count": len(rows),
                "linked_audit_event_ids": [],
                "redaction": {
                    "applied": bool(redaction.get("applied", False)),
                    "reasons": list(redaction.get("reasons") or []),
                },
            }
        )
    return sorted(approvals, key=lambda item: _sort_key(item.get("created_at")), reverse=True)


def link_audit_to_approval(actions: list[dict], approvals: list[dict]) -> None:
    by_id = {item["approval_id"]: item for item in approvals if item.get("approval_id")}
    for action in actions:
        approval_id = action.get("approval_id")
        if approval_id and approval_id in by_id and action.get("event_id"):
            by_id[approval_id]["linked_audit_event_ids"].append(action["event_id"])


def build_view_data(
    *,
    audit_path: str | Path = AUDIT_PATH,
    approval_path: str | Path = APPROVAL_PATH,
    limit: int = 20,
    status: str = "",
    scope: str = "",
    approval_status: str = "",
    approval_id: str = "",
    event_id: str = "",
    session_id: str = "",
    user_id: str = "",
    since: str = "",
    show: str = "all",
    now: datetime | None = None,
) -> dict:
    audit_rows, corrupt_audit, audit_exists = read_jsonl(audit_path)
    approval_rows, corrupt_approval, approval_exists = read_jsonl(approval_path)
    actions = [summarize_audit_event(row) for row in audit_rows]
    approvals = group_approvals(approval_rows, now=now)
    link_audit_to_approval(actions, approvals)

    actions = _filter_actions(
        actions,
        status=status,
        scope=scope,
        approval_id=approval_id,
        event_id=event_id,
        session_id=session_id,
        user_id=user_id,
        since=since,
    )
    approvals = _filter_approvals(
        approvals,
        scope=scope,
        approval_status=approval_status,
        approval_id=approval_id,
        session_id=session_id,
        user_id=user_id,
        since=since,
    )
    actions = sorted(actions, key=lambda item: _sort_key(item.get("ts")), reverse=True)[: max(0, int(limit))]
    summary = {
        "audit_count": len(actions),
        "approval_count": len(approvals),
        "blocked_count": sum(1 for item in actions if item.get("status") == "blocked"),
        "pending_approval_count": sum(1 for item in approvals if item.get("status") == "pending"),
        "used_approval_count": sum(1 for item in approvals if item.get("status") == "used"),
        "expired_approval_count": sum(1 for item in approvals if item.get("status") == "expired"),
        "revoked_approval_count": sum(1 for item in approvals if item.get("status") == "revoked"),
        "corrupt_audit_lines": corrupt_audit,
        "corrupt_approval_lines": corrupt_approval,
    }
    return {
        "ok": True,
        "audit_file_exists": audit_exists,
        "approval_file_exists": approval_exists,
        "show": show,
        "summary": summary,
        "actions": actions if show in {"all", "actions"} else [],
        "approvals": approvals if show in {"all", "approvals"} else [],
    }


def render_table(data: dict) -> str:
    lines: list[str] = []
    summary = _dict(data.get("summary"))
    lines.append(
        "Summary: "
        f"actions={summary.get('audit_count', 0)} "
        f"blocked={summary.get('blocked_count', 0)} "
        f"approvals pending={summary.get('pending_approval_count', 0)} "
        f"used={summary.get('used_approval_count', 0)} "
        f"expired={summary.get('expired_approval_count', 0)} "
        f"revoked={summary.get('revoked_approval_count', 0)} "
        f"corrupt_audit={summary.get('corrupt_audit_lines', 0)} "
        f"corrupt_approvals={summary.get('corrupt_approval_lines', 0)}"
    )
    if data.get("actions"):
        lines.append("")
        lines.append("Recent action attempts")
        lines.append(f"{'TS':19} {'STATUS':17} {'SCOPE':24} {'OUTCOME':18} {'APPROVAL':24} {'EVENT':8} TEXT")
        for item in data["actions"]:
            approval = item.get("approval_id") or "-"
            if item.get("approval_status"):
                approval = f"{approval} {item['approval_status']}"
            lines.append(
                f"{_short_ts(item.get('ts')):19} "
                f"{_clip(item.get('status'), 17):17} "
                f"{_clip(item.get('scope'), 24):24} "
                f"{_clip(item.get('outcome'), 18):18} "
                f"{_clip(approval, 24):24} "
                f"{_clip(item.get('event_id'), 8):8} "
                f"{_clip(item.get('text_preview'), 160)}"
            )
    if data.get("approvals"):
        lines.append("")
        lines.append("Approvals")
        lines.append(f"{'APPROVAL':24} {'STATUS':10} {'SCOPE':24} {'EXPIRES':19} {'EVENTS':6} TEXT")
        for item in data["approvals"]:
            lines.append(
                f"{_clip(item.get('approval_id'), 24):24} "
                f"{_clip(item.get('status'), 10):10} "
                f"{_clip(item.get('scope'), 24):24} "
                f"{_short_ts(item.get('expires_at')):19} "
                f"{str(item.get('event_count', 0)):6} "
                f"{_clip(item.get('text_preview'), 160)}"
            )
    return "\n".join(lines)


def render_json(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Read-only local viewer for AYEX-IA action audit and approval logs.")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--status", choices=("blocked", "requires_approval", "ok", "error"), default="")
    parser.add_argument("--scope", default="")
    parser.add_argument("--approval-status", choices=("pending", "used", "expired", "revoked"), default="")
    parser.add_argument("--approval-id", default="")
    parser.add_argument("--event-id", default="")
    parser.add_argument("--session-id", default="")
    parser.add_argument("--user-id", default="")
    parser.add_argument("--since", default="")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--show", choices=("approvals", "actions", "all"), default="all")
    parser.add_argument("--audit-path", default=str(AUDIT_PATH), help=argparse.SUPPRESS)
    parser.add_argument("--approval-path", default=str(APPROVAL_PATH), help=argparse.SUPPRESS)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    data = build_view_data(
        audit_path=args.audit_path,
        approval_path=args.approval_path,
        limit=args.limit,
        status=args.status,
        scope=args.scope,
        approval_status=args.approval_status,
        approval_id=args.approval_id,
        event_id=args.event_id,
        session_id=args.session_id,
        user_id=args.user_id,
        since=args.since,
        show=args.show,
    )
    print(render_json(data) if args.json else render_table(data))
    return 0


def _filter_actions(actions: list[dict], **filters) -> list[dict]:
    out = []
    since = str(filters.get("since") or "")
    for item in actions:
        if filters.get("status") and item.get("status") != filters["status"]:
            continue
        if filters.get("scope") and item.get("scope") != filters["scope"]:
            continue
        if filters.get("approval_id") and item.get("approval_id") != filters["approval_id"]:
            continue
        if filters.get("event_id") and item.get("event_id") != filters["event_id"]:
            continue
        if filters.get("session_id") and item.get("session_id") != filters["session_id"]:
            continue
        if filters.get("user_id") and item.get("user_id") != filters["user_id"]:
            continue
        if since and _sort_key(item.get("ts")) < _sort_key(since):
            continue
        out.append(item)
    return out


def _filter_approvals(approvals: list[dict], **filters) -> list[dict]:
    out = []
    since = str(filters.get("since") or "")
    for item in approvals:
        if filters.get("approval_status") and item.get("status") != filters["approval_status"]:
            continue
        if filters.get("scope") and item.get("scope") != filters["scope"]:
            continue
        if filters.get("approval_id") and item.get("approval_id") != filters["approval_id"]:
            continue
        if filters.get("session_id") and item.get("session_id") != filters["session_id"]:
            continue
        if filters.get("user_id") and item.get("user_id") != filters["user_id"]:
            continue
        if since and _sort_key(item.get("created_at")) < _sort_key(since):
            continue
        out.append(item)
    return out


def _safe_preview(value: str, limit: int) -> str:
    redacted = redact_action_text_preview(value, max_chars=limit)
    return str(redacted["text_preview"] or "")[:limit]


def _result_outcome(status: str, boundary_decision: str, ok: bool) -> str:
    if status == "blocked" or boundary_decision == "blocked":
        return "blocked"
    if status == "requires_approval":
        return "approval_required"
    if status == "ok" and ok:
        return "executed"
    if status == "error":
        return "failed"
    return status or ""


def _dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _patch_binding_summary(binding: dict) -> dict:
    targets = binding.get("targets") if isinstance(binding.get("targets"), list) else []
    return {
        "approval_patch_id": str(binding.get("patch_id") or ""),
        "approval_patch_sha256": str(binding.get("patch_sha256") or ""),
        "approval_apply_payload_sha256": str(binding.get("apply_payload_sha256") or ""),
        "approval_patch_targets": [str(_dict(target).get("path") or "") for target in targets if str(_dict(target).get("path") or "")],
    }


def _parse_time(value: Any) -> datetime | None:
    raw = str(value or "")
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None


def _sort_key(value: Any) -> float:
    parsed = _parse_time(value)
    return parsed.timestamp() if parsed else 0.0


def _is_before(value: str, now: datetime) -> bool:
    parsed = _parse_time(value)
    return bool(parsed and parsed < now)


def _short_ts(value: Any) -> str:
    raw = str(value or "")
    if not raw:
        return ""
    return raw.replace("T", " ").replace("Z", "")[:19]


def _clip(value: Any, limit: int) -> str:
    raw = str(value or "")
    if len(raw) <= limit:
        return raw
    return raw[: max(0, limit - 1)] + "…"


if __name__ == "__main__":
    raise SystemExit(main())
