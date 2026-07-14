from __future__ import annotations

import json
import os
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter

from backend.src.schemas import ProjectCockpitItemResponse, ProjectCockpitResponse

router = APIRouter()

PROJECT_ROOT = Path(__file__).resolve().parents[3]
MAX_PROJECTS = 10
MAX_TEXT_CHARS = 160


@router.get("/projects/cockpit", response_model=ProjectCockpitResponse)
def projects_cockpit() -> ProjectCockpitResponse:
    """Read-only, redacted project cockpit summary."""

    total_projects = _read_project_count()
    rows = _read_project_rows()
    decision_counts = _read_decision_counts()
    items = [_safe_project_item(row, decision_counts=decision_counts) for row in rows]
    active = _active_project(items)
    project_summary, recommended_next_step, risk_level = _project_meaning(items, active)

    return ProjectCockpitResponse(
        ok=True,
        read_only=True,
        total_projects=total_projects,
        active_project=active,
        projects=items[:MAX_PROJECTS],
        project_summary=project_summary,
        recommended_next_step=recommended_next_step,
        risk_level=risk_level,
    )


def _read_project_count() -> int:
    db_path = _state_db_path()
    if not db_path.exists():
        return 0
    try:
        conn = _connect_read_only(db_path)
    except sqlite3.Error:
        return 0
    try:
        row = conn.execute("SELECT COUNT(*) AS count FROM projects").fetchone()
        return int(row["count"] or 0) if row else 0
    except sqlite3.Error:
        return 0
    finally:
        conn.close()


def _read_project_rows() -> list[dict[str, Any]]:
    db_path = _state_db_path()
    if not db_path.exists():
        return []
    try:
        conn = _connect_read_only(db_path)
    except sqlite3.Error:
        return []
    try:
        rows = conn.execute(
            """
            SELECT p.id, p.name, p.goal, p.status, p.priority, p.current_focus, p.next_actions_json,
                   p.blocked_by_json, p.metadata_json, p.created_at, p.updated_at,
                   ps.project_id AS state_project_id,
                   ps.purpose AS state_purpose,
                   ps.current_phase AS state_current_phase,
                   ps.current_focus AS state_current_focus,
                   ps.open_loops_json AS state_open_loops_json,
                   ps.decisions_json AS state_decisions_json,
                   ps.risks_json AS state_risks_json,
                   ps.next_actions_json AS state_next_actions_json,
                   COALESCE(NULLIF(ps.last_reviewed_at, ''), ps.updated_at, p.updated_at) AS state_updated_at
            FROM projects p
            LEFT JOIN project_state ps ON ps.project_id = p.id
            ORDER BY p.priority DESC, state_updated_at DESC
            LIMIT ?
            """,
            (MAX_PROJECTS,),
        ).fetchall()
    except sqlite3.Error:
        try:
            rows = conn.execute(
                """
                SELECT id, name, goal, status, priority, current_focus, next_actions_json,
                       blocked_by_json, metadata_json, created_at, updated_at
                FROM projects
                ORDER BY priority DESC, updated_at DESC
                LIMIT ?
                """,
                (MAX_PROJECTS,),
            ).fetchall()
        except sqlite3.Error:
            return []
    finally:
        conn.close()
    return [dict(row) for row in rows]


def _read_decision_counts() -> dict[str, int]:
    db_path = _state_db_path()
    if not db_path.exists():
        return {}
    try:
        conn = _connect_read_only(db_path)
    except sqlite3.Error:
        return {}
    try:
        rows = conn.execute(
            """
            SELECT project_id, COUNT(*) AS count
            FROM decision_history
            WHERE project_id IS NOT NULL AND project_id != ''
            GROUP BY project_id
            """
        ).fetchall()
    except sqlite3.Error:
        return {}
    finally:
        conn.close()
    return {str(row["project_id"]): int(row["count"] or 0) for row in rows}


