from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query

from backend.src.routes.deps import get_services
from backend.src.schemas import DecisionFeedbackRequest, MessageInfo, SessionCreateRequest, SessionInfo, SessionListResponse, SessionMessagesResponse
from backend.src.services.container import BackendServices

router = APIRouter()
_ALLOWED_DECISION_OUTCOMES = {"dogru", "yanlis", "beklemede", "gecersiz"}


@router.get("/sessions", response_model=SessionListResponse)
def list_sessions(
    limit: int = Query(default=30, ge=1, le=200),
    services: BackendServices = Depends(get_services),
) -> SessionListResponse:
    safe_limit = _safe_limit(limit, default=30, maximum=200)
    sessions = [SessionInfo(**row) for row in services.sessions.list_sessions(limit=safe_limit)]
    return SessionListResponse(sessions=sessions)


@router.post("/sessions", response_model=SessionInfo)
def create_session(
    payload: SessionCreateRequest,
    services: BackendServices = Depends(get_services),
) -> SessionInfo:
    session = services.sessions.create_session(title=payload.title)
    return SessionInfo(
        id=session.id,
        title=session.title,
        created_at=session.created_at,
        updated_at=session.updated_at,
        last_preview=session.last_preview,
        turn_count=session.turn_count,
    )


@router.get("/sessions/{session_id}/messages", response_model=SessionMessagesResponse)
def session_messages(
    session_id: str,
    limit: int = Query(default=200, ge=1, le=500),
    services: BackendServices = Depends(get_services),
) -> SessionMessagesResponse:
    safe_limit = _safe_limit(limit, default=200, maximum=500)
    session = services.sessions.get_session(session_id)
    if not session:
        return SessionMessagesResponse(session=None, messages=[])
    messages = [MessageInfo(**row) for row in services.sessions.messages(session_id, limit=safe_limit)]
    return SessionMessagesResponse(session=SessionInfo(**session), messages=messages)


def _safe_limit(value: Any, *, default: int, maximum: int) -> int:
    try:
        return max(1, min(maximum, int(value)))
    except (TypeError, ValueError):
        return default


@router.delete("/sessions/{session_id}")
def delete_session(session_id: str, services: BackendServices = Depends(get_services)) -> dict:
    deleted = services.sessions.delete_session(session_id)
    return {"status": "ok", "deleted": deleted}


@router.post("/sessions/{session_id}/messages/{message_id}/decision-feedback")
def decision_feedback(
    session_id: str,
    message_id: str,
    payload: DecisionFeedbackRequest,
    services: BackendServices = Depends(get_services),
) -> dict:
    outcome = str(payload.outcome_status or "").strip().lower()
    if outcome not in _ALLOWED_DECISION_OUTCOMES:
        return {"status": "invalid", "updated": False}
    patch = {
        "decision_feedback": {
            "outcome_status": outcome,
            "note": str(payload.note or "").strip(),
        }
    }
    updated = services.sessions.update_message_metrics(session_id, message_id, patch)
    if updated:
        try:
            services.state.update_decision_feedback(
                message_id=message_id,
                outcome_status=outcome,
                note=str(payload.note or "").strip(),
            )
        except Exception:
            pass
    return {"status": "ok", "updated": bool(updated), "message_id": message_id, "outcome_status": outcome}
