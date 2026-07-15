from __future__ import annotations

import json
import hashlib
import re
import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from backend.src.operator.daily_focus import (
    ISTANBUL_TIMEZONE,
    OperatorFocusError,
    normalize_operator_focus_date,
    normalize_operator_focus_pin,
)
from backend.src.personal_state.service import (
    PERSONAL_STATE_CHANGE_FIELDS,
    PERSONAL_STATE_DEFAULT_STATUS,
    PERSONAL_STATE_ITEM_TYPES,
    PERSONAL_STATE_STRING_LIMITS,
    PersonalStateError,
    normalize_personal_state_proposal,
    personal_state_has_sensitive_value,
    validate_personal_state_undo_reason,
)


PROJECT_STATE_TEXT_FIELDS = ("purpose", "current_phase", "current_focus")
PROJECT_STATE_LIST_FIELDS = ("open_loops", "decisions", "risks", "next_actions", "source_refs")
PROJECT_STATE_FIELDS = PROJECT_STATE_TEXT_FIELDS + PROJECT_STATE_LIST_FIELDS
PROJECT_STATE_SENSITIVE_RE = re.compile(
    r"(?i)(authorization\s*:\s*bearer|api[_-]?key\s*[:=]|token\s*[:=]|"
    r"password\s*[:=]|secret\s*[:=]|credential\s*[:=]|"
    r"-----begin [a-z ]*private key-----)"
)
PROJECT_STATE_PRIVATE_RE = re.compile(
    r"(?i)(?<!\w)(?:/Users/|/home/|/var/|/private/|~/)[^\s]+|"
    r"(?:\.env|\.ayex)(?:[/\\][^\s]*)?"
)


class ProjectStateProposalError(ValueError):
    def __init__(self, code: str):
        self.code = str(code or "project_state_proposal_error")
        super().__init__(self.code)


def _utc_now() -> str:
    return datetime.now(UTC).replace(tzinfo=None).isoformat(timespec="seconds")


def _json_dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def _json_load(value: str | None, default: Any) -> Any:
    raw = str(value or "").strip()
    if not raw:
        return default
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return default


def _project_state_has_sensitive_value(value: Any) -> bool:
    if isinstance(value, dict):
        return any(_project_state_has_sensitive_value(item) for item in value.values())
    if isinstance(value, (list, tuple, set)):
        return any(_project_state_has_sensitive_value(item) for item in value)
    text = str(value or "")
    return bool(PROJECT_STATE_SENSITIVE_RE.search(text) or PROJECT_STATE_PRIVATE_RE.search(text))


