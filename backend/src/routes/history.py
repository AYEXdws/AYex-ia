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
    sessions = _merge_chat_and_state_sessions(services, limit=limit)
    return SessionListResponse(sessions=sessions)


@router.post("/sessions", response_model=SessionInfo)
def create_session(
    payload: SessionCreateRequest,
    services: BackendServices = Depends(get_services),
) -> SessionInfo:
    session = services.chat_store.create_session(title=payload.title)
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
    session = services.chat_store.get_session(session_id)
    messages = [MessageInfo(**m) for m in services.chat_store.messages(session_id, limit=limit)] if session else []
    if session and messages:
        return SessionMessagesResponse(session=SessionInfo(**session), messages=messages)

    state_messages = _state_session_messages(services, session_id=session_id, limit=limit)
    if state_messages:
        session_info = SessionInfo(**session) if session else _state_session_info(
            services,
            session_id=session_id,
            messages=state_messages,
        )
        return SessionMessagesResponse(session=session_info, messages=state_messages)

    if not session:
        return SessionMessagesResponse(session=None, messages=[])
    return SessionMessagesResponse(session=SessionInfo(**session), messages=messages)


def _merge_chat_and_state_sessions(services: BackendServices, *, limit: int) -> list[SessionInfo]:
    safe_limit = _safe_limit(limit, default=30, maximum=200)
    chat_sessions = [dict(item) for item in services.chat_store.list_sessions(limit=safe_limit)]
    by_id = {str(item.get("id") or ""): item for item in chat_sessions if str(item.get("id") or "").strip()}
    state = getattr(services, "state", None)
    if state and hasattr(state, "list_session_memory_summaries"):
        try:
            for row in state.list_session_memory_summaries(limit=safe_limit):
                session_id = str(row.get("session_id") or "").strip()
                if not session_id or session_id in by_id:
                    continue
                count = int(row.get("message_count") or 0)
                by_id[session_id] = {
                    "id": session_id,
                    "title": "Kurtarılmış oturum",
                    "created_at": str(row.get("created_at") or ""),
                    "updated_at": str(row.get("updated_at") or ""),
                    "last_preview": "State hafızasından güvenli şekilde yüklendi.",
                    "turn_count": max(0, count // 2),
                }
        except Exception:
            pass
    items = sorted(by_id.values(), key=lambda item: str(item.get("updated_at") or ""), reverse=True)
    return [SessionInfo(**item) for item in items[:safe_limit]]


def _safe_limit(value: Any, *, default: int, maximum: int) -> int:
    try:
        return max(1, min(maximum, int(value)))
    except (TypeError, ValueError):
        return default


def _state_session_info(services: BackendServices, *, session_id: str, messages: list[MessageInfo]) -> SessionInfo:
    summary = _state_session_summary(services, session_id=session_id)
    first = messages[0].ts if messages else ""
    last = messages[-1].ts if messages else first
    return SessionInfo(
        id=session_id,
        title="Kurtarılmış oturum",
        created_at=str(summary.get("created_at") or first),
        updated_at=str(summary.get("updated_at") or last),
        last_preview="State hafızasından güvenli şekilde yüklendi.",
        turn_count=max(0, int(summary.get("message_count") or len(messages)) // 2),
    )


def _state_session_summary(services: BackendServices, *, session_id: str) -> dict[str, Any]:
    state = getattr(services, "state", None)
    if not state or not hasattr(state, "list_session_memory_summaries"):
        return {}
    try:
        for row in state.list_session_memory_summaries(limit=200):
            if str(row.get("session_id") or "").strip() == session_id:
                return dict(row)
    except Exception:
        return {}
    return {}


def _state_session_messages(services: BackendServices, *, session_id: str, limit: int) -> list[MessageInfo]:
    state = getattr(services, "state", None)
    if not state or not hasattr(state, "list_session_memory"):
        return []
    try:
        rows = list(state.list_session_memory(session_id=session_id, limit=limit) or [])
    except Exception:
        return []
    rows = list(reversed(rows))
    messages: list[MessageInfo] = []
    for row in rows:
        role = str(row.get("role") or "").strip().lower()
        if role not in {"user", "assistant"}:
            continue
        text = str(row.get("content") or "").strip()
        if not text:
            continue
        metadata = dict(row.get("metadata") or {})
        metrics = metadata if isinstance(metadata, dict) else {}
        response_mode = str(row.get("response_mode") or "").strip()
        if response_mode and "response_mode" not in metrics:
            metrics = {**metrics, "response_mode": response_mode}
        messages.append(
            MessageInfo(
                id=str(row.get("id") or ""),
                session_id=session_id,
                ts=str(row.get("created_at") or ""),
                role=role,
                text=text,
                source=str(metrics.get("source") or "state_memory"),
                latency_ms=None,
                metrics={**metrics, "source": str(metrics.get("source") or "state_memory"), "state_fallback": True},
            )
        )
    return messages


@router.delete("/sessions/{session_id}")
def delete_session(session_id: str, services: BackendServices = Depends(get_services)) -> dict:
    deleted = services.chat_store.delete_session(session_id)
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
    updated = services.chat_store.update_message_metrics(session_id, message_id, patch)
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
