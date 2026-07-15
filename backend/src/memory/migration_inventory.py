from __future__ import annotations

from collections.abc import Iterable
import json
from pathlib import Path
import sqlite3
from typing import Any


MAX_SEED_SOURCES = 32
MAX_SEED_BYTES = 2_000_000
_SEED_MEMORY_GROUPS = (
    "identity_items",
    "preference_items",
    "behavioral_patterns",
    "temporal_context",
)
_APPROVAL_STATUSES = ("approved", "candidate", "rejected", "deprecated")


def build_legacy_memory_inventory(
    *,
    state_db_path: str | Path,
    seed_paths: Iterable[str | Path] = (),
) -> dict[str, Any]:
    """Build a bounded, values-free inventory without opening any source for writes."""

    bounded_seed_paths = tuple(Path(path).expanduser().resolve() for path in seed_paths)
    return {
        "mode": "dry_run",
        "read_only": True,
        "database": _inventory_database(Path(state_db_path).expanduser().resolve()),
        "seed_sources": _inventory_seed_sources(bounded_seed_paths),
    }


def _inventory_database(path: Path) -> dict[str, Any]:
    counts = _empty_database_counts()
    if not path.is_file():
        return {"status": "missing", "schema_status": "unknown", "counts": counts}

    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only = ON")
    except sqlite3.Error:
        if conn is not None:
            conn.close()
        return {"status": "unreadable", "schema_status": "unknown", "counts": counts}

    try:
        tables = {
            str(row["name"])
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name IN (?, ?)",
                ("long_term_memory", "memory_records"),
            ).fetchall()
        }
        has_legacy = "long_term_memory" in tables
        has_canonical = "memory_records" in tables
        schema_status = _memory_schema_status(has_legacy=has_legacy, has_canonical=has_canonical)

        if has_legacy:
            counts["legacy_rows_total"] = _count(conn, "SELECT COUNT(*) FROM long_term_memory")
        if has_canonical:
            counts["canonical_records_total"] = _count(conn, "SELECT COUNT(*) FROM memory_records")
            counts["canonical_active_applied"] = _count(
                conn,
                """
                SELECT COUNT(*) FROM memory_records
                WHERE lifecycle_status='active' AND review_status='applied_to_memory'
                """,
            )
            counts["canonical_active_unapplied"] = _count(
                conn,
                """
                SELECT COUNT(*) FROM memory_records
                WHERE lifecycle_status='active' AND review_status<>'applied_to_memory'
                """,
            )
            counts["canonical_rolled_back"] = _count(
                conn,
                "SELECT COUNT(*) FROM memory_records WHERE lifecycle_status='rolled_back'",
            )
            counts["canonical_other_lifecycle"] = _count(
                conn,
                """
                SELECT COUNT(*) FROM memory_records
                WHERE lifecycle_status NOT IN ('active', 'rolled_back')
                """,
            )
        if has_legacy and has_canonical:
            counts["legacy_rows_linked"] = _count(
                conn,
                """
                SELECT COUNT(*) FROM long_term_memory ltm
                WHERE EXISTS (
                    SELECT 1 FROM memory_records mr WHERE mr.long_term_memory_id=ltm.id
                )
                """,
            )
            counts["legacy_rows_orphaned"] = _count(
                conn,
                """
                SELECT COUNT(*) FROM long_term_memory ltm
                WHERE NOT EXISTS (
                    SELECT 1 FROM memory_records mr WHERE mr.long_term_memory_id=ltm.id
                )
                """,
            )
            counts["canonical_records_unlinked"] = _count(
                conn,
                """
                SELECT COUNT(*) FROM memory_records mr
                WHERE NOT EXISTS (
                    SELECT 1 FROM long_term_memory ltm WHERE ltm.id=mr.long_term_memory_id
                )
                """,
            )
            counts["prompt_eligible"] = _count(
                conn,
                """
                SELECT COUNT(*) FROM memory_records mr
                JOIN long_term_memory ltm ON ltm.id=mr.long_term_memory_id
                WHERE mr.lifecycle_status='active' AND mr.review_status='applied_to_memory'
                """,
            )
        elif has_legacy:
            counts["legacy_rows_orphaned"] = counts["legacy_rows_total"]
        elif has_canonical:
            counts["canonical_records_unlinked"] = counts["canonical_records_total"]
        return {"status": "available", "schema_status": schema_status, "counts": counts}
    except sqlite3.Error:
        return {"status": "unreadable", "schema_status": "unknown", "counts": _empty_database_counts()}
    finally:
        if conn is not None:
            conn.close()


