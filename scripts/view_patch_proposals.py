#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any


DEFAULT_PROPOSAL_DIR = Path(".ayex/patch_proposals")
TABLE_DIFF_LIMIT = 120
JSON_DIFF_LIMIT = 1000
SHOW_DIFF_LIMIT = 4000


def read_proposal_files(proposal_dir: str | Path) -> tuple[list[tuple[dict, Path]], int, bool]:
    root = Path(proposal_dir)
    if not root.exists():
        return [], 0, False
    rows: list[tuple[dict, Path]] = []
    corrupt = 0
    for path in sorted(root.glob("*.json")):
        try:
            item = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            corrupt += 1
            continue
        if isinstance(item, dict):
            rows.append((item, path))
        else:
            corrupt += 1
    return rows, corrupt, True


def summarize_patch_proposal(record: dict, path: str | Path, show_diff: bool = False) -> dict:
    target = _first(record.get("targets"))
    patch = _dict(record.get("patch"))
    safety = _dict(record.get("safety"))
    apply_payload = _dict(record.get("apply_payload"))
    apply_ready = _apply_ready(apply_payload, target)
    unsafe, unsafe_reasons = proposal_is_unsafe(safety)
    diff = str(patch.get("diff") or "")
    diff_limit = SHOW_DIFF_LIMIT if show_diff else JSON_DIFF_LIMIT
    return {
        "patch_id": str(record.get("patch_id") or ""),
        "created_at": str(record.get("created_at") or ""),
        "created_by": str(record.get("created_by") or ""),
        "status": str(record.get("status") or ""),
        "reason": str(record.get("reason") or ""),
        "target": str(target.get("path") or ""),
        "operation": str(target.get("operation") or ""),
        "base_sha256": str(target.get("base_sha256") or ""),
        "after_sha256_expected": str(target.get("after_sha256_expected") or ""),
        "patch_sha256": str(patch.get("patch_sha256") or ""),
        "patch_size": int(patch.get("patch_size") or 0),
        "apply_ready": apply_ready,
        "apply_payload_type": str(apply_payload.get("type") or ""),
        "apply_payload_sha256": str(apply_payload.get("apply_payload_sha256") or ""),
        "apply_payload_after_size_bytes": int(apply_payload.get("after_size_bytes") or 0),
        "safety": safety,
        "unsafe": unsafe,
        "unsafe_reasons": unsafe_reasons,
        "verification_plan": _dict(record.get("verification_plan")),
        "diff_preview": _one_line(diff[:diff_limit]),
        "diff_truncated": bool(patch.get("diff_truncated", False) or len(diff) > diff_limit),
        "proposal_path": str(path),
    }


def proposal_is_unsafe(safety: dict) -> tuple[bool, list[str]]:
    reasons = []
    if safety.get("project_root_confined") is False:
        reasons.append("project_root_confined_false")
    if safety.get("secret_path") is True:
        reasons.append("secret_path_true")
    if safety.get("binary_file") is True:
        reasons.append("binary_file_true")
    if safety.get("file_count") not in (1, "1"):
        reasons.append("file_count_not_one")
    if safety.get("patch_size_ok") is False:
        reasons.append("patch_size_not_ok")
    if safety.get("target_size_ok") is False:
        reasons.append("target_size_not_ok")
    if safety.get("symlink_safe") is False:
        reasons.append("symlink_not_safe")
    return bool(reasons), reasons


def filter_proposals(
    proposals: list[dict],
    *,
    patch_id: str = "",
    target: str = "",
    status: str = "",
    since: str = "",
) -> list[dict]:
    out = []
    since_ts = _sort_key(since)
    for item in proposals:
        if patch_id and item.get("patch_id") != patch_id:
            continue
        if target and item.get("target") != target:
            continue
        if status and item.get("status") != status:
            continue
        if since and _sort_key(item.get("created_at")) < since_ts:
            continue
        out.append(item)
    return out


def build_view_data(
    *,
    proposal_dir: str | Path = DEFAULT_PROPOSAL_DIR,
    limit: int = 20,
    patch_id: str = "",
    target: str = "",
    status: str = "",
    since: str = "",
    show_diff: bool = False,
) -> dict:
    rows, corrupt, exists = read_proposal_files(proposal_dir)
    proposals = [summarize_patch_proposal(record, path, show_diff=show_diff) for record, path in rows]
    proposals = filter_proposals(proposals, patch_id=patch_id, target=target, status=status, since=since)
    proposals = sorted(proposals, key=lambda item: _sort_key(item.get("created_at")), reverse=True)[: max(0, int(limit))]
    summary = {
        "proposal_count": len(proposals),
        "proposed_count": sum(1 for item in proposals if item.get("status") == "proposed"),
        "applied_count": sum(1 for item in proposals if item.get("status") == "applied"),
        "rejected_count": sum(1 for item in proposals if item.get("status") == "rejected"),
        "expired_count": sum(1 for item in proposals if item.get("status") == "expired"),
        "unsafe_count": sum(1 for item in proposals if item.get("unsafe")),
        "apply_ready_count": sum(1 for item in proposals if item.get("apply_ready")),
        "not_apply_ready_count": sum(1 for item in proposals if not item.get("apply_ready")),
    }
    return {
        "ok": True,
        "proposal_only": True,
        "proposal_dir_exists": exists,
        "corrupt_proposal_count": corrupt,
        "summary": summary,
        "proposals": proposals,
    }


