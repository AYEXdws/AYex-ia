from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Any


SNAPSHOT_VERSION = "v0.5"
PROJECT_STALE_AFTER_DAYS = 30
PROJECT_TEXT_LIMIT = 240
SOURCE_NAMES = ("operator", "today", "projects", "memory", "actions", "performance")
REQUIRED_SOURCE_NAMES = frozenset({"operator", "today", "projects", "memory", "actions"})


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

    generated_at = _as_utc(now or datetime.now(timezone.utc))
    operator_data = _mapping(operator)
    today_data = _mapping(today)
    project_data = _mapping(projects)
    memory_data = _mapping(memory)
    action_data = _mapping(actions)
    performance_data = _mapping(performance)
    active = _mapping(project_data.get("active_project"))

    project_updated_at = _text(active.get("updated_at"))
    project_age_days = _age_days(project_updated_at, now=generated_at)
    stale_sources: list[str] = []
    if active and (project_age_days is None or project_age_days > PROJECT_STALE_AFTER_DAYS):
        stale_sources.append("project_state")

    source_values = {
        "operator": operator,
        "today": today,
        "projects": projects,
        "memory": memory,
        "actions": actions,
        "performance": performance,
    }
    source_data = {
        "operator": operator_data,
        "today": today_data,
        "projects": project_data,
        "memory": memory_data,
        "actions": action_data,
        "performance": performance_data,
    }
    sources = _source_truth_metadata(
        values=source_values,
        data=source_data,
        explicitly_degraded=set(degraded_sources or []),
        project_is_stale=bool(stale_sources),
    )
    unhealthy_required_sources = {
        source["name"]
        for source in sources
        if source["name"] in REQUIRED_SOURCE_NAMES and source["state"] in {"degraded", "unavailable"}
    }
    degraded_source_names = sorted(unhealthy_required_sources | set(degraded_sources or []))

    git = _mapping(operator_data.get("git"))
    focus_items = _text_list(today_data.get("focus_items"))
    blockers = _text_list(today_data.get("blockers"))
    sequence = _text_list(today_data.get("recommended_sequence"))

    operator_runtime = _mapping(operator_data.get("runtime"))
    pending = {
        "memory": _memory_attention_count(
            memory_data,
            operator_data=operator_data,
            operator_runtime=operator_runtime,
        ),
        "approvals": _count_from(
            (action_data, ("approvals_count",)),
            (operator_data, ("action_approval_count",)),
            (operator_runtime, ("action_approval_count",)),
        ),
        "patch_proposals": _count_from(
            (action_data, ("patch_proposals_count",)),
            (operator_data, ("patch_proposal_count",)),
            (operator_runtime, ("patch_proposal_count",)),
        ),
        "audit_events": _count_from(
            (action_data, ("audit_events_count",)),
            (operator_data, ("action_audit_count",)),
            (operator_runtime, ("action_audit_count",)),
        ),
        "patch_apply_events": _count_from(
            (action_data, ("patch_apply_events_count",)),
            (operator_data, ("patch_apply_event_count",)),
            (operator_runtime, ("patch_apply_event_count",)),
        ),
        "patch_recovery_events": _count_from(
            (action_data, ("patch_recovery_events_count",)),
            (operator_data, ("patch_recovery_event_count",)),
            (operator_runtime, ("patch_recovery_event_count",)),
        ),
        "low_risk_action_proposals": _count_from(
            (
                action_data,
                (
                    "low_risk_proposals_count",
                    "low_risk_action_proposals_count",
                    "low_risk_action_proposal_count",
                ),
            ),
            (
                operator_data,
                ("low_risk_action_proposals_count", "low_risk_action_proposal_count"),
            ),
            (
                operator_runtime,
                ("low_risk_action_proposals", "low_risk_proposals_count"),
            ),
        ),
    }
    health_reason = _text(operator_data.get("health_reason"))
    if not health_reason and degraded_source_names:
        health_reason = "Bazı operator kaynakları okunamadı; güvenli kısmi özet gösteriliyor."

    project_purpose = _safe_project_text(active.get("purpose"), limit=PROJECT_TEXT_LIMIT)
    project_phase = _safe_project_text(active.get("current_phase"), limit=80)
    project_focus = _safe_project_text(active.get("current_focus"), limit=160)
    project_freshness = _project_freshness(active.get("freshness"))
    project_next_action = _safe_project_text(active.get("next_action"), limit=160)
    project_is_stale = bool(stale_sources)
    active_project_name = _text(active.get("name"), "Aktif proje")
    stale_focus = f"{active_project_name} projesinin durumunu güncelle ve bugünkü tek hamleyi doğrula."
    stale_risk = (
        f"{active_project_name} projesinin durumu {project_age_days} gündür güncellenmedi; "
        "kayıtlı faz mevcut durumu temsil etmeyebilir."
        if project_age_days is not None
        else f"{active_project_name} projesinin güncelliği doğrulanamadı."
    )
    stale_next_step = (
        f"{active_project_name} için mevcut faz, bugünkü odak ve tek sonraki hamle değişikliğini teklif et; "
        "onaylanana kadar eski kaydı güncel gerçek sayma."
    )
    stale_summary = (
        f"Aktif proje {active_project_name}. Kayıtlı proje durumu güncel değil; "
        "eski faz bilgisi yalnızca tarihsel kayıt olarak ele alınmalı."
    )

    return {
        "ok": not unhealthy_required_sources,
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
            "purpose": project_purpose,
            "current_phase": project_phase,
            "current_focus": project_focus,
            "project_freshness": project_freshness,
            "next_action": project_next_action,
            "today_focus": stale_focus
            if project_is_stale
            else project_focus
            or _first(focus_items, _text(active.get("summary"), project_data.get("project_summary"))),
            "top_risk": stale_risk if project_is_stale else _first(blockers, health_reason),
            "next_step": stale_next_step
            if project_is_stale
            else project_next_action
            or _first(
                sequence,
                _text(project_data.get("recommended_next_step"), operator_data.get("recommended_next_step")),
            ),
            "project_summary": stale_summary
            if project_is_stale
            else _text(project_data.get("project_summary"), active.get("summary")),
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
        "sources": sources,
        "freshness": {
            "generated_at": generated_at.isoformat().replace("+00:00", "Z"),
            "project_updated_at": project_updated_at,
            "project_age_days": project_age_days,
            "stale_sources": stale_sources,
            "degraded_sources": degraded_source_names,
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


def _project_freshness(value: Any) -> str:
    freshness = _text(value).lower()
    return freshness if freshness in {"fresh", "aging", "stale"} else "unknown"


def _safe_project_text(value: Any, *, limit: int) -> str:
    text = " ".join(_text(value).split())
    if not text:
        return ""
    if re.search(
        r"(?i)(authorization\s*:\s*bearer|api[_-]?key\s*[:=]|token\s*[:=]|password\s*[:=]|pass\s*[:=]|secret\s*[:=]|credential\s*[:=])",
        text,
    ):
        return "[sensitive-looking value detected]"
    text = re.sub(r"(?<![\w:/])(?:/|~/)[^\s]+", "[private_path]", text)
    text = re.sub(r"(?i)(?:\.env|\.ayex)(?:[/\\][^\s]*)?", "[private_data]", text)
    return text[:limit]


def _first(items: list[str], fallback: str = "") -> str:
    return items[0] if items else fallback


def _number(primary: Any, fallback: Any = 0) -> int:
    value = primary if primary is not None else fallback
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def _count_from(*sources: tuple[dict[str, Any], tuple[str, ...]]) -> int:
    for source, keys in sources:
        for key in keys:
            if key in source and source.get(key) is not None:
                return _number(source.get(key))
    return 0


def _memory_attention_count(
    memory_data: dict[str, Any],
    *,
    operator_data: dict[str, Any],
    operator_runtime: dict[str, Any],
) -> int:
    """Count every memory item that still needs an operator decision or apply step."""

    if "total_pending" in memory_data or "total_approved_pending_apply" in memory_data:
        return _number(memory_data.get("total_pending")) + _number(
            memory_data.get("total_approved_pending_apply")
        )
    return _count_from(
        (operator_data, ("memory_review_pending_count",)),
        (operator_runtime, ("memory_review_pending_count",)),
    )


def _source_truth_metadata(
    *,
    values: dict[str, Any],
    data: dict[str, dict[str, Any]],
    explicitly_degraded: set[str],
    project_is_stale: bool,
) -> list[dict[str, Any]]:
    sources: list[dict[str, Any]] = []
    for name in SOURCE_NAMES:
        value = values.get(name)
        payload = data.get(name, {})
        available = value is not None
        read_only = _source_read_only(name, payload, available=available)
        state = "fresh"

        if not available or _source_reports_unavailable(name, payload):
            available = False
            state = "unavailable"
        elif name in explicitly_degraded or payload.get("ok") is False or not read_only:
            state = "degraded"
        elif name == "projects" and project_is_stale:
            state = "stale"

        sources.append(
            {
                "name": name,
                "available": available,
                "read_only": read_only,
                "state": state,
                "observed_at": _source_observed_at(name, payload),
            }
        )
    return sources


def _source_read_only(name: str, payload: dict[str, Any], *, available: bool) -> bool:
    if not available:
        return True
    if "read_only" in payload:
        return bool(payload.get("read_only"))
    return name in SOURCE_NAMES


def _source_reports_unavailable(name: str, payload: dict[str, Any]) -> bool:
    if name != "performance":
        return False
    return _text(payload.get("status")) == "chat_metadata_unavailable"


def _source_observed_at(name: str, payload: dict[str, Any]) -> str:
    for key in ("observed_at", "generated_at", "updated_at"):
        if observed_at := _timestamp(payload.get(key)):
            return observed_at
    if name == "projects":
        return _timestamp(_mapping(payload.get("active_project")).get("updated_at"))
    if name == "performance":
        return _timestamp(payload.get("latest_response_at"))
    return ""


def _timestamp(value: Any) -> str:
    text = _text(value)
    if not text:
        return ""
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return ""
    return _as_utc(parsed).isoformat().replace("+00:00", "Z")


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _age_days(value: str, *, now: datetime) -> int | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return max(0, int((now - _as_utc(parsed)).total_seconds() // 86400))