class SQLiteStateStore:
    def __init__(self, db_path: str | Path):
        self.path = Path(db_path).expanduser().resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._lock:
            conn = self._connect()
            try:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS profile_state (
                        key TEXT PRIMARY KEY,
                        value_json TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS chat_sessions (
                        id TEXT PRIMARY KEY,
                        title TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        last_preview TEXT DEFAULT '',
                        turn_count INTEGER NOT NULL DEFAULT 0,
                        deleted_at TEXT DEFAULT '',
                        tombstone_reason TEXT DEFAULT '',
                        current_turn_id TEXT DEFAULT '',
                        turn_status TEXT NOT NULL DEFAULT 'idle',
                        last_idempotency_key TEXT DEFAULT ''
                    );
                    CREATE INDEX IF NOT EXISTS idx_chat_sessions_active_updated
                    ON chat_sessions(deleted_at, updated_at DESC);

                    CREATE TABLE IF NOT EXISTS chat_messages (
                        id TEXT PRIMARY KEY,
                        session_id TEXT NOT NULL,
                        ts TEXT NOT NULL,
                        role TEXT NOT NULL,
                        text TEXT NOT NULL,
                        source TEXT DEFAULT 'model_direct',
                        latency_ms INTEGER,
                        metrics_json TEXT DEFAULT '{}',
                        turn_id TEXT DEFAULT '',
                        turn_status TEXT NOT NULL DEFAULT 'completed',
                        idempotency_key TEXT,
                        created_at TEXT NOT NULL,
                        FOREIGN KEY(session_id) REFERENCES chat_sessions(id)
                    );
                    CREATE INDEX IF NOT EXISTS idx_chat_messages_session_ts
                    ON chat_messages(session_id, ts ASC);
                    CREATE UNIQUE INDEX IF NOT EXISTS idx_chat_messages_session_idempotency
                    ON chat_messages(session_id, idempotency_key)
                    WHERE idempotency_key IS NOT NULL AND idempotency_key <> '';

                    CREATE TABLE IF NOT EXISTS session_summaries (
                        session_id TEXT PRIMARY KEY,
                        summary_text TEXT NOT NULL,
                        through_message_id TEXT DEFAULT '',
                        message_count INTEGER NOT NULL DEFAULT 0,
                        summary_version INTEGER NOT NULL DEFAULT 1,
                        metadata_json TEXT DEFAULT '{}',
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        FOREIGN KEY(session_id) REFERENCES chat_sessions(id)
                    );

                    CREATE TABLE IF NOT EXISTS session_memory (
                        id TEXT PRIMARY KEY,
                        session_id TEXT NOT NULL,
                        role TEXT NOT NULL,
                        content TEXT NOT NULL,
                        response_mode TEXT DEFAULT '',
                        project_id TEXT DEFAULT '',
                        metadata_json TEXT DEFAULT '{}',
                        created_at TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_session_memory_session_ts
                    ON session_memory(session_id, created_at DESC);

                    CREATE TABLE IF NOT EXISTS long_term_memory (
                        id TEXT PRIMARY KEY,
                        category TEXT NOT NULL,
                        memory_key TEXT DEFAULT '',
                        content TEXT NOT NULL,
                        project_id TEXT DEFAULT '',
                        weight REAL DEFAULT 1.0,
                        metadata_json TEXT DEFAULT '{}',
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_long_term_memory_project
                    ON long_term_memory(project_id, updated_at DESC);

                    CREATE TABLE IF NOT EXISTS project_memory (
                        id TEXT PRIMARY KEY,
                        project_id TEXT NOT NULL,
                        kind TEXT NOT NULL,
                        content TEXT NOT NULL,
                        metadata_json TEXT DEFAULT '{}',
                        created_at TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_project_memory_project_ts
                    ON project_memory(project_id, created_at DESC);

                    CREATE TABLE IF NOT EXISTS projects (
                        id TEXT PRIMARY KEY,
                        name TEXT NOT NULL,
                        goal TEXT DEFAULT '',
                        status TEXT NOT NULL,
                        priority INTEGER DEFAULT 3,
                        current_focus TEXT DEFAULT '',
                        next_actions_json TEXT DEFAULT '[]',
                        blocked_by_json TEXT DEFAULT '[]',
                        metadata_json TEXT DEFAULT '{}',
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_projects_status_priority
                    ON projects(status, priority DESC, updated_at DESC);

                    CREATE TABLE IF NOT EXISTS decision_history (
                        id TEXT PRIMARY KEY,
                        session_id TEXT NOT NULL,
                        message_id TEXT UNIQUE,
                        project_id TEXT DEFAULT '',
                        decision_type TEXT NOT NULL,
                        verdict TEXT NOT NULL,
                        why TEXT DEFAULT '',
                        risks_json TEXT DEFAULT '[]',
                        next_step TEXT DEFAULT '',
                        confidence REAL DEFAULT 0.0,
                        outcome_status TEXT DEFAULT '',
                        outcome_note TEXT DEFAULT '',
                        metadata_json TEXT DEFAULT '{}',
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_decision_history_session_ts
                    ON decision_history(session_id, updated_at DESC);

                    CREATE TABLE IF NOT EXISTS permission_grants (
                        scope TEXT PRIMARY KEY,
                        level TEXT NOT NULL,
                        granted INTEGER NOT NULL DEFAULT 1,
                        revocable INTEGER NOT NULL DEFAULT 1,
                        requires_approval INTEGER NOT NULL DEFAULT 0,
                        metadata_json TEXT DEFAULT '{}',
                        updated_at TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS action_audit (
                        id TEXT PRIMARY KEY,
                        action_type TEXT NOT NULL,
                        target TEXT DEFAULT '',
                        scope TEXT NOT NULL,
                        status TEXT NOT NULL,
                        approval_state TEXT DEFAULT '',
                        summary TEXT DEFAULT '',
                        metadata_json TEXT DEFAULT '{}',
                        created_at TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_action_audit_created
                    ON action_audit(created_at DESC);

                    CREATE TABLE IF NOT EXISTS schema_migrations (
                        version TEXT PRIMARY KEY,
                        applied_at TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS project_state (
                        project_id TEXT PRIMARY KEY,
                        purpose TEXT DEFAULT '',
                        current_phase TEXT DEFAULT '',
                        current_focus TEXT DEFAULT '',
                        open_loops_json TEXT DEFAULT '[]',
                        decisions_json TEXT DEFAULT '[]',
                        risks_json TEXT DEFAULT '[]',
                        next_actions_json TEXT DEFAULT '[]',
                        source_refs_json TEXT DEFAULT '[]',
                        last_reviewed_at TEXT DEFAULT '',
                        version INTEGER NOT NULL DEFAULT 1,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        FOREIGN KEY(project_id) REFERENCES projects(id)
                    );

                    CREATE TABLE IF NOT EXISTS project_state_proposals (
                        id TEXT PRIMARY KEY,
                        project_id TEXT NOT NULL,
                        status TEXT NOT NULL DEFAULT 'pending_review',
                        proposal_json TEXT NOT NULL,
                        reason TEXT DEFAULT '',
                        source TEXT DEFAULT 'user',
                        created_at TEXT NOT NULL,
                        reviewed_at TEXT DEFAULT '',
                        before_state_json TEXT NOT NULL DEFAULT '',
                        before_state_hash TEXT NOT NULL DEFAULT '',
                        applied_version INTEGER NOT NULL DEFAULT 0,
                        undone_at TEXT DEFAULT '',
                        undo_reason TEXT DEFAULT '',
                        FOREIGN KEY(project_id) REFERENCES projects(id)
                    );
                    CREATE INDEX IF NOT EXISTS idx_project_state_proposals_project
                    ON project_state_proposals(project_id, created_at DESC);

                    CREATE TABLE IF NOT EXISTS project_state_audit (
                        id TEXT PRIMARY KEY,
                        project_id TEXT NOT NULL,
                        event_type TEXT NOT NULL,
                        before_hash TEXT DEFAULT '',
                        after_hash TEXT DEFAULT '',
                        summary TEXT DEFAULT '',
                        actor TEXT DEFAULT 'system',
                        metadata_json TEXT DEFAULT '{}',
                        created_at TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_project_state_audit_project
                    ON project_state_audit(project_id, created_at DESC);

                    CREATE TABLE IF NOT EXISTS personal_state_items (
                        id TEXT PRIMARY KEY,
                        item_type TEXT NOT NULL,
                        title TEXT NOT NULL,
                        status TEXT NOT NULL,
                        priority INTEGER NOT NULL DEFAULT 3,
                        summary TEXT DEFAULT '',
                        project_id TEXT DEFAULT '',
                        goal_id TEXT DEFAULT '',
                        horizon TEXT DEFAULT '',
                        success_criteria TEXT DEFAULT '',
                        due_at TEXT DEFAULT '',
                        blocker TEXT DEFAULT '',
                        cadence TEXT DEFAULT '',
                        next_occurrence TEXT DEFAULT '',
                        completion_count INTEGER NOT NULL DEFAULT 0,
                        version INTEGER NOT NULL DEFAULT 1,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_personal_state_items_type_status
                    ON personal_state_items(item_type, status, priority DESC, updated_at DESC);
                    CREATE INDEX IF NOT EXISTS idx_personal_state_items_task_due
                    ON personal_state_items(item_type, due_at, status);
                    CREATE INDEX IF NOT EXISTS idx_personal_state_items_routine_due
                    ON personal_state_items(item_type, next_occurrence, status);

                    CREATE TABLE IF NOT EXISTS personal_state_proposals (
                        id TEXT PRIMARY KEY,
                        status TEXT NOT NULL DEFAULT 'pending_review',
                        item_type TEXT NOT NULL,
                        operation TEXT NOT NULL,
                        target_id TEXT DEFAULT '',
                        expected_version INTEGER,
                        changed_fields_json TEXT NOT NULL DEFAULT '[]',
                        changes_json TEXT NOT NULL DEFAULT '{}',
                        redacted_summary TEXT NOT NULL,
                        risk_level TEXT NOT NULL DEFAULT 'low',
                        reason TEXT NOT NULL,
                        source TEXT NOT NULL DEFAULT 'user',
                        created_at TEXT NOT NULL,
                        reviewed_at TEXT DEFAULT '',
                        before_state_json TEXT NOT NULL DEFAULT '',
                        before_state_hash TEXT NOT NULL DEFAULT '',
                        applied_version INTEGER NOT NULL DEFAULT 0,
                        undone_at TEXT DEFAULT '',
                        undo_reason TEXT DEFAULT ''
                    );
                    CREATE INDEX IF NOT EXISTS idx_personal_state_proposals_status
                    ON personal_state_proposals(status, created_at DESC);
                    CREATE INDEX IF NOT EXISTS idx_personal_state_proposals_target
                    ON personal_state_proposals(target_id, created_at DESC);

                    CREATE TABLE IF NOT EXISTS personal_state_audit (
                        id TEXT PRIMARY KEY,
                        proposal_id TEXT NOT NULL,
                        item_id TEXT DEFAULT '',
                        event_type TEXT NOT NULL,
                        before_hash TEXT DEFAULT '',
                        after_hash TEXT DEFAULT '',
                        summary TEXT NOT NULL,
                        actor TEXT NOT NULL DEFAULT 'system',
                        metadata_json TEXT NOT NULL DEFAULT '{}',
                        created_at TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_personal_state_audit_proposal
                    ON personal_state_audit(proposal_id, created_at DESC);
                    CREATE INDEX IF NOT EXISTS idx_personal_state_audit_item
                    ON personal_state_audit(item_id, created_at DESC);

                    CREATE TABLE IF NOT EXISTS operator_daily_focus (
                        local_date TEXT PRIMARY KEY,
                        timezone TEXT NOT NULL DEFAULT 'Europe/Istanbul',
                        focus TEXT NOT NULL,
                        why_it_matters TEXT NOT NULL,
                        personal_item_id TEXT DEFAULT '',
                        personal_item_type TEXT DEFAULT '',
                        version INTEGER NOT NULL DEFAULT 1,
                        pinned_by TEXT NOT NULL DEFAULT 'user',
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS operator_daily_focus_audit (
                        id TEXT PRIMARY KEY,
                        local_date TEXT NOT NULL,
                        event_type TEXT NOT NULL,
                        previous_focus_hash TEXT DEFAULT '',
                        focus_hash TEXT DEFAULT '',
                        version INTEGER NOT NULL DEFAULT 0,
                        actor TEXT NOT NULL DEFAULT 'user',
                        metadata_json TEXT NOT NULL DEFAULT '{}',
                        created_at TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_operator_daily_focus_audit_date
                    ON operator_daily_focus_audit(local_date, created_at DESC);

                    CREATE TABLE IF NOT EXISTS memory_records (
                        id TEXT PRIMARY KEY,
                        long_term_memory_id TEXT NOT NULL UNIQUE,
                        review_item_id TEXT NOT NULL UNIQUE,
                        memory_type TEXT NOT NULL,
                        redacted_summary TEXT NOT NULL,
                        project_id TEXT DEFAULT '',
                        confidence REAL DEFAULT 0.0,
                        review_status TEXT NOT NULL,
                        lifecycle_status TEXT NOT NULL DEFAULT 'active',
                        reconciliation_status TEXT NOT NULL DEFAULT 'unknown',
                        applied_version INTEGER NOT NULL DEFAULT 1,
                        source_ref TEXT DEFAULT '',
                        content_hash TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_memory_records_hash_status
                    ON memory_records(content_hash, lifecycle_status);

                    CREATE TABLE IF NOT EXISTS memory_record_audit (
                        id TEXT PRIMARY KEY,
                        memory_id TEXT NOT NULL,
                        review_item_id TEXT NOT NULL,
                        event_type TEXT NOT NULL,
                        before_hash TEXT DEFAULT '',
                        after_hash TEXT DEFAULT '',
                        actor TEXT DEFAULT 'operator',
                        summary TEXT DEFAULT '',
                        metadata_json TEXT DEFAULT '{}',
                        created_at TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_memory_record_audit_memory
                    ON memory_record_audit(memory_id, created_at DESC);

                    CREATE TABLE IF NOT EXISTS low_risk_action_proposals (
                        id TEXT PRIMARY KEY,
                        operation TEXT NOT NULL,
                        status TEXT NOT NULL,
                        risk_level TEXT NOT NULL,
                        target TEXT NOT NULL,
                        redacted_summary TEXT NOT NULL,
                        payload_json TEXT NOT NULL,
                        payload_hash TEXT NOT NULL,
                        created_by TEXT DEFAULT 'operator',
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_low_risk_action_proposals_status
                    ON low_risk_action_proposals(status, updated_at DESC);

                    CREATE TABLE IF NOT EXISTS low_risk_action_executions (
                        id TEXT PRIMARY KEY,
                        proposal_id TEXT NOT NULL,
                        approval_id TEXT NOT NULL,
                        operation TEXT NOT NULL,
                        status TEXT NOT NULL,
                        target TEXT NOT NULL,
                        result_hash TEXT NOT NULL,
                        rollback_status TEXT DEFAULT 'available',
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        FOREIGN KEY(proposal_id) REFERENCES low_risk_action_proposals(id)
                    );
                    CREATE INDEX IF NOT EXISTS idx_low_risk_action_executions_proposal
                    ON low_risk_action_executions(proposal_id, updated_at DESC);

                    CREATE TABLE IF NOT EXISTS repo_observation_jobs (
                        id TEXT PRIMARY KEY,
                        status TEXT NOT NULL,
                        repo_fingerprint TEXT NOT NULL,
                        model_mode TEXT NOT NULL DEFAULT 'deterministic',
                        summary TEXT NOT NULL,
                        result_json TEXT NOT NULL,
                        created_by TEXT DEFAULT 'operator',
                        created_at TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_repo_observation_jobs_created
                    ON repo_observation_jobs(created_at DESC);

                    CREATE TABLE IF NOT EXISTS self_change_proposals (
                        id TEXT PRIMARY KEY,
                        observation_id TEXT NOT NULL,
                        status TEXT NOT NULL DEFAULT 'pending_review',
                        title TEXT NOT NULL,
                        intent TEXT NOT NULL,
                        risk_level TEXT NOT NULL,
                        proposal_json TEXT NOT NULL,
                        created_by TEXT DEFAULT 'operator',
                        created_at TEXT NOT NULL,
                        FOREIGN KEY(observation_id) REFERENCES repo_observation_jobs(id)
                    );
                    CREATE INDEX IF NOT EXISTS idx_self_change_proposals_created
                    ON self_change_proposals(created_at DESC);
                    """
                )
                self._migrate_project_state_v1(conn)
                self._migrate_project_state_undo_v1(conn)
                self._migrate_memory_reconciliation_v1(conn)
                self._migrate_low_risk_action_reconciliation_v1(conn)
                conn.execute(
                    "INSERT OR IGNORE INTO schema_migrations(version, applied_at) VALUES(?, ?)",
                    ("0002_memory_records_v1", _utc_now()),
                )
                conn.execute(
                    "INSERT OR IGNORE INTO schema_migrations(version, applied_at) VALUES(?, ?)",
                    ("0003_low_risk_actions_v1", _utc_now()),
                )
                conn.execute(
                    "INSERT OR IGNORE INTO schema_migrations(version, applied_at) VALUES(?, ?)",
                    ("0004_repo_intelligence_v1", _utc_now()),
                )
                conn.execute(
                    "INSERT OR IGNORE INTO schema_migrations(version, applied_at) VALUES(?, ?)",
                    ("0005_memory_reconciliation_v1", _utc_now()),
                )
                conn.execute(
                    "INSERT OR IGNORE INTO schema_migrations(version, applied_at) VALUES(?, ?)",
                    ("0006_low_risk_action_reconciliation_v1", _utc_now()),
                )
                conn.execute(
                    "INSERT OR IGNORE INTO schema_migrations(version, applied_at) VALUES(?, ?)",
                    ("0007_canonical_chat_sessions_v1", _utc_now()),
                )
                conn.execute(
                    "INSERT OR IGNORE INTO schema_migrations(version, applied_at) VALUES(?, ?)",
                    ("0008_personal_state_v1", _utc_now()),
                )
                conn.execute(
                    "INSERT OR IGNORE INTO schema_migrations(version, applied_at) VALUES(?, ?)",
                    ("0009_operator_daily_focus_v1", _utc_now()),
                )
                conn.commit()
            finally:
                conn.close()

    def seed_profile(self, profile: dict[str, Any]) -> dict[str, Any]:
        current = self.load_profile_state()
        if current:
            return current
        return self.update_profile_state(profile)

    def load_profile_state(self) -> dict[str, Any]:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute("SELECT value_json FROM profile_state WHERE key='profile'").fetchone()
            finally:
                conn.close()
        return dict(_json_load(row["value_json"] if row else "", {}))

    def update_profile_state(self, updates: dict[str, Any]) -> dict[str, Any]:
        current = self.load_profile_state()
        current.update(dict(updates or {}))
        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO profile_state(key, value_json, updated_at)
                    VALUES('profile', ?, ?)
                    ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json, updated_at=excluded.updated_at
                    """,
                    (_json_dump(current), now),
                )
                conn.commit()
            finally:
                conn.close()
        return current

    def create_chat_session(
        self,
        *,
        session_id: str,
        title: str,
        created_at: str | None = None,
        updated_at: str | None = None,
        last_preview: str = "",
        turn_count: int = 0,
    ) -> dict[str, Any]:
        now = _utc_now()
        created = str(created_at or now)
        updated = str(updated_at or created)
        with self._lock:
            conn = self._connect()
            try:
                existing = conn.execute(
                    "SELECT * FROM chat_sessions WHERE id = ?",
                    (session_id,),
                ).fetchone()
                if existing:
                    if str(existing["deleted_at"] or ""):
                        raise ValueError("session_tombstoned")
                    return self._chat_session_row_to_dict(existing)
                conn.execute(
                    """
                    INSERT INTO chat_sessions(
                        id, title, created_at, updated_at, last_preview, turn_count,
                        deleted_at, tombstone_reason, current_turn_id, turn_status,
                        last_idempotency_key
                    )
                    VALUES(?, ?, ?, ?, ?, ?, '', '', '', 'idle', '')
                    """,
                    (
                        session_id,
                        title,
                        created,
                        updated,
                        last_preview,
                        max(0, int(turn_count or 0)),
                    ),
                )
                conn.commit()
                row = conn.execute("SELECT * FROM chat_sessions WHERE id = ?", (session_id,)).fetchone()
            finally:
                conn.close()
        return self._chat_session_row_to_dict(row)

    def get_chat_session(self, session_id: str, *, include_deleted: bool = False) -> dict[str, Any] | None:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM chat_sessions WHERE id = ?",
                    (session_id,),
                ).fetchone()
            finally:
                conn.close()
        if not row or (not include_deleted and str(row["deleted_at"] or "")):
            return None
        return self._chat_session_row_to_dict(row)

    def list_chat_sessions(self, *, limit: int = 30, include_deleted: bool = False) -> list[dict[str, Any]]:
        where = "" if include_deleted else "WHERE deleted_at = ''"
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    f"SELECT * FROM chat_sessions {where} ORDER BY updated_at DESC LIMIT ?",
                    (max(1, min(500, int(limit or 30))),),
                ).fetchall()
            finally:
                conn.close()
        return [self._chat_session_row_to_dict(row) for row in rows]

    def list_chat_session_tombstone_ids(self) -> set[str]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT id FROM chat_sessions WHERE deleted_at <> ''",
                ).fetchall()
            finally:
                conn.close()
        return {str(row["id"]) for row in rows}

    def append_chat_message(
        self,
        *,
        session_id: str,
        role: str,
        text: str,
        source: str = "model_direct",
        latency_ms: int | None = None,
        metrics: dict[str, Any] | None = None,
        message_id: str | None = None,
        ts: str | None = None,
        turn_id: str = "",
        turn_status: str = "completed",
        idempotency_key: str | None = None,
        title_if_default: str = "",
    ) -> dict[str, Any]:
        message_id = str(message_id or uuid4().hex[:12])
        timestamp = str(ts or _utc_now())
        idempotency = str(idempotency_key or "").strip() or None
        row_values = (
            message_id,
            session_id,
            timestamp,
            role,
            text,
            source,
            latency_ms,
            _json_dump(dict(metrics or {})),
            turn_id,
            turn_status,
            idempotency,
            timestamp,
        )
        with self._lock:
            conn = self._connect()
            try:
                session = conn.execute(
                    "SELECT * FROM chat_sessions WHERE id = ?",
                    (session_id,),
                ).fetchone()
                if not session or str(session["deleted_at"] or ""):
                    raise ValueError("session_unavailable")
                if idempotency:
                    existing = conn.execute(
                        "SELECT * FROM chat_messages WHERE session_id = ? AND idempotency_key = ?",
                        (session_id, idempotency),
                    ).fetchone()
                    if existing:
                        return self._chat_message_row_to_dict(existing)
                try:
                    conn.execute(
                        """
                        INSERT INTO chat_messages(
                            id, session_id, ts, role, text, source, latency_ms,
                            metrics_json, turn_id, turn_status, idempotency_key, created_at
                        )
                        VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        row_values,
                    )
                except sqlite3.IntegrityError:
                    existing = conn.execute(
                        "SELECT * FROM chat_messages WHERE id = ?",
                        (message_id,),
                    ).fetchone()
                    if not existing or str(existing["session_id"] or "") != session_id:
                        raise
                    return self._chat_message_row_to_dict(existing)
                title = str(session["title"] or "")
                if role == "user" and title == "Yeni Sohbet" and title_if_default:
                    title = title_if_default
                turn_count_delta = 1 if role == "assistant" else 0
                conn.execute(
                    """
                    UPDATE chat_sessions
                    SET title = ?, updated_at = ?, last_preview = ?,
                        turn_count = turn_count + ?, current_turn_id = ?,
                        turn_status = ?,
                        last_idempotency_key = CASE WHEN ? <> '' THEN ? ELSE last_idempotency_key END
                    WHERE id = ? AND deleted_at = ''
                    """,
                    (
                        title,
                        timestamp,
                        text.strip()[:120],
                        turn_count_delta,
                        turn_id,
                        turn_status,
                        idempotency or "",
                        idempotency or "",
                        session_id,
                    ),
                )
                conn.commit()
                row = conn.execute("SELECT * FROM chat_messages WHERE id = ?", (message_id,)).fetchone()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
        return self._chat_message_row_to_dict(row)

    def list_chat_messages(self, *, session_id: str, limit: int = 200) -> list[dict[str, Any]]:
        safe_limit = max(1, min(500, int(limit or 200)))
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    """
                    SELECT * FROM (
                        SELECT rowid AS storage_order, * FROM chat_messages
                        WHERE session_id = ?
                        ORDER BY ts DESC, rowid DESC
                        LIMIT ?
                    )
                    ORDER BY ts ASC, storage_order ASC
                    """,
                    (session_id, safe_limit),
                ).fetchall()
            finally:
                conn.close()
        return [self._chat_message_row_to_dict(row) for row in rows]

    def update_chat_message_metrics(
        self,
        *,
        session_id: str,
        message_id: str,
        metrics_patch: dict[str, Any],
    ) -> dict[str, Any] | None:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM chat_messages WHERE id = ? AND session_id = ?",
                    (message_id, session_id),
                ).fetchone()
                if not row:
                    return None
                metrics = dict(_json_load(row["metrics_json"], {}))
                metrics.update(dict(metrics_patch or {}))
                conn.execute(
                    "UPDATE chat_messages SET metrics_json = ? WHERE id = ? AND session_id = ?",
                    (_json_dump(metrics), message_id, session_id),
                )
                conn.commit()
                row = conn.execute(
                    "SELECT * FROM chat_messages WHERE id = ? AND session_id = ?",
                    (message_id, session_id),
                ).fetchone()
            finally:
                conn.close()
        return self._chat_message_row_to_dict(row)

    def soft_delete_chat_session(self, session_id: str, *, reason: str = "operator_delete") -> bool:
        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT deleted_at FROM chat_sessions WHERE id = ?",
                    (session_id,),
                ).fetchone()
                if not row:
                    conn.execute(
                        """
                        INSERT INTO chat_sessions(
                            id, title, created_at, updated_at, deleted_at,
                            tombstone_reason, turn_status
                        )
                        VALUES(?, 'Silinmiş oturum', ?, ?, ?, ?, 'deleted')
                        """,
                        (session_id, now, now, now, reason),
                    )
                    conn.commit()
                    return True
                if str(row["deleted_at"] or ""):
                    return False
                conn.execute(
                    """
                    UPDATE chat_sessions
                    SET deleted_at = ?, tombstone_reason = ?, updated_at = ?, turn_status = 'deleted'
                    WHERE id = ? AND deleted_at = ''
                    """,
                    (now, reason, now, session_id),
                )
                conn.commit()
                return True
            finally:
                conn.close()

    def upsert_session_summary(
        self,
        *,
        session_id: str,
        summary_text: str,
        through_message_id: str = "",
        message_count: int = 0,
        summary_version: int = 1,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                session = conn.execute(
                    "SELECT deleted_at FROM chat_sessions WHERE id = ?",
                    (session_id,),
                ).fetchone()
                if not session or str(session["deleted_at"] or ""):
                    raise ValueError("session_unavailable")
                conn.execute(
                    """
                    INSERT INTO session_summaries(
                        session_id, summary_text, through_message_id, message_count,
                        summary_version, metadata_json, created_at, updated_at
                    )
                    VALUES(?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(session_id) DO UPDATE SET
                        summary_text = excluded.summary_text,
                        through_message_id = excluded.through_message_id,
                        message_count = excluded.message_count,
                        summary_version = excluded.summary_version,
                        metadata_json = excluded.metadata_json,
                        updated_at = excluded.updated_at
                    """,
                    (
                        session_id,
                        summary_text,
                        through_message_id,
                        max(0, int(message_count or 0)),
                        max(1, int(summary_version or 1)),
                        _json_dump(dict(metadata or {})),
                        now,
                        now,
                    ),
                )
                conn.commit()
                row = conn.execute(
                    "SELECT * FROM session_summaries WHERE session_id = ?",
                    (session_id,),
                ).fetchone()
            finally:
                conn.close()
        return self._session_summary_row_to_dict(row)

    def get_session_summary(self, session_id: str) -> dict[str, Any] | None:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    """
                    SELECT summary.* FROM session_summaries AS summary
                    JOIN chat_sessions AS session ON session.id = summary.session_id
                    WHERE summary.session_id = ? AND session.deleted_at = ''
                    """,
                    (session_id,),
                ).fetchone()
            finally:
                conn.close()
        return self._session_summary_row_to_dict(row) if row else None

    def append_session_memory(
        self,
        *,
        session_id: str,
        role: str,
        content: str,
        response_mode: str = "",
        project_id: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        row = {
            "id": uuid4().hex[:12],
            "session_id": session_id,
            "role": role,
            "content": content,
            "response_mode": response_mode,
            "project_id": project_id,
            "metadata": dict(metadata or {}),
            "created_at": _utc_now(),
        }
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO session_memory(id, session_id, role, content, response_mode, project_id, metadata_json, created_at)
                    VALUES(?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        row["id"],
                        row["session_id"],
                        row["role"],
                        row["content"],
                        row["response_mode"],
                        row["project_id"],
                        _json_dump(row["metadata"]),
                        row["created_at"],
                    ),
                )
                conn.commit()
            finally:
                conn.close()
        return row

    def list_session_memory(self, *, session_id: str, limit: int = 12) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    """
                    SELECT * FROM session_memory
                    WHERE session_id = ?
                    ORDER BY created_at DESC, rowid DESC
                    LIMIT ?
                    """,
                    (session_id, max(1, min(500, int(limit or 12)))),
                ).fetchall()
            finally:
                conn.close()
        return [self._session_row_to_dict(row) for row in rows]

    def get_session_memory_summary(self, *, session_id: str) -> dict[str, Any] | None:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    """
                    SELECT
                        session_id,
                        MIN(created_at) AS created_at,
                        MAX(created_at) AS updated_at,
                        COUNT(*) AS message_count
                    FROM session_memory
                    WHERE session_id = ?
                    GROUP BY session_id
                    """,
                    (session_id,),
                ).fetchone()
            finally:
                conn.close()
        if not row:
            return None
        return {
            "session_id": row["session_id"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "message_count": int(row["message_count"] or 0),
        }

    def list_session_memory_summaries(self, *, limit: int = 30) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    """
                    SELECT
                        session_id,
                        MIN(created_at) AS created_at,
                        MAX(created_at) AS updated_at,
                        COUNT(*) AS message_count
                    FROM session_memory
                    GROUP BY session_id
                    ORDER BY updated_at DESC
                    LIMIT ?
                    """,
                    (max(1, min(200, int(limit or 30))),),
                ).fetchall()
            finally:
                conn.close()
        return [
            {
                "session_id": row["session_id"],
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
                "message_count": int(row["message_count"] or 0),
            }
            for row in rows
        ]

    def write_long_term_memory(
        self,
        *,
        category: str,
        content: str,
        memory_key: str = "",
        project_id: str = "",
        weight: float = 1.0,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        now = _utc_now()
        row = {
            "id": uuid4().hex[:12],
            "category": category,
            "memory_key": memory_key,
            "content": content,
            "project_id": project_id,
            "weight": float(weight),
            "metadata": dict(metadata or {}),
            "created_at": now,
            "updated_at": now,
        }
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO long_term_memory(id, category, memory_key, content, project_id, weight, metadata_json, created_at, updated_at)
                    VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        row["id"],
                        row["category"],
                        row["memory_key"],
                        row["content"],
                        row["project_id"],
                        row["weight"],
                        _json_dump(row["metadata"]),
                        row["created_at"],
                        row["updated_at"],
                    ),
                )
                conn.commit()
            finally:
                conn.close()
        return row

    def search_canonical_memory_records(
        self,
        *,
        query: str,
        project_id: str = "",
        limit: int = 6,
    ) -> list[dict[str, Any]]:
        """Return bounded prompt-safe content for active, applied canonical memories."""

        tokens = {token for token in query.lower().split() if len(token) >= 3}
        selected_project_id = str(project_id or "").strip()
        bounded_limit = max(1, min(20, int(limit or 6)))
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    """
                    SELECT
                        mr.id AS memory_id,
                        mr.memory_type AS category,
                        mr.project_id AS project_id,
                        mr.content_hash AS content_hash,
                        ltm.memory_key AS memory_key,
                        ltm.content AS content,
                        ltm.weight AS weight,
                        ltm.updated_at AS updated_at
                    FROM memory_records mr
                    JOIN long_term_memory ltm ON ltm.id = mr.long_term_memory_id
                    WHERE mr.lifecycle_status = 'active'
                      AND mr.review_status = 'applied_to_memory'
                      AND (
                          (? = '' AND COALESCE(mr.project_id, '') = '')
                          OR
                          (? <> '' AND COALESCE(mr.project_id, '') IN ('', ?))
                      )
                    ORDER BY ltm.updated_at DESC
                    LIMIT 200
                    """,
                    (selected_project_id, selected_project_id, selected_project_id),
                ).fetchall()
            finally:
                conn.close()
        scored: list[tuple[float, dict[str, Any]]] = []
        for row in rows:
            item = {
                "id": str(row["memory_id"]),
                "category": str(row["category"] or ""),
                "content": str(row["content"] or ""),
                "project_id": str(row["project_id"] or ""),
            }
            if not item["content"].strip():
                continue
            score = float(row["weight"] or 1.0)
            haystack = " ".join(
                [
                    str(item.get("category") or ""),
                    str(row["memory_key"] or ""),
                    str(item.get("content") or ""),
                    str(item.get("project_id") or ""),
                ]
            ).lower()
            if selected_project_id and str(item.get("project_id") or "").strip() == selected_project_id:
                score += 1.5
            if tokens:
                matches = sum(1 for token in tokens if token in haystack)
                if (
                    matches <= 0
                    and selected_project_id
                    and str(item.get("project_id") or "").strip() != selected_project_id
                ):
                    continue
                score += matches * 0.9
            scored.append(
                (
                    score,
                    {
                        **item,
                        "_content_hash": str(row["content_hash"] or ""),
                        "_updated_at": str(row["updated_at"] or ""),
                    },
                )
            )
        scored.sort(key=lambda pair: (pair[0], pair[1]["_updated_at"]), reverse=True)

        out: list[dict[str, Any]] = []
        seen: set[str] = set()
        for _, item in scored:
            dedupe_key = item["_content_hash"] or "|".join(
                (
                    item["category"].strip().lower(),
                    item["project_id"].strip().lower(),
                    " ".join(item["content"].lower().split()),
                )
            )
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)
            out.append({key: item[key] for key in ("id", "category", "content", "project_id")})
            if len(out) >= bounded_limit:
                break
        return out

    def search_long_term_memory(self, *, query: str, project_id: str = "", limit: int = 6) -> list[dict[str, Any]]:
        """Compatibility alias; legacy-only rows are intentionally not searchable."""

        return self.search_canonical_memory_records(query=query, project_id=project_id, limit=limit)

    def apply_memory_record(
        self,
        *,
        review_item_id: str,
        memory_type: str,
        content: str,
        project_id: str = "",
        confidence: float = 0.0,
        source_ref: str = "",
        actor: str = "operator",
    ) -> tuple[dict[str, Any] | None, str]:
        normalized = " ".join(str(content or "").split()).strip()
        content_hash = hashlib.sha256(
            f"{memory_type.strip().lower()}|{project_id.strip().lower()}|{normalized.lower()}".encode("utf-8")
        ).hexdigest()
        operation_id, audit_event_id = self._memory_lifecycle_ids("apply", review_item_id)
        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                existing = conn.execute(
                    "SELECT * FROM memory_records WHERE review_item_id = ?",
                    (review_item_id,),
                ).fetchone()
                if existing:
                    record = self._memory_record_row_to_dict(existing)
                    operation_id, audit_event_id = self._existing_memory_lifecycle_ids(
                        conn,
                        memory_id=record["id"],
                        event_type="memory_applied",
                        fallback_operation_id=operation_id,
                        fallback_audit_event_id=audit_event_id,
                    )
                    record.update(operation_id=operation_id, audit_event_id=audit_event_id)
                    return record, "already_applied"
                duplicate = conn.execute(
                    "SELECT * FROM memory_records WHERE content_hash = ? AND lifecycle_status = 'active' LIMIT 1",
                    (content_hash,),
                ).fetchone()
                if duplicate:
                    return self._memory_record_row_to_dict(duplicate), "duplicate_active_memory"

                memory_id = uuid4().hex[:12]
                long_term_memory_id = uuid4().hex[:12]
                record = {
                    "id": memory_id,
                    "long_term_memory_id": long_term_memory_id,
                    "review_item_id": review_item_id,
                    "memory_type": memory_type.strip(),
                    "redacted_summary": normalized,
                    "project_id": project_id.strip(),
                    "confidence": max(0.0, min(1.0, float(confidence or 0.0))),
                    "review_status": "applied_to_memory",
                    "lifecycle_status": "active",
                    "reconciliation_status": "queue_sync_required",
                    "applied_version": 1,
                    "source_ref": source_ref.strip(),
                    "content_hash": content_hash,
                    "created_at": now,
                    "updated_at": now,
                }
                conn.execute(
                    """
                    INSERT INTO long_term_memory(
                        id, category, memory_key, content, project_id, weight, metadata_json, created_at, updated_at
                    ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        long_term_memory_id,
                        record["memory_type"],
                        review_item_id,
                        normalized,
                        record["project_id"],
                        max(0.1, record["confidence"]),
                        _json_dump({"memory_record_id": memory_id, "source_ref": record["source_ref"]}),
                        now,
                        now,
                    ),
                )
                conn.execute(
                    """
                    INSERT INTO memory_records(
                        id, long_term_memory_id, review_item_id, memory_type, redacted_summary, project_id,
                        confidence, review_status, lifecycle_status, reconciliation_status, applied_version, source_ref,
                        content_hash, created_at, updated_at
                    ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        record["id"],
                        record["long_term_memory_id"],
                        record["review_item_id"],
                        record["memory_type"],
                        record["redacted_summary"],
                        record["project_id"],
                        record["confidence"],
                        record["review_status"],
                        record["lifecycle_status"],
                        record["reconciliation_status"],
                        record["applied_version"],
                        record["source_ref"],
                        record["content_hash"],
                        record["created_at"],
                        record["updated_at"],
                    ),
                )
                self._append_memory_record_audit(
                    conn,
                    record=record,
                    event_type="memory_applied",
                    before=None,
                    after=record,
                    actor=actor,
                    summary="Approved memory candidate applied to canonical memory.",
                    operation_id=operation_id,
                    audit_event_id=audit_event_id,
                )
                conn.commit()
                record.update(operation_id=operation_id, audit_event_id=audit_event_id)
                return record, ""
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def get_memory_record(self, memory_id: str) -> dict[str, Any] | None:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute("SELECT * FROM memory_records WHERE id = ?", (memory_id,)).fetchone()
            finally:
                conn.close()
        return self._memory_record_row_to_dict(row) if row else None

    def list_memory_records(self, *, limit: int = 20, include_rolled_back: bool = True) -> list[dict[str, Any]]:
        where = "" if include_rolled_back else "WHERE lifecycle_status = 'active'"
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    f"SELECT * FROM memory_records {where} ORDER BY updated_at DESC LIMIT ?",
                    (max(1, min(100, int(limit or 20))),),
                ).fetchall()
            finally:
                conn.close()
        return [self._memory_record_row_to_dict(row) for row in rows]

    def undo_memory_record(self, memory_id: str, *, actor: str = "operator") -> tuple[dict[str, Any] | None, str]:
        operation_id, audit_event_id = self._memory_lifecycle_ids("undo", memory_id)
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute("SELECT * FROM memory_records WHERE id = ?", (memory_id,)).fetchone()
                if not row:
                    return None, "memory_record_not_found"
                before = self._memory_record_row_to_dict(row)
                if before["lifecycle_status"] == "rolled_back":
                    operation_id, audit_event_id = self._existing_memory_lifecycle_ids(
                        conn,
                        memory_id=before["id"],
                        event_type="memory_rolled_back",
                        fallback_operation_id=operation_id,
                        fallback_audit_event_id=audit_event_id,
                    )
                    before.update(operation_id=operation_id, audit_event_id=audit_event_id)
                    return before, "already_undone"
                if before["lifecycle_status"] != "active":
                    return before, "memory_record_not_active"
                now = _utc_now()
                conn.execute(
                    """
                    UPDATE memory_records
                    SET lifecycle_status='rolled_back', reconciliation_status='queue_sync_required',
                        applied_version=applied_version + 1, updated_at=?
                    WHERE id=?
                    """,
                    (now, memory_id),
                )
                after_row = conn.execute("SELECT * FROM memory_records WHERE id = ?", (memory_id,)).fetchone()
                after = self._memory_record_row_to_dict(after_row)
                self._append_memory_record_audit(
                    conn,
                    record=after,
                    event_type="memory_rolled_back",
                    before=before,
                    after=after,
                    actor=actor,
                    summary="Applied memory was rolled back and excluded from retrieval.",
                    operation_id=operation_id,
                    audit_event_id=audit_event_id,
                )
                conn.commit()
                after.update(operation_id=operation_id, audit_event_id=audit_event_id)
                return after, ""
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def set_memory_reconciliation_status(
        self,
        memory_id: str,
        *,
        status: str,
        operation_id: str,
        audit_event_id: str,
    ) -> dict[str, Any] | None:
        bounded_status = str(status or "").strip()
        if bounded_status not in {"synchronized", "queue_sync_required"}:
            raise ValueError("invalid_memory_reconciliation_status")
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute("SELECT * FROM memory_records WHERE id = ?", (memory_id,)).fetchone()
                if not row:
                    return None
                audit = conn.execute(
                    "SELECT metadata_json FROM memory_record_audit WHERE id=? AND memory_id=?",
                    (audit_event_id, memory_id),
                ).fetchone()
                if not audit:
                    raise ValueError("memory_audit_event_not_found")
                metadata = dict(_json_load(audit["metadata_json"], {}))
                metadata.update(
                    {
                        "operation_id": operation_id,
                        "reconciliation_status": bounded_status,
                    }
                )
                conn.execute(
                    "UPDATE memory_records SET reconciliation_status=?, updated_at=? WHERE id=?",
                    (bounded_status, _utc_now(), memory_id),
                )
                conn.execute(
                    "UPDATE memory_record_audit SET metadata_json=? WHERE id=? AND memory_id=?",
                    (_json_dump(metadata), audit_event_id, memory_id),
                )
                conn.commit()
                updated = conn.execute("SELECT * FROM memory_records WHERE id = ?", (memory_id,)).fetchone()
                return self._memory_record_row_to_dict(updated) if updated else None
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def create_low_risk_action_proposal(
        self,
        *,
        operation: str,
        target: str,
        redacted_summary: str,
        payload: dict[str, Any],
        payload_hash: str,
        created_by: str,
    ) -> dict[str, Any]:
        now = _utc_now()
        row = {
            "id": f"actprop_{uuid4().hex[:16]}",
            "operation": operation,
            "status": "pending_approval",
            "risk_level": "low",
            "target": target,
            "redacted_summary": redacted_summary,
            "payload": dict(payload),
            "payload_hash": payload_hash,
            "created_by": created_by,
            "created_at": now,
            "updated_at": now,
        }
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO low_risk_action_proposals(
                        id, operation, status, risk_level, target, redacted_summary,
                        payload_json, payload_hash, created_by, created_at, updated_at
                    ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        row["id"],
                        row["operation"],
                        row["status"],
                        row["risk_level"],
                        row["target"],
                        row["redacted_summary"],
                        _json_dump(row["payload"]),
                        row["payload_hash"],
                        row["created_by"],
                        row["created_at"],
                        row["updated_at"],
                    ),
                )
                conn.commit()
            finally:
                conn.close()
        return row

    def get_low_risk_action_proposal(self, proposal_id: str) -> dict[str, Any] | None:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM low_risk_action_proposals WHERE id = ?",
                    (proposal_id,),
                ).fetchone()
            finally:
                conn.close()
        return self._low_risk_action_proposal_row_to_dict(row) if row else None

    def list_low_risk_action_proposals(self, *, limit: int = 20) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    """
                    SELECT
                        proposal.id,
                        proposal.operation,
                        proposal.status,
                        proposal.risk_level,
                        proposal.redacted_summary,
                        proposal.created_at,
                        CASE
                            WHEN execution.updated_at > proposal.updated_at THEN execution.updated_at
                            ELSE proposal.updated_at
                        END AS updated_at,
                        execution.id AS execution_id,
                        execution.status AS execution_status,
                        execution.rollback_status AS execution_rollback_status,
                        execution.reconciliation_status AS execution_reconciliation_status
                    FROM low_risk_action_proposals AS proposal
                    LEFT JOIN low_risk_action_executions AS execution
                      ON execution.id = (
                          SELECT latest.id
                          FROM low_risk_action_executions AS latest
                          WHERE latest.proposal_id = proposal.id
                          ORDER BY latest.updated_at DESC, latest.id DESC
                          LIMIT 1
                      )
                    ORDER BY updated_at DESC
                    LIMIT ?
                    """,
                    (max(1, min(100, int(limit or 20))),),
                ).fetchall()
            finally:
                conn.close()
        return [self._low_risk_action_proposal_list_row_to_dict(row) for row in rows]

    def update_low_risk_action_proposal_status(self, proposal_id: str, status: str) -> dict[str, Any] | None:
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    "UPDATE low_risk_action_proposals SET status=?, updated_at=? WHERE id=?",
                    (status, _utc_now(), proposal_id),
                )
                conn.commit()
            finally:
                conn.close()
        return self.get_low_risk_action_proposal(proposal_id)

    def create_low_risk_action_execution(
        self,
        *,
        proposal_id: str,
        approval_id: str,
        operation: str,
        target: str,
        result_hash: str,
    ) -> dict[str, Any]:
        now = _utc_now()
        row = {
            "id": f"actexec_{uuid4().hex[:16]}",
            "proposal_id": proposal_id,
            "approval_id": approval_id,
            "operation": operation,
            "status": "executed",
            "target": target,
            "result_hash": result_hash,
            "rollback_status": "available",
            "created_at": now,
            "updated_at": now,
        }
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO low_risk_action_executions(
                        id, proposal_id, approval_id, operation, status, target,
                        result_hash, rollback_status, created_at, updated_at
                    ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        row["id"],
                        row["proposal_id"],
                        row["approval_id"],
                        row["operation"],
                        row["status"],
                        row["target"],
                        row["result_hash"],
                        row["rollback_status"],
                        row["created_at"],
                        row["updated_at"],
                    ),
                )
                conn.commit()
            finally:
                conn.close()
        return row

    def prepare_low_risk_action_execution(
        self,
        *,
        execution_id: str,
        operation_id: str,
        audit_event_id: str,
        proposal_id: str,
        approval_id: str,
        operation: str,
        target: str,
        result_hash: str,
    ) -> dict[str, Any]:
        """Reserve one approval-bound execution and its audit row atomically."""

        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                existing = conn.execute(
                    "SELECT * FROM low_risk_action_executions WHERE operation_id=?",
                    (operation_id,),
                ).fetchone()
                if existing:
                    conn.commit()
                    return self._low_risk_action_execution_row_to_dict(existing)
                proposal = conn.execute(
                    "SELECT status FROM low_risk_action_proposals WHERE id=?",
                    (proposal_id,),
                ).fetchone()
                if not proposal:
                    raise ValueError("action_proposal_not_found")
                if str(proposal["status"]) != "approval_pending":
                    raise ValueError("action_proposal_not_executable")
                conn.execute(
                    """
                    INSERT INTO low_risk_action_executions(
                        id, proposal_id, approval_id, operation, status, target,
                        result_hash, rollback_status, operation_id,
                        reconciliation_status, audit_event_id, created_at, updated_at
                    ) VALUES(?, ?, ?, ?, 'preparing', ?, ?, 'unavailable', ?,
                             'file_write_required', ?, ?, ?)
                    """,
                    (
                        execution_id,
                        proposal_id,
                        approval_id,
                        operation,
                        target,
                        result_hash,
                        operation_id,
                        audit_event_id,
                        now,
                        now,
                    ),
                )
                conn.execute(
                    "UPDATE low_risk_action_proposals SET status='executing', updated_at=? WHERE id=?",
                    (now, proposal_id),
                )
                conn.execute(
                    """
                    INSERT INTO action_audit(
                        id, action_type, target, scope, status, approval_state,
                        summary, metadata_json, created_at
                    ) VALUES(?, ?, ?, 'docs/operator-output', 'prepared', 'pending', ?, ?, ?)
                    """,
                    (
                        audit_event_id,
                        operation,
                        target,
                        "Approved operator document execution prepared.",
                        _json_dump(
                            {
                                "operation_id": operation_id,
                                "proposal_id": proposal_id,
                                "execution_id": execution_id,
                                "reconciliation_status": "file_write_required",
                            }
                        ),
                        now,
                    ),
                )
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
        return self.get_low_risk_action_execution(execution_id) or {}

    def get_low_risk_action_execution_by_operation(self, operation_id: str) -> dict[str, Any] | None:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM low_risk_action_executions WHERE operation_id=?",
                    (operation_id,),
                ).fetchone()
            finally:
                conn.close()
        return self._low_risk_action_execution_row_to_dict(row) if row else None

    def record_low_risk_action_file_result(self, execution_id: str) -> dict[str, Any]:
        """Commit file-created state, proposal state and audit state together."""

        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute(
                    "SELECT * FROM low_risk_action_executions WHERE id=?",
                    (execution_id,),
                ).fetchone()
                if not row:
                    raise ValueError("action_execution_not_found")
                if (
                    str(row["status"]) != "preparing"
                    or str(row["reconciliation_status"]) != "file_write_required"
                ):
                    raise ValueError("action_execution_state_invalid")
                conn.execute(
                    """
                    UPDATE low_risk_action_executions
                    SET status='executed', rollback_status='available',
                        reconciliation_status='approval_sync_required', updated_at=?
                    WHERE id=?
                    """,
                    (now, execution_id),
                )
                conn.execute(
                    "UPDATE low_risk_action_proposals SET status='executed', updated_at=? WHERE id=?",
                    (now, row["proposal_id"]),
                )
                conn.execute(
                    """
                    UPDATE action_audit
                    SET status='reconciliation_required', approval_state='pending',
                        summary=?, metadata_json=?
                    WHERE id=?
                    """,
                    (
                        "Operator document created; approval ledger synchronization required.",
                        _json_dump(
                            {
                                "operation_id": row["operation_id"],
                                "proposal_id": row["proposal_id"],
                                "execution_id": execution_id,
                                "reconciliation_status": "approval_sync_required",
                            }
                        ),
                        row["audit_event_id"],
                    ),
                )
                if conn.execute("SELECT changes()").fetchone()[0] != 1:
                    raise ValueError("action_audit_event_missing")
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
        return self.get_low_risk_action_execution(execution_id) or {}

    def mark_low_risk_action_consistent(self, execution_id: str) -> dict[str, Any]:
        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute(
                    "SELECT * FROM low_risk_action_executions WHERE id=?",
                    (execution_id,),
                ).fetchone()
                if not row:
                    raise ValueError("action_execution_not_found")
                if str(row["status"]) != "executed" or str(row["reconciliation_status"]) not in {
                    "approval_sync_required",
                    "consistent",
                }:
                    raise ValueError("action_execution_state_invalid")
                conn.execute(
                    "UPDATE low_risk_action_executions SET reconciliation_status='consistent', updated_at=? WHERE id=?",
                    (now, execution_id),
                )
                conn.execute(
                    """
                    UPDATE action_audit
                    SET status='ok', approval_state='used', summary=?, metadata_json=?
                    WHERE id=?
                    """,
                    (
                        "Approved operator document created.",
                        _json_dump(
                            {
                                "operation_id": row["operation_id"],
                                "proposal_id": row["proposal_id"],
                                "execution_id": execution_id,
                                "reconciliation_status": "consistent",
                            }
                        ),
                        row["audit_event_id"],
                    ),
                )
                if conn.execute("SELECT changes()").fetchone()[0] != 1:
                    raise ValueError("action_audit_event_missing")
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
        return self.get_low_risk_action_execution(execution_id) or {}

    def set_low_risk_action_reconciliation_status(
        self,
        execution_id: str,
        status: str,
    ) -> dict[str, Any] | None:
        allowed = {"file_missing", "content_mismatch", "state_sync_required"}
        if status not in allowed:
            raise ValueError("invalid_action_reconciliation_status")
        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute(
                    "SELECT * FROM low_risk_action_executions WHERE id=?",
                    (execution_id,),
                ).fetchone()
                if not row:
                    conn.commit()
                    return None
                conn.execute(
                    "UPDATE low_risk_action_executions SET reconciliation_status=?, updated_at=? WHERE id=?",
                    (status, now, execution_id),
                )
                conn.execute(
                    """
                    UPDATE action_audit
                    SET status='reconciliation_required', summary=?, metadata_json=?
                    WHERE id=?
                    """,
                    (
                        "Operator action requires manual reconciliation.",
                        _json_dump(
                            {
                                "operation_id": row["operation_id"],
                                "proposal_id": row["proposal_id"],
                                "execution_id": execution_id,
                                "reconciliation_status": status,
                            }
                        ),
                        row["audit_event_id"],
                    ),
                )
                if conn.execute("SELECT changes()").fetchone()[0] != 1:
                    raise ValueError("action_audit_event_missing")
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
        return self.get_low_risk_action_execution(execution_id)

    def prepare_low_risk_action_undo(
        self,
        execution_id: str,
        *,
        undo_operation_id: str,
        undo_audit_event_id: str,
        actor: str,
    ) -> dict[str, Any]:
        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute(
                    "SELECT * FROM low_risk_action_executions WHERE id=?",
                    (execution_id,),
                ).fetchone()
                if not row:
                    raise ValueError("action_execution_not_found")
                if str(row["status"]) == "undone":
                    conn.commit()
                    return self._low_risk_action_execution_row_to_dict(row)
                if str(row["status"]) != "executed" or str(row["rollback_status"]) != "available":
                    raise ValueError("action_rollback_not_available")
                if str(row["reconciliation_status"]) not in {"consistent", "undo_pending"}:
                    raise ValueError("action_reconciliation_required")
                conn.execute(
                    """
                    UPDATE low_risk_action_executions
                    SET reconciliation_status='undo_pending', undo_operation_id=?, updated_at=?
                    WHERE id=?
                    """,
                    (undo_operation_id, now, execution_id),
                )
                conn.execute(
                    """
                    INSERT OR IGNORE INTO action_audit(
                        id, action_type, target, scope, status, approval_state,
                        summary, metadata_json, created_at
                    ) VALUES(?, 'document.undo', ?, 'docs/operator-output', 'prepared',
                             'operator_confirmed', ?, ?, ?)
                    """,
                    (
                        undo_audit_event_id,
                        row["target"],
                        "Operator document rollback prepared.",
                        _json_dump(
                            {
                                "operation_id": undo_operation_id,
                                "execution_id": execution_id,
                                "actor": str(actor or "operator")[:80],
                                "reconciliation_status": "undo_pending",
                            }
                        ),
                        now,
                    ),
                )
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
        return self.get_low_risk_action_execution(execution_id) or {}

    def complete_low_risk_action_undo(
        self,
        execution_id: str,
        *,
        undo_audit_event_id: str,
        actor: str,
    ) -> dict[str, Any]:
        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute(
                    "SELECT * FROM low_risk_action_executions WHERE id=?",
                    (execution_id,),
                ).fetchone()
                if not row:
                    raise ValueError("action_execution_not_found")
                if str(row["status"]) == "undone":
                    conn.commit()
                    return self._low_risk_action_execution_row_to_dict(row)
                if str(row["reconciliation_status"]) != "undo_pending":
                    raise ValueError("action_undo_not_prepared")
                conn.execute(
                    """
                    UPDATE low_risk_action_executions
                    SET status='undone', rollback_status='used',
                        reconciliation_status='consistent', updated_at=?
                    WHERE id=?
                    """,
                    (now, execution_id),
                )
                conn.execute(
                    "UPDATE low_risk_action_proposals SET status='undone', updated_at=? WHERE id=?",
                    (now, row["proposal_id"]),
                )
                conn.execute(
                    """
                    UPDATE action_audit
                    SET status='ok', summary=?, metadata_json=?
                    WHERE id=?
                    """,
                    (
                        "Operator-created document rolled back.",
                        _json_dump(
                            {
                                "operation_id": row["undo_operation_id"],
                                "execution_id": execution_id,
                                "actor": str(actor or "operator")[:80],
                                "reconciliation_status": "consistent",
                            }
                        ),
                        undo_audit_event_id,
                    ),
                )
                if conn.execute("SELECT changes()").fetchone()[0] != 1:
                    raise ValueError("action_undo_audit_event_missing")
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
        return self.get_low_risk_action_execution(execution_id) or {}

    def get_low_risk_action_execution(self, execution_id: str) -> dict[str, Any] | None:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM low_risk_action_executions WHERE id = ?",
                    (execution_id,),
                ).fetchone()
            finally:
                conn.close()
        return self._low_risk_action_execution_row_to_dict(row) if row else None

    def mark_low_risk_action_undone(self, execution_id: str) -> dict[str, Any] | None:
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    UPDATE low_risk_action_executions
                    SET status='undone', rollback_status='used', updated_at=?
                    WHERE id=? AND status='executed'
                    """,
                    (_utc_now(), execution_id),
                )
                conn.commit()
            finally:
                conn.close()
        return self.get_low_risk_action_execution(execution_id)

    def create_repo_observation(
        self,
        *,
        repo_fingerprint: str,
        model_mode: str,
        summary: str,
        result: dict[str, Any],
        created_by: str,
        status: str = "completed",
    ) -> dict[str, Any]:
        safe_status = str(status or "completed")
        if safe_status not in {"completed", "partial"}:
            safe_status = "partial"
        row = {
            "id": f"obs_{uuid4().hex[:16]}",
            "status": safe_status,
            "repo_fingerprint": repo_fingerprint,
            "model_mode": model_mode,
            "summary": summary,
            "result": dict(result),
            "created_by": created_by,
            "created_at": _utc_now(),
        }
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO repo_observation_jobs(
                        id, status, repo_fingerprint, model_mode, summary,
                        result_json, created_by, created_at
                    ) VALUES(?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        row["id"],
                        row["status"],
                        row["repo_fingerprint"],
                        row["model_mode"],
                        row["summary"],
                        _json_dump(row["result"]),
                        row["created_by"],
                        row["created_at"],
                    ),
                )
                conn.commit()
            finally:
                conn.close()
        return row

    def get_repo_observation(self, observation_id: str) -> dict[str, Any] | None:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM repo_observation_jobs WHERE id = ?",
                    (observation_id,),
                ).fetchone()
            finally:
                conn.close()
        return self._repo_observation_row_to_dict(row) if row else None

    def latest_repo_observation(self) -> dict[str, Any] | None:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM repo_observation_jobs ORDER BY created_at DESC, id DESC LIMIT 1"
                ).fetchone()
            finally:
                conn.close()
        return self._repo_observation_row_to_dict(row) if row else None

    def create_self_change_proposal(
        self,
        *,
        observation_id: str,
        title: str,
        intent: str,
        risk_level: str,
        proposal: dict[str, Any],
        created_by: str,
    ) -> dict[str, Any]:
        row = {
            "id": f"selfprop_{uuid4().hex[:16]}",
            "observation_id": observation_id,
            "status": "pending_review",
            "title": title,
            "intent": intent,
            "risk_level": risk_level,
            "proposal": dict(proposal),
            "created_by": created_by,
            "created_at": _utc_now(),
        }
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO self_change_proposals(
                        id, observation_id, status, title, intent, risk_level,
                        proposal_json, created_by, created_at
                    ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        row["id"],
                        row["observation_id"],
                        row["status"],
                        row["title"],
                        row["intent"],
                        row["risk_level"],
                        _json_dump(row["proposal"]),
                        row["created_by"],
                        row["created_at"],
                    ),
                )
                conn.commit()
            finally:
                conn.close()
        return row

    def create_project(
        self,
        *,
        name: str,
        goal: str = "",
        status: str = "active",
        priority: int = 3,
        current_focus: str = "",
        next_actions: list[str] | None = None,
        blocked_by: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        now = _utc_now()
        row = {
            "id": uuid4().hex[:12],
            "name": name.strip(),
            "goal": goal.strip(),
            "status": status.strip() or "active",
            "priority": max(1, min(5, int(priority or 3))),
            "current_focus": current_focus.strip(),
            "next_actions": list(next_actions or []),
            "blocked_by": list(blocked_by or []),
            "metadata": dict(metadata or {}),
            "created_at": now,
            "updated_at": now,
        }
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO projects(id, name, goal, status, priority, current_focus, next_actions_json, blocked_by_json, metadata_json, created_at, updated_at)
                    VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        row["id"],
                        row["name"],
                        row["goal"],
                        row["status"],
                        row["priority"],
                        row["current_focus"],
                        _json_dump(row["next_actions"]),
                        _json_dump(row["blocked_by"]),
                        _json_dump(row["metadata"]),
                        row["created_at"],
                        row["updated_at"],
                    ),
                )
                state = self._legacy_project_to_state(row)
                self._insert_project_state(conn, state)
                self._append_project_state_audit(
                    conn,
                    project_id=row["id"],
                    event_type="project_state_created",
                    before=None,
                    after=state,
                    summary="Canonical project state created with project record.",
                    actor="project_service",
                )
                conn.commit()
            finally:
                conn.close()
        return row

    def update_project(self, project_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        current = self.get_project(project_id)
        if not current:
            return None
        merged = dict(current)
        merged.update({k: v for k, v in dict(updates or {}).items() if v is not None})
        merged["updated_at"] = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    UPDATE projects
                    SET name=?, goal=?, status=?, priority=?, current_focus=?, next_actions_json=?, blocked_by_json=?, metadata_json=?, updated_at=?
                    WHERE id=?
                    """,
                    (
                        str(merged.get("name") or "").strip(),
                        str(merged.get("goal") or "").strip(),
                        str(merged.get("status") or "active").strip(),
                        max(1, min(5, int(merged.get("priority") or 3))),
                        str(merged.get("current_focus") or "").strip(),
                        _json_dump(list(merged.get("next_actions") or [])),
                        _json_dump(list(merged.get("blocked_by") or [])),
                        _json_dump(dict(merged.get("metadata") or {})),
                        merged["updated_at"],
                        project_id,
                    ),
                )
                before_state = self._get_project_state_conn(conn, project_id)
                state_updates = self._legacy_project_to_state(merged)
                if before_state:
                    state_updates.update(
                        {
                            "current_phase": str(
                                dict(merged.get("metadata") or {}).get("current_phase")
                                or before_state["current_phase"]
                            ),
                            "open_loops": before_state["open_loops"],
                            "decisions": before_state["decisions"],
                            "source_refs": before_state["source_refs"],
                            "last_reviewed_at": before_state["last_reviewed_at"],
                            "version": int(before_state["version"] or 1) + 1,
                            "created_at": before_state["created_at"],
                        }
                    )
                self._upsert_project_state(conn, state_updates)
                self._append_project_state_audit(
                    conn,
                    project_id=project_id,
                    event_type="legacy_project_sync",
                    before=before_state,
                    after=state_updates,
                    summary="Compatibility project update synchronized to canonical state.",
                    actor="project_service",
                )
                conn.commit()
            finally:
                conn.close()
        return self.get_project(project_id)

    def get_project(self, project_id: str) -> dict[str, Any] | None:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
            finally:
                conn.close()
        return self._project_row_to_dict(row) if row else None

    def list_projects(self, *, limit: int = 24, include_archived: bool = True) -> list[dict[str, Any]]:
        where = "" if include_archived else "WHERE status != 'archived'"
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    f"""
                    SELECT * FROM projects
                    {where}
                    ORDER BY priority DESC, updated_at DESC
                    LIMIT ?
                    """,
                    (max(1, min(200, int(limit or 24))),),
                ).fetchall()
            finally:
                conn.close()
        return [self._project_row_to_dict(row) for row in rows]

    def get_project_state(self, project_id: str) -> dict[str, Any] | None:
        with self._lock:
            conn = self._connect()
            try:
                return self._get_project_state_conn(conn, project_id)
            finally:
                conn.close()

    def create_project_state_proposal(
        self,
        *,
        project_id: str,
        proposal: dict[str, Any],
        reason: str = "",
        source: str = "user",
    ) -> dict[str, Any] | None:
        if not self.get_project(project_id):
            return None
        row = {
            "id": uuid4().hex[:12],
            "project_id": project_id,
            "status": "pending_review",
            "proposal": dict(proposal or {}),
            "reason": str(reason or "").strip(),
            "source": str(source or "user").strip() or "user",
            "created_at": _utc_now(),
            "reviewed_at": "",
        }
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO project_state_proposals(
                        id, project_id, status, proposal_json, reason, source, created_at, reviewed_at
                    ) VALUES(?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        row["id"],
                        row["project_id"],
                        row["status"],
                        _json_dump(row["proposal"]),
                        row["reason"],
                        row["source"],
                        row["created_at"],
                        row["reviewed_at"],
                    ),
                )
                self._append_project_state_audit(
                    conn,
                    project_id=project_id,
                    event_type="project_state_proposal_created",
                    before=None,
                    after={"changed_fields": sorted(row["proposal"])},
                    summary="Project state proposal created; canonical state was not changed.",
                    actor=row["source"],
                    metadata={"proposal_id": row["id"]},
                )
                conn.commit()
            finally:
                conn.close()
        return row

    def list_project_state_proposals(
        self,
        project_id: str,
        *,
        limit: int = 50,
    ) -> dict[str, Any] | None:
        with self._lock:
            conn = self._connect()
            try:
                project = conn.execute(
                    "SELECT id FROM projects WHERE id = ?",
                    (project_id,),
                ).fetchone()
                state = self._get_project_state_conn(conn, project_id)
                if not project or not state:
                    return None
                rows = conn.execute(
                    """
                    SELECT * FROM project_state_proposals
                    WHERE project_id = ?
                    ORDER BY created_at DESC, id DESC
                    LIMIT ?
                    """,
                    (project_id, max(1, min(100, int(limit or 50)))),
                ).fetchall()
            finally:
                conn.close()
        return {
            "project_id": project_id,
            "canonical_version": int(state["version"] or 1),
            "proposals": [
                {
                    **self._project_state_proposal_row_to_dict(row),
                    "undo_available": self._project_state_proposal_undo_available(
                        row,
                        canonical_version=int(state["version"] or 1),
                    ),
                }
                for row in rows
            ],
        }

    def apply_project_state_proposal(
        self,
        *,
        project_id: str,
        proposal_id: str,
        expected_version: int,
        actor: str = "user",
    ) -> dict[str, Any]:
        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                proposal_row = conn.execute(
                    "SELECT * FROM project_state_proposals WHERE id = ?",
                    (proposal_id,),
                ).fetchone()
                if not proposal_row or str(proposal_row["project_id"]) != project_id:
                    raise ProjectStateProposalError("project_state_proposal_not_found")
                if str(proposal_row["status"]) != "pending_review":
                    raise ProjectStateProposalError("project_state_proposal_not_pending")

                project_row = conn.execute(
                    "SELECT id, name, status FROM projects WHERE id = ?",
                    (project_id,),
                ).fetchone()
                before = self._get_project_state_conn(conn, project_id)
                if not project_row or not before:
                    raise ProjectStateProposalError("project_state_not_found")

                current_version = int(before["version"] or 1)
                if int(expected_version) != current_version:
                    raise ProjectStateProposalError("project_state_version_conflict")

                proposal = dict(_json_load(proposal_row["proposal_json"], {}))
                changed_fields = sorted(field for field in PROJECT_STATE_FIELDS if field in proposal)
                if not changed_fields:
                    raise ProjectStateProposalError("project_state_proposal_empty")
                if _project_state_has_sensitive_value(proposal):
                    raise ProjectStateProposalError("project_state_proposal_sensitive")
                before_snapshot = self._project_state_undo_snapshot(before)

                after = dict(before)
                for field in PROJECT_STATE_TEXT_FIELDS:
                    if field in proposal:
                        after[field] = str(proposal[field] or "").strip()
                for field in PROJECT_STATE_LIST_FIELDS:
                    if field in proposal:
                        after[field] = self._string_list(proposal[field])
                after.update(
                    {
                        "last_reviewed_at": now,
                        "version": current_version + 1,
                        "updated_at": now,
                    }
                )

                self._upsert_project_state(conn, after)
                project_update = conn.execute(
                    """
                    UPDATE projects
                    SET goal = ?, current_focus = ?, next_actions_json = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        after["purpose"],
                        after["current_focus"],
                        _json_dump(after["next_actions"]),
                        now,
                        project_id,
                    ),
                )
                proposal_update = conn.execute(
                    """
                    UPDATE project_state_proposals
                    SET status = 'applied', reviewed_at = ?, before_state_json = ?,
                        before_state_hash = ?, applied_version = ?, undone_at = '', undo_reason = ''
                    WHERE id = ? AND project_id = ? AND status = 'pending_review'
                    """,
                    (
                        now,
                        _json_dump(before_snapshot),
                        self._state_hash(before_snapshot),
                        current_version + 1,
                        proposal_id,
                        project_id,
                    ),
                )
                if project_update.rowcount != 1 or proposal_update.rowcount != 1:
                    raise ProjectStateProposalError("project_state_proposal_apply_conflict")

                self._append_project_state_audit(
                    conn,
                    project_id=project_id,
                    event_type="project_state_proposal_applied",
                    before=before,
                    after=after,
                    summary="Reviewed project state proposal applied to canonical state.",
                    actor=actor,
                    metadata={
                        "proposal_id": proposal_id,
                        "changed_fields": changed_fields,
                        "previous_version": current_version,
                        "version": current_version + 1,
                    },
                )
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

        return {
            "id": proposal_id,
            "project_id": project_id,
            "status": "applied",
            "changed_fields": changed_fields,
            "previous_version": current_version,
            "version": current_version + 1,
            "reviewed_at": now,
            "state": {
                **after,
                "project_name": str(project_row["name"]),
                "status": str(project_row["status"]),
            },
        }

    def undo_project_state_proposal(
        self,
        *,
        project_id: str,
        proposal_id: str,
        expected_version: int,
        reason: str,
        actor: str = "user",
    ) -> dict[str, Any]:
        normalized_reason = " ".join(str(reason or "").split())
        if len(normalized_reason) < 3 or len(normalized_reason) > 500:
            raise ProjectStateProposalError("project_state_proposal_undo_reason_invalid")
        if _project_state_has_sensitive_value(normalized_reason):
            raise ProjectStateProposalError("project_state_proposal_undo_reason_sensitive")

        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                proposal_row = conn.execute(
                    "SELECT * FROM project_state_proposals WHERE id = ?",
                    (proposal_id,),
                ).fetchone()
                if not proposal_row or str(proposal_row["project_id"]) != project_id:
                    raise ProjectStateProposalError("project_state_proposal_not_found")

                proposal_status = str(proposal_row["status"] or "")
                if proposal_status == "undone":
                    raise ProjectStateProposalError("project_state_proposal_already_undone")
                if proposal_status != "applied":
                    raise ProjectStateProposalError("project_state_proposal_not_applied")

                project_row = conn.execute(
                    "SELECT id, name, status FROM projects WHERE id = ?",
                    (project_id,),
                ).fetchone()
                before = self._get_project_state_conn(conn, project_id)
                if not project_row or not before:
                    raise ProjectStateProposalError("project_state_not_found")

                current_version = int(before["version"] or 1)
                if int(expected_version) != current_version:
                    raise ProjectStateProposalError("project_state_version_conflict")

                applied_version = int(proposal_row["applied_version"] or 0)
                snapshot_hash = str(proposal_row["before_state_hash"] or "").strip()
                if (
                    applied_version < 2
                    or not str(proposal_row["before_state_json"] or "").strip()
                    or not snapshot_hash
                ):
                    raise ProjectStateProposalError("project_state_proposal_undo_unavailable")
                if current_version != applied_version:
                    raise ProjectStateProposalError("project_state_proposal_undo_stale")

                restored = self._load_project_state_undo_snapshot(
                    proposal_row["before_state_json"],
                    project_id=project_id,
                    applied_version=applied_version,
                )
                if self._state_hash(restored) != snapshot_hash:
                    raise ProjectStateProposalError("project_state_proposal_snapshot_integrity")
                proposal = dict(_json_load(proposal_row["proposal_json"], {}))
                changed_fields = sorted(field for field in PROJECT_STATE_FIELDS if field in proposal)
                restored.update(
                    {
                        "last_reviewed_at": now,
                        "version": current_version + 1,
                        "updated_at": now,
                    }
                )

                self._upsert_project_state(conn, restored)
                project_update = conn.execute(
                    """
                    UPDATE projects
                    SET goal = ?, current_focus = ?, next_actions_json = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        restored["purpose"],
                        restored["current_focus"],
                        _json_dump(restored["next_actions"]),
                        now,
                        project_id,
                    ),
                )
                proposal_update = conn.execute(
                    """
                    UPDATE project_state_proposals
                    SET status = 'undone', undone_at = ?, undo_reason = ?
                    WHERE id = ? AND project_id = ? AND status = 'applied' AND applied_version = ?
                    """,
                    (now, normalized_reason, proposal_id, project_id, current_version),
                )
                if project_update.rowcount != 1 or proposal_update.rowcount != 1:
                    raise ProjectStateProposalError("project_state_proposal_undo_conflict")

                self._append_project_state_audit(
                    conn,
                    project_id=project_id,
                    event_type="project_state_proposal_undone",
                    before=before,
                    after=restored,
                    summary="Applied project state proposal was undone through explicit review.",
                    actor=actor,
                    metadata={
                        "proposal_id": proposal_id,
                        "changed_fields": changed_fields,
                        "applied_version": applied_version,
                        "previous_version": current_version,
                        "version": current_version + 1,
                        "reason_recorded": True,
                    },
                )
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

        return {
            "id": proposal_id,
            "project_id": project_id,
            "status": "undone",
            "changed_fields": changed_fields,
            "previous_version": current_version,
            "version": current_version + 1,
            "reviewed_at": str(proposal_row["reviewed_at"] or ""),
            "undone_at": now,
            "state": {
                **restored,
                "project_name": str(project_row["name"]),
                "status": str(project_row["status"]),
            },
        }

    def reject_project_state_proposal(
        self,
        *,
        project_id: str,
        proposal_id: str,
        actor: str = "user",
    ) -> dict[str, Any]:
        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                proposal_row = conn.execute(
                    "SELECT * FROM project_state_proposals WHERE id = ?",
                    (proposal_id,),
                ).fetchone()
                if not proposal_row or str(proposal_row["project_id"]) != project_id:
                    raise ProjectStateProposalError("project_state_proposal_not_found")
                if str(proposal_row["status"]) != "pending_review":
                    raise ProjectStateProposalError("project_state_proposal_not_pending")

                state = self._get_project_state_conn(conn, project_id)
                if not state:
                    raise ProjectStateProposalError("project_state_not_found")
                proposal = dict(_json_load(proposal_row["proposal_json"], {}))
                changed_fields = sorted(field for field in PROJECT_STATE_FIELDS if field in proposal)
                proposal_update = conn.execute(
                    """
                    UPDATE project_state_proposals
                    SET status = 'rejected', reviewed_at = ?
                    WHERE id = ? AND project_id = ? AND status = 'pending_review'
                    """,
                    (now, proposal_id, project_id),
                )
                if proposal_update.rowcount != 1:
                    raise ProjectStateProposalError("project_state_proposal_reject_conflict")

                self._append_project_state_audit(
                    conn,
                    project_id=project_id,
                    event_type="project_state_proposal_rejected",
                    before={"status": "pending_review", "changed_fields": changed_fields},
                    after={"status": "rejected", "changed_fields": changed_fields},
                    summary="Reviewed project state proposal rejected; canonical state was not changed.",
                    actor=actor,
                    metadata={"proposal_id": proposal_id, "changed_fields": changed_fields},
                )
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

        return {
            "id": proposal_id,
            "project_id": project_id,
            "status": "rejected",
            "changed_fields": changed_fields,
            "version": int(state["version"] or 1),
            "reviewed_at": now,
        }

    def get_operator_daily_focus(self, *, local_date: str) -> dict[str, Any] | None:
        normalized_date = normalize_operator_focus_date(local_date)
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM operator_daily_focus WHERE local_date = ?",
                    (normalized_date,),
                ).fetchone()
            finally:
                conn.close()
        return self._operator_daily_focus_row_to_dict(row) if row else None

    def pin_operator_daily_focus(
        self,
        *,
        local_date: str,
        focus: str,
        why_it_matters: str,
        personal_item_id: str = "",
        personal_item_type: str = "",
        actor: str = "user",
    ) -> dict[str, Any]:
        normalized_date = normalize_operator_focus_date(local_date)
        normalized = normalize_operator_focus_pin(
            focus=focus,
            why_it_matters=why_it_matters,
            personal_item_id=personal_item_id,
            personal_item_type=personal_item_type,
            actor=actor,
        )
        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                existing = conn.execute(
                    "SELECT * FROM operator_daily_focus WHERE local_date = ?",
                    (normalized_date,),
                ).fetchone()
                audit_version_row = conn.execute(
                    "SELECT MAX(version) AS version FROM operator_daily_focus_audit WHERE local_date = ?",
                    (normalized_date,),
                ).fetchone()
                if normalized["personal_item_id"]:
                    item = conn.execute(
                        "SELECT item_type, status FROM personal_state_items WHERE id = ?",
                        (normalized["personal_item_id"],),
                    ).fetchone()
                    if not item or str(item["status"] or "") == "archived":
                        raise OperatorFocusError("operator_focus_item_not_found")
                    if str(item["item_type"] or "") != normalized["personal_item_type"]:
                        raise OperatorFocusError("operator_focus_item_type_conflict")

                version = max(
                    int(existing["version"] or 0) if existing else 0,
                    int(audit_version_row["version"] or 0) if audit_version_row else 0,
                ) + 1
                created_at = str(existing["created_at"] or now) if existing else now
                conn.execute(
                    """
                    INSERT INTO operator_daily_focus(
                        local_date, timezone, focus, why_it_matters, personal_item_id,
                        personal_item_type, version, pinned_by, created_at, updated_at
                    ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(local_date) DO UPDATE SET
                        timezone=excluded.timezone,
                        focus=excluded.focus,
                        why_it_matters=excluded.why_it_matters,
                        personal_item_id=excluded.personal_item_id,
                        personal_item_type=excluded.personal_item_type,
                        version=excluded.version,
                        pinned_by=excluded.pinned_by,
                        updated_at=excluded.updated_at
                    """,
                    (
                        normalized_date,
                        ISTANBUL_TIMEZONE,
                        normalized["focus"],
                        normalized["why_it_matters"],
                        normalized["personal_item_id"],
                        normalized["personal_item_type"],
                        version,
                        normalized["actor"],
                        created_at,
                        now,
                    ),
                )
                self._append_operator_daily_focus_audit(
                    conn,
                    local_date=normalized_date,
                    event_type="focus_replaced" if existing else "focus_pinned",
                    previous_focus=str(existing["focus"] or "") if existing else "",
                    focus=normalized["focus"],
                    version=version,
                    actor=normalized["actor"],
                    metadata={
                        "focus_length": len(normalized["focus"]),
                        "why_length": len(normalized["why_it_matters"]),
                        "has_personal_link": bool(normalized["personal_item_id"]),
                        "personal_item_type": normalized["personal_item_type"],
                    },
                )
                conn.commit()
                row = conn.execute(
                    "SELECT * FROM operator_daily_focus WHERE local_date = ?",
                    (normalized_date,),
                ).fetchone()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
        return self._operator_daily_focus_row_to_dict(row)

    def clear_operator_daily_focus(
        self,
        *,
        local_date: str,
        actor: str = "user",
    ) -> dict[str, Any]:
        normalized_date = normalize_operator_focus_date(local_date)
        normalized_actor = normalize_operator_focus_pin(
            focus="validation",
            why_it_matters="validation",
            actor=actor,
        )["actor"]
        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                existing = conn.execute(
                    "SELECT * FROM operator_daily_focus WHERE local_date = ?",
                    (normalized_date,),
                ).fetchone()
                audit_version_row = conn.execute(
                    "SELECT MAX(version) AS version FROM operator_daily_focus_audit WHERE local_date = ?",
                    (normalized_date,),
                ).fetchone()
                version = max(
                    int(existing["version"] or 0) if existing else 0,
                    int(audit_version_row["version"] or 0) if audit_version_row else 0,
                ) + 1
                if existing:
                    conn.execute(
                        "DELETE FROM operator_daily_focus WHERE local_date = ?",
                        (normalized_date,),
                    )
                self._append_operator_daily_focus_audit(
                    conn,
                    local_date=normalized_date,
                    event_type="focus_cleared" if existing else "focus_clear_noop",
                    previous_focus=str(existing["focus"] or "") if existing else "",
                    focus="",
                    version=version,
                    actor=normalized_actor,
                    metadata={
                        "had_focus": bool(existing),
                        "had_personal_link": bool(existing and existing["personal_item_id"]),
                    },
                )
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
        return {
            "local_date": normalized_date,
            "timezone": ISTANBUL_TIMEZONE,
            "version": version,
            "created_at": str(existing["created_at"] or "") if existing else "",
            "updated_at": now,
        }

    def personal_state_daily_snapshot(self, *, limit: int = 100) -> dict[str, Any]:
        safe_limit = max(1, min(100, int(limit or 100)))
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    """
                    SELECT * FROM personal_state_items
                    WHERE status != 'archived'
                    ORDER BY priority ASC,
                        CASE WHEN due_at = '' THEN 1 ELSE 0 END,
                        due_at ASC,
                        CASE WHEN next_occurrence = '' THEN 1 ELSE 0 END,
                        next_occurrence ASC,
                        updated_at DESC,
                        id DESC
                    LIMIT ?
                    """,
                    (safe_limit,),
                ).fetchall()
                counts = self._personal_state_counts_conn(conn)
                pending_row = conn.execute(
                    "SELECT COUNT(*) AS count FROM personal_state_proposals WHERE status = 'pending_review'"
                ).fetchone()
            finally:
                conn.close()
        return {
            "items": [self._personal_state_item_row_to_dict(row) for row in rows],
            "counts": counts,
            "pending_proposals": int(pending_row["count"] if pending_row else 0),
        }

    def list_personal_state_items(
        self,
        *,
        item_type: str = "",
        status: str = "",
        limit: int = 50,
    ) -> dict[str, Any]:
        clauses: list[str] = []
        params: list[Any] = []
        normalized_type = str(item_type or "").strip().lower()
        normalized_status = str(status or "").strip().lower()
        if normalized_type:
            clauses.append("item_type = ?")
            params.append(normalized_type)
        if normalized_status:
            clauses.append("status = ?")
            params.append(normalized_status)
        else:
            clauses.append("status != 'archived'")
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(max(1, min(100, int(limit or 50))))

        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    f"""
                    SELECT * FROM personal_state_items
                    {where}
                    ORDER BY priority DESC,
                        CASE WHEN due_at = '' THEN 1 ELSE 0 END,
                        due_at ASC,
                        CASE WHEN next_occurrence = '' THEN 1 ELSE 0 END,
                        next_occurrence ASC,
                        updated_at DESC,
                        id DESC
                    LIMIT ?
                    """,
                    tuple(params),
                ).fetchall()
                counts = self._personal_state_counts_conn(conn)
            finally:
                conn.close()
        return {
            "items": [self._personal_state_item_row_to_dict(row) for row in rows],
            "counts": counts,
        }

    def get_personal_state_item(self, item_id: str) -> dict[str, Any] | None:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM personal_state_items WHERE id = ?",
                    (str(item_id or "").strip(),),
                ).fetchone()
            finally:
                conn.close()
        return self._personal_state_item_row_to_dict(row) if row else None

    def create_personal_state_proposal(
        self,
        *,
        item_type: str,
        operation: str,
        target_id: str = "",
        expected_version: int | None = None,
        changes: dict[str, Any],
        reason: str,
        source: str,
    ) -> dict[str, Any]:
        proposal = normalize_personal_state_proposal(
            item_type=item_type,
            operation=operation,
            target_id=target_id,
            expected_version=expected_version,
            changes=changes,
            reason=reason,
            source=source,
        )
        now = _utc_now()
        proposal_id = f"psprop_{uuid4().hex[:16]}"
        changed_fields = sorted(proposal["changes"])
        risk_level = "medium" if proposal["operation"] == "archive" else "low"
        redacted_summary = (
            f"Pending {proposal['item_type']} {proposal['operation']} proposal "
            f"affecting {len(changed_fields)} field(s)."
        )

        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                target = None
                if proposal["operation"] != "create":
                    target = self._get_personal_state_item_conn(conn, proposal["target_id"])
                    if not target:
                        raise PersonalStateError("personal_state_item_not_found")
                    if target["item_type"] != proposal["item_type"]:
                        raise PersonalStateError("personal_state_item_type_conflict")
                    if int(target["version"]) != int(proposal["expected_version"]):
                        raise PersonalStateError("personal_state_version_conflict")

                prospective = self._prospective_personal_state_item(proposal, target=target, now=now)
                self._validate_personal_state_references(conn, prospective)
                conn.execute(
                    """
                    INSERT INTO personal_state_proposals(
                        id, status, item_type, operation, target_id, expected_version,
                        changed_fields_json, changes_json, redacted_summary, risk_level,
                        reason, source, created_at, reviewed_at
                    ) VALUES(?, 'pending_review', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '')
                    """,
                    (
                        proposal_id,
                        proposal["item_type"],
                        proposal["operation"],
                        proposal["target_id"],
                        proposal["expected_version"],
                        _json_dump(changed_fields),
                        _json_dump(proposal["changes"]),
                        redacted_summary,
                        risk_level,
                        proposal["reason"],
                        proposal["source"],
                        now,
                    ),
                )
                self._append_personal_state_audit(
                    conn,
                    proposal_id=proposal_id,
                    item_id=proposal["target_id"],
                    event_type="personal_state_proposal_created",
                    before=None,
                    after={
                        "status": "pending_review",
                        "item_type": proposal["item_type"],
                        "operation": proposal["operation"],
                        "changed_fields": changed_fields,
                    },
                    summary="Personal state proposal created; canonical state was not changed.",
                    actor=proposal["source"],
                    metadata={
                        "item_type": proposal["item_type"],
                        "operation": proposal["operation"],
                        "changed_fields": changed_fields,
                        "expected_version": proposal["expected_version"],
                    },
                )
                conn.commit()
                row = conn.execute(
                    "SELECT * FROM personal_state_proposals WHERE id = ?",
                    (proposal_id,),
                ).fetchone()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
        return {
            **self._personal_state_proposal_row_to_dict(row),
            "undo_available": False,
        }

    def list_personal_state_proposals(
        self,
        *,
        status: str = "",
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        normalized_status = str(status or "").strip().lower()
        where = "WHERE status = ?" if normalized_status else ""
        params: tuple[Any, ...]
        safe_limit = max(1, min(100, int(limit or 50)))
        if normalized_status:
            params = (normalized_status, safe_limit)
        else:
            params = (safe_limit,)
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    f"""
                    SELECT * FROM personal_state_proposals
                    {where}
                    ORDER BY created_at DESC, id DESC
                    LIMIT ?
                    """,
                    params,
                ).fetchall()
                proposals = [
                    {
                        **self._personal_state_proposal_row_to_dict(row),
                        "undo_available": self._personal_state_proposal_undo_available(conn, row),
                    }
                    for row in rows
                ]
            finally:
                conn.close()
        return proposals

    def apply_personal_state_proposal(
        self,
        *,
        proposal_id: str,
        expected_version: int,
        actor: str = "user",
    ) -> dict[str, Any]:
        if isinstance(expected_version, bool):
            raise PersonalStateError("personal_state_expected_version_invalid")
        try:
            requested_version = int(expected_version)
        except (TypeError, ValueError) as exc:
            raise PersonalStateError("personal_state_expected_version_invalid") from exc

        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                proposal_row = conn.execute(
                    "SELECT * FROM personal_state_proposals WHERE id = ?",
                    (proposal_id,),
                ).fetchone()
                if not proposal_row:
                    raise PersonalStateError("personal_state_proposal_not_found")
                if str(proposal_row["status"]) != "pending_review":
                    raise PersonalStateError("personal_state_proposal_not_pending")

                proposal = normalize_personal_state_proposal(
                    item_type=proposal_row["item_type"],
                    operation=proposal_row["operation"],
                    target_id=proposal_row["target_id"],
                    expected_version=proposal_row["expected_version"],
                    changes=_json_load(proposal_row["changes_json"], {}),
                    reason=proposal_row["reason"],
                    source=proposal_row["source"],
                )
                changed_fields = sorted(proposal["changes"])
                target = None
                if proposal["operation"] == "create":
                    if requested_version != 0:
                        raise PersonalStateError("personal_state_version_conflict")
                    item_id = f"psitem_{uuid4().hex[:16]}"
                    before_snapshot = {
                        "kind": "absent",
                        "item_id": item_id,
                        "item_type": proposal["item_type"],
                        "version": 0,
                    }
                    after = self._prospective_personal_state_item(
                        proposal,
                        target=None,
                        now=now,
                        item_id=item_id,
                    )
                    self._validate_personal_state_references(conn, after)
                    conn.execute(
                        """
                        INSERT INTO personal_state_items(
                            id, item_type, title, status, priority, summary, project_id, goal_id,
                            horizon, success_criteria, due_at, blocker, cadence, next_occurrence,
                            completion_count, version, created_at, updated_at
                        ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        self._personal_state_item_values(after),
                    )
                    previous_version = 0
                    applied_version = 1
                else:
                    target = self._get_personal_state_item_conn(conn, proposal["target_id"])
                    if not target:
                        raise PersonalStateError("personal_state_item_not_found")
                    if target["item_type"] != proposal["item_type"]:
                        raise PersonalStateError("personal_state_item_type_conflict")
                    current_version = int(target["version"])
                    proposal_version = int(proposal["expected_version"])
                    if requested_version != proposal_version or current_version != proposal_version:
                        raise PersonalStateError("personal_state_version_conflict")
                    if personal_state_has_sensitive_value(target):
                        raise PersonalStateError("personal_state_snapshot_sensitive")
                    item_id = target["id"]
                    before_snapshot = {"kind": "item", "item": dict(target)}
                    after = self._prospective_personal_state_item(proposal, target=target, now=now)
                    self._validate_personal_state_references(conn, after)
                    item_update = conn.execute(
                        """
                        UPDATE personal_state_items
                        SET title = ?, status = ?, priority = ?, summary = ?, project_id = ?,
                            goal_id = ?, horizon = ?, success_criteria = ?, due_at = ?, blocker = ?,
                            cadence = ?, next_occurrence = ?, completion_count = ?, version = ?,
                            updated_at = ?
                        WHERE id = ? AND version = ?
                        """,
                        (
                            after["title"],
                            after["status"],
                            after["priority"],
                            after["summary"],
                            after["project_id"],
                            after["goal_id"],
                            after["horizon"],
                            after["success_criteria"],
                            after["due_at"],
                            after["blocker"],
                            after["cadence"],
                            after["next_occurrence"],
                            after["completion_count"],
                            after["version"],
                            after["updated_at"],
                            item_id,
                            current_version,
                        ),
                    )
                    if item_update.rowcount != 1:
                        raise PersonalStateError("personal_state_apply_conflict")
                    previous_version = current_version
                    applied_version = current_version + 1

                snapshot_hash = self._state_hash(before_snapshot)
                proposal_update = conn.execute(
                    """
                    UPDATE personal_state_proposals
                    SET status = 'applied', target_id = ?, reviewed_at = ?,
                        before_state_json = ?, before_state_hash = ?, applied_version = ?,
                        undone_at = '', undo_reason = ''
                    WHERE id = ? AND status = 'pending_review'
                    """,
                    (
                        item_id,
                        now,
                        _json_dump(before_snapshot),
                        snapshot_hash,
                        applied_version,
                        proposal_id,
                    ),
                )
                if proposal_update.rowcount != 1:
                    raise PersonalStateError("personal_state_apply_conflict")

                self._append_personal_state_audit(
                    conn,
                    proposal_id=proposal_id,
                    item_id=item_id,
                    event_type="personal_state_proposal_applied",
                    before=target,
                    after=after,
                    summary="Reviewed personal state proposal applied to canonical state.",
                    actor=actor,
                    metadata={
                        "item_type": proposal["item_type"],
                        "operation": proposal["operation"],
                        "changed_fields": changed_fields,
                        "previous_version": previous_version,
                        "version": applied_version,
                    },
                )
                conn.commit()
                updated_proposal = conn.execute(
                    "SELECT * FROM personal_state_proposals WHERE id = ?",
                    (proposal_id,),
                ).fetchone()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
        return {
            **self._personal_state_proposal_row_to_dict(updated_proposal),
            "undo_available": True,
        }

    def reject_personal_state_proposal(
        self,
        *,
        proposal_id: str,
        actor: str = "user",
    ) -> dict[str, Any]:
        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                proposal_row = conn.execute(
                    "SELECT * FROM personal_state_proposals WHERE id = ?",
                    (proposal_id,),
                ).fetchone()
                if not proposal_row:
                    raise PersonalStateError("personal_state_proposal_not_found")
                if str(proposal_row["status"]) != "pending_review":
                    raise PersonalStateError("personal_state_proposal_not_pending")
                changed_fields = self._personal_state_changed_fields(
                    proposal_row["changed_fields_json"]
                )
                proposal_update = conn.execute(
                    """
                    UPDATE personal_state_proposals
                    SET status = 'rejected', reviewed_at = ?
                    WHERE id = ? AND status = 'pending_review'
                    """,
                    (now, proposal_id),
                )
                if proposal_update.rowcount != 1:
                    raise PersonalStateError("personal_state_reject_conflict")
                self._append_personal_state_audit(
                    conn,
                    proposal_id=proposal_id,
                    item_id=str(proposal_row["target_id"] or ""),
                    event_type="personal_state_proposal_rejected",
                    before={"status": "pending_review", "changed_fields": changed_fields},
                    after={"status": "rejected", "changed_fields": changed_fields},
                    summary="Reviewed personal state proposal rejected; canonical state was not changed.",
                    actor=actor,
                    metadata={
                        "item_type": str(proposal_row["item_type"]),
                        "operation": str(proposal_row["operation"]),
                        "changed_fields": changed_fields,
                    },
                )
                conn.commit()
                updated_proposal = conn.execute(
                    "SELECT * FROM personal_state_proposals WHERE id = ?",
                    (proposal_id,),
                ).fetchone()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
        return {
            **self._personal_state_proposal_row_to_dict(updated_proposal),
            "undo_available": False,
        }

    def undo_personal_state_proposal(
        self,
        *,
        proposal_id: str,
        expected_version: int,
        reason: str,
        actor: str = "user",
    ) -> dict[str, Any]:
        normalized_reason = validate_personal_state_undo_reason(reason)
        if isinstance(expected_version, bool):
            raise PersonalStateError("personal_state_expected_version_invalid")
        try:
            requested_version = int(expected_version)
        except (TypeError, ValueError) as exc:
            raise PersonalStateError("personal_state_expected_version_invalid") from exc
        if requested_version < 1:
            raise PersonalStateError("personal_state_expected_version_invalid")

        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                proposal_row = conn.execute(
                    "SELECT * FROM personal_state_proposals WHERE id = ?",
                    (proposal_id,),
                ).fetchone()
                if not proposal_row:
                    raise PersonalStateError("personal_state_proposal_not_found")
                proposal_status = str(proposal_row["status"] or "")
                if proposal_status == "undone":
                    raise PersonalStateError("personal_state_proposal_already_undone")
                if proposal_status != "applied":
                    raise PersonalStateError("personal_state_proposal_not_applied")

                item_id = str(proposal_row["target_id"] or "")
                current = self._get_personal_state_item_conn(conn, item_id)
                if not current:
                    raise PersonalStateError("personal_state_item_not_found")
                current_version = int(current["version"])
                applied_version = int(proposal_row["applied_version"] or 0)
                if requested_version != current_version:
                    raise PersonalStateError("personal_state_version_conflict")
                if current_version != applied_version:
                    raise PersonalStateError("personal_state_undo_stale")

                snapshot_raw = str(proposal_row["before_state_json"] or "")
                snapshot_hash = str(proposal_row["before_state_hash"] or "")
                if not snapshot_raw or not snapshot_hash or applied_version < 1:
                    raise PersonalStateError("personal_state_undo_unavailable")
                snapshot = self._load_personal_state_undo_snapshot(
                    snapshot_raw,
                    item_id=item_id,
                    item_type=str(proposal_row["item_type"]),
                    applied_version=applied_version,
                )
                if self._state_hash(snapshot) != snapshot_hash:
                    raise PersonalStateError("personal_state_snapshot_integrity")

                if snapshot["kind"] == "absent":
                    restored = dict(current)
                    restored.update(
                        {
                            "status": "archived",
                            "version": current_version + 1,
                            "updated_at": now,
                        }
                    )
                else:
                    restored = dict(snapshot["item"])
                    restored.update(
                        {
                            "version": current_version + 1,
                            "updated_at": now,
                        }
                    )
                self._validate_personal_state_references(conn, restored)
                item_update = conn.execute(
                    """
                    UPDATE personal_state_items
                    SET title = ?, status = ?, priority = ?, summary = ?, project_id = ?,
                        goal_id = ?, horizon = ?, success_criteria = ?, due_at = ?, blocker = ?,
                        cadence = ?, next_occurrence = ?, completion_count = ?, version = ?,
                        updated_at = ?
                    WHERE id = ? AND version = ?
                    """,
                    (
                        restored["title"],
                        restored["status"],
                        restored["priority"],
                        restored["summary"],
                        restored["project_id"],
                        restored["goal_id"],
                        restored["horizon"],
                        restored["success_criteria"],
                        restored["due_at"],
                        restored["blocker"],
                        restored["cadence"],
                        restored["next_occurrence"],
                        restored["completion_count"],
                        restored["version"],
                        restored["updated_at"],
                        item_id,
                        current_version,
                    ),
                )
                proposal_update = conn.execute(
                    """
                    UPDATE personal_state_proposals
                    SET status = 'undone', undone_at = ?, undo_reason = ?
                    WHERE id = ? AND status = 'applied' AND applied_version = ?
                    """,
                    (now, normalized_reason, proposal_id, current_version),
                )
                if item_update.rowcount != 1 or proposal_update.rowcount != 1:
                    raise PersonalStateError("personal_state_undo_conflict")

                changed_fields = self._personal_state_changed_fields(
                    proposal_row["changed_fields_json"]
                )
                self._append_personal_state_audit(
                    conn,
                    proposal_id=proposal_id,
                    item_id=item_id,
                    event_type="personal_state_proposal_undone",
                    before=current,
                    after=restored,
                    summary="Applied personal state proposal was undone through explicit review.",
                    actor=actor,
                    metadata={
                        "item_type": str(proposal_row["item_type"]),
                        "operation": str(proposal_row["operation"]),
                        "changed_fields": changed_fields,
                        "applied_version": applied_version,
                        "previous_version": current_version,
                        "version": current_version + 1,
                        "reason_recorded": True,
                    },
                )
                conn.commit()
                updated_proposal = conn.execute(
                    "SELECT * FROM personal_state_proposals WHERE id = ?",
                    (proposal_id,),
                ).fetchone()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
        return {
            **self._personal_state_proposal_row_to_dict(updated_proposal),
            "undo_available": False,
        }

    def _prospective_personal_state_item(
        self,
        proposal: dict[str, Any],
        *,
        target: dict[str, Any] | None,
        now: str,
        item_id: str = "",
    ) -> dict[str, Any]:
        if target is None:
            item = {
                "id": item_id,
                "item_type": proposal["item_type"],
                "title": "",
                "status": PERSONAL_STATE_DEFAULT_STATUS[proposal["item_type"]],
                "priority": 3,
                "summary": "",
                "project_id": "",
                "goal_id": "",
                "horizon": "",
                "success_criteria": "",
                "due_at": "",
                "blocker": "",
                "cadence": "",
                "next_occurrence": "",
                "completion_count": 0,
                "version": 1,
                "created_at": now,
                "updated_at": now,
            }
        else:
            item = dict(target)
            item["version"] = int(target["version"]) + 1
            item["updated_at"] = now

        if proposal["operation"] in {"create", "update"}:
            for field, value in proposal["changes"].items():
                if field in PERSONAL_STATE_CHANGE_FIELDS:
                    item[field] = value
        elif proposal["operation"] == "archive":
            item["status"] = "archived"
        return item

    def _validate_personal_state_references(
        self,
        conn: sqlite3.Connection,
        item: dict[str, Any],
    ) -> None:
        project_id = str(item.get("project_id") or "").strip()
        if project_id:
            project = conn.execute(
                "SELECT id FROM projects WHERE id = ?",
                (project_id,),
            ).fetchone()
            if not project:
                raise PersonalStateError("personal_state_project_not_found")

        goal_id = str(item.get("goal_id") or "").strip()
        if goal_id:
            if goal_id == str(item.get("id") or ""):
                raise PersonalStateError("personal_state_goal_reference_invalid")
            goal = conn.execute(
                "SELECT id, item_type FROM personal_state_items WHERE id = ?",
                (goal_id,),
            ).fetchone()
            if not goal or str(goal["item_type"]) != "goal":
                raise PersonalStateError("personal_state_goal_not_found")

    def _get_personal_state_item_conn(
        self,
        conn: sqlite3.Connection,
        item_id: str,
    ) -> dict[str, Any] | None:
        row = conn.execute(
            "SELECT * FROM personal_state_items WHERE id = ?",
            (str(item_id or "").strip(),),
        ).fetchone()
        return self._personal_state_item_row_to_dict(row) if row else None

    def _personal_state_item_values(self, item: dict[str, Any]) -> tuple[Any, ...]:
        return (
            item["id"],
            item["item_type"],
            item["title"],
            item["status"],
            max(1, min(5, int(item.get("priority") or 3))),
            item.get("summary", ""),
            item.get("project_id", ""),
            item.get("goal_id", ""),
            item.get("horizon", ""),
            item.get("success_criteria", ""),
            item.get("due_at", ""),
            item.get("blocker", ""),
            item.get("cadence", ""),
            item.get("next_occurrence", ""),
            max(0, int(item.get("completion_count") or 0)),
            max(1, int(item.get("version") or 1)),
            item.get("created_at") or _utc_now(),
            item.get("updated_at") or _utc_now(),
        )

    def _personal_state_counts_conn(self, conn: sqlite3.Connection) -> dict[str, int]:
        counts = {
            "goal": 0,
            "task": 0,
            "routine": 0,
            "due_tasks": 0,
            "due_routines": 0,
        }
        rows = conn.execute(
            """
            SELECT item_type, COUNT(*) AS count
            FROM personal_state_items
            WHERE status != 'archived'
            GROUP BY item_type
            """
        ).fetchall()
        for row in rows:
            item_type = str(row["item_type"] or "")
            if item_type in PERSONAL_STATE_ITEM_TYPES:
                counts[item_type] = int(row["count"] or 0)
        due_tasks = conn.execute(
            """
            SELECT COUNT(*) AS count FROM personal_state_items
            WHERE item_type = 'task'
              AND due_at != ''
              AND datetime(due_at) <= datetime('now')
              AND status NOT IN ('archived', 'completed', 'done', 'cancelled')
            """
        ).fetchone()
        due_routines = conn.execute(
            """
            SELECT COUNT(*) AS count FROM personal_state_items
            WHERE item_type = 'routine'
              AND next_occurrence != ''
              AND datetime(next_occurrence) <= datetime('now')
              AND status NOT IN ('archived', 'completed', 'done', 'cancelled', 'paused')
            """
        ).fetchone()
        counts["due_tasks"] = int(due_tasks["count"] if due_tasks else 0)
        counts["due_routines"] = int(due_routines["count"] if due_routines else 0)
        return counts

    def _load_personal_state_undo_snapshot(
        self,
        raw: str,
        *,
        item_id: str,
        item_type: str,
        applied_version: int,
    ) -> dict[str, Any]:
        try:
            snapshot = json.loads(raw)
        except (TypeError, json.JSONDecodeError) as exc:
            raise PersonalStateError("personal_state_snapshot_invalid") from exc
        if not isinstance(snapshot, dict) or personal_state_has_sensitive_value(snapshot):
            raise PersonalStateError("personal_state_snapshot_invalid")

        kind = str(snapshot.get("kind") or "")
        if kind == "absent":
            if set(snapshot) != {"kind", "item_id", "item_type", "version"}:
                raise PersonalStateError("personal_state_snapshot_invalid")
            if (
                str(snapshot.get("item_id") or "") != item_id
                or str(snapshot.get("item_type") or "") != item_type
                or snapshot.get("version") != 0
                or applied_version != 1
            ):
                raise PersonalStateError("personal_state_snapshot_version_conflict")
            return snapshot

        if kind != "item" or set(snapshot) != {"kind", "item"}:
            raise PersonalStateError("personal_state_snapshot_invalid")
        item = snapshot.get("item")
        required = {
            "id",
            "item_type",
            "title",
            "status",
            "priority",
            "summary",
            "project_id",
            "goal_id",
            "horizon",
            "success_criteria",
            "due_at",
            "blocker",
            "cadence",
            "next_occurrence",
            "completion_count",
            "version",
            "created_at",
            "updated_at",
        }
        if not isinstance(item, dict) or set(item) != required:
            raise PersonalStateError("personal_state_snapshot_invalid")
        if str(item.get("id") or "") != item_id or str(item.get("item_type") or "") != item_type:
            raise PersonalStateError("personal_state_snapshot_invalid")
        if any(not isinstance(item.get(field), str) for field in PERSONAL_STATE_STRING_LIMITS):
            raise PersonalStateError("personal_state_snapshot_invalid")
        if any(not isinstance(item.get(field), str) for field in ("id", "item_type", "created_at", "updated_at")):
            raise PersonalStateError("personal_state_snapshot_invalid")
        if isinstance(item.get("priority"), bool) or isinstance(item.get("completion_count"), bool):
            raise PersonalStateError("personal_state_snapshot_invalid")
        try:
            snapshot_version = int(item["version"])
            priority = int(item["priority"])
            completion_count = int(item["completion_count"])
        except (TypeError, ValueError) as exc:
            raise PersonalStateError("personal_state_snapshot_invalid") from exc
        if snapshot_version != applied_version - 1:
            raise PersonalStateError("personal_state_snapshot_version_conflict")
        if not 1 <= priority <= 5 or completion_count < 0:
            raise PersonalStateError("personal_state_snapshot_invalid")
        return {"kind": "item", "item": dict(item)}

    @staticmethod
    def _personal_state_changed_fields(raw: object) -> list[str]:
        parsed = _json_load(str(raw or ""), [])
        if not isinstance(parsed, list):
            return []
        return sorted(
            {
                str(field)
                for field in parsed
                if str(field) in PERSONAL_STATE_CHANGE_FIELDS
            }
        )

    def _append_personal_state_audit(
        self,
        conn: sqlite3.Connection,
        *,
        proposal_id: str,
        item_id: str,
        event_type: str,
        before: dict[str, Any] | None,
        after: dict[str, Any] | None,
        summary: str,
        actor: str,
        metadata: dict[str, Any],
    ) -> None:
        conn.execute(
            """
            INSERT INTO personal_state_audit(
                id, proposal_id, item_id, event_type, before_hash, after_hash,
                summary, actor, metadata_json, created_at
            ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                f"psaudit_{uuid4().hex[:16]}",
                proposal_id,
                item_id,
                event_type,
                self._state_hash(before),
                self._state_hash(after),
                summary,
                actor,
                _json_dump(dict(metadata or {})),
                _utc_now(),
            ),
        )

    def _personal_state_proposal_undo_available(
        self,
        conn: sqlite3.Connection,
        row: sqlite3.Row,
    ) -> bool:
        if str(row["status"] or "") != "applied":
            return False
        item_id = str(row["target_id"] or "")
        item = self._get_personal_state_item_conn(conn, item_id)
        applied_version = int(row["applied_version"] or 0)
        snapshot_hash = str(row["before_state_hash"] or "")
        if not item or int(item["version"]) != applied_version or not snapshot_hash:
            return False
        try:
            snapshot = self._load_personal_state_undo_snapshot(
                str(row["before_state_json"] or ""),
                item_id=item_id,
                item_type=str(row["item_type"] or ""),
                applied_version=applied_version,
            )
        except PersonalStateError:
            return False
        return self._state_hash(snapshot) == snapshot_hash

    def _migrate_project_state_v1(self, conn: sqlite3.Connection) -> None:
        migration_version = "0001_project_state_v1"
        exists = conn.execute(
            "SELECT 1 FROM schema_migrations WHERE version = ?",
            (migration_version,),
        ).fetchone()
        if exists:
            return

        rows = conn.execute("SELECT * FROM projects ORDER BY created_at ASC").fetchall()
        for db_row in rows:
            project = self._project_row_to_dict(db_row)
            state = self._legacy_project_to_state(project)
            self._insert_project_state(conn, state)
            self._append_project_state_audit(
                conn,
                project_id=project["id"],
                event_type="project_state_migrated",
                before=None,
                after=state,
                summary="Legacy project fields migrated to canonical project state.",
                actor="schema_migration",
                metadata={"migration": migration_version},
            )
        conn.execute(
            "INSERT INTO schema_migrations(version, applied_at) VALUES(?, ?)",
            (migration_version, _utc_now()),
        )

    def _migrate_project_state_undo_v1(self, conn: sqlite3.Connection) -> None:
        columns = {
            str(row["name"])
            for row in conn.execute("PRAGMA table_info(project_state_proposals)").fetchall()
        }
        additions = {
            "before_state_json": "TEXT NOT NULL DEFAULT ''",
            "before_state_hash": "TEXT NOT NULL DEFAULT ''",
            "applied_version": "INTEGER NOT NULL DEFAULT 0",
            "undone_at": "TEXT DEFAULT ''",
            "undo_reason": "TEXT DEFAULT ''",
        }
        for name, declaration in additions.items():
            if name not in columns:
                conn.execute(
                    f"ALTER TABLE project_state_proposals ADD COLUMN {name} {declaration}"
                )
        conn.execute(
            "INSERT OR IGNORE INTO schema_migrations(version, applied_at) VALUES(?, ?)",
            ("0007_project_state_undo_v1", _utc_now()),
        )

    def _migrate_memory_reconciliation_v1(self, conn: sqlite3.Connection) -> None:
        columns = {
            str(row["name"])
            for row in conn.execute("PRAGMA table_info(memory_records)").fetchall()
        }
        if "reconciliation_status" not in columns:
            conn.execute(
                "ALTER TABLE memory_records ADD COLUMN reconciliation_status TEXT NOT NULL DEFAULT 'unknown'"
            )

    def _migrate_low_risk_action_reconciliation_v1(self, conn: sqlite3.Connection) -> None:
        columns = {
            str(row["name"])
            for row in conn.execute("PRAGMA table_info(low_risk_action_executions)").fetchall()
        }
        additions = {
            "operation_id": "TEXT NOT NULL DEFAULT ''",
            "reconciliation_status": "TEXT NOT NULL DEFAULT 'unknown'",
            "audit_event_id": "TEXT NOT NULL DEFAULT ''",
            "undo_operation_id": "TEXT NOT NULL DEFAULT ''",
        }
        for name, declaration in additions.items():
            if name not in columns:
                conn.execute(
                    f"ALTER TABLE low_risk_action_executions ADD COLUMN {name} {declaration}"
                )
        conn.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS idx_low_risk_action_executions_operation
            ON low_risk_action_executions(operation_id)
            WHERE operation_id <> ''
            """
        )

    def _legacy_project_to_state(self, project: dict[str, Any]) -> dict[str, Any]:
        metadata = dict(project.get("metadata") or {})
        created_at = str(project.get("created_at") or _utc_now())
        updated_at = str(project.get("updated_at") or created_at)
        return {
            "project_id": str(project.get("id") or ""),
            "purpose": str(project.get("goal") or "").strip(),
            "current_phase": str(metadata.get("current_phase") or "").strip(),
            "current_focus": str(project.get("current_focus") or "").strip(),
            "open_loops": self._string_list(metadata.get("open_loops")),
            "decisions": self._string_list(metadata.get("decisions")),
            "risks": self._string_list(project.get("blocked_by")) or self._string_list(metadata.get("risks")),
            "next_actions": self._string_list(project.get("next_actions")),
            "source_refs": self._string_list(metadata.get("source_refs")),
            "last_reviewed_at": str(metadata.get("last_reviewed_at") or updated_at),
            "version": 1,
            "created_at": created_at,
            "updated_at": updated_at,
        }

    def _project_state_undo_snapshot(self, state: dict[str, Any]) -> dict[str, Any]:
        snapshot = {
            "project_id": str(state.get("project_id") or ""),
            **{
                field: str(state.get(field) or "").strip()
                for field in PROJECT_STATE_TEXT_FIELDS
            },
            **{
                field: self._string_list(state.get(field))
                for field in PROJECT_STATE_LIST_FIELDS
            },
            "last_reviewed_at": str(state.get("last_reviewed_at") or ""),
            "version": max(1, int(state.get("version") or 1)),
            "created_at": str(state.get("created_at") or ""),
            "updated_at": str(state.get("updated_at") or ""),
        }
        if not snapshot["project_id"] or not snapshot["created_at"] or not snapshot["updated_at"]:
            raise ProjectStateProposalError("project_state_proposal_snapshot_invalid")
        if _project_state_has_sensitive_value(snapshot):
            raise ProjectStateProposalError("project_state_proposal_snapshot_sensitive")
        return snapshot

    def _load_project_state_undo_snapshot(
        self,
        raw: object,
        *,
        project_id: str,
        applied_version: int,
    ) -> dict[str, Any]:
        try:
            snapshot = json.loads(str(raw or ""))
        except (TypeError, json.JSONDecodeError) as exc:
            raise ProjectStateProposalError("project_state_proposal_snapshot_invalid") from exc
        if not isinstance(snapshot, dict):
            raise ProjectStateProposalError("project_state_proposal_snapshot_invalid")
        if _project_state_has_sensitive_value(snapshot):
            raise ProjectStateProposalError("project_state_proposal_snapshot_sensitive")

        required = {
            "project_id",
            *PROJECT_STATE_FIELDS,
            "last_reviewed_at",
            "version",
            "created_at",
            "updated_at",
        }
        if not required.issubset(snapshot):
            raise ProjectStateProposalError("project_state_proposal_snapshot_invalid")
        if str(snapshot.get("project_id") or "") != project_id:
            raise ProjectStateProposalError("project_state_proposal_snapshot_invalid")
        try:
            snapshot_version = int(snapshot.get("version") or 0)
        except (TypeError, ValueError) as exc:
            raise ProjectStateProposalError("project_state_proposal_snapshot_invalid") from exc
        if snapshot_version != applied_version - 1:
            raise ProjectStateProposalError("project_state_proposal_snapshot_version_conflict")
        if any(not isinstance(snapshot.get(field), str) for field in PROJECT_STATE_TEXT_FIELDS):
            raise ProjectStateProposalError("project_state_proposal_snapshot_invalid")
        if any(not isinstance(snapshot.get(field), list) for field in PROJECT_STATE_LIST_FIELDS):
            raise ProjectStateProposalError("project_state_proposal_snapshot_invalid")
        if any(
            not isinstance(item, str)
            for field in PROJECT_STATE_LIST_FIELDS
            for item in snapshot[field]
        ):
            raise ProjectStateProposalError("project_state_proposal_snapshot_invalid")
        if any(
            not isinstance(snapshot.get(field), str)
            for field in ("last_reviewed_at", "created_at", "updated_at")
        ):
            raise ProjectStateProposalError("project_state_proposal_snapshot_invalid")

        return {
            "project_id": project_id,
            **{field: str(snapshot[field]).strip() for field in PROJECT_STATE_TEXT_FIELDS},
            **{field: self._string_list(snapshot[field]) for field in PROJECT_STATE_LIST_FIELDS},
            "last_reviewed_at": str(snapshot["last_reviewed_at"]),
            "version": snapshot_version,
            "created_at": str(snapshot["created_at"]),
            "updated_at": str(snapshot["updated_at"]),
        }

    def _insert_project_state(self, conn: sqlite3.Connection, state: dict[str, Any]) -> None:
        conn.execute(
            """
            INSERT OR IGNORE INTO project_state(
                project_id, purpose, current_phase, current_focus, open_loops_json, decisions_json,
                risks_json, next_actions_json, source_refs_json, last_reviewed_at, version, created_at, updated_at
            ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            self._project_state_values(state),
        )

    def _upsert_project_state(self, conn: sqlite3.Connection, state: dict[str, Any]) -> None:
        conn.execute(
            """
            INSERT INTO project_state(
                project_id, purpose, current_phase, current_focus, open_loops_json, decisions_json,
                risks_json, next_actions_json, source_refs_json, last_reviewed_at, version, created_at, updated_at
            ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(project_id) DO UPDATE SET
                purpose=excluded.purpose,
                current_phase=excluded.current_phase,
                current_focus=excluded.current_focus,
                open_loops_json=excluded.open_loops_json,
                decisions_json=excluded.decisions_json,
                risks_json=excluded.risks_json,
                next_actions_json=excluded.next_actions_json,
                source_refs_json=excluded.source_refs_json,
                last_reviewed_at=excluded.last_reviewed_at,
                version=excluded.version,
                updated_at=excluded.updated_at
            """,
            self._project_state_values(state),
        )

    def _project_state_values(self, state: dict[str, Any]) -> tuple[Any, ...]:
        return (
            state["project_id"],
            state.get("purpose", ""),
            state.get("current_phase", ""),
            state.get("current_focus", ""),
            _json_dump(self._string_list(state.get("open_loops"))),
            _json_dump(self._string_list(state.get("decisions"))),
            _json_dump(self._string_list(state.get("risks"))),
            _json_dump(self._string_list(state.get("next_actions"))),
            _json_dump(self._string_list(state.get("source_refs"))),
            state.get("last_reviewed_at", ""),
            max(1, int(state.get("version") or 1)),
            state.get("created_at") or _utc_now(),
            state.get("updated_at") or _utc_now(),
        )

    def _get_project_state_conn(self, conn: sqlite3.Connection, project_id: str) -> dict[str, Any] | None:
        row = conn.execute("SELECT * FROM project_state WHERE project_id = ?", (project_id,)).fetchone()
        return self._project_state_row_to_dict(row) if row else None

    def _append_project_state_audit(
        self,
        conn: sqlite3.Connection,
        *,
        project_id: str,
        event_type: str,
        before: dict[str, Any] | None,
        after: dict[str, Any] | None,
        summary: str,
        actor: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        conn.execute(
            """
            INSERT INTO project_state_audit(
                id, project_id, event_type, before_hash, after_hash, summary, actor, metadata_json, created_at
            ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                uuid4().hex[:12],
                project_id,
                event_type,
                self._state_hash(before),
                self._state_hash(after),
                summary,
                actor,
                _json_dump(dict(metadata or {})),
                _utc_now(),
            ),
        )

    def _append_memory_record_audit(
        self,
        conn: sqlite3.Connection,
        *,
        record: dict[str, Any],
        event_type: str,
        before: dict[str, Any] | None,
        after: dict[str, Any] | None,
        actor: str,
        summary: str,
        operation_id: str,
        audit_event_id: str,
    ) -> str:
        conn.execute(
            """
            INSERT INTO memory_record_audit(
                id, memory_id, review_item_id, event_type, before_hash, after_hash,
                actor, summary, metadata_json, created_at
            ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                audit_event_id,
                record["id"],
                record["review_item_id"],
                event_type,
                self._state_hash(before),
                self._state_hash(after),
                str(actor or "operator")[:80],
                summary,
                _json_dump(
                    {
                        "applied_version": int(record.get("applied_version") or 1),
                        "operation_id": operation_id,
                        "reconciliation_status": str(
                            record.get("reconciliation_status") or "queue_sync_required"
                        ),
                    }
                ),
                _utc_now(),
            ),
        )
        return audit_event_id

    @staticmethod
    def _memory_lifecycle_ids(operation: str, stable_key: str) -> tuple[str, str]:
        operation_hash = hashlib.sha256(str(stable_key or "").encode("utf-8")).hexdigest()[:20]
        operation_id = f"memop_{operation}_{operation_hash}"
        audit_hash = hashlib.sha256(operation_id.encode("utf-8")).hexdigest()[:20]
        return operation_id, f"memaudit_{audit_hash}"

    @staticmethod
    def _existing_memory_lifecycle_ids(
        conn: sqlite3.Connection,
        *,
        memory_id: str,
        event_type: str,
        fallback_operation_id: str,
        fallback_audit_event_id: str,
    ) -> tuple[str, str]:
        row = conn.execute(
            """
            SELECT id, metadata_json
            FROM memory_record_audit
            WHERE memory_id = ? AND event_type = ?
            ORDER BY created_at DESC, id DESC
            LIMIT 1
            """,
            (memory_id, event_type),
        ).fetchone()
        if not row:
            return fallback_operation_id, fallback_audit_event_id
        metadata = _json_load(row["metadata_json"], {})
        operation_id = str(metadata.get("operation_id") or fallback_operation_id)
        return operation_id, str(row["id"] or fallback_audit_event_id)

    @staticmethod
    def _state_hash(value: dict[str, Any] | None) -> str:
        if not value:
            return ""
        canonical = json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), default=str)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    @staticmethod
    def _string_list(value: Any) -> list[str]:
        if not isinstance(value, list):
            return []
        return [str(item).strip() for item in value if str(item or "").strip()]

    def record_decision(
        self,
        *,
        session_id: str,
        message_id: str,
        decision_type: str,
        verdict: str,
        why: str = "",
        risks: list[str] | None = None,
        next_step: str = "",
        confidence: float = 0.0,
        project_id: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        current = self.get_decision_by_message(message_id)
        now = _utc_now()
        row_id = current["id"] if current else uuid4().hex[:12]
        created_at = current["created_at"] if current else now
        payload = {
            "id": row_id,
            "session_id": session_id,
            "message_id": message_id,
            "project_id": project_id,
            "decision_type": decision_type,
            "verdict": verdict,
            "why": why,
            "risks": list(risks or []),
            "next_step": next_step,
            "confidence": float(confidence or 0.0),
            "outcome_status": str(current.get("outcome_status") or "") if current else "",
            "outcome_note": str(current.get("outcome_note") or "") if current else "",
            "metadata": dict(metadata or {}),
            "created_at": created_at,
            "updated_at": now,
        }
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO decision_history(
                        id, session_id, message_id, project_id, decision_type, verdict, why, risks_json,
                        next_step, confidence, outcome_status, outcome_note, metadata_json, created_at, updated_at
                    ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(message_id) DO UPDATE SET
                        project_id=excluded.project_id,
                        decision_type=excluded.decision_type,
                        verdict=excluded.verdict,
                        why=excluded.why,
                        risks_json=excluded.risks_json,
                        next_step=excluded.next_step,
                        confidence=excluded.confidence,
                        metadata_json=excluded.metadata_json,
                        updated_at=excluded.updated_at
                    """,
                    (
                        payload["id"],
                        payload["session_id"],
                        payload["message_id"],
                        payload["project_id"],
                        payload["decision_type"],
                        payload["verdict"],
                        payload["why"],
                        _json_dump(payload["risks"]),
                        payload["next_step"],
                        payload["confidence"],
                        payload["outcome_status"],
                        payload["outcome_note"],
                        _json_dump(payload["metadata"]),
                        payload["created_at"],
                        payload["updated_at"],
                    ),
                )
                conn.commit()
            finally:
                conn.close()
        return self.get_decision_by_message(message_id) or payload

    def update_decision_feedback(self, *, message_id: str, outcome_status: str, note: str = "") -> dict[str, Any] | None:
        current = self.get_decision_by_message(message_id)
        if not current:
            return None
        now = _utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    UPDATE decision_history
                    SET outcome_status=?, outcome_note=?, updated_at=?
                    WHERE message_id=?
                    """,
                    (outcome_status, note, now, message_id),
                )
                conn.commit()
            finally:
                conn.close()
        return self.get_decision_by_message(message_id)

    def get_decision_by_message(self, message_id: str) -> dict[str, Any] | None:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute("SELECT * FROM decision_history WHERE message_id = ?", (message_id,)).fetchone()
            finally:
                conn.close()
        return self._decision_row_to_dict(row) if row else None

    def recent_decisions(self, *, limit: int = 8) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT * FROM decision_history ORDER BY updated_at DESC LIMIT ?",
                    (max(1, min(100, int(limit or 8))),),
                ).fetchall()
            finally:
                conn.close()
        return [self._decision_row_to_dict(row) for row in rows]

    def upsert_permission_grant(
        self,
        *,
        scope: str,
        level: str,
        granted: bool,
        revocable: bool = True,
        requires_approval: bool = False,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        row = {
            "scope": scope,
            "level": level,
            "granted": bool(granted),
            "revocable": bool(revocable),
            "requires_approval": bool(requires_approval),
            "metadata": dict(metadata or {}),
            "updated_at": _utc_now(),
        }
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO permission_grants(scope, level, granted, revocable, requires_approval, metadata_json, updated_at)
                    VALUES(?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(scope) DO UPDATE SET
                        level=excluded.level,
                        granted=excluded.granted,
                        revocable=excluded.revocable,
                        requires_approval=excluded.requires_approval,
                        metadata_json=excluded.metadata_json,
                        updated_at=excluded.updated_at
                    """,
                    (
                        row["scope"],
                        row["level"],
                        1 if row["granted"] else 0,
                        1 if row["revocable"] else 0,
                        1 if row["requires_approval"] else 0,
                        _json_dump(row["metadata"]),
                        row["updated_at"],
                    ),
                )
                conn.commit()
            finally:
                conn.close()
        return self.get_permission_grant(scope) or row

    def get_permission_grant(self, scope: str) -> dict[str, Any] | None:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute("SELECT * FROM permission_grants WHERE scope = ?", (scope,)).fetchone()
            finally:
                conn.close()
        return self._grant_row_to_dict(row) if row else None

    def list_permission_grants(self) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute("SELECT * FROM permission_grants ORDER BY scope ASC").fetchall()
            finally:
                conn.close()
        return [self._grant_row_to_dict(row) for row in rows]

    def append_action_audit(
        self,
        *,
        action_type: str,
        target: str,
        scope: str,
        status: str,
        approval_state: str,
        summary: str,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        row = {
            "id": uuid4().hex[:12],
            "action_type": action_type,
            "target": target,
            "scope": scope,
            "status": status,
            "approval_state": approval_state,
            "summary": summary,
            "metadata": dict(metadata or {}),
            "created_at": _utc_now(),
        }
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO action_audit(id, action_type, target, scope, status, approval_state, summary, metadata_json, created_at)
                    VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        row["id"],
                        row["action_type"],
                        row["target"],
                        row["scope"],
                        row["status"],
                        row["approval_state"],
                        row["summary"],
                        _json_dump(row["metadata"]),
                        row["created_at"],
                    ),
                )
                conn.commit()
            finally:
                conn.close()
        return row

    def recent_action_audit(self, *, limit: int = 12) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT * FROM action_audit ORDER BY created_at DESC LIMIT ?",
                    (max(1, min(100, int(limit or 12))),),
                ).fetchall()
            finally:
                conn.close()
        return [self._action_row_to_dict(row) for row in rows]

    def counts(self) -> dict[str, int]:
        tables = (
            "chat_sessions",
            "chat_messages",
            "session_summaries",
            "session_memory",
            "long_term_memory",
            "project_memory",
            "projects",
            "project_state",
            "project_state_proposals",
            "project_state_audit",
            "personal_state_items",
            "personal_state_proposals",
            "personal_state_audit",
            "operator_daily_focus",
            "operator_daily_focus_audit",
            "memory_records",
            "memory_record_audit",
            "low_risk_action_proposals",
            "low_risk_action_executions",
            "repo_observation_jobs",
            "self_change_proposals",
            "decision_history",
            "action_audit",
        )
        out: dict[str, int] = {}
        with self._lock:
            conn = self._connect()
            try:
                for table in tables:
                    row = conn.execute(f"SELECT COUNT(*) AS count FROM {table}").fetchone()
                    out[table] = int(row["count"] if row else 0)
            finally:
                conn.close()
        return out

    def _chat_session_row_to_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "title": row["title"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "last_preview": row["last_preview"],
            "turn_count": int(row["turn_count"] or 0),
            "deleted_at": row["deleted_at"],
            "tombstone_reason": row["tombstone_reason"],
            "current_turn_id": row["current_turn_id"],
            "turn_status": row["turn_status"],
            "last_idempotency_key": row["last_idempotency_key"],
        }

    def _chat_message_row_to_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "session_id": row["session_id"],
            "ts": row["ts"],
            "role": row["role"],
            "text": row["text"],
            "source": row["source"],
            "latency_ms": row["latency_ms"],
            "metrics": _json_load(row["metrics_json"], {}),
            "turn_id": row["turn_id"],
            "turn_status": row["turn_status"],
            "idempotency_key": row["idempotency_key"],
        }

    def _session_summary_row_to_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "session_id": row["session_id"],
            "summary_text": row["summary_text"],
            "through_message_id": row["through_message_id"],
            "message_count": int(row["message_count"] or 0),
            "summary_version": int(row["summary_version"] or 1),
            "metadata": _json_load(row["metadata_json"], {}),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def _session_row_to_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "session_id": row["session_id"],
            "role": row["role"],
            "content": row["content"],
            "response_mode": row["response_mode"],
            "project_id": row["project_id"],
            "metadata": _json_load(row["metadata_json"], {}),
            "created_at": row["created_at"],
        }

    def _long_term_row_to_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "category": row["category"],
            "memory_key": row["memory_key"],
            "content": row["content"],
            "project_id": row["project_id"],
            "weight": float(row["weight"] or 1.0),
            "metadata": _json_load(row["metadata_json"], {}),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def _project_row_to_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "name": row["name"],
            "goal": row["goal"],
            "status": row["status"],
            "priority": int(row["priority"] or 3),
            "current_focus": row["current_focus"],
            "next_actions": list(_json_load(row["next_actions_json"], [])),
            "blocked_by": list(_json_load(row["blocked_by_json"], [])),
            "metadata": dict(_json_load(row["metadata_json"], {})),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def _project_state_row_to_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "project_id": row["project_id"],
            "purpose": row["purpose"],
            "current_phase": row["current_phase"],
            "current_focus": row["current_focus"],
            "open_loops": list(_json_load(row["open_loops_json"], [])),
            "decisions": list(_json_load(row["decisions_json"], [])),
            "risks": list(_json_load(row["risks_json"], [])),
            "next_actions": list(_json_load(row["next_actions_json"], [])),
            "source_refs": list(_json_load(row["source_refs_json"], [])),
            "last_reviewed_at": row["last_reviewed_at"],
            "version": int(row["version"] or 1),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def _project_state_proposal_row_to_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "project_id": row["project_id"],
            "status": row["status"],
            "proposal": dict(_json_load(row["proposal_json"], {})),
            "reason": row["reason"],
            "source": row["source"],
            "created_at": row["created_at"],
            "reviewed_at": row["reviewed_at"],
            "applied_version": int(row["applied_version"] or 0),
            "undone_at": str(row["undone_at"] or ""),
        }

    def _project_state_proposal_undo_available(
        self,
        row: sqlite3.Row,
        *,
        canonical_version: int,
    ) -> bool:
        if str(row["status"] or "") != "applied":
            return False
        applied_version = int(row["applied_version"] or 0)
        snapshot_hash = str(row["before_state_hash"] or "").strip()
        if applied_version < 2 or applied_version != canonical_version or not snapshot_hash:
            return False
        try:
            snapshot = self._load_project_state_undo_snapshot(
                row["before_state_json"],
                project_id=str(row["project_id"]),
                applied_version=applied_version,
            )
        except ProjectStateProposalError:
            return False
        return self._state_hash(snapshot) == snapshot_hash

    def _append_operator_daily_focus_audit(
        self,
        conn: sqlite3.Connection,
        *,
        local_date: str,
        event_type: str,
        previous_focus: str,
        focus: str,
        version: int,
        actor: str,
        metadata: dict[str, Any],
    ) -> None:
        conn.execute(
            """
            INSERT INTO operator_daily_focus_audit(
                id, local_date, event_type, previous_focus_hash, focus_hash,
                version, actor, metadata_json, created_at
            ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                f"focusaudit_{uuid4().hex[:16]}",
                local_date,
                str(event_type or "operator_focus_event")[:80],
                hashlib.sha256(previous_focus.encode("utf-8")).hexdigest() if previous_focus else "",
                hashlib.sha256(focus.encode("utf-8")).hexdigest() if focus else "",
                max(0, int(version or 0)),
                actor,
                _json_dump(metadata),
                _utc_now(),
            ),
        )

    @staticmethod
    def _operator_daily_focus_row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        item_type = str(row["personal_item_type"] or "")
        return {
            "local_date": str(row["local_date"]),
            "timezone": str(row["timezone"] or ISTANBUL_TIMEZONE),
            "focus": str(row["focus"] or ""),
            "why_it_matters": str(row["why_it_matters"] or ""),
            "personal_item_id": str(row["personal_item_id"] or ""),
            "personal_item_type": item_type if item_type in {"goal", "task", "routine"} else "",
            "version": max(1, int(row["version"] or 1)),
            "pinned_by": str(row["pinned_by"] or "user"),
            "created_at": str(row["created_at"] or ""),
            "updated_at": str(row["updated_at"] or ""),
        }

    def _personal_state_item_row_to_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": str(row["id"]),
            "item_type": str(row["item_type"]),
            "title": str(row["title"] or ""),
            "status": str(row["status"] or ""),
            "priority": max(1, min(5, int(row["priority"] or 3))),
            "summary": str(row["summary"] or ""),
            "project_id": str(row["project_id"] or ""),
            "goal_id": str(row["goal_id"] or ""),
            "horizon": str(row["horizon"] or ""),
            "success_criteria": str(row["success_criteria"] or ""),
            "due_at": str(row["due_at"] or ""),
            "blocker": str(row["blocker"] or ""),
            "cadence": str(row["cadence"] or ""),
            "next_occurrence": str(row["next_occurrence"] or ""),
            "completion_count": max(0, int(row["completion_count"] or 0)),
            "version": max(1, int(row["version"] or 1)),
            "created_at": str(row["created_at"]),
            "updated_at": str(row["updated_at"]),
        }

    def _personal_state_proposal_row_to_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        expected_version = row["expected_version"]
        changes = _json_load(row["changes_json"], {})
        return {
            "id": str(row["id"]),
            "status": str(row["status"]),
            "item_type": str(row["item_type"]),
            "operation": str(row["operation"]),
            "target_id": str(row["target_id"] or ""),
            "expected_version": int(expected_version) if expected_version is not None else None,
            "changed_fields": self._personal_state_changed_fields(row["changed_fields_json"]),
            "changes": dict(changes) if isinstance(changes, dict) else {},
            "redacted_summary": str(row["redacted_summary"] or ""),
            "risk_level": str(row["risk_level"] or "low"),
            "reason": str(row["reason"] or ""),
            "source": str(row["source"] or ""),
            "created_at": str(row["created_at"]),
            "reviewed_at": str(row["reviewed_at"] or ""),
            "applied_version": (
                int(row["applied_version"])
                if int(row["applied_version"] or 0) > 0
                else None
            ),
            "undone_at": str(row["undone_at"] or ""),
        }

    def _memory_record_row_to_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "long_term_memory_id": row["long_term_memory_id"],
            "review_item_id": row["review_item_id"],
            "memory_type": row["memory_type"],
            "redacted_summary": row["redacted_summary"],
            "project_id": row["project_id"],
            "confidence": float(row["confidence"] or 0.0),
            "review_status": row["review_status"],
            "lifecycle_status": row["lifecycle_status"],
            "reconciliation_status": row["reconciliation_status"],
            "applied_version": int(row["applied_version"] or 1),
            "source_ref": row["source_ref"],
            "content_hash": row["content_hash"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def _low_risk_action_proposal_row_to_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "operation": row["operation"],
            "status": row["status"],
            "risk_level": row["risk_level"],
            "target": row["target"],
            "redacted_summary": row["redacted_summary"],
            "payload": dict(_json_load(row["payload_json"], {})),
            "payload_hash": row["payload_hash"],
            "created_by": row["created_by"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def _low_risk_action_proposal_list_row_to_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        execution_id = str(row["execution_id"] or "")
        execution_status = str(row["execution_status"] or "")
        rollback_status = str(row["execution_rollback_status"] or "unavailable")
        reconciliation_status = str(row["execution_reconciliation_status"] or "unknown")
        reconciliation_required = bool(execution_id and reconciliation_status != "consistent")
        retry_available = (
            execution_status == "preparing" and reconciliation_status == "file_write_required"
        ) or (
            execution_status == "executed" and reconciliation_status == "approval_sync_required"
        )
        undo_available = (
            execution_status == "executed"
            and rollback_status == "available"
            and reconciliation_status in {"consistent", "undo_pending"}
        )
        if retry_available:
            recovery_action = "retry_execution"
        elif undo_available and reconciliation_status == "undo_pending":
            recovery_action = "retry_undo"
        elif reconciliation_required:
            recovery_action = "manual_reconciliation"
        else:
            recovery_action = "none"
        return {
            "id": row["id"],
            "operation": row["operation"],
            "status": row["status"],
            "risk_level": row["risk_level"],
            "redacted_summary": row["redacted_summary"],
            "execution_id": execution_id,
            "execution_status": execution_status,
            "rollback_status": rollback_status,
            "reconciliation_status": reconciliation_status,
            "reconciliation_required": reconciliation_required,
            "retry_available": retry_available,
            "undo_available": undo_available,
            "recovery_action": recovery_action,
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def _low_risk_action_execution_row_to_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        result = dict(row)
        reconciliation_status = str(result.get("reconciliation_status") or "unknown")
        result["operation_id"] = str(result.get("operation_id") or "")
        result["audit_event_id"] = str(result.get("audit_event_id") or "")
        result["undo_operation_id"] = str(result.get("undo_operation_id") or "")
        result["reconciliation_status"] = reconciliation_status
        result["reconciliation_required"] = reconciliation_status != "consistent"
        return result

    def _repo_observation_row_to_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "status": row["status"],
            "repo_fingerprint": row["repo_fingerprint"],
            "model_mode": row["model_mode"],
            "summary": row["summary"],
            "result": dict(_json_load(row["result_json"], {})),
            "created_by": row["created_by"],
            "created_at": row["created_at"],
        }

    def _decision_row_to_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "session_id": row["session_id"],
            "message_id": row["message_id"],
            "project_id": row["project_id"],
            "decision_type": row["decision_type"],
            "verdict": row["verdict"],
            "why": row["why"],
            "risks": list(_json_load(row["risks_json"], [])),
            "next_step": row["next_step"],
            "confidence": float(row["confidence"] or 0.0),
            "outcome_status": row["outcome_status"],
            "outcome_note": row["outcome_note"],
            "metadata": dict(_json_load(row["metadata_json"], {})),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def _grant_row_to_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "scope": row["scope"],
            "level": row["level"],
            "granted": bool(row["granted"]),
            "revocable": bool(row["revocable"]),
            "requires_approval": bool(row["requires_approval"]),
            "metadata": dict(_json_load(row["metadata_json"], {})),
            "updated_at": row["updated_at"],
        }

    def _action_row_to_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "action_type": row["action_type"],
            "target": row["target"],
            "scope": row["scope"],
            "status": row["status"],
            "approval_state": row["approval_state"],
            "summary": row["summary"],
            "metadata": dict(_json_load(row["metadata_json"], {})),
            "created_at": row["created_at"],
        }