def _safe_project_item(row: dict[str, Any], *, decision_counts: dict[str, int]) -> ProjectCockpitItemResponse:
    metadata = _json_dict(row.get("metadata_json"))
    state_available = bool(row.get("state_project_id"))
    next_actions = _json_list(
        row.get("state_next_actions_json") if state_available else row.get("next_actions_json")
    )
    risks = _json_list(row.get("state_risks_json") if state_available else row.get("blocked_by_json"))
    open_loops = _json_list(row.get("state_open_loops_json")) if state_available else []
    state_decisions = _json_list(row.get("state_decisions_json")) if state_available else []
    project_id = str(row.get("id") or "")
    name = _redact_text(str(row.get("name") or "Untitled project"), limit=80)
    purpose_value = row.get("state_purpose") if state_available else row.get("goal")
    phase_value = row.get("state_current_phase") if state_available else ""
    focus_value = row.get("state_current_focus") if state_available else row.get("current_focus")
    updated_at_value = row.get("state_updated_at") if state_available else row.get("updated_at")
    purpose = _redact_text(
        str(purpose_value or ""),
        limit=240,
    )
    phase = _redact_text(str(phase_value or ""), limit=80)
    focus = _redact_text(
        str(focus_value or ""),
        limit=MAX_TEXT_CHARS,
    )
    next_note = _redact_text(str(next_actions[0]) if next_actions else "", limit=MAX_TEXT_CHARS)
    updated_at = str(updated_at_value or "")
    freshness = _project_state_freshness(updated_at) if state_available else "unknown"
    summary = _redact_text(
        " · ".join(part for part in (phase, focus, purpose) if part)
        or f"{name} icin proje ozeti henuz zayif.",
        limit=240,
    )
    return ProjectCockpitItemResponse(
        id=project_id,
        name=name,
        status=_redact_text(str(row.get("status") or "unknown"), limit=40),
        priority=int(row.get("priority") or 3),
        updated_at=updated_at,
        purpose=purpose,
        current_phase=phase,
        current_focus=focus,
        freshness=freshness,
        next_action=next_note,
        summary=summary,
        open_loops_count=len(open_loops) if state_available else _count_metadata_items(metadata, "open_loops", "open_loop_ids"),
        decisions_count=max(
            decision_counts.get(project_id, 0),
            len(state_decisions) if state_available else _count_metadata_items(metadata, "decisions", "decision_ids"),
        ),
        risks_count=len(risks) if state_available else _count_metadata_items(metadata, "risks", "risk_ids"),
        next_actions_count=len(next_actions),
        redacted_note=next_note or "Ham proje notu gösterilmiyor.",
    )


def _project_meaning(
    projects: list[ProjectCockpitItemResponse],
    active: ProjectCockpitItemResponse | None,
) -> tuple[str, str, str]:
    if not projects:
        return (
            "Kayıtlı proje yok; önce bir ana proje tanımlanmalı.",
            "Önce tek bir ana proje kaydı oluştur; sonra odak, sıradaki aksiyon ve risk alanlarını doldur.",
            "warning",
        )
    if not active:
        return (
            "Proje kayıtları var ama aktif proje seçimi net değil.",
            "Önce aktif projeyi belirginleştir; sonra proje kokpiti alanlarını tamamla.",
            "warning",
        )

    counts = (
        f"{active.open_loops_count} açık döngü, {active.decisions_count} karar, "
        f"{active.risks_count} risk ve {active.next_actions_count} sıradaki aksiyon"
    )
    if active.freshness in {"stale", "unknown"}:
        return (
            f"Aktif proje {active.name}; {counts} kayıtlı. Proje durumu güncel değil.",
            "Önce aktif projenin mevcut fazını ve bugünkü tek hamlesini güncelle.",
            "warning",
        )

    missing = []
    if active.open_loops_count == 0:
        missing.append("açık döngü")
    if active.decisions_count == 0:
        missing.append("karar")
    if active.next_actions_count == 0:
        missing.append("sıradaki aksiyon")
    if missing:
        return (
            f"Aktif proje {active.name}; {counts} kayıtlı. {', '.join(missing)} alanı zayıf.",
            "Eksik proje durumu alanlarını tamamla ve bugünkü tek hamleyi seç.",
            "attention",
        )

    return (
        f"Aktif proje {active.name}; {counts} kayıtlı.",
        "Aktif projenin en yüksek öncelikli sıradaki aksiyonunu bugünkü tek hamle olarak seç.",
        "low",
    )


