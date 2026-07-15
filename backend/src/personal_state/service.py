from __future__ import annotations

import re
from datetime import datetime
from typing import Any


PERSONAL_STATE_ITEM_TYPES = ("goal", "task", "routine")
PERSONAL_STATE_OPERATIONS = ("create", "update", "archive")
PERSONAL_STATE_PROPOSAL_STATUSES = ("pending_review", "applied", "rejected", "undone")
PERSONAL_STATE_TEXT_FIELDS = (
    "title",
    "status",
    "summary",
    "project_id",
    "goal_id",
    "horizon",
    "success_criteria",
    "due_at",
    "blocker",
    "cadence",
    "next_occurrence",
)
PERSONAL_STATE_INTEGER_FIELDS = ("priority", "completion_count")
PERSONAL_STATE_CHANGE_FIELDS = PERSONAL_STATE_TEXT_FIELDS + PERSONAL_STATE_INTEGER_FIELDS
PERSONAL_STATE_STRING_LIMITS = {
    "title": 240,
    "status": 40,
    "summary": 1000,
    "project_id": 160,
    "goal_id": 160,
    "horizon": 240,
    "success_criteria": 1000,
    "due_at": 80,
    "blocker": 500,
    "cadence": 240,
    "next_occurrence": 80,
}
PERSONAL_STATE_DEFAULT_STATUS = {
    "goal": "active",
    "task": "pending",
    "routine": "active",
}
PERSONAL_STATE_SENSITIVE_RE = re.compile(
    r"(?i)(authorization\s*:\s*bearer|api[_-]?key\s*[:=]|token\s*[:=]|"
    r"password\s*[:=]|secret\s*[:=]|credential\s*[:=]|"
    r"-----begin [a-z ]*private key-----)"
)
PERSONAL_STATE_ABSOLUTE_PATH_RE = re.compile(
    r"(?i)(?<!\w)(?:/Users/|/home/|/var/|/private/|/etc/|~/|[a-z]:[\\/])[^\s]+"
)
PERSONAL_STATE_PRIVATE_DATA_RE = re.compile(r"(?i)(?:\.env|\.ayex)(?:[/\\][^\s]*)?")
PERSONAL_STATE_STATUS_RE = re.compile(r"^[a-z][a-z0-9_-]{0,39}$")


class PersonalStateError(ValueError):
    def __init__(self, code: str):
        self.code = str(code or "personal_state_error")
        super().__init__(self.code)


def personal_state_has_sensitive_value(value: Any) -> bool:
    if isinstance(value, dict):
        return any(personal_state_has_sensitive_value(item) for item in value.values())
    if isinstance(value, (list, tuple, set)):
        return any(personal_state_has_sensitive_value(item) for item in value)
    text = str(value or "")
    return bool(
        PERSONAL_STATE_SENSITIVE_RE.search(text)
        or PERSONAL_STATE_ABSOLUTE_PATH_RE.search(text)
        or PERSONAL_STATE_PRIVATE_DATA_RE.search(text)
    )


def normalize_personal_state_proposal(
    *,
    item_type: object,
    operation: object,
    target_id: object = "",
    expected_version: object = None,
    changes: object = None,
    reason: object,
    source: object,
) -> dict[str, Any]:
    normalized_item_type = str(item_type or "").strip().lower()
    normalized_operation = str(operation or "").strip().lower()
    normalized_target = str(target_id or "").strip()
    normalized_source = str(source or "").strip().lower()
    normalized_reason = " ".join(str(reason or "").split())

    if normalized_item_type not in PERSONAL_STATE_ITEM_TYPES:
        raise PersonalStateError("personal_state_item_type_invalid")
    if normalized_operation not in PERSONAL_STATE_OPERATIONS:
        raise PersonalStateError("personal_state_operation_invalid")
    if normalized_source not in {"user", "chat"}:
        raise PersonalStateError("personal_state_source_invalid")
    if len(normalized_reason) < 3 or len(normalized_reason) > 500:
        raise PersonalStateError("personal_state_reason_invalid")
    if personal_state_has_sensitive_value(normalized_reason):
        raise PersonalStateError("personal_state_sensitive")

    if not isinstance(changes, dict):
        raise PersonalStateError("personal_state_changes_invalid")
    unknown_fields = set(changes) - set(PERSONAL_STATE_CHANGE_FIELDS)
    if unknown_fields:
        raise PersonalStateError("personal_state_changes_invalid")
    normalized_changes = _normalize_changes(changes)

    normalized_expected: int | None
    if expected_version is None or expected_version == "":
        normalized_expected = None
    else:
        if isinstance(expected_version, bool):
            raise PersonalStateError("personal_state_expected_version_invalid")
        try:
            normalized_expected = int(expected_version)
        except (TypeError, ValueError) as exc:
            raise PersonalStateError("personal_state_expected_version_invalid") from exc

    if normalized_operation == "create":
        if normalized_target or normalized_expected not in {None, 0}:
            raise PersonalStateError("personal_state_create_binding_invalid")
        if not str(normalized_changes.get("title") or ""):
            raise PersonalStateError("personal_state_title_required")
        normalized_expected = None
    else:
        if not normalized_target:
            raise PersonalStateError("personal_state_target_required")
        if normalized_expected is None or normalized_expected < 1:
            raise PersonalStateError("personal_state_expected_version_required")
        if normalized_operation == "update" and not normalized_changes:
            raise PersonalStateError("personal_state_changes_required")
        if normalized_operation == "archive" and normalized_changes:
            raise PersonalStateError("personal_state_archive_changes_forbidden")
    if normalized_operation != "archive" and normalized_changes.get("status") == "archived":
        raise PersonalStateError("personal_state_archive_operation_required")

    if personal_state_has_sensitive_value(normalized_changes):
        raise PersonalStateError("personal_state_sensitive")

    return {
        "item_type": normalized_item_type,
        "operation": normalized_operation,
        "target_id": normalized_target,
        "expected_version": normalized_expected,
        "changes": normalized_changes,
        "reason": normalized_reason,
        "source": normalized_source,
    }


