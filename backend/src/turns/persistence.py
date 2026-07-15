from __future__ import annotations

from typing import Any

from backend.src.services.container import BackendServices
from backend.src.services.session_repository import SessionRepository


def append_state_message(
    services: BackendServices,
    *,
    session_id: str,
    role: str,
    content: str,
    response_mode: str = "",
    metadata: dict[str, Any] | None = None,
) -> None:
    if isinstance(getattr(services, "chat_store", None), SessionRepository):
        return
    state = getattr(services, "state", None)
    if not state:
        return
    try:
        state.append_session_memory(
            session_id=session_id,
            role=role,
            content=content,
            response_mode=response_mode,
            metadata=metadata or {},
        )
    except Exception:
        return


def record_state_decision(
    services: BackendServices,
    *,
    session_id: str,
    session_title: str,
    message_id: str,
    decision: dict[str, Any],
    source: str,
) -> None:
    state = getattr(services, "state", None)
    if not state or not message_id or not decision.get("active"):
        return
    try:
        state.record_decision(
            session_id=session_id,
            message_id=message_id,
            decision_type=str(decision.get("decision_type") or "general"),
            verdict=str(decision.get("verdict") or decision.get("summary") or "").strip(),
            why=str(decision.get("why") or "").strip(),
            risks=list(decision.get("risks") or []),
            next_step=str(decision.get("next_step") or "").strip(),
            confidence=float(decision.get("confidence") or decision.get("score") or 0.0),
            project_id=str(decision.get("metadata", {}).get("project_id") or ""),
            metadata={**dict(decision.get("metadata") or {}), "session_title": session_title, "source": source},
        )
    except Exception:
        return
