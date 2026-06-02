"""Compatibility wrapper.

Legacy imports (`ayex_api.server:app`) still work. The canonical application
entrypoint is `backend.src.index:app`; this module only re-exports existing
runtime objects for compatibility.
"""

from backend.src.index import app
from backend.src.schemas import (
    ActionRequest,
    ActionResponse,
    ChatRequest,
    ChatResponse,
    EventRequest,
    EventResponse,
    MessageInfo,
    ProfileResponse,
    ProfileUpdateRequest,
    SessionCreateRequest,
    SessionInfo,
    SessionListResponse,
    SessionMessagesResponse,
    TTSRequest,
)

__all__ = [
    "app",
    "ChatRequest",
    "ChatResponse",
    "ActionRequest",
    "ActionResponse",
    "TTSRequest",
    "EventRequest",
    "EventResponse",
    "SessionCreateRequest",
    "SessionInfo",
    "SessionListResponse",
    "MessageInfo",
    "SessionMessagesResponse",
    "ProfileResponse",
    "ProfileUpdateRequest",
]