def _project_state_is_stale(updated_at: str, *, now: datetime | None = None, max_age_days: int = 30) -> bool:
    return _project_state_freshness(
        updated_at,
        now=now,
        fresh_days=max_age_days,
        aging_days=max_age_days,
    ) in {"stale", "unknown"}


def _project_state_freshness(
    updated_at: str,
    *,
    now: datetime | None = None,
    fresh_days: int = 7,
    aging_days: int = 30,
) -> str:
    raw = str(updated_at or "").strip()
    if not raw:
        return "unknown"
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return "unknown"
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    current = now or datetime.now(timezone.utc)
    age = current - parsed
    if age <= timedelta(days=fresh_days):
        return "fresh"
    if age <= timedelta(days=aging_days):
        return "aging"
    return "stale"


def _active_project(projects: list[ProjectCockpitItemResponse]) -> ProjectCockpitItemResponse | None:
    for project in projects:
        if project.status == "active":
            return project
    return projects[0] if projects else None


def _state_db_path() -> Path:
    data_dir = Path(os.environ.get("AYEX_DATA_DIR", ".ayex")).expanduser()
    return Path(os.environ.get("AYEX_STATE_DB_PATH") or str(data_dir / "state.db")).expanduser().resolve()


def _connect_read_only(path: Path) -> sqlite3.Connection:
    uri = f"file:{path.as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _json_list(value: Any) -> list[Any]:
    parsed = _json_value(value, default=[])
    return parsed if isinstance(parsed, list) else []


def _json_dict(value: Any) -> dict[str, Any]:
    parsed = _json_value(value, default={})
    return parsed if isinstance(parsed, dict) else {}


def _json_value(value: Any, *, default: Any) -> Any:
    raw = str(value or "").strip()
    if not raw:
        return default
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return default


def _count_metadata_items(metadata: dict[str, Any], *keys: str) -> int:
    for key in keys:
        value = metadata.get(key)
        if isinstance(value, list):
            return len(value)
        if isinstance(value, dict):
            return len(value)
        if isinstance(value, int):
            return max(0, value)
    return 0


def _redact_text(value: str, *, limit: int = MAX_TEXT_CHARS) -> str:
    text = " ".join(str(value or "").split())
    if not text:
        return ""
    replacements = (
        (r"(?i)(authorization:\s*bearer\s+)[^\s]+", r"\1[redacted]"),
        (r"(?i)\b(bearer)\s+[a-z0-9._~+/=-]{12,}", r"\1 [redacted]"),
        (
            r"(?i)\b([a-z0-9_]*(?:api[_-]?key|token|password|pass|secret|credential)[a-z0-9_]*)\s*[:=]\s*[^\s,;]+",
            r"\1=[redacted]",
        ),
        (r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b", "[email]"),
        (r"https?://[^\s]+", "[url]"),
        (r"(?<!\w)(?:/|~/)[^\s]+", "[path]"),
        (r"\b[A-Za-z0-9_-]{24,}\b", "[redacted]"),
    )
    for pattern, replacement in replacements:
        text = re.sub(pattern, replacement, text)
    text = re.sub(r"(?i)(?:\.env|\.ayex)(?:[/\\][^\s]*)?", "[private_data]", text)
    if len(text) <= limit:
        return text
    return f"{text[: limit - 1]}…"
