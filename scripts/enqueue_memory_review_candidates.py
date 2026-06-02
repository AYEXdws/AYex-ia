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

from backend.src.context_engine.candidates import (  # noqa: E402
    MemoryCandidateDisposition,
    extract_memory_candidates_from_user_text,
    summarize_memory_candidate_batch,
)
from backend.src.context_engine.review_queue import (  # noqa: E402
    DEFAULT_MEMORY_REVIEW_QUEUE_PATH,
    MemoryReviewStatus,
    append_memory_review_queue_item,
    build_memory_review_queue_item_from_candidate,
    memory_review_queue_item_fingerprint,
    read_memory_review_queue_items,
    summarize_memory_review_queue_item,
)


def build_enqueue_data(
    *,
    text: str,
    queue_path: str | Path = DEFAULT_MEMORY_REVIEW_QUEUE_PATH,
    apply: bool = False,
    allow_duplicate: bool = False,
) -> dict[str, Any]:
    path = Path(queue_path)
    try:
        batch = extract_memory_candidates_from_user_text(text)
        extraction_ok = True
        extraction_failure_reason = ""
    except Exception:
        batch = None
        extraction_ok = False
        extraction_failure_reason = "memory_candidate_extraction_failed"

    if batch is None:
        return {
            "ok": False,
            "read_only": not apply,
            "dry_run": not apply,
            "applied": apply,
            "enqueue_cli_version": "v0",
            "extraction_ok": extraction_ok,
            "extraction_failure_reason": extraction_failure_reason,
            "candidate_count": 0,
            "enqueueable_count": 0,
            "would_enqueue_count": 0,
            "enqueued_count": 0,
            "skipped_count": 0,
            "duplicate_suppressed_count": 0,
            "malformed_queue_count": 0,
            "queue_exists": path.exists(),
            "queue_path": _safe_display_path(path),
            "review_item_ids": [],
            "candidate_type_counts": {},
            "candidate_disposition_counts": {},
            "enqueueable_summaries": [],
            "issues": [{"code": extraction_failure_reason, "message": "Candidate extraction failed safely."}],
        }

    candidate_summary = summarize_memory_candidate_batch(batch)
    enqueueable = [
        candidate
        for candidate in batch.candidates
        if candidate.disposition == MemoryCandidateDisposition.REVIEW_REQUIRED and candidate.requires_user_review
    ]

    existing_items, malformed, exists = read_memory_review_queue_items(path)
    pending_fingerprints = {
        memory_review_queue_item_fingerprint(item)
        for item in existing_items
        if item.review_status == MemoryReviewStatus.PENDING_REVIEW
    }

    prepared_items = [build_memory_review_queue_item_from_candidate(candidate) for candidate in enqueueable]
    appendable_items = []
    duplicate_suppressed = 0
    for item in prepared_items:
        fingerprint = memory_review_queue_item_fingerprint(item)
        if not allow_duplicate and fingerprint in pending_fingerprints:
            duplicate_suppressed += 1
            continue
        appendable_items.append(item)
        pending_fingerprints.add(fingerprint)

    issues: list[dict[str, str]] = []
    enqueued_count = 0
    if apply:
        try:
            for item in appendable_items:
                append_memory_review_queue_item(path, item)
                enqueued_count += 1
        except Exception:
            issues.append({"code": "queue_append_failed", "message": "Queue append failed safely."})

    skipped_count = len(batch.candidates) - len(enqueueable) + duplicate_suppressed
    queue_exists = path.exists() if apply else exists
    return {
        "ok": not issues,
        "read_only": not apply,
        "dry_run": not apply,
        "applied": apply,
        "enqueue_cli_version": "v0",
        "extraction_ok": extraction_ok,
        "extraction_failure_reason": extraction_failure_reason,
        "candidate_count": len(batch.candidates),
        "enqueueable_count": len(enqueueable),
        "would_enqueue_count": 0 if apply else len(appendable_items),
        "enqueued_count": enqueued_count,
        "skipped_count": skipped_count,
        "duplicate_suppressed_count": duplicate_suppressed,
        "malformed_queue_count": malformed,
        "queue_exists": queue_exists,
        "queue_path": _safe_display_path(path),
        "review_item_ids": [item.review_item_id for item in appendable_items[:enqueued_count]],
        "candidate_type_counts": candidate_summary.get("type_counts", {}),
        "candidate_disposition_counts": candidate_summary.get("disposition_counts", {}),
        "enqueueable_summaries": [summarize_memory_review_queue_item(item) for item in appendable_items[:5]],
        "issues": issues,
    }


def render_table(data: dict[str, Any]) -> str:
    lines = [
        "Memory Review Candidate Enqueue",
        f"Mode: {'apply' if data.get('applied') else 'dry-run'}",
        f"Read-only: {'true' if data.get('read_only') else 'false'}",
        f"Extraction: {'ok' if data.get('extraction_ok') else 'failed'}",
        f"Candidates: {data.get('candidate_count', 0)}",
        f"Enqueueable: {data.get('enqueueable_count', 0)}",
        f"Would enqueue: {data.get('would_enqueue_count', 0)}",
        f"Enqueued: {data.get('enqueued_count', 0)}",
        f"Skipped: {data.get('skipped_count', 0)}",
        f"Duplicate suppressed: {data.get('duplicate_suppressed_count', 0)}",
        f"Malformed queue lines: {data.get('malformed_queue_count', 0)}",
        f"Queue path: {data.get('queue_path', '')}",
    ]
    if data.get("enqueueable_summaries"):
        lines.extend(["", f"{'TYPE':20} {'PROJECT':12} {'ID':24} STATEMENT"])
        for item in data["enqueueable_summaries"]:
            lines.append(
                f"{_clip(item.get('candidate_type'), 20):20} "
                f"{_clip(item.get('detected_project_id'), 12):12} "
                f"{_clip(item.get('review_item_id'), 24):24} "
                f"{_clip(item.get('statement'), 90)}"
            )
    if data.get("issues"):
        lines.append("")
        lines.extend(f"issue: {issue.get('code', 'unknown')}" for issue in data["issues"])
    return "\n".join(lines)


def render_json(data: dict[str, Any]) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Explicit manual enqueue CLI for AYEX-IA memory review candidates.")
    parser.add_argument("--text", required=True)
    parser.add_argument("--queue-path", default=str(DEFAULT_MEMORY_REVIEW_QUEUE_PATH))
    parser.add_argument("--apply", action="store_true", help="Append enqueueable candidates to the review queue JSONL.")
    parser.add_argument("--allow-duplicate", action="store_true", help="Allow duplicate pending candidates to be appended.")
    parser.add_argument("--json", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    data = build_enqueue_data(
        text=args.text,
        queue_path=args.queue_path,
        apply=args.apply,
        allow_duplicate=args.allow_duplicate,
    )
    print(render_json(data) if args.json else render_table(data))
    return 0 if data.get("ok") else 1


def _safe_display_path(path: Path) -> str:
    if not path.is_absolute():
        return path.as_posix()
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return "[external_queue_path]"


def _clip(value: Any, limit: int) -> str:
    raw = str(value or "")
    if len(raw) <= limit:
        return raw
    return raw[: max(0, limit - 1)] + "…"


if __name__ == "__main__":
    raise SystemExit(main())
