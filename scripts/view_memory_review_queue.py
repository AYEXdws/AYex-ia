#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
SRC_ROOT = ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from backend.src.context_engine.review_queue import (  # noqa: E402
    DEFAULT_MEMORY_REVIEW_QUEUE_PATH,
    filter_memory_review_queue_items,
    read_memory_review_queue_items,
    summarize_memory_review_queue_item,
    summarize_memory_review_queue_items,
)


def build_view_data(
    *,
    queue_path: str | Path = DEFAULT_MEMORY_REVIEW_QUEUE_PATH,
    status: str = "",
    candidate_type: str = "",
    project_id: str = "",
    sensitivity: str = "",
    limit: int = 20,
) -> dict[str, Any]:
    items, malformed, exists = read_memory_review_queue_items(queue_path)
    filtered = filter_memory_review_queue_items(
        items,
        status=status,
        candidate_type=candidate_type,
        project_id=project_id,
        sensitivity=sensitivity,
    )
    filtered = sorted(filtered, key=lambda item: str(item.created_at or ""), reverse=True)[: max(0, int(limit))]
    summary = summarize_memory_review_queue_items(filtered, malformed_count=malformed, queue_exists=exists)
    return {
        "ok": True,
        "read_only": True,
        "queue_exists": exists,
        "newest_first": True,
        "summary": summary.model_dump(mode="json"),
        "items": [summarize_memory_review_queue_item(item) for item in filtered],
    }


def render_table(data: dict[str, Any]) -> str:
    summary = _dict(data.get("summary"))
    lines = [
        "Memory review queue viewer is read-only; secrets, oversized evidence, file contents, diffs, and payloads are never displayed.",
        (
            "Summary: "
            f"items={summary.get('total_count', 0)} "
            f"pending={summary.get('pending_count', 0)} "
            f"approved={summary.get('approved_for_persistence_count', 0)} "
            f"rejected={summary.get('rejected_count', 0)} "
            f"needs_edit={summary.get('needs_edit_count', 0)} "
            f"duplicate={summary.get('duplicate_suspected_count', 0)} "
            f"expired={summary.get('expired_count', 0)} "
            f"applied={summary.get('applied_to_memory_count', 0)} "
            f"malformed={summary.get('malformed_count', 0)}"
        ),
    ]
    if data.get("items"):
        lines.extend(
            [
                "",
                f"{'CREATED':19} {'STATUS':24} {'TYPE':20} {'PROJECT':12} {'SENS':8} {'REVIEW':6} {'ID':22} STATEMENT",
            ]
        )
        for item in data["items"]:
            lines.append(
                f"{_short_ts(item.get('created_at')):19} "
                f"{_clip(item.get('review_status'), 24):24} "
                f"{_clip(item.get('candidate_type'), 20):20} "
                f"{_clip(item.get('detected_project_id'), 12):12} "
                f"{_clip(item.get('sensitivity'), 8):8} "
                f"{'yes' if item.get('requires_user_review') else 'no':6} "
                f"{_clip(item.get('review_item_id'), 22):22} "
                f"{_clip(item.get('statement'), 90)}"
            )
    return "\n".join(lines)


def render_json(data: dict[str, Any]) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Read-only viewer for AYEX-IA memory review queue items.")
    parser.add_argument("--queue-path", default=str(DEFAULT_MEMORY_REVIEW_QUEUE_PATH))
    parser.add_argument(
        "--status",
        choices=(
            "pending_review",
            "approved_for_persistence",
            "rejected",
            "needs_edit",
            "duplicate_suspected",
            "expired",
            "applied_to_memory",
        ),
        default="",
    )
    parser.add_argument(
        "--type",
        dest="candidate_type",
        choices=("stable_identity", "adaptive_preference", "behavioral_pattern", "temporal_context", "project_knowledge", "unknown"),
        default="",
    )
    parser.add_argument("--project-id", default="")
    parser.add_argument("--sensitivity", choices=("low", "medium", "high"), default="")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--json", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    data = build_view_data(
        queue_path=args.queue_path,
        status=args.status,
        candidate_type=args.candidate_type,
        project_id=args.project_id,
        sensitivity=args.sensitivity,
        limit=args.limit,
    )
    print(render_json(data) if args.json else render_table(data))
    return 0


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _short_ts(value: Any) -> str:
    return str(value or "").replace("T", " ").replace("Z", "")[:19]


def _clip(value: Any, limit: int) -> str:
    raw = str(value or "")
    if len(raw) <= limit:
        return raw
    return raw[: max(0, limit - 1)] + "…"


if __name__ == "__main__":
    raise SystemExit(main())
