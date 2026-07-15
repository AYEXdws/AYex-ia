from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Literal

from backend.src.services.intent_router import ChatMode


ContextSource = Literal[
    "current_message",
    "recent_session",
    "active_project",
    "approved_memory",
    "profile",
    "repo_intel",
]

CONTEXT_PRECEDENCE: tuple[ContextSource, ...] = (
    "current_message",
    "recent_session",
    "active_project",
    "approved_memory",
    "profile",
    "repo_intel",
)
CONTEXT_PRECEDENCE_POLICY = (
    "Final prompt context order: current_message -> recent_session -> active_project -> "
    "approved_memory -> profile -> repo_intel. Use recent_session to interpret the current request, "
    "but use canonical active_project for project facts. Approved memory and supporting recall must never "
    "overwrite conflicting canonical Project State."
)

_SENSITIVE_ASSIGNMENT_RE = re.compile(
    r"(?i)\b(api[_-]?key|token|password|secret|credential|authorization)\b\s*[:=]\s*\S+"
)
_PRIVATE_PATH_RE = re.compile(r"(?<!\w)(?:/Users/|/home/|/private/|/var/|~/)[^\s]+")
_SOURCE_TRUST_POLICY = (
    "Kaynak güveni: Kullanıcının niyetini mevcut mesaj ve yakın oturumdan anla. "
    "Proje gerçeklerinde canonical Project State authoritative kaynaktır. "
    "Supporting recalled context onunla çelişirse canonical state'i kullan; eski bilgiyi birleştirme "
    "veya güncelmiş gibi sunma."
)
_PROJECT_CONTEXT_MODES: frozenset[ChatMode] = frozenset(
    {"project_work", "operator_status", "action_request"}
)


@dataclass(frozen=True)
class ContextMessage:
    role: Literal["user", "assistant"]
    content: str


@dataclass(frozen=True)
class CanonicalProjectContext:
    project_id: str
    name: str
    status: str
    purpose: str
    current_phase: str
    current_focus: str
    open_loops: tuple[str, ...]
    decisions: tuple[str, ...]
    risks: tuple[str, ...]
    next_actions: tuple[str, ...]
    version: int
    updated_at: str

    def as_text(self) -> str:
        rows = [
            f"Project: {self.name or self.project_id}",
            f"Status: {self.status or 'unknown'}",
        ]
        for label, value in (
            ("Purpose", self.purpose),
            ("Current phase", self.current_phase),
            ("Current focus", self.current_focus),
        ):
            if value:
                rows.append(f"{label}: {value}")
        for label, values in (
            ("Open loops", self.open_loops),
            ("Decisions", self.decisions),
            ("Risks", self.risks),
            ("Next actions", self.next_actions),
        ):
            if values:
                rows.append(f"{label}: " + " | ".join(values[:6]))
        rows.append(f"Canonical state version: {self.version}")
        if self.updated_at:
            rows.append(f"Updated at: {self.updated_at}")
        return "\n".join(rows)


@dataclass(frozen=True)
class ApprovedMemoryItem:
    memory_id: str
    category: str
    summary: str
    project_id: str = ""

    def as_text(self) -> str:
        prefix = self.category or "memory"
        if self.project_id:
            prefix += f" project={self.project_id}"
        return f"- {prefix}: {self.summary}"


@dataclass(frozen=True)
class ChatContextSection:
    source: ContextSource
    rank: int
    text: str
    item_count: int


