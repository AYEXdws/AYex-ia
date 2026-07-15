from __future__ import annotations

from collections.abc import Callable
import re
from typing import Any

from fastapi import APIRouter, Depends

from backend.src.operator.chat_telemetry import build_chat_performance_summary
from backend.src.operator.daily_focus import istanbul_local_date
from backend.src.operator.snapshot import build_system_snapshot
from backend.src.routes.actions_review import review_actions
from backend.src.routes.deps import get_services
from backend.src.routes.memory_review import memory_review
from backend.src.routes.operator import operator_status
from backend.src.routes.operator_today import operator_today
from backend.src.routes.projects_cockpit import projects_cockpit
from backend.src.schemas import SystemSnapshotResponse
from backend.src.services.container import BackendServices

router = APIRouter()
_SENSITIVE_VALUE_RE = re.compile(
    r"(?i)(authorization\s*:\s*bearer|bearer\s+[a-z0-9._-]+|"
    r"api[_-]?key\s*[:=]|token\s*[:=]|password\s*[:=]|pass\s*[:=]|"
    r"secret\s*[:=]|credential\s*[:=]|-----begin [a-z ]*private key-----)"
)
_PRIVATE_PATH_RE = re.compile(r"(?<!\w)(?:/Users/|/home/|/var/|/private/|~/)[^\s]+")
_PRIVATE_DATA_RE = re.compile(r"(?i)(?:\.env|\.ayex)(?:[/\\][^\s]*)?")


@router.get("/operator/snapshot", response_model=SystemSnapshotResponse)
def operator_snapshot(
    services: BackendServices | None = Depends(get_services),
) -> SystemSnapshotResponse:
    runtime_services = services if getattr(services, "settings", None) is not None else None
    sources = {
        "operator": _safe_call(operator_status),
        "today": _safe_call(operator_today),
        "projects": _safe_call(projects_cockpit),
        "personal": _safe_call(lambda: _personal_snapshot(runtime_services))
        if runtime_services is not None
        else {"items": [], "counts": {}, "pending_proposals": 0},
        "memory": _safe_call(lambda: memory_review(runtime_services)),
        "actions": _safe_call(review_actions),
        "performance": _safe_call(build_chat_performance_summary),
    }
    degraded = [name for name, value in sources.items() if value is None]
    pinned_focus = None
    if runtime_services is not None and getattr(runtime_services, "state", None) is not None:
        try:
            pinned_focus = runtime_services.state.get_operator_daily_focus(
                local_date=istanbul_local_date()
            )
        except Exception:
            degraded.append("daily_focus")
    payload = build_system_snapshot(
        **sources,
        pinned_focus=pinned_focus,
        degraded_sources=degraded,
    )
    return SystemSnapshotResponse(**_safe_snapshot_payload(payload))


def _safe_call(fn: Callable[[], Any]) -> Any:
    try:
        return fn()
    except Exception:
        return None


def _personal_snapshot(services: BackendServices | None) -> dict[str, Any]:
    if services is None or getattr(services, "personal_state", None) is None:
        raise RuntimeError("personal_state_unavailable")
    value = services.personal_state.daily_snapshot(limit=100)
    return dict(value) if isinstance(value, dict) else {}


def _safe_snapshot_payload(value: Any) -> Any:
    """Enforce the public metadata boundary after combining trusted providers."""

    if isinstance(value, dict):
        return {str(key): _safe_snapshot_payload(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_safe_snapshot_payload(item) for item in value]
    if not isinstance(value, str):
        return value
    text = " ".join(value.split())
    if _SENSITIVE_VALUE_RE.search(text):
        return "[sensitive-looking value detected]"
    text = _PRIVATE_PATH_RE.sub("[private_path]", text)
    return _PRIVATE_DATA_RE.sub("[private_data]", text)
