from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4


def _utc_now() -> str:
    return datetime.utcnow().isoformat(timespec="seconds")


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
                    """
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
                    ORDER BY created_at DESC
                    LIMIT ?
                    """,
                    (session_id, max(1, min(200, int(limit or 12)))),
                ).fetchall()
            finally:
                conn.close()
        return [self._session_row_to_dict(row) for row in rows]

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

    def search_long_term_memory(self, *, query: str, project_id: str = "", limit: int = 6) -> list[dict[str, Any]]:
        tokens = {token for token in query.lower().split() if len(token) >= 3}
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    """
                    SELECT * FROM long_term_memory
                    ORDER BY updated_at DESC
                    LIMIT 200
                    """
                ).fetchall()
            finally:
                conn.close()
        scored: list[tuple[float, dict[str, Any]]] = []
        for row in rows:
            item = self._long_term_row_to_dict(row)
            score = float(item.get("weight") or 1.0)
            haystack = " ".join(
                [
                    str(item.get("category") or ""),
                    str(item.get("memory_key") or ""),
                    str(item.get("content") or ""),
                    str(item.get("project_id") or ""),
                ]
            ).lower()
            if project_id and str(item.get("project_id") or "").strip() == project_id:
                score += 1.5
            if tokens:
                matches = sum(1 for token in tokens if token in haystack)
                if matches <= 0 and project_id and str(item.get("project_id") or "").strip() != project_id:
                    continue
                score += matches * 0.9
            scored.append((score, item))
        scored.sort(key=lambda pair: (pair[0], pair[1].get("updated_at", "")), reverse=True)
        return [item for _, item in scored[: max(1, min(20, int(limit or 6)))]]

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
            "session_memory",
            "long_term_memory",
            "project_memory",
            "projects",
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