@dataclass(frozen=True)
class ChatContextPacket:
    mode: ChatMode
    current_message: str
    recent_session: tuple[ContextMessage, ...]
    active_project: CanonicalProjectContext | None
    approved_memory: tuple[ApprovedMemoryItem, ...]
    profile_context: str
    repo_intel_context: str
    degraded_sources: tuple[ContextSource, ...] = ()
    version: str = "v0.5"

    @property
    def precedence(self) -> tuple[ContextSource, ...]:
        return CONTEXT_PRECEDENCE

    @property
    def source_trust_policy(self) -> str:
        return _SOURCE_TRUST_POLICY if self.active_project else ""

    @property
    def precedence_policy(self) -> str:
        return CONTEXT_PRECEDENCE_POLICY

    def ordered_sections(self) -> tuple[ChatContextSection, ...]:
        recent_text = "\n".join(f"{item.role}: {item.content}" for item in self.recent_session)
        project_text = self.active_project.as_text() if self.active_project else ""
        memory_text = "\n".join(item.as_text() for item in self.approved_memory)
        values: dict[ContextSource, tuple[str, int]] = {
            "current_message": (self.current_message, 1 if self.current_message else 0),
            "recent_session": (recent_text, len(self.recent_session)),
            "active_project": (project_text, 1 if self.active_project else 0),
            "approved_memory": (memory_text, len(self.approved_memory)),
            "profile": (self.profile_context, 1 if self.profile_context else 0),
            "repo_intel": (self.repo_intel_context, 1 if self.repo_intel_context else 0),
        }
        return tuple(
            ChatContextSection(source=source, rank=rank, text=values[source][0], item_count=values[source][1])
            for rank, source in enumerate(CONTEXT_PRECEDENCE, start=1)
        )

    def render(self, *, include_empty: bool = False) -> str:
        blocks: list[str] = [f"[CONTEXT_PRECEDENCE]\n{self.precedence_policy}"]
        if self.source_trust_policy:
            blocks.append(f"[SOURCE_TRUST]\n{self.source_trust_policy}")
        for section in self.ordered_sections():
            if not section.text and not include_empty:
                continue
            blocks.append(f"[{section.rank} {section.source.upper()}]\n{section.text or '[unavailable]'}")
        return "\n\n".join(blocks)

    def render_provider_prompt(
        self,
        *,
        turn_guidance: str = "",
        supporting_context: str = "",
        decision_context: str = "",
        tool_evidence: str = "",
    ) -> str:
        """Render one self-contained provider prompt with the current message exactly once."""

        blocks = [self.render()]
        for label, value, limit in (
            ("TURN_GUIDANCE", turn_guidance, 5200),
            ("SUPPORTING_CONTEXT", supporting_context, 5200),
            ("DECISION_CONTEXT", decision_context, 2400),
            ("TOOL_EVIDENCE", tool_evidence, 3200),
        ):
            clean = _clean_block(value, limit=limit)
            if clean:
                blocks.append(f"[{label}]\n{clean}")
        return "\n\n".join(blocks)

    def canonical_memory_text(self) -> str:
        blocks: list[str] = []
        if self.active_project:
            blocks.append("Authoritative canonical Project State:\n" + self.active_project.as_text())
        if self.approved_memory:
            blocks.append("Approved memory:\n" + "\n".join(item.as_text() for item in self.approved_memory))
        return "\n\n".join(blocks)


def build_chat_context_packet(
    services: Any,
    *,
    current_message: str,
    session_id: str,
    user_id: str,
    mode: ChatMode,
    profile_context: str = "",
    active_project_id: str = "",
    repo_intel_context: str = "",
    recent_turns: int = 6,
    memory_limit: int = 4,
) -> ChatContextPacket:
    """Build local context in a fixed precedence order and fail soft per source."""
    degraded: list[ContextSource] = []
    project_context_requested = mode in _PROJECT_CONTEXT_MODES
    recent_session = _load_recent_session(
        services,
        session_id=session_id,
        current_message=current_message,
        turns=recent_turns,
        degraded=degraded,
    )
    active_project = (
        _load_active_project(
            services,
            active_project_id=active_project_id,
            degraded=degraded,
        )
        if project_context_requested
        else None
    )
    approved_memory = _load_approved_memory(
        services,
        query=current_message,
        project_id=(
            active_project.project_id
            if active_project
            else (active_project_id if project_context_requested else "")
        ),
        limit=memory_limit,
        allow_project_scoped=project_context_requested,
        degraded=degraded,
    )
    return ChatContextPacket(
        mode=mode,
        current_message=_clean_text(current_message, limit=4000),
        recent_session=recent_session,
        active_project=active_project,
        approved_memory=approved_memory,
        profile_context=_clean_text(profile_context, limit=1800),
        repo_intel_context=(
            _clean_text(repo_intel_context, limit=2200)
            if project_context_requested or mode == "live_data"
            else ""
        ),
        degraded_sources=tuple(_dedupe_sources(degraded)),
    )


def _load_recent_session(
    services: Any,
    *,
    session_id: str,
    current_message: str,
    turns: int,
    degraded: list[ContextSource],
) -> tuple[ContextMessage, ...]:
    try:
        rows = list(getattr(services.chat_store, "model_context")(session_id, turns=max(1, min(12, turns))) or [])
    except Exception:
        degraded.append("recent_session")
        return ()
    out: list[ContextMessage] = []
    for row in rows[-24:]:
        role = str(row.get("role") or "").strip().lower()
        if role not in {"user", "assistant"}:
            continue
        content = _clean_text(row.get("content") or row.get("text"), limit=1400)
        if content:
            out.append(ContextMessage(role=role, content=content))
    if out and out[-1].role == "user" and _comparable(out[-1].content) == _comparable(current_message):
        out.pop()
    return tuple(out[-max(2, min(24, turns * 2)) :])


