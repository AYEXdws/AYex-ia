#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.src.memory.sqlite_state import SQLiteStateStore
from backend.src.projects.service import ProjectService


PROJECT_NAME = "AYEX-IA"
METADATA_ARG_MAP = {
    "metadata_current_phase": "current_phase",
    "metadata_current_stage": "current_stage",
    "metadata_last_technical_work": "last_technical_work",
    "metadata_last_checkpoint": "last_checkpoint",
    "metadata_state_confidence": "state_confidence",
    "metadata_state_updated_by": "state_updated_by",
}


def _timestamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def _clean_text(value: str | None, *, field: str) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        raise SystemExit(f"Refusing blank value for {field}.")
    return cleaned


def _clean_list(values: list[str] | None, *, field: str) -> list[str] | None:
    if values is None:
        return None
    cleaned = [item.strip() for item in values if item.strip()]
    if not cleaned:
        raise SystemExit(f"Refusing empty {field}; provide at least one non-blank value.")
    return cleaned


def _project_summary(project: dict[str, Any]) -> dict[str, Any]:
    metadata = dict(project.get("metadata") or {})
    return {
        "id": project.get("id", ""),
        "name": project.get("name", ""),
        "status": project.get("status", ""),
        "priority": project.get("priority", ""),
        "current_focus": project.get("current_focus", ""),
        "next_actions": list(project.get("next_actions") or []),
        "blocked_by": list(project.get("blocked_by") or []),
        "metadata": {key: metadata.get(key, "") for key in METADATA_ARG_MAP.values()},
        "updated_at": project.get("updated_at", ""),
    }


def _print_summary(title: str, project: dict[str, Any]) -> None:
    print(f"\n{title}")
    print(json.dumps(_project_summary(project), ensure_ascii=False, indent=2))


def _find_ayex_project(projects: ProjectService) -> dict[str, Any]:
    matches = [
        project
        for project in projects.list(limit=200, include_archived=True)
        if str(project.get("name") or "").strip() == PROJECT_NAME
    ]
    if not matches:
        raise SystemExit(f"No project row found with name == {PROJECT_NAME!r}.")
    if len(matches) > 1:
        ids = ", ".join(str(project.get("id", "")) for project in matches)
        raise SystemExit(f"Multiple {PROJECT_NAME!r} project rows found; refusing update. ids={ids}")
    return matches[0]


def _build_updates(args: argparse.Namespace, current: dict[str, Any]) -> dict[str, Any]:
    updates: dict[str, Any] = {}

    current_focus = _clean_text(args.current_focus, field="current_focus")
    if current_focus is not None:
        updates["current_focus"] = current_focus

    next_actions = _clean_list(args.next_action, field="next_actions")
    if next_actions is not None:
        updates["next_actions"] = next_actions

    blocked_by = _clean_list(args.blocked_by, field="blocked_by")
    if blocked_by is not None:
        updates["blocked_by"] = blocked_by

    metadata_updates: dict[str, Any] = {}
    for arg_name, metadata_key in METADATA_ARG_MAP.items():
        value = _clean_text(getattr(args, arg_name), field=f"metadata.{metadata_key}")
        if value is not None:
            metadata_updates[metadata_key] = value

    if metadata_updates:
        metadata = dict(current.get("metadata") or {})
        metadata.update(metadata_updates)
        updates["metadata"] = metadata

    if not updates:
        raise SystemExit("Refusing empty update payload; provide at least one explicit field.")

    return updates


def _backup_db(db_path: Path) -> Path:
    backup_dir = db_path.parent / "project_state_backups" / _timestamp()
    backup_dir.mkdir(parents=True, exist_ok=False)
    backup_path = backup_dir / db_path.name
    shutil.copy2(db_path, backup_path)
    return backup_path


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Safely update the local AYEX-IA project state row in .ayex/state.db.",
    )
    parser.add_argument("--apply", action="store_true", help="Write changes. Defaults to dry-run.")
    parser.add_argument("--db-path", default=".ayex/state.db", help="SQLite state DB path.")
    parser.add_argument("--current-focus")
    parser.add_argument("--next-action", action="append", dest="next_action")
    parser.add_argument("--blocked-by", action="append")
    parser.add_argument("--metadata-current-phase")
    parser.add_argument("--metadata-current-stage")
    parser.add_argument("--metadata-last-technical-work")
    parser.add_argument("--metadata-last-checkpoint")
    parser.add_argument(
        "--metadata-state-confidence",
        choices=("low", "medium", "high"),
    )
    parser.add_argument("--metadata-state-updated-by")
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    db_path = Path(args.db_path).expanduser()
    if not db_path.is_absolute():
        db_path = ROOT / db_path
    db_path = db_path.resolve()

    if not db_path.exists():
        raise SystemExit(f"State DB not found: {db_path}")

    state_store = SQLiteStateStore(db_path)
    projects = ProjectService(state_store)
    current = _find_ayex_project(projects)
    updates = _build_updates(args, current)
    planned = dict(current)
    planned.update(updates)

    _print_summary("Before", current)
    _print_summary("Planned", planned)

    if not args.apply:
        print("\nDry-run only. Re-run with --apply to write changes.")
        return 0

    backup_path = _backup_db(db_path)
    print(f"\nBackup created: {backup_path}")

    updated = projects.update(str(current["id"]), updates)
    if not updated:
        raise SystemExit("Project update failed unexpectedly.")

    _print_summary("After", updated)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
