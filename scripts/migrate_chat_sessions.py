#!/usr/bin/env python3
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.src.config.env import load_settings  # noqa: E402
from backend.src.memory.sqlite_state import SQLiteStateStore  # noqa: E402
from backend.src.services.session_repository import SessionRepository  # noqa: E402


APPLY_CONFIRMATION = "APPLY_CANONICAL_SESSION_MIGRATION"


@dataclass
class MigrationSnapshot:
    chat_sessions: dict[str, dict[str, Any]] = field(default_factory=dict)
    chat_messages: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    state_sessions: dict[str, dict[str, Any]] = field(default_factory=dict)
    state_messages: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    canonical_active_ids: set[str] = field(default_factory=set)
    tombstone_ids: set[str] = field(default_factory=set)
    canonical_message_count: int = 0
    issues: Counter[str] = field(default_factory=Counter)

    def selected_messages(self, session_id: str) -> tuple[str, list[dict[str, Any]]]:
        chat_rows = self.chat_messages.get(session_id, [])
        if chat_rows:
            return "chat_store", chat_rows
        return "session_memory", self.state_messages.get(session_id, [])

    def source_session_ids(self) -> set[str]:
        return set(self.chat_sessions) | set(self.state_sessions)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Inspect or migrate legacy chat sessions into canonical SQLite tables.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Report counts and issue codes without writing (default).")
    mode.add_argument("--apply", action="store_true", help="Back up SQLite and apply the migration.")
    parser.add_argument("--backup", type=Path, help="Required non-existing SQLite backup path for --apply.")
    parser.add_argument("--confirm", default="", help="Required literal confirmation token for --apply.")
    parser.add_argument("--state-db", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--chat-dir", type=Path, help=argparse.SUPPRESS)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    settings = load_settings()
    state_db = (args.state_db or Path(settings.state_db_path)).expanduser().resolve()
    chat_dir = (args.chat_dir or Path(settings.chat_dir)).expanduser().resolve()

    if args.apply:
        if args.confirm != APPLY_CONFIRMATION:
            parser.error(f"--apply requires --confirm {APPLY_CONFIRMATION}")
        if args.backup is None:
            parser.error("--apply requires an explicit --backup path")
        backup_path = args.backup.expanduser().resolve()
        _validate_backup_path(state_db, backup_path, parser)
        snapshot = collect_snapshot(state_db=state_db, chat_dir=chat_dir)
        _backup_sqlite(state_db, backup_path)
        result = apply_snapshot(snapshot=snapshot, state_db=state_db)
        _print_report(mode="apply", counts=result, issues=snapshot.issues)
        return 0

    snapshot = collect_snapshot(state_db=state_db, chat_dir=chat_dir)
    _print_report(mode="dry-run", counts=snapshot_counts(snapshot), issues=snapshot.issues)
    return 0


def collect_snapshot(*, state_db: Path, chat_dir: Path) -> MigrationSnapshot:
    snapshot = MigrationSnapshot()
    _read_chat_store(chat_dir, snapshot)
    _read_sqlite(state_db, snapshot)
    return snapshot


def snapshot_counts(snapshot: MigrationSnapshot) -> dict[str, int]:
    source_ids = snapshot.source_session_ids()
    candidates = source_ids - snapshot.tombstone_ids
    candidate_messages = sum(len(snapshot.selected_messages(session_id)[1]) for session_id in candidates)
    return {
        "canonical_active_sessions": len(snapshot.canonical_active_ids),
        "canonical_messages": snapshot.canonical_message_count,
        "canonical_tombstones": len(snapshot.tombstone_ids),
        "legacy_chat_sessions": len(snapshot.chat_sessions),
        "legacy_chat_messages": sum(len(rows) for rows in snapshot.chat_messages.values()),
        "state_memory_sessions": len(snapshot.state_sessions),
        "state_memory_messages": sum(len(rows) for rows in snapshot.state_messages.values()),
        "state_only_sessions": len(set(snapshot.state_sessions) - set(snapshot.chat_sessions)),
        "migration_candidate_sessions": len(candidates),
        "migration_candidate_messages": candidate_messages,
        "issues_total": sum(snapshot.issues.values()),
    }


def apply_snapshot(*, snapshot: MigrationSnapshot, state_db: Path) -> dict[str, int]:
    state = SQLiteStateStore(state_db)
    repository = SessionRepository(state_store=state)
    before = state.counts()
    skipped_tombstones = 0

    for session_id in sorted(snapshot.source_session_ids()):
        if session_id in snapshot.tombstone_ids:
            skipped_tombstones += 1
            continue
        metadata = snapshot.chat_sessions.get(session_id) or _state_session_metadata(
            session_id,
            snapshot.state_sessions.get(session_id, {}),
        )
        source_name, messages = snapshot.selected_messages(session_id)
        existing = state.get_chat_session(session_id, include_deleted=True)
        if not existing:
            repository.create_session(
                title=str(metadata.get("title") or "Recovered session"),
                session_id=session_id,
                created_at=str(metadata.get("created_at") or "") or None,
                updated_at=str(metadata.get("updated_at") or "") or None,
                last_preview=str(metadata.get("last_preview") or ""),
                turn_count=0 if messages else int(metadata.get("turn_count") or 0),
            )
        for row in messages:
            normalized = _migration_message(row, session_id=session_id, source_name=source_name)
            repository.append_message(
                session_id,
                role=normalized["role"],
                text=normalized["text"],
                source=normalized["source"],
                latency_ms=normalized["latency_ms"],
                metrics=normalized["metrics"],
                message_id=normalized["id"],
                ts=normalized["ts"],
                turn_id=normalized["turn_id"],
                turn_status=normalized["turn_status"],
                idempotency_key=normalized["idempotency_key"],
            )

    after = state.counts()
    return {
        "sessions_inserted": max(0, after["chat_sessions"] - before["chat_sessions"]),
        "messages_inserted": max(0, after["chat_messages"] - before["chat_messages"]),
        "tombstoned_sessions_skipped": skipped_tombstones,
        "issues_total": sum(snapshot.issues.values()),
    }


def _read_chat_store(chat_dir: Path, snapshot: MigrationSnapshot) -> None:
    index_path = chat_dir / "sessions.json"
    index: Any = {}
    if index_path.exists():
        try:
            index = json.loads(index_path.read_text(encoding="utf-8") or "{}")
        except (json.JSONDecodeError, OSError):
            snapshot.issues["chat_index_unreadable"] += 1
            index = {}
    if isinstance(index, dict):
        rows = index.values()
    elif isinstance(index, list):
        rows = index
    else:
        snapshot.issues["chat_index_shape_invalid"] += 1
        rows = []
    for row in rows:
        if not isinstance(row, dict):
            snapshot.issues["chat_session_row_invalid"] += 1
            continue
        session_id = str(row.get("id") or "").strip()
        if not session_id:
            snapshot.issues["chat_session_id_missing"] += 1
            continue
        snapshot.chat_sessions[session_id] = dict(row)

    session_dir = chat_dir / "sessions"
    if not session_dir.exists():
        return
    try:
        message_paths = sorted(session_dir.glob("*.jsonl"))
    except OSError:
        snapshot.issues["chat_session_directory_unreadable"] += 1
        return
    for path in message_paths:
        session_id = path.stem.strip()
        if not session_id:
            snapshot.issues["chat_message_file_id_missing"] += 1
            continue
        snapshot.chat_sessions.setdefault(session_id, _state_session_metadata(session_id, {}))
        parsed: list[dict[str, Any]] = []
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError:
            snapshot.issues["chat_message_file_unreadable"] += 1
            continue
        for line in lines:
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                snapshot.issues["chat_message_json_invalid"] += 1
                continue
            if not isinstance(row, dict):
                snapshot.issues["chat_message_row_invalid"] += 1
                continue
            parsed.append(row)
        snapshot.chat_messages[session_id] = parsed


def _read_sqlite(state_db: Path, snapshot: MigrationSnapshot) -> None:
    if not state_db.exists():
        snapshot.issues["state_db_missing"] += 1
        return
    try:
        conn = sqlite3.connect(f"file:{state_db.as_posix()}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
    except sqlite3.Error:
        snapshot.issues["state_db_unreadable"] += 1
        return
    try:
        if _table_exists(conn, "chat_sessions"):
            rows = conn.execute("SELECT id, deleted_at FROM chat_sessions").fetchall()
            for row in rows:
                session_id = str(row["id"] or "")
                if str(row["deleted_at"] or ""):
                    snapshot.tombstone_ids.add(session_id)
                else:
                    snapshot.canonical_active_ids.add(session_id)
        if _table_exists(conn, "chat_messages"):
            row = conn.execute("SELECT COUNT(*) AS count FROM chat_messages").fetchone()
            snapshot.canonical_message_count = int(row["count"] or 0)
        if _table_exists(conn, "session_memory"):
            rows = conn.execute(
                """
                SELECT id, session_id, role, content, response_mode, project_id,
                       metadata_json, created_at
                FROM session_memory
                ORDER BY created_at ASC, rowid ASC
                """
            ).fetchall()
            for row in rows:
                session_id = str(row["session_id"] or "").strip()
                if not session_id:
                    snapshot.issues["state_memory_session_id_missing"] += 1
                    continue
                value = dict(row)
                snapshot.state_messages.setdefault(session_id, []).append(value)
                summary = snapshot.state_sessions.setdefault(
                    session_id,
                    {
                        "session_id": session_id,
                        "created_at": str(row["created_at"] or ""),
                        "updated_at": str(row["created_at"] or ""),
                        "message_count": 0,
                    },
                )
                summary["updated_at"] = str(row["created_at"] or summary["updated_at"])
                summary["message_count"] += 1
    except sqlite3.Error:
        snapshot.issues["state_db_query_failed"] += 1
    finally:
        conn.close()


def _migration_message(row: dict[str, Any], *, session_id: str, source_name: str) -> dict[str, Any]:
    role = str(row.get("role") or "").strip().lower()
    text = str(row.get("text") if "text" in row else row.get("content") or "")
    timestamp = str(row.get("ts") or row.get("created_at") or "")
    legacy_id = str(row.get("id") or "").strip()
    stable_payload = "|".join((source_name, session_id, legacy_id, role, timestamp, text))
    stable_hash = hashlib.sha256(stable_payload.encode("utf-8")).hexdigest()
    metrics = row.get("metrics")
    if not isinstance(metrics, dict):
        try:
            metrics = json.loads(str(row.get("metadata_json") or "{}"))
        except json.JSONDecodeError:
            metrics = {}
    return {
        "id": legacy_id or stable_hash[:24],
        "role": role or "unknown",
        "text": text,
        "source": str(row.get("source") or source_name),
        "latency_ms": row.get("latency_ms"),
        "metrics": dict(metrics or {}),
        "ts": timestamp or None,
        "turn_id": str(row.get("turn_id") or ""),
        "turn_status": str(row.get("turn_status") or "completed"),
        "idempotency_key": f"migration:{source_name}:{legacy_id or stable_hash}",
    }


def _state_session_metadata(session_id: str, summary: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": session_id,
        "title": "Recovered session",
        "created_at": str(summary.get("created_at") or ""),
        "updated_at": str(summary.get("updated_at") or summary.get("created_at") or ""),
        "last_preview": "",
        "turn_count": max(0, int(summary.get("message_count") or 0) // 2),
    }


def _table_exists(conn: sqlite3.Connection, table: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
        (table,),
    ).fetchone()
    return row is not None


def _validate_backup_path(state_db: Path, backup_path: Path, parser: argparse.ArgumentParser) -> None:
    if not state_db.exists():
        parser.error("--apply requires an existing state database to back up")
    if backup_path == state_db:
        parser.error("--backup must differ from the state database path")
    if backup_path.exists():
        parser.error("--backup path must not already exist")


def _backup_sqlite(state_db: Path, backup_path: Path) -> None:
    backup_path.parent.mkdir(parents=True, exist_ok=True)
    source = sqlite3.connect(str(state_db))
    target = sqlite3.connect(str(backup_path))
    try:
        source.backup(target)
        target.commit()
    finally:
        target.close()
        source.close()


def _print_report(*, mode: str, counts: dict[str, int], issues: Counter[str]) -> None:
    report = {
        "mode": mode,
        "counts": {key: int(value) for key, value in sorted(counts.items())},
        "issues": {key: int(value) for key, value in sorted(issues.items()) if value},
    }
    print(json.dumps(report, sort_keys=True, separators=(",", ":")))


if __name__ == "__main__":
    raise SystemExit(main())