def validate_personal_state_undo_reason(reason: object) -> str:
    normalized = " ".join(str(reason or "").split())
    if len(normalized) < 3 or len(normalized) > 500:
        raise PersonalStateError("personal_state_undo_reason_invalid")
    if personal_state_has_sensitive_value(normalized):
        raise PersonalStateError("personal_state_sensitive")
    return normalized


def safe_personal_state_text(value: object, *, limit: int) -> str:
    text = " ".join(str(value or "").split())
    if PERSONAL_STATE_SENSITIVE_RE.search(text):
        return "[sensitive-looking value detected]"
    text = PERSONAL_STATE_ABSOLUTE_PATH_RE.sub("[private_path]", text)
    text = PERSONAL_STATE_PRIVATE_DATA_RE.sub("[private_data]", text)
    return text[:limit]


def safe_personal_state_changes(value: object) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    safe: dict[str, Any] = {}
    for field in PERSONAL_STATE_CHANGE_FIELDS:
        if field not in value:
            continue
        if field in PERSONAL_STATE_INTEGER_FIELDS:
            raw = value[field]
            if isinstance(raw, bool):
                continue
            try:
                number = max(0, int(raw))
            except (TypeError, ValueError):
                continue
            safe[field] = min(5, number) if field == "priority" else min(1_000_000_000, number)
        else:
            safe[field] = safe_personal_state_text(
                value[field],
                limit=PERSONAL_STATE_STRING_LIMITS[field],
            )
    return safe


def _normalize_changes(changes: dict[str, Any]) -> dict[str, Any]:
    normalized: dict[str, Any] = {}
    for field, value in changes.items():
        if field in PERSONAL_STATE_INTEGER_FIELDS:
            if isinstance(value, bool):
                raise PersonalStateError("personal_state_changes_invalid")
            try:
                number = int(value)
            except (TypeError, ValueError) as exc:
                raise PersonalStateError("personal_state_changes_invalid") from exc
            if field == "priority" and not 1 <= number <= 5:
                raise PersonalStateError("personal_state_priority_invalid")
            if field == "completion_count" and not 0 <= number <= 1_000_000_000:
                raise PersonalStateError("personal_state_completion_count_invalid")
            normalized[field] = number
            continue

        text = " ".join(str(value or "").split())
        if len(text) > PERSONAL_STATE_STRING_LIMITS[field]:
            raise PersonalStateError("personal_state_changes_too_long")
        if field == "status" and text and not PERSONAL_STATE_STATUS_RE.fullmatch(text.lower()):
            raise PersonalStateError("personal_state_status_invalid")
        if field in {"title", "status"} and not text:
            raise PersonalStateError(
                "personal_state_title_required" if field == "title" else "personal_state_status_invalid"
            )
        if field == "status":
            text = text.lower()
        if field in {"due_at", "next_occurrence"} and text:
            try:
                datetime.fromisoformat(text.replace("Z", "+00:00"))
            except ValueError as exc:
                raise PersonalStateError("personal_state_datetime_invalid") from exc
        normalized[field] = text
    return normalized


class PersonalStateService:
    def __init__(self, state_store: Any):
        self.state_store = state_store

    def list_items(self, *, item_type: str = "", status: str = "", limit: int = 50) -> dict[str, Any]:
        return self.state_store.list_personal_state_items(
            item_type=item_type,
            status=status,
            limit=limit,
        )

    def get_item(self, item_id: str) -> dict[str, Any] | None:
        return self.state_store.get_personal_state_item(item_id)

    def daily_snapshot(self, *, limit: int = 100) -> dict[str, Any]:
        return self.state_store.personal_state_daily_snapshot(limit=limit)

    def create_proposal(self, payload: dict[str, Any]) -> dict[str, Any]:
        normalized = normalize_personal_state_proposal(**payload)
        return self.state_store.create_personal_state_proposal(**normalized)

    def list_proposals(self, *, status: str = "", limit: int = 50) -> list[dict[str, Any]]:
        return self.state_store.list_personal_state_proposals(status=status, limit=limit)

    def apply_proposal(self, proposal_id: str, *, expected_version: int, actor: str) -> dict[str, Any]:
        return self.state_store.apply_personal_state_proposal(
            proposal_id=proposal_id,
            expected_version=expected_version,
            actor=actor,
        )

    def reject_proposal(self, proposal_id: str, *, actor: str) -> dict[str, Any]:
        return self.state_store.reject_personal_state_proposal(proposal_id=proposal_id, actor=actor)

    def undo_proposal(
        self,
        proposal_id: str,
        *,
        expected_version: int,
        reason: str,
        actor: str,
    ) -> dict[str, Any]:
        return self.state_store.undo_personal_state_proposal(
            proposal_id=proposal_id,
            expected_version=expected_version,
            reason=reason,
            actor=actor,
        )


__all__ = [
    "PERSONAL_STATE_CHANGE_FIELDS",
    "PERSONAL_STATE_DEFAULT_STATUS",
    "PERSONAL_STATE_ITEM_TYPES",
    "PERSONAL_STATE_OPERATIONS",
    "PERSONAL_STATE_PROPOSAL_STATUSES",
    "PERSONAL_STATE_STRING_LIMITS",
    "PersonalStateError",
    "PersonalStateService",
    "normalize_personal_state_proposal",
    "personal_state_has_sensitive_value",
    "safe_personal_state_changes",
    "safe_personal_state_text",
    "validate_personal_state_undo_reason",
]
