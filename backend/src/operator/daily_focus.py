from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo


ISTANBUL_TIMEZONE = "Europe/Istanbul"
ISTANBUL_ZONE = ZoneInfo(ISTANBUL_TIMEZONE)
OPERATOR_FOCUS_LIMIT = 240
OPERATOR_FOCUS_WHY_LIMIT = 500
OPERATOR_FOCUS_ITEM_ID_LIMIT = 160
OPERATOR_FOCUS_ITEM_TYPES = ("goal", "task", "routine")
OPERATOR_FOCUS_SENSITIVE_RE = re.compile(
    r"(?i)(authorization\s*:\s*bearer|bearer\s+[a-z0-9._-]+|"
    r"api[_-]?key\s*[:=]|token\s*[:=]|password\s*[:=]|pass\s*[:=]|"
    r"secret\s*[:=]|credential\s*[:=]|-----begin [a-z ]*private key-----)"
)
OPERATOR_FOCUS_PRIVATE_PATH_RE = re.compile(
    r"(?i)(?<![\w:/])(?:/|~/)[^\s]+|(?<!\w)[a-z]:[\\/][^\s]+"
)
OPERATOR_FOCUS_PRIVATE_DATA_RE = re.compile(r"(?i)(?:\.env|\.ayex)(?:[/\\][^\s]*)?")
OPERATOR_FOCUS_ACTOR_RE = re.compile(r"^[a-z][a-z0-9_-]{0,39}$")


class OperatorFocusError(ValueError):
    def __init__(self, code: str):
        self.code = str(code or "operator_focus_error")
        super().__init__(self.code)


def istanbul_local_date(now: datetime | None = None) -> str:
    current = now or datetime.now(tz=ISTANBUL_ZONE)
    if current.tzinfo is None:
        current = current.replace(tzinfo=ISTANBUL_ZONE)
    return current.astimezone(ISTANBUL_ZONE).date().isoformat()


def normalize_operator_focus_date(value: object) -> str:
    normalized = str(value or "").strip()
    try:
        parsed = date.fromisoformat(normalized)
    except ValueError as exc:
        raise OperatorFocusError("operator_focus_date_invalid") from exc
    if parsed.isoformat() != normalized:
        raise OperatorFocusError("operator_focus_date_invalid")
    return normalized


def operator_focus_has_sensitive_value(value: Any) -> bool:
    if isinstance(value, dict):
        return any(operator_focus_has_sensitive_value(item) for item in value.values())
    if isinstance(value, (list, tuple, set)):
        return any(operator_focus_has_sensitive_value(item) for item in value)
    text = str(value or "")
    return bool(
        OPERATOR_FOCUS_SENSITIVE_RE.search(text)
        or OPERATOR_FOCUS_PRIVATE_PATH_RE.search(text)
        or OPERATOR_FOCUS_PRIVATE_DATA_RE.search(text)
    )


def normalize_operator_focus_pin(
    *,
    focus: object,
    why_it_matters: object,
    personal_item_id: object = "",
    personal_item_type: object = "",
    actor: object = "user",
) -> dict[str, str]:
    normalized = {
        "focus": " ".join(str(focus or "").split()),
        "why_it_matters": " ".join(str(why_it_matters or "").split()),
        "personal_item_id": str(personal_item_id or "").strip(),
        "personal_item_type": str(personal_item_type or "").strip().lower(),
        "actor": str(actor or "").strip().lower(),
    }
    if not normalized["focus"] or len(normalized["focus"]) > OPERATOR_FOCUS_LIMIT:
        raise OperatorFocusError("operator_focus_text_invalid")
    if not normalized["why_it_matters"] or len(normalized["why_it_matters"]) > OPERATOR_FOCUS_WHY_LIMIT:
        raise OperatorFocusError("operator_focus_why_invalid")
    if len(normalized["personal_item_id"]) > OPERATOR_FOCUS_ITEM_ID_LIMIT:
        raise OperatorFocusError("operator_focus_item_invalid")
    if bool(normalized["personal_item_id"]) != bool(normalized["personal_item_type"]):
        raise OperatorFocusError("operator_focus_item_binding_invalid")
    if normalized["personal_item_type"] and normalized["personal_item_type"] not in OPERATOR_FOCUS_ITEM_TYPES:
        raise OperatorFocusError("operator_focus_item_type_invalid")
    if not OPERATOR_FOCUS_ACTOR_RE.fullmatch(normalized["actor"]):
        raise OperatorFocusError("operator_focus_actor_invalid")
    if operator_focus_has_sensitive_value(normalized):
        raise OperatorFocusError("operator_focus_sensitive")
    return normalized


def safe_operator_focus_text(value: object, *, limit: int) -> str:
    text = " ".join(str(value or "").split())
    if OPERATOR_FOCUS_SENSITIVE_RE.search(text):
        return "[sensitive-looking value detected]"
    text = OPERATOR_FOCUS_PRIVATE_PATH_RE.sub("[private_path]", text)
    text = OPERATOR_FOCUS_PRIVATE_DATA_RE.sub("[private_data]", text)
    return text[: max(0, int(limit))]


__all__ = [
    "ISTANBUL_TIMEZONE",
    "OPERATOR_FOCUS_ITEM_TYPES",
    "OPERATOR_FOCUS_LIMIT",
    "OPERATOR_FOCUS_WHY_LIMIT",
    "OperatorFocusError",
    "istanbul_local_date",
    "normalize_operator_focus_date",
    "normalize_operator_focus_pin",
    "operator_focus_has_sensitive_value",
    "safe_operator_focus_text",
]
