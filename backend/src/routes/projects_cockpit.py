from __future__ import annotations

import json
import os
import re
import sqlite3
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
    next_actions = _json_list(row.get("next_actions_json"))
    blocked_by = _json_list(row.get("blocked_by_json"))
    project_id = str(row.get("id") or "")
    name = _redact_text(str(row.get("name") or "Untitled project"), limit=80)
    focus = _redact_text(str(row.get("current_focus") or row.get("goal") or ""), limit=MAX_TEXT_CHARS)
    next_note = _redact_text(str(next_actions[0]) if next_actions else "", limit=MAX_TEXT_CHARS)
    summary = focus or f"{name} icin proje ozeti henuz zayif."
    return ProjectCockpitItemResponse(
        id=project_id,
        name=name,
        status=_redact_text(str(row.get("status") or "unknown"), limit=40),
        priority=int(row.get("priority") or 3),
        updated_at=str(row.get("updated_at") or ""),
        summary=summary,
        open_loops_count=_count_metadata_items(metadata, "open_loops", "open_loop_ids"),
        decisions_count=max(decision_counts.get(project_id, 0), _count_metadata_items(metadata, "decisions", "decision_ids")),
        risks_count=max(len(blocked_by), _count_metadata_items(metadata, "risks", "risk_ids")),
        next_actions_count=len(next_actions),
        redacted_note=next_note or "Ham proje notu gosterilmiyor.",
    )


def _project_meaning(
    projects: list[ProjectCockpitItemResponse],
    active: ProjectCockpitItemResponse | None,
) -> tuple[str, str, str]:
    if not projects:
        return (
            "Kayitli proje yok; once bir ana proje tanimlanmali.",
            "Once tek bir ana proje kaydi olustur; sonra odak, next action ve risk alanlarini doldur.",
            "warning",
        )
    if not active:
        return (
            "Proje kayitlari var ama aktif proje secimi net degil.",
            "Once aktif projeyi belirginlestir; sonra project cockpit alanlarini tamamla.",
            "warning",
        )

    weak_count = sum(
        1
        for project in projects
        if project.open_loops_count == 0 and project.decisions_count == 0 and project.risks_count == 0
    )
    if weak_count:
        return (
            "Proje kayitlari var ama acik dongu/karar/risk alanlari zayif.",
            "Aktif projede next action, risk ve karar izlerini netlestir; sonra operator roadmap kararina gec.",
            "warning",
        )

    return (
        f"Aktif proje {active.name}. Sistem operator cockpit fazinda; siradaki mantikli adim project cockpit gorunurlugunu tamamlamak.",
        "Project cockpit gorunurlugunu kullanarak aktif projenin acik dongu, karar ve risk eksiklerini kapat.",
        "low",
    )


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
        (r"(?i)\b(api[_-]?key|apikey|token|password|secret|credential)\s*[:=]\s*[^\s,;]+", r"\1=[redacted]"),
        (r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b", "[email]"),
        (r"https?://[^\s]+", "[url]"),
        (r"(?<!\w)(?:/|~/)[^\s]+", "[path]"),
        (r"\b[A-Za-z0-9_-]{24,}\b", "[redacted]"),
    )
    for pattern, replacement in replacements:
        text = re.sub(pattern, replacement, text)
    text = text.replace(".env", "[env_file]")
    if len(text) <= limit:
        return text
    return f"{text[: limit - 1]}…"
