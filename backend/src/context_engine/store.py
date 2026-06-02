from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from backend.src.context_engine.models import ContextBundle


class ContextStoreError(ValueError):
    pass


def empty_context_bundle() -> ContextBundle:
    return ContextBundle()


def load_context_bundle_from_dict(data: dict[str, Any]) -> ContextBundle:
    try:
        return ContextBundle.model_validate(data)
    except ValidationError as exc:
        raise ContextStoreError("context_bundle_schema_invalid") from exc


def load_context_bundle_from_json_path(path: str | Path, *, project_root: str | Path | None = None) -> ContextBundle:
    target = _resolve_load_path(path, project_root=project_root)
    try:
        raw = target.read_text(encoding="utf-8")
    except OSError as exc:
        raise ContextStoreError("context_bundle_read_failed") from exc
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ContextStoreError("context_bundle_json_malformed") from exc
    if not isinstance(data, dict):
        raise ContextStoreError("context_bundle_root_must_be_object")
    return load_context_bundle_from_dict(data)


def summarize_context_bundle(bundle: ContextBundle) -> dict[str, Any]:
    return {
        "identity_count": len(bundle.identity_items),
        "preference_count": len(bundle.preference_items),
        "behavioral_pattern_count": len(bundle.behavioral_patterns),
        "temporal_context_count": len(bundle.temporal_context),
        "has_session_context": bundle.session_context is not None,
        "project_count": len(bundle.projects),
        "workspace_count": len(bundle.workspaces),
        "identity_ids": [item.context_id for item in bundle.identity_items],
        "preference_ids": [item.context_id for item in bundle.preference_items],
        "behavioral_pattern_ids": [item.context_id for item in bundle.behavioral_patterns],
        "temporal_context_ids": [item.context_id for item in bundle.temporal_context],
        "session_id": bundle.session_context.session_id if bundle.session_context else "",
        "project_ids": [item.project_id for item in bundle.projects],
        "workspace_ids": [item.workspace_id for item in bundle.workspaces],
        "project_phases": [
            {
                "project_id": item.project_id,
                "current_phase": item.current_phase,
                "milestone_count": len(item.milestones),
                "open_loop_count": len(item.open_loops),
                "risk_count": len(item.risks),
                "decision_count": len(item.decisions),
            }
            for item in bundle.projects
        ],
        "workspace_access": [
            {
                "workspace_id": item.workspace_id,
                "project_id": item.project_id,
                "source_type": item.source_type.value,
                "access_mode": item.access_mode.value,
                "health": item.health.value,
            }
            for item in bundle.workspaces
        ],
    }


def _resolve_load_path(path: str | Path, *, project_root: str | Path | None) -> Path:
    raw = Path(path)
    if project_root is None:
        return raw
    root = Path(project_root).resolve()
    target = raw if raw.is_absolute() else root / raw
    resolved = target.resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise ContextStoreError("context_bundle_path_outside_project_root") from exc
    return resolved
