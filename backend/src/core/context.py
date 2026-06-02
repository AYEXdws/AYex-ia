from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class CoreContextBundle:
    profile_state: dict[str, Any]
    relevant_memory: list[dict[str, Any]]
    active_projects: list[dict[str, Any]]
    recent_decisions: list[dict[str, Any]]
    prompt_text: str


class CoreContextBuilder:
    def __init__(self, *, state_store: Any):
        self.state_store = state_store

    def build(self, *, query: str, session_id: str = "", project_id: str = "") -> CoreContextBundle:
        profile_state = dict(self.state_store.load_profile_state() or {})
        relevant_memory = list(self.state_store.search_long_term_memory(query=query, project_id=project_id, limit=4) or [])
        active_projects = list(self.state_store.list_projects(limit=6, include_archived=False) or [])
        if project_id:
            active_projects = [p for p in active_projects if str(p.get("id") or "") == project_id] or active_projects
        recent_decisions = list(self.state_store.recent_decisions(limit=4) or [])

        parts: list[str] = []
        if profile_state:
            parts.append(
                "Profil durumu: "
                f"assistant={profile_state.get('assistant_name', 'AYEX')}, "
                f"kullanici={profile_state.get('name', 'Ahmet')}, "
                f"ton={profile_state.get('communication_tone', 'net')}, "
                f"risk={profile_state.get('risk_mode', 'balanced')}, "
                f"ufuk={profile_state.get('time_horizon', 'medium')}."
            )
        if active_projects:
            project_state = _format_project_state(active_projects[0])
            if project_state:
                parts.append(project_state)
            project_rows = []
            for row in active_projects[:3]:
                project_rows.append(
                    f"{row.get('name')}: status={row.get('status')}, focus={row.get('current_focus') or 'yok'}"
                )
            parts.append("Aktif projeler:\n- " + "\n- ".join(project_rows))
        if relevant_memory:
            memory_rows = []
            for row in relevant_memory[:3]:
                memory_rows.append(f"{row.get('category')}: {str(row.get('content') or '')[:180]}")
            parts.append("Ilgili hafiza:\n- " + "\n- ".join(memory_rows))
        if recent_decisions:
            decision_rows = []
            for row in recent_decisions[:3]:
                decision_rows.append(
                    f"{row.get('decision_type')}: {row.get('verdict')} (durum={row.get('outcome_status') or 'beklemede'})"
                )
            parts.append("Son kararlar:\n- " + "\n- ".join(decision_rows))
        return CoreContextBundle(
            profile_state=profile_state,
            relevant_memory=relevant_memory,
            active_projects=active_projects,
            recent_decisions=recent_decisions,
            prompt_text="\n\n".join([part for part in parts if part.strip()]),
        )


def _format_project_state(project: dict[str, Any]) -> str:
    metadata = dict(project.get("metadata") or {})
    lines: list[str] = []

    name = _clean(project.get("name"))
    if name:
        lines.append(f"ad={name}")
    for label, value in (
        ("hedef", project.get("goal")),
        ("status", project.get("status")),
        ("priority", project.get("priority")),
        ("faz", metadata.get("current_phase")),
        ("asama", metadata.get("current_stage")),
        ("odak", project.get("current_focus")),
        ("son_teknik_is", metadata.get("last_technical_work")),
        ("son_checkpoint", metadata.get("last_checkpoint")),
        ("guven", metadata.get("state_confidence")),
    ):
        clean = _clean(value)
        if clean:
            lines.append(f"{label}={clean}")

    next_actions = _clean_list(project.get("next_actions"))
    if next_actions:
        lines.append("siradaki=" + " | ".join(next_actions[:3]))

    blocked_by = _clean_list(project.get("blocked_by"))
    if blocked_by:
        lines.append("engeller=" + " | ".join(blocked_by[:3]))

    if not lines:
        return ""
    return "Proje durumu:\n- " + "\n- ".join(lines)


def _clean(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple, set, dict)):
        return ""
    return str(value).strip()


def _clean_list(value: Any) -> list[str]:
    if not isinstance(value, (list, tuple)):
        return []
    return [str(item).strip() for item in value if str(item).strip()]
