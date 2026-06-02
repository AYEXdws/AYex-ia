from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal


TurnMode = Literal["chat", "action"]


@dataclass(frozen=True)
class TurnInput:
    mode: TurnMode
    text: str
    session_id: str = ""
    user_id: str = "default"
    request_id: str = ""
    workspace: str | None = None
    model: str | None = None
    use_profile: bool = True


@dataclass(frozen=True)
class TurnResult:
    reply: str
    session_id: str = ""
    status: str = "ok"
    source: str = ""
    metrics: dict[str, Any] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)
