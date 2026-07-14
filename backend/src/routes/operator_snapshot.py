from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastapi import APIRouter

from backend.src.operator.chat_telemetry import build_chat_performance_summary
from backend.src.operator.snapshot import build_system_snapshot
from backend.src.routes.actions_review import review_actions
from backend.src.routes.memory_review import memory_review
from backend.src.routes.operator import operator_status
from backend.src.routes.operator_today import operator_today
from backend.src.routes.projects_cockpit import projects_cockpit
from backend.src.schemas import SystemSnapshotResponse

router = APIRouter()


@router.get("/operator/snapshot", response_model=SystemSnapshotResponse)
def operator_snapshot() -> SystemSnapshotResponse:
    sources = {
        "operator": _safe_call(operator_status),
        "today": _safe_call(operator_today),
        "projects": _safe_call(projects_cockpit),
        "memory": _safe_call(memory_review),
        "actions": _safe_call(review_actions),
        "performance": _safe_call(build_chat_performance_summary),
    }
    degraded = [name for name, value in sources.items() if value is None]
    return SystemSnapshotResponse(**build_system_snapshot(**sources, degraded_sources=degraded))


def _safe_call(fn: Callable[[], Any]) -> Any:
    try:
        return fn()
    except Exception:
        return None