def _inventory_seed_sources(paths: tuple[Path, ...]) -> dict[str, Any]:
    counts = _empty_seed_counts()
    status_counts = {status: 0 for status in ("available", "missing", "unreadable", "too_large", "invalid")}
    if not paths:
        return {
            "status": "not_requested",
            "source_count": 0,
            "source_status_counts": status_counts,
            "counts": counts,
        }
    if len(paths) > MAX_SEED_SOURCES:
        return {
            "status": "source_limit_exceeded",
            "source_count": len(paths),
            "source_status_counts": status_counts,
            "counts": counts,
        }

    for path in paths:
        source_status, data = _load_seed(path)
        status_counts[source_status] += 1
        if data is not None:
            _accumulate_seed_counts(counts, data)

    available = status_counts["available"]
    if available == len(paths):
        status = "available"
    elif available:
        status = "partial"
    else:
        status = "unavailable"
    return {
        "status": status,
        "source_count": len(paths),
        "source_status_counts": status_counts,
        "counts": counts,
    }


def _load_seed(path: Path) -> tuple[str, dict[str, Any] | None]:
    if not path.is_file():
        return "missing", None
    try:
        if path.stat().st_size > MAX_SEED_BYTES:
            return "too_large", None
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError:
        return "unreadable", None
    except json.JSONDecodeError:
        return "invalid", None
    if not isinstance(data, dict):
        return "invalid", None
    return "available", data


def _accumulate_seed_counts(counts: dict[str, int], data: dict[str, Any]) -> None:
    for group in _SEED_MEMORY_GROUPS:
        rows = data.get(group)
        if not isinstance(rows, list):
            continue
        counts["persistent_items_total"] += len(rows)
        for row in rows:
            raw_status = str(row.get("approval_status") or "").strip().lower() if isinstance(row, dict) else ""
            status = raw_status if raw_status in _APPROVAL_STATUSES else ("missing" if not raw_status else "unknown")
            counts[f"approval_{status}"] += 1

    projects = data.get("projects")
    workspaces = data.get("workspaces")
    counts["project_records_total"] += len(projects) if isinstance(projects, list) else 0
    counts["workspace_records_total"] += len(workspaces) if isinstance(workspaces, list) else 0
    counts["session_records_total"] += 1 if isinstance(data.get("session_context"), dict) else 0


def _memory_schema_status(*, has_legacy: bool, has_canonical: bool) -> str:
    if has_legacy and has_canonical:
        return "complete"
    if has_legacy:
        return "canonical_table_missing"
    if has_canonical:
        return "legacy_table_missing"
    return "memory_tables_missing"


def _count(conn: sqlite3.Connection, statement: str) -> int:
    row = conn.execute(statement).fetchone()
    return max(0, int(row[0] if row else 0))


def _empty_database_counts() -> dict[str, int]:
    return {
        "legacy_rows_total": 0,
        "legacy_rows_linked": 0,
        "legacy_rows_orphaned": 0,
        "canonical_records_total": 0,
        "canonical_records_unlinked": 0,
        "canonical_active_applied": 0,
        "canonical_active_unapplied": 0,
        "canonical_rolled_back": 0,
        "canonical_other_lifecycle": 0,
        "prompt_eligible": 0,
    }


def _empty_seed_counts() -> dict[str, int]:
    return {
        "persistent_items_total": 0,
        "approval_approved": 0,
        "approval_candidate": 0,
        "approval_rejected": 0,
        "approval_deprecated": 0,
        "approval_missing": 0,
        "approval_unknown": 0,
        "project_records_total": 0,
        "workspace_records_total": 0,
        "session_records_total": 0,
    }