def _load_active_project(
    services: Any,
    *,
    active_project_id: str,
    degraded: list[ContextSource],
) -> CanonicalProjectContext | None:
    try:
        projects = getattr(services, "projects")
        project_id = str(active_project_id or "").strip()
        if not project_id:
            rows = list(getattr(projects, "list")(limit=10, include_archived=False) or [])
            active = next((row for row in rows if str(row.get("status") or "").lower() == "active"), None)
            selected = active or (rows[0] if rows else None)
            project_id = str((selected or {}).get("id") or "").strip()
        if not project_id:
            return None
        row = getattr(projects, "get_state")(project_id)
    except Exception:
        degraded.append("active_project")
        return None
    if not row:
        return None
    return CanonicalProjectContext(
        project_id=_clean_text(row.get("project_id") or project_id, limit=120),
        name=_clean_text(row.get("project_name") or row.get("name"), limit=160),
        status=_clean_text(row.get("status"), limit=40),
        purpose=_clean_text(row.get("purpose"), limit=1000),
        current_phase=_clean_text(row.get("current_phase"), limit=240),
        current_focus=_clean_text(row.get("current_focus"), limit=600),
        open_loops=_clean_list(row.get("open_loops"), limit=500),
        decisions=_clean_list(row.get("decisions"), limit=500),
        risks=_clean_list(row.get("risks"), limit=500),
        next_actions=_clean_list(row.get("next_actions"), limit=500),
        version=max(1, int(row.get("version") or 1)),
        updated_at=_clean_text(row.get("updated_at"), limit=80),
    )


def _load_approved_memory(
    services: Any,
    *,
    query: str,
    project_id: str,
    limit: int,
    allow_project_scoped: bool,
    degraded: list[ContextSource],
) -> tuple[ApprovedMemoryItem, ...]:
    try:
        state = getattr(services, "state")
        rows = list(
            getattr(state, "search_canonical_memory_records")(
                query=query,
                project_id=project_id,
                limit=max(1, min(10, limit)),
            )
            or []
        )
    except Exception:
        degraded.append("approved_memory")
        return ()
    out: list[ApprovedMemoryItem] = []
    seen_memory_ids: set[str] = set()
    seen_summaries: set[str] = set()
    for row in rows[: max(1, min(10, limit))]:
        summary = _clean_text(row.get("content"), limit=700)
        if not summary:
            continue
        row_project_id = _clean_text(row.get("project_id"), limit=120)
        if row_project_id and not allow_project_scoped:
            continue
        memory_id = _clean_text(row.get("id"), limit=120)
        summary_key = _comparable(summary)
        if (memory_id and memory_id in seen_memory_ids) or summary_key in seen_summaries:
            continue
        if memory_id:
            seen_memory_ids.add(memory_id)
        seen_summaries.add(summary_key)
        out.append(
            ApprovedMemoryItem(
                memory_id=memory_id,
                category=_clean_text(row.get("category"), limit=80),
                summary=summary,
                project_id=row_project_id,
            )
        )
    return tuple(out)


def _clean_list(values: Any, *, limit: int) -> tuple[str, ...]:
    if not isinstance(values, (list, tuple)):
        return ()
    return tuple(text for item in values[:12] if (text := _clean_text(item, limit=limit)))


def _clean_text(value: Any, *, limit: int) -> str:
    text = " ".join(str(value or "").split())
    text = _SENSITIVE_ASSIGNMENT_RE.sub("[sensitive-looking value detected]", text)
    text = _PRIVATE_PATH_RE.sub("[private_path]", text)
    return text[: max(1, limit)]


def _clean_block(value: Any, *, limit: int) -> str:
    lines = [_clean_text(line, limit=limit) for line in str(value or "").splitlines()]
    text = "\n".join(line for line in lines if line).strip()
    return text[: max(1, limit)]


def sanitize_context_text(value: Any, *, limit: int) -> str:
    """Bound and redact context text before it can enter a model prompt."""
    return _clean_text(value, limit=limit)


def _comparable(value: Any) -> str:
    return " ".join(str(value or "").strip().lower().split())


def _dedupe_sources(values: list[ContextSource]) -> list[ContextSource]:
    out: list[ContextSource] = []
    for value in values:
        if value not in out:
            out.append(value)
    return out
