from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from backend.src.memory.sqlite_state import SQLiteStateStore
from backend.src.services.chat_store import ChatSession, ChatStore


class SessionRepository:
    """Canonical SQLite session facade with read-only legacy compatibility."""

    def __init__(
        self,
        state_store: SQLiteStateStore,
        compatibility_source: ChatStore | Any | None = None,
    ):
        self.state = state_store
        self.compatibility_source = compatibility_source

    def create_session(
        self,
        title: str | None = None,
        *,
        session_id: str | None = None,
        created_at: str | None = None,
        updated_at: str | None = None,
        last_preview: str = "",
        turn_count: int = 0,
    ) -> ChatSession:
        clean_title = str(title or "Yeni Sohbet").strip()[:56] or "Yeni Sohbet"
        requested_id = str(session_id or "").strip()
        if requested_id:
            row = self.state.create_chat_session(
                session_id=requested_id,
                title=clean_title,
                created_at=created_at,
                updated_at=updated_at,
                last_preview=last_preview,
                turn_count=turn_count,
            )
            return self._as_session(row)

        for _ in range(5):
            generated_id = uuid4().hex[:12]
            if self.state.get_chat_session(generated_id, include_deleted=True):
                continue
            row = self.state.create_chat_session(
                session_id=generated_id,
                title=clean_title,
                created_at=created_at,
                updated_at=updated_at,
                last_preview=last_preview,
                turn_count=turn_count,
            )
            return self._as_session(row)
        raise RuntimeError("session_id_generation_failed")

    def ensure_session(self, session_id: str | None = None, title_hint: str | None = None) -> ChatSession:
        requested_id = str(session_id or "").strip()
        if requested_id:
            canonical = self.state.get_chat_session(requested_id, include_deleted=True)
            if canonical and not str(canonical.get("deleted_at") or ""):
                return self._as_session(canonical)
            if not canonical:
                compatibility = self._compatibility_session(requested_id)
                state_memory = self.state.get_session_memory_summary(session_id=requested_id)
                if compatibility or state_memory:
                    source = compatibility or self._state_session_info(state_memory)
                    return self.create_session(
                        title=str(source.get("title") or "Kurtarılmış oturum"),
                        session_id=requested_id,
                        created_at=str(source.get("created_at") or "") or None,
                        updated_at=str(source.get("updated_at") or "") or None,
                        last_preview=str(source.get("last_preview") or ""),
                        turn_count=int(source.get("turn_count") or 0),
                    )
        title = self._session_title_from_text(title_hint or "") if title_hint else "Yeni Sohbet"
        return self.create_session(title=title)

    def list_sessions(self, limit: int = 30) -> list[dict[str, Any]]:
        safe_limit = max(1, min(200, int(limit or 30)))
        canonical = self.state.list_chat_sessions(limit=safe_limit)
        tombstones = self.state.list_chat_session_tombstone_ids()
        by_id = {str(row["id"]): self._public_session(row) for row in canonical}

        source = self.compatibility_source
        if source and hasattr(source, "list_sessions"):
            try:
                for row in source.list_sessions(limit=safe_limit):
                    normalized = self._normalize_compatibility_session(row)
                    session_id = str(normalized.get("id") or "")
                    if session_id and session_id not in tombstones and session_id not in by_id:
                        by_id[session_id] = normalized
            except (OSError, TypeError, ValueError):
                pass

        try:
            state_rows = self.state.list_session_memory_summaries(limit=safe_limit)
        except (OSError, TypeError, ValueError):
            state_rows = []
        for row in state_rows:
            session_id = str(row.get("session_id") or "").strip()
            if session_id and session_id not in tombstones and session_id not in by_id:
                by_id[session_id] = self._state_session_info(row)

        rows = sorted(by_id.values(), key=lambda row: str(row.get("updated_at") or ""), reverse=True)
        return rows[:safe_limit]

    def get_session(self, session_id: str) -> dict[str, Any] | None:
        canonical = self.state.get_chat_session(session_id, include_deleted=True)
        if canonical:
            if str(canonical.get("deleted_at") or ""):
                return None
            return self._public_session(canonical)
        compatibility = self._compatibility_session(session_id)
        if compatibility:
            return compatibility
        state_memory = self.state.get_session_memory_summary(session_id=session_id)
        return self._state_session_info(state_memory) if state_memory else None

    def append_message(
        self,
        session_id: str,
        role: str,
        text: str,
        source: str = "model_direct",
        latency_ms: int | None = None,
        metrics: dict[str, Any] | None = None,
        *,
        message_id: str | None = None,
        ts: str | None = None,
        turn_id: str = "",
        turn_status: str = "completed",
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        return self.state.append_chat_message(
            session_id=session_id,
            role=role,
            text=text,
            source=source,
            latency_ms=latency_ms,
            metrics=metrics,
            message_id=message_id,
            ts=ts,
            turn_id=turn_id,
            turn_status=turn_status,
            idempotency_key=idempotency_key,
            title_if_default=self._session_title_from_text(text),
        )

    def messages(self, session_id: str, limit: int = 200) -> list[dict[str, Any]]:
        session = self.state.get_chat_session(session_id, include_deleted=True)
        if session and str(session.get("deleted_at") or ""):
            return []

        safe_limit = max(1, min(500, int(limit or 200)))
        legacy_messages = self._compatibility_messages(session_id, limit=safe_limit)
        if not legacy_messages:
            legacy_messages = self._state_memory_messages(session_id, limit=safe_limit)
        canonical_messages = self.state.list_chat_messages(session_id=session_id, limit=safe_limit)
        legacy_messages = self._without_canonical_mirrors(legacy_messages, canonical_messages)

        merged: dict[str, tuple[int, dict[str, Any]]] = {}
        for order, message in enumerate([*legacy_messages, *canonical_messages]):
            key = str(message.get("id") or "").strip()
            if not key:
                key = "|".join(
                    (
                        str(message.get("role") or ""),
                        str(message.get("ts") or ""),
                        str(message.get("text") or ""),
                    )
                )
            merged[key] = (order, message)
        rows = sorted(
            merged.values(),
            key=lambda item: (str(item[1].get("ts") or ""), item[0]),
        )
        return [row for _, row in rows[-safe_limit:]]

    @classmethod
    def _without_canonical_mirrors(
        cls,
        legacy_messages: list[dict[str, Any]],
        canonical_messages: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        available = list(canonical_messages)
        kept: list[dict[str, Any]] = []
        for legacy in legacy_messages:
            legacy_message_id = str(dict(legacy.get("metrics") or {}).get("message_id") or "").strip()
            match_index = next(
                (
                    index
                    for index, canonical in enumerate(available)
                    if legacy_message_id
                    and legacy_message_id == str(canonical.get("id") or "").strip()
                ),
                None,
            )
            if match_index is None:
                match_index = next(
                    (
                        index
                        for index, canonical in enumerate(available)
                        if cls._messages_are_near_mirrors(legacy, canonical)
                    ),
                    None,
                )
            if match_index is None:
                kept.append(legacy)
                continue
            available.pop(match_index)
        return kept

    @classmethod
    def _messages_are_near_mirrors(cls, left: dict[str, Any], right: dict[str, Any]) -> bool:
        if str(left.get("role") or "").strip().lower() != str(right.get("role") or "").strip().lower():
            return False
        if str(left.get("text") or "").strip() != str(right.get("text") or "").strip():
            return False
        left_ts = cls._message_timestamp(left.get("ts"))
        right_ts = cls._message_timestamp(right.get("ts"))
        return left_ts is not None and right_ts is not None and abs((left_ts - right_ts).total_seconds()) <= 5.0

    @staticmethod
    def _message_timestamp(value: Any) -> datetime | None:
        raw = str(value or "").strip()
        if not raw:
            return None
        try:
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            return None
        return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)

    def model_context(self, session_id: str, turns: int = 6) -> list[dict[str, str]]:
        safe_turns = max(1, min(12, int(turns or 6)))
        context: list[dict[str, str]] = []
        for message in self.messages(session_id, limit=safe_turns * 2):
            role = str(message.get("role") or "").strip().lower()
            text = str(message.get("text") or "").strip()
            if role in {"user", "assistant"} and text:
                context.append({"role": role, "content": text})
        return context[-(safe_turns * 2) :]

    def delete_session(self, session_id: str) -> bool:
        canonical = self.state.get_chat_session(session_id, include_deleted=True)
        if canonical:
            if str(canonical.get("deleted_at") or ""):
                return False
            return self.state.soft_delete_chat_session(session_id)
        if self._compatibility_session(session_id) or self.state.get_session_memory_summary(session_id=session_id):
            return self.state.soft_delete_chat_session(session_id)
        return False

    def summary(
        self,
        session_id: str,
        summary_text: str | None = None,
        *,
        through_message_id: str = "",
        message_count: int = 0,
        summary_version: int = 1,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        if summary_text is None:
            return self.state.get_session_summary(session_id)
        return self.state.upsert_session_summary(
            session_id=session_id,
            summary_text=summary_text,
            through_message_id=through_message_id,
            message_count=message_count,
            summary_version=summary_version,
            metadata=metadata,
        )

    def get_summary(self, session_id: str) -> dict[str, Any] | None:
        return self.summary(session_id)

    def upsert_summary(self, session_id: str, summary_text: str, **kwargs: Any) -> dict[str, Any]:
        summary = self.summary(session_id, summary_text, **kwargs)
        if summary is None:
            raise RuntimeError("summary_write_failed")
        return summary

    def update_message_metrics(
        self,
        session_id: str,
        message_id: str,
        metrics_patch: dict[str, Any],
    ) -> dict[str, Any] | None:
        return self.state.update_chat_message_metrics(
            session_id=session_id,
            message_id=message_id,
            metrics_patch=metrics_patch,
        )

    def recent_assistant_for_duplicate(
        self,
        session_id: str,
        user_text: str,
        max_age_sec: int = 45,
    ) -> dict[str, Any] | None:
        recent = self.messages(session_id, limit=4)
        if len(recent) < 2:
            return None
        previous_user, previous_assistant = recent[-2:]
        if previous_user.get("role") != "user" or previous_assistant.get("role") != "assistant":
            return None
        if str(previous_user.get("text") or "").strip().lower() != user_text.strip().lower():
            return None
        try:
            timestamp = datetime.fromisoformat(str(previous_assistant.get("ts") or ""))
            now = datetime.now(UTC) if timestamp.tzinfo else datetime.now(UTC).replace(tzinfo=None)
            age = (now - timestamp).total_seconds()
        except ValueError:
            return None
        return previous_assistant if age <= max(0, max_age_sec) else None

    def cross_session_recall(
        self,
        query: str,
        exclude_session_id: str | None = None,
        limit: int = 4,
        sessions_window: int = 20,
    ) -> list[dict[str, Any]]:
        query_tokens = self._tokenize(query)
        if not query_tokens:
            return []
        candidates: list[dict[str, Any]] = []
        for session in self.list_sessions(limit=max(1, min(60, sessions_window))):
            session_id = str(session.get("id") or "")
            if not session_id or session_id == exclude_session_id:
                continue
            for message in self.messages(session_id, limit=60):
                role = str(message.get("role") or "").strip().lower()
                text = str(message.get("text") or "").strip()
                if role not in {"user", "assistant"} or not text:
                    continue
                score = self._memory_score(query_tokens, text)
                if score <= 0 or ("proje" in query_tokens and "proje" not in text.lower()):
                    continue
                candidates.append(
                    {
                        "score": score + (0.6 if role == "user" else 0.0),
                        "session_id": session_id,
                        "title": str(session.get("title") or "Sohbet"),
                        "role": role,
                        "text": text[:300],
                        "ts": str(message.get("ts") or ""),
                    }
                )
        candidates.sort(key=lambda item: (item["score"], item["ts"]), reverse=True)
        picked: list[dict[str, Any]] = []
        seen: set[str] = set()
        for item in candidates:
            key = f"{item['session_id']}|{item['text'][:80]}"
            if key in seen:
                continue
            seen.add(key)
            picked.append(item)
            if len(picked) >= max(1, min(12, limit)):
                break
        return picked

    def recall_context_text(self, query: str, exclude_session_id: str | None = None, limit: int = 4) -> str:
        recalls = self.cross_session_recall(
            query=query,
            exclude_session_id=exclude_session_id,
            limit=limit,
        )
        if not recalls:
            return ""
        lines = [
            f"[{index}] {item['title']} ({item['role']}): {item['text']}"
            for index, item in enumerate(recalls, start=1)
        ]
        return "Gecmis sohbetlerden ilgili notlar:\n" + "\n".join(lines)

    def _compatibility_session(self, session_id: str) -> dict[str, Any] | None:
        source = self.compatibility_source
        if not source or not hasattr(source, "get_session"):
            return None
        try:
            row = source.get_session(session_id)
        except (OSError, TypeError, ValueError):
            return None
        return self._normalize_compatibility_session(row) if row else None

    def _compatibility_messages(self, session_id: str, *, limit: int) -> list[dict[str, Any]]:
        source = self.compatibility_source
        if not source or not hasattr(source, "messages"):
            return []
        try:
            rows = source.messages(session_id, limit=limit)
        except (OSError, TypeError, ValueError):
            return []
        return [self._normalize_compatibility_message(row, session_id=session_id) for row in rows]

    def _state_memory_messages(self, session_id: str, *, limit: int) -> list[dict[str, Any]]:
        try:
            rows = reversed(self.state.list_session_memory(session_id=session_id, limit=limit))
        except (OSError, TypeError, ValueError):
            return []
        messages: list[dict[str, Any]] = []
        for row in rows:
            role = str(row.get("role") or "").strip().lower()
            text = str(row.get("content") or "").strip()
            if role not in {"user", "assistant"} or not text:
                continue
            metrics = dict(row.get("metadata") or {})
            response_mode = str(row.get("response_mode") or "").strip()
            if response_mode and "response_mode" not in metrics:
                metrics["response_mode"] = response_mode
            metrics["state_fallback"] = True
            messages.append(
                {
                    "id": str(row.get("id") or ""),
                    "session_id": session_id,
                    "ts": str(row.get("created_at") or ""),
                    "role": role,
                    "text": text,
                    "source": str(metrics.get("source") or "state_memory"),
                    "latency_ms": None,
                    "metrics": metrics,
                }
            )
        return messages

    @staticmethod
    def _normalize_compatibility_session(row: Any) -> dict[str, Any]:
        value = dict(row or {})
        return {
            "id": str(value.get("id") or ""),
            "title": str(value.get("title") or "Yeni Sohbet"),
            "created_at": str(value.get("created_at") or ""),
            "updated_at": str(value.get("updated_at") or value.get("created_at") or ""),
            "last_preview": str(value.get("last_preview") or ""),
            "turn_count": max(0, int(value.get("turn_count") or 0)),
        }

    @staticmethod
    def _normalize_compatibility_message(row: Any, *, session_id: str) -> dict[str, Any]:
        value = dict(row or {})
        return {
            "id": str(value.get("id") or ""),
            "session_id": session_id,
            "ts": str(value.get("ts") or value.get("created_at") or ""),
            "role": str(value.get("role") or ""),
            "text": str(value.get("text") or value.get("content") or ""),
            "source": str(value.get("source") or "legacy_chat_store"),
            "latency_ms": value.get("latency_ms"),
            "metrics": dict(value.get("metrics") or value.get("metadata") or {}),
        }

    @staticmethod
    def _state_session_info(row: dict[str, Any]) -> dict[str, Any]:
        count = max(0, int(row.get("message_count") or 0))
        return {
            "id": str(row.get("session_id") or ""),
            "title": "Kurtarılmış oturum",
            "created_at": str(row.get("created_at") or ""),
            "updated_at": str(row.get("updated_at") or ""),
            "last_preview": "State hafızasından güvenli şekilde yüklendi.",
            "turn_count": count // 2,
        }

    @staticmethod
    def _public_session(row: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": str(row.get("id") or ""),
            "title": str(row.get("title") or "Yeni Sohbet"),
            "created_at": str(row.get("created_at") or ""),
            "updated_at": str(row.get("updated_at") or ""),
            "last_preview": str(row.get("last_preview") or ""),
            "turn_count": max(0, int(row.get("turn_count") or 0)),
        }

    @classmethod
    def _as_session(cls, row: dict[str, Any]) -> ChatSession:
        return ChatSession(**cls._public_session(row))

    @staticmethod
    def _session_title_from_text(text: str) -> str:
        words = [word for word in text.strip().split() if word]
        return (" ".join(words[:6])[:56] if words else "Yeni Sohbet") or "Yeni Sohbet"

    @staticmethod
    def _tokenize(text: str) -> set[str]:
        return {word for word in re.findall(r"[a-zA-Z0-9_]+", text.lower()) if len(word) >= 3}

    @classmethod
    def _memory_score(cls, query_tokens: set[str], text: str) -> float:
        text_tokens = cls._tokenize(text)
        overlap = len(query_tokens & text_tokens)
        if overlap == 0:
            return 0.0
        bonus = 1.2 if any(
            keyword in text.lower()
            for keyword in ("proje", "plan", "hedef", "mvp", "roadmap", "yol haritasi", "todo")
        ) else 0.0
        return float(overlap) + bonus + (0.2 if len(text) >= 80 else 0.0)
