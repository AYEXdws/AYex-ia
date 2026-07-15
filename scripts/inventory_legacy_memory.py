#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.src.memory.migration_inventory import build_legacy_memory_inventory  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Report values-free counts for legacy memory migration planning (read-only dry-run)."
    )
    parser.add_argument("--dry-run", action="store_true", help="Explicitly select the default read-only mode.")
    parser.add_argument("--state-db", type=Path, required=True, help="SQLite state database to inspect read-only.")
    parser.add_argument(
        "--seed",
        type=Path,
        action="append",
        default=[],
        help="Optional seed JSON to inventory; repeat for multiple explicit sources.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    report = build_legacy_memory_inventory(state_db_path=args.state_db, seed_paths=args.seed)
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
