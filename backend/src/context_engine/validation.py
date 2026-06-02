from __future__ import annotations

from pathlib import PurePosixPath


def validate_confidence_range(value: float) -> float:
    try:
        numeric = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("confidence_must_be_numeric") from exc
    if numeric < 0.0 or numeric > 1.0:
        raise ValueError("confidence_out_of_range")
    return numeric


def validate_workspace_reference_safety(value: str) -> str:
    raw = str(value or "").strip()
    if not raw:
        raise ValueError("workspace_reference_required")
    normalized = raw.replace("\\", "/")
    if normalized.startswith("/") or normalized.startswith("~/"):
        raise ValueError("workspace_reference_must_not_be_absolute")
    path = PurePosixPath(normalized)
    if any(part == ".." for part in path.parts):
        raise ValueError("workspace_reference_must_not_traverse")
    return normalized


def ensure_no_absolute_public_path(value: str) -> str:
    raw = str(value or "")
    if raw.startswith("/") or raw.startswith("~/"):
        raise ValueError("absolute_path_not_allowed")
    return raw
