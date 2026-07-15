from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Any


SNAPSHOT_VERSION = "v0.5"
PROJECT_STALE_AFTER_DAYS = 30
PROJECT_TEXT_LIMIT = 240
SOURCE_NAMES = ("operator", "today", "projects", "personal", "memory", "actions", "performance")
REQUIRED_SOURCE_NAMES = frozenset({"operator", "today", "projects", "memory", "actions"})


def build_system_snapshot(
    *,
    operator: Any = None,
    today: Any = None,
    projects: Any = None,
    personal: Any = None,
    pinned_focus: Any = None,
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
    personal_data = _mapping(personal)
    pinned_focus_data = _mapping(pinned_focus)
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
        "personal": personal,
        "memory": memory,
        "actions": actions,
        "performance": performance,
    }
    source_data = {
        "operator": operator_data,
        "today": today_data,
        "projects": project_data,
        "personal": personal_data,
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
    blockers = _text_list(today_data.get("blockers"))
    sequence = _text_list(today_data.get("recommended_sequence"))

    operator_runtime = _mapping(operator_data.get("runtime"))
    personal_counts = _mapping(personal_data.get("counts"))
    pending = {
        "due_tasks": _personal_due_count(
            personal_counts,
            personal_data=personal_data,
            item_type="task",
            now=generated_at,
        ),
        "due_routines": _personal_due_count(
            personal_counts,
            personal_data=personal_data,
            item_type="routine",
            now=generated_at,
        ),
        "personal_proposals": _personal_proposal_count(personal_data),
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
    daily_focus = _select_daily_focus(
        pinned_focus=pinned_focus_data,
        personal=personal_data,
        active_project=active,
        memory=memory_data,
        actions=action_data,
        operator=operator_data,
        now=generated_at,
        project_is_stale=project_is_stale,
        stale_focus=stale_focus,
        stale_next_step=stale_next_step,
    )
    personal_next_step = _personal_next_step(
        personal=personal_data,
        daily_focus=daily_focus,
        active_project=active,
        now=generated_at,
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
            "source": daily_focus["source"],
            "why_it_matters": daily_focus["why_it_matters"],
            "personal_item_id": daily_focus["personal_item_id"],
            "personal_item_type": daily_focus["personal_item_type"],
            "personal_next_step": personal_next_step,
            "active_project_id": _text(active.get("id")),
            "active_project_name": _text(active.get("name")),
            "project_status": _text(active.get("status"), "unknown"),
            "purpose": project_purpose,
            "current_phase": project_phase,
            "current_focus": project_focus,
            "project_freshness": project_freshness,
            "next_action": project_next_action,
            "today_focus": daily_focus["focus"],
            "top_risk": stale_risk if project_is_stale else _first(blockers, health_reason),
            "next_step": daily_focus["next_step"]
            or (
                stale_next_step
                if project_is_stale
                else project_next_action
                or _first(
                    sequence,
                    _text(project_data.get("recommended_next_step"), operator_data.get("recommended_next_step")),
                )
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


def _select_daily_focus(
    *,
    pinned_focus: dict[str, Any],
    personal: dict[str, Any],
    active_project: dict[str, Any],
    memory: dict[str, Any],
    actions: dict[str, Any],
    operator: dict[str, Any],
    now: datetime,
    project_is_stale: bool,
    stale_focus: str,
    stale_next_step: str,
) -> dict[str, Any]:
    pinned_text = _safe_project_text(pinned_focus.get("focus"), limit=240)
    if pinned_text:
        item_type = _personal_item_type(pinned_focus.get("personal_item_type"))
        item_id = _safe_project_text(pinned_focus.get("personal_item_id"), limit=160) if item_type else ""
        return _daily_focus_result(
            source="user_pinned",
            focus=pinned_text,
            why_it_matters=_safe_project_text(pinned_focus.get("why_it_matters"), limit=500)
            or "Kullanıcı bugünün odağını açıkça sabitledi.",
            personal_item_id=item_id,
            personal_item_type=item_type,
            next_step=pinned_text,
        )

    items = _personal_items(personal)
    critical_tasks = [
        item
        for item in items
        if item.get("item_type") == "task"
        and _is_active_personal_item(item)
        and _number(item.get("priority"), 3) <= 2
        and (_is_overdue(item.get("due_at"), now=now) or _is_blocked_task(item))
    ]
    if critical_tasks:
        task = sorted(critical_tasks, key=lambda item: _personal_item_sort_key(item, now=now))[0]
        blocked = _is_blocked_task(task)
        overdue = _is_overdue(task.get("due_at"), now=now)
        reason = (
            "Kritik görev gecikmiş ve engellenmiş durumda."
            if blocked and overdue
            else "Kritik görev engellenmiş durumda."
            if blocked
            else "Kritik görevin son tarihi geçti."
        )
        return _focus_from_personal_item(task, source="critical_task", why_it_matters=reason)

    goal_task = _active_goal_task(items, now=now)
    if goal_task:
        task, goal = goal_task
        goal_title = _safe_project_text(goal.get("title"), limit=160)
        return _focus_from_personal_item(
            task,
            source="goal_task",
            why_it_matters=(
                f"Bu görev aktif {goal_title} hedefine bağlı sıradaki kişisel adımdır."
                if goal_title
                else "Bu görev aktif hedefe bağlı sıradaki kişisel adımdır."
            ),
        )

    active_project_id = _text(active_project.get("id"))
    project_task = _active_project_task(items, project_id=active_project_id, now=now)
    if project_task:
        return _focus_from_personal_item(
            project_task,
            source="project_task",
            why_it_matters="Bu görev aktif projenin sıradaki kişisel aksiyonudur.",
        )

    if active_project and project_is_stale:
        return _daily_focus_result(
            source="project_next_action",
            focus=stale_focus,
            why_it_matters="Aktif proje kaydı güncel değil; eski proje durumu bugünün gerçeği sayılmamalı.",
            next_step=stale_next_step,
        )

    project_next_action = _safe_project_text(active_project.get("next_action"), limit=160)
    if active_project and project_next_action:
        project_name = _safe_project_text(active_project.get("name"), limit=80)
        return _daily_focus_result(
            source="project_next_action",
            focus=project_next_action,
            why_it_matters=(
                f"Bu adım aktif {project_name} projesinin kayıtlı sıradaki aksiyonudur."
                if project_name
                else "Bu adım aktif projenin kayıtlı sıradaki aksiyonudur."
            ),
            next_step=project_next_action,
        )

    memory_pending = _memory_attention_count(memory, operator_data=operator, operator_runtime=_mapping(operator.get("runtime")))
    if memory_pending:
        focus = "Bekleyen hafıza kayıtlarını incele."
        return _daily_focus_result(
            source="memory_review",
            focus=focus,
            why_it_matters="Kalıcı hafıza adayları açık kullanıcı kararı olmadan gerçek kabul edilmemeli.",
            next_step=focus,
        )

    action_pending = _action_attention_count(actions, operator=operator)
    if action_pending:
        focus = "Bekleyen aksiyon ve onay kayıtlarını incele."
        return _daily_focus_result(
            source="action_review",
            focus=focus,
            why_it_matters="Bekleyen aksiyonlar çalıştırılmadan önce niyet, risk ve etki alanı doğrulanmalı.",
            next_step=focus,
        )

    release_blocker = _repo_release_blocker(operator)
    if release_blocker:
        focus = "Yayın engeli olan depo durumunu gider."
        return _daily_focus_result(
            source="repo_release_blocker",
            focus=focus,
            why_it_matters=release_blocker,
            next_step=focus,
        )

    return _daily_focus_result(source="none")


def _daily_focus_result(
    *,
    source: str,
    focus: str = "",
    why_it_matters: str = "",
    personal_item_id: str = "",
    personal_item_type: str | None = None,
    next_step: str = "",
) -> dict[str, Any]:
    return {
        "source": source,
        "focus": _safe_project_text(focus, limit=240),
        "why_it_matters": _safe_project_text(why_it_matters, limit=500),
        "personal_item_id": _safe_project_text(personal_item_id, limit=160),
        "personal_item_type": personal_item_type,
        "next_step": _safe_project_text(next_step, limit=240),
    }


def _focus_from_personal_item(
    item: dict[str, Any],
    *,
    source: str,
    why_it_matters: str,
) -> dict[str, Any]:
    title = _safe_project_text(item.get("title"), limit=240)
    return _daily_focus_result(
        source=source,
        focus=title,
        why_it_matters=why_it_matters,
        personal_item_id=_text(item.get("id")),
        personal_item_type=_personal_item_type(item.get("item_type")),
        next_step=title,
    )


def _personal_next_step(
    *,
    personal: dict[str, Any],
    daily_focus: dict[str, Any],
    active_project: dict[str, Any],
    now: datetime,
) -> str:
    if daily_focus.get("personal_item_id"):
        return _text(daily_focus.get("focus"))

    items = _personal_items(personal)
    due_tasks = [
        item
        for item in items
        if item.get("item_type") == "task"
        and _is_active_personal_item(item)
        and _is_overdue(item.get("due_at"), now=now)
    ]
    if due_tasks:
        return _safe_project_text(
            sorted(due_tasks, key=lambda item: _personal_item_sort_key(item, now=now))[0].get("title"),
            limit=240,
        )

    due_routines = [
        item
        for item in items
        if item.get("item_type") == "routine"
        and _is_active_personal_item(item)
        and _is_overdue(item.get("next_occurrence"), now=now)
    ]
    if due_routines:
        return _safe_project_text(
            sorted(due_routines, key=lambda item: _personal_item_sort_key(item, now=now))[0].get("title"),
            limit=240,
        )

    pending_proposals = _personal_proposal_count(personal)
    if pending_proposals:
        return f"{pending_proposals} bekleyen kişisel durum teklifini incele."

    goal_task = _active_goal_task(items, now=now)
    if goal_task:
        return _safe_project_text(goal_task[0].get("title"), limit=240)

    project_task = _active_project_task(items, project_id=_text(active_project.get("id")), now=now)
    if project_task:
        return _safe_project_text(project_task.get("title"), limit=240)
    return _safe_project_text(active_project.get("next_action"), limit=240)


def _personal_items(personal: dict[str, Any]) -> list[dict[str, Any]]:
    value = personal.get("items")
    if not isinstance(value, (list, tuple)):
        return []
    return [dict(item) for item in value if isinstance(item, dict)]


def _personal_item_type(value: object) -> str | None:
    item_type = _text(value).lower()
    return item_type if item_type in {"goal", "task", "routine"} else None


def _is_active_personal_item(item: dict[str, Any]) -> bool:
    return _text(item.get("status")).lower() not in {
        "archived",
        "cancelled",
        "completed",
        "done",
        "paused",
    }


def _is_blocked_task(item: dict[str, Any]) -> bool:
    return _text(item.get("status")).lower() == "blocked" or bool(_text(item.get("blocker")))


def _is_overdue(value: object, *, now: datetime) -> bool:
    parsed = _parse_datetime(value)
    return parsed is not None and parsed <= _as_utc(now)


def _parse_datetime(value: object) -> datetime | None:
    raw = _text(value)
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    return _as_utc(parsed)


def _personal_item_sort_key(item: dict[str, Any], *, now: datetime) -> tuple[Any, ...]:
    due_value = item.get("due_at") or item.get("next_occurrence")
    due = _parse_datetime(due_value)
    return (
        _number(item.get("priority"), 3),
        0 if _is_blocked_task(item) else 1,
        due.timestamp() if due else float("inf"),
        _text(item.get("updated_at")),
        _text(item.get("id")),
    )


def _active_goal_task(
    items: list[dict[str, Any]],
    *,
    now: datetime,
) -> tuple[dict[str, Any], dict[str, Any]] | None:
    goals = [
        item
        for item in items
        if item.get("item_type") == "goal" and _text(item.get("status")).lower() in {"active", "in_progress", "open"}
    ]
    for goal in sorted(goals, key=lambda item: _personal_item_sort_key(item, now=now)):
        tasks = [
            item
            for item in items
            if item.get("item_type") == "task"
            and _is_active_personal_item(item)
            and _text(item.get("goal_id")) == _text(goal.get("id"))
        ]
        if tasks:
            return sorted(tasks, key=lambda item: _personal_item_sort_key(item, now=now))[0], goal
    return None


def _active_project_task(
    items: list[dict[str, Any]],
    *,
    project_id: str,
    now: datetime,
) -> dict[str, Any] | None:
    if not project_id:
        return None
    tasks = [
        item
        for item in items
        if item.get("item_type") == "task"
        and _is_active_personal_item(item)
        and _text(item.get("project_id")) == project_id
    ]
    return sorted(tasks, key=lambda item: _personal_item_sort_key(item, now=now))[0] if tasks else None


def _personal_due_count(
    counts: dict[str, Any],
    *,
    personal_data: dict[str, Any],
    item_type: str,
    now: datetime,
) -> int:
    key = "due_tasks" if item_type == "task" else "due_routines"
    if key in counts:
        return _number(counts.get(key))
    timestamp_key = "due_at" if item_type == "task" else "next_occurrence"
    return sum(
        1
        for item in _personal_items(personal_data)
        if item.get("item_type") == item_type
        and _is_active_personal_item(item)
        and _is_overdue(item.get(timestamp_key), now=now)
    )


def _personal_proposal_count(personal: dict[str, Any]) -> int:
    for key in ("pending_proposals", "pending_proposals_count", "personal_proposals"):
        value = personal.get(key)
        if isinstance(value, (list, tuple)):
            return len(value)
        if value is not None:
            return _number(value)
    return 0


def _action_attention_count(actions: dict[str, Any], *, operator: dict[str, Any]) -> int:
    runtime = _mapping(operator.get("runtime"))
    return sum(
        (
            _count_from(
                (actions, ("approvals_count",)),
                (operator, ("action_approval_count",)),
                (runtime, ("action_approval_count",)),
            ),
            _count_from(
                (actions, ("patch_proposals_count",)),
                (operator, ("patch_proposal_count",)),
                (runtime, ("patch_proposal_count",)),
            ),
            _count_from(
                (actions, ("low_risk_proposals_count", "low_risk_action_proposals_count")),
                (operator, ("low_risk_action_proposals_count",)),
                (runtime, ("low_risk_action_proposals",)),
            ),
        )
    )


def _repo_release_blocker(operator: dict[str, Any]) -> str:
    git = _mapping(operator.get("git"))
    for source in (operator, git):
        explicit = source.get("release_blocker")
        if explicit is True or _text(explicit).lower() in {"true", "yes", "blocked", "critical"}:
            return _safe_project_text(
                source.get("release_blocker_reason"),
                limit=500,
            ) or "Depo durumu yayın akışını açıkça engelliyor."
        if _number(source.get("merge_conflicts")) > 0:
            return "Çözülmemiş birleştirme çakışmaları yayın akışını engelliyor."
    if _text(git.get("working_tree_state")).lower() == "conflicted":
        return "Çalışma ağacındaki çakışmalar yayın akışını engelliyor."
    return ""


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
