#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.src.actions.patch_proposal import (  # noqa: E402
    DEFAULT_PROPOSAL_DIR,
    PatchProposalError,
    build_patch_proposal,
    proposal_output_summary,
    write_patch_proposal,
)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create a read-only patch proposal for review.")
    parser.add_argument("--target", required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--replacement-file")
    source.add_argument("--replacement-text")
    source.add_argument("--find")
    parser.add_argument("--replace")
    parser.add_argument("--reason", default="")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--write-proposal", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--proposal-dir", default=str(DEFAULT_PROPOSAL_DIR))
    parser.add_argument("--project-root", default=".")
    return parser.parse_args(argv)


def build_from_args(args: argparse.Namespace) -> tuple[dict, Path, bool]:
    replacement_text = args.replacement_text
    find = args.find
    replace = args.replace
    if args.replacement_file:
        replacement_text = Path(args.replacement_file).read_text(encoding="utf-8")
    if find is not None and replace is None:
        raise PatchProposalError("replace_required_with_find")
    proposal = build_patch_proposal(
        target=args.target,
        replacement_text=replacement_text,
        find=find,
        replace=replace,
        reason=args.reason,
        project_root=args.project_root,
    )
    proposal_path = Path(args.proposal_dir) / f"{proposal['patch_id']}.json"
    should_write = bool(args.apply or args.write_proposal)
    if should_write:
        proposal_path = write_patch_proposal(proposal, args.proposal_dir)
    return proposal, proposal_path, should_write


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        proposal, proposal_path, wrote = build_from_args(args)
        summary = proposal_output_summary(proposal, proposal_path, dry_run=not wrote, proposal_written=wrote)
    except Exception as exc:
        summary = {
            "ok": False,
            "dry_run": not bool(getattr(args, "apply", False) or getattr(args, "write_proposal", False)),
            "error": str(exc),
        }
    print(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if summary.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