def render_table(data: dict) -> str:
    summary = data.get("summary") if isinstance(data.get("summary"), dict) else {}
    lines = [
        "Patch proposals are proposal-only; apply_ready means deterministic payload is present, not applied.",
        (
            "Summary: "
            f"proposals={summary.get('proposal_count', 0)} "
            f"proposed={summary.get('proposed_count', 0)} "
            f"applied={summary.get('applied_count', 0)} "
            f"rejected={summary.get('rejected_count', 0)} "
            f"expired={summary.get('expired_count', 0)} "
            f"unsafe={summary.get('unsafe_count', 0)} "
            f"apply_ready={summary.get('apply_ready_count', 0)} "
            f"corrupt={data.get('corrupt_proposal_count', 0)}"
        ),
    ]
    if data.get("proposals"):
        lines.extend(
            [
                "",
                f"{'CREATED':19} {'PATCH':12} {'STATUS':10} {'TARGET':28} {'OPERATION':14} {'PATCH':8} {'BASE':8} {'AFTER':8} {'SAFE':4} {'APPLY':5} DIFF",
            ]
        )
        for item in data["proposals"]:
            lines.append(
                f"{_short_ts(item.get('created_at')):19} "
                f"{_clip(item.get('patch_id'), 12):12} "
                f"{_clip(item.get('status'), 10):10} "
                f"{_clip(item.get('target'), 28):28} "
                f"{_clip(item.get('operation'), 14):14} "
                f"{_short_hash(item.get('patch_sha256')):8} "
                f"{_short_hash(item.get('base_sha256')):8} "
                f"{_short_hash(item.get('after_sha256_expected')):8} "
                f"{'no' if item.get('unsafe') else 'yes':4} "
                f"{'yes' if item.get('apply_ready') else 'no':5} "
                f"{_clip(item.get('diff_preview'), TABLE_DIFF_LIMIT)}"
            )
    return "\n".join(lines)


def render_json(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Read-only viewer for AYEX-IA patch proposals.")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--patch-id", default="")
    parser.add_argument("--target", default="")
    parser.add_argument("--status", choices=("proposed", "applied", "rejected", "expired"), default="")
    parser.add_argument("--since", default="")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--show-diff", action="store_true")
    parser.add_argument("--proposal-dir", default=str(DEFAULT_PROPOSAL_DIR))
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    data = build_view_data(
        proposal_dir=args.proposal_dir,
        limit=args.limit,
        patch_id=args.patch_id,
        target=args.target,
        status=args.status,
        since=args.since,
        show_diff=args.show_diff,
    )
    print(render_json(data) if args.json else render_table(data))
    return 0


def _first(value: Any) -> dict:
    if isinstance(value, list) and value and isinstance(value[0], dict):
        return value[0]
    return {}


def _dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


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


def _short_ts(value: Any) -> str:
    return str(value or "").replace("T", " ").replace("Z", "")[:19]


def _short_hash(value: Any) -> str:
    return str(value or "")[:8]


def _clip(value: Any, limit: int) -> str:
    raw = str(value or "")
    if len(raw) <= limit:
        return raw
    return raw[: max(0, limit - 1)] + "…"


def _one_line(value: str) -> str:
    return " ".join(str(value or "").split())


def _apply_ready(payload: dict, target: dict) -> bool:
    if not payload:
        return False
    return (
        str(payload.get("apply_payload_version") or "") == "v0"
        and str(payload.get("type") or "") == "full_file_after_content_b64"
        and str(payload.get("encoding") or "") == "utf-8"
        and str(payload.get("target_path") or "") == str(target.get("path") or "")
        and str(payload.get("base_sha256") or "") == str(target.get("base_sha256") or "")
        and str(payload.get("after_sha256_expected") or "") == str(target.get("after_sha256_expected") or "")
        and bool(str(payload.get("after_content_b64") or ""))
        and bool(str(payload.get("apply_payload_sha256") or ""))
    )


if __name__ == "__main__":
    raise SystemExit(main())
