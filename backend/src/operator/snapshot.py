from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


SNAPSHOT_VERSION = "v0.5"
PROJECT_STALE_AFTER_DAYS = 30


def build_system_snapshot(
    *,
    operator: Any = None,
    today: Any = None,
    projects: Any = None,
    memory: Any = None,
    actions: Any = None,
    performance: Any = None,
    degraded_sources: list[str] | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Build one safe operator truth packet from existing redacted providers."""

    generated_at = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    operator_data = _mapping(operator)
    today_data = _mapping(today)
    project_data = _mapping(projects)
    memory_data = _mapping(memory)
    action_data = _mapping(actions)
    performance_data = _mapping(performance)
    active = _mapping(project_data.get("active_project"))

    project_updated_at = _text(active.get("updated_at"))
    project_age_days = _age_days(project_updated_at, now=generated_at)
    stale_sources = []
    if active and (project_age_days is None or project_age_days > PROJECT_STALE_AFTER_DAYS):
        stale_sources.append("project_state")

    operator_details = _mapping(operator_data.get("operator"))
    git = _mapping(operator_data.get("git"))
    focus_items = _text_list(today_data.get("focus_items"))
    blockers = _text_list(today_data.get("blockers"))
    sequence = _text_list(today_data.get("recommended_sequence"))

    pending = {
        "memory": _number(memory_data.get("total_pending"), operator_data.get("memory_review_pending_count")),
        "approvals": _number(action_data.get("approvals_count"), operator_data.get("action_approval_count")),
        "patch_proposals": _number(action_data.get("patch_proposals_count"), operator_data.get("patch_proposal_count")),
        "audit_events": _number(action_data.get("audit_events_count"), operator_data.get("action_audit_count")),
        "patch_apply_events": _number(action_data.get("patch_apply_events_count"), operator_data.get("patch_apply_event_count")),
        "patch_recovery_events": _number(
            action_data.get("patch_recovery_events_count"), operator_data.get("patch_recovery_event_count")
        ),
        "low_risk_action_proposals": _number(action_data.get("low_risk_proposals_count")),
    }
    health_reason = _text(operator_data.get("health_reason"))
    if not health_reason and degraded_sources:
        health_reason = "Bazı operator kaynakları okunamadı; güvenli kısmi özet gösteriliyor."

    return {
        "ok": not degraded_sources,
        "read_only": True,
        "version": SNAPSHOT_VERSION,
        "health": {
            "label": _text(operator_data.get("health_label"), "Bilinmiyor"),
            "reason": health_reason,
            "risk_level": _text(operator_data.get("risk_level"), "unknown"),
            "verdict": _text(operator_data.get("system_health_verdict"), "unknown"),
        },
        "focus": {
            "active_project_id": _text(active.get("id")),
            "active_project_name": _text(active.get("name")),
            "project_status": _text(active.get("status"), "unknown"),
            "current_phase": _text(operator_details.get("current_phase")),
            "today_focus": _first(focus_items, _text(active.get("summary"), project_data.get("project_summary"))),
            "top_risk": _first(blockers, health_reason),
            "next_step": _first(
                sequence,
                _text(project_data.get("recommended_next_step"), operator_data.get("recommended_next_step")),
            ),
            "project_summary": _text(project_data.get("project_summary"), active.get("summary")),
        },
        "pending": pending,
        "repo": {
            "branch": _text(operator_data.get("branch")),
            "changed_entries": _number(operator_data.get("changed_entries")),
            "working_tree_state": _text(git.get("working_tree_state"), "unknown"),
        },
        "performance": {
            "sample_count": _number(performance_data.get("sample_count")),
            "average_latency_ms": _number(performance_data.get("average_latency_ms")),
            "p50_latency_ms": _number(performance_data.get("p50_latency_ms")),
            "p95_latency_ms": _number(performance_data.get("p95_latency_ms")),
            "slow_response_count": _number(performance_data.get("slow_response_count")),
            "local_response_count": _number(performance_data.get("local_response_count")),
            "model_response_count": _number(performance_data.get("model_response_count")),
            "latest_response_at": _text(performance_data.get("latest_response_at")),
            "status": _text(performance_data.get("status"), "unavailable"),
        },
        "freshness": {
            "generated_at": generated_at.isoformat().replace("+00:00", "Z"),
            "project_updated_at": project_updated_at,
            "project_age_days": project_age_days,
            "stale_sources": stale_sources,
            "degraded_sources": sorted(set(degraded_sources or [])),
        },
    }


def _mapping(value: Any) -> dict[str, Any]:
    if value is None:
        return {}
    if isinstance(value, dict):
        return dict(value)
    if hasattr(value, "model_dump"):
        return dict(value.model_dump())
    return {}


def _text(value: Any, fallback: Any = "") -> str:
    raw = str(value or "").strip()
    return raw or str(fallback or "").strip()


def _text_list(value: Any) -> list[str]:
    if not isinstance(value, (list, tuple)):
        return []
    return [text for item in value if (text := _text(item))]


def _first(items: list[str], fallback: str = "") -> str:
    return items[0] if items else fallback


def _number(primary: Any, fallback: Any = 0) -> int:
    value = primary if primary is not None else fallback
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def _age_days(value: str, *, now: datetime) -> int | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return max(0, int((now - parsed.astimezone(timezone.utc)).total_seconds() // 86400))
