from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping
from typing import Any


ModelCallable = Callable[[str], str | Mapping[str, Any]]

_MAX_PROMPT_CHARS = 6_000
_MAX_MODEL_RESPONSE_CHARS = 12_000
_MAX_TEXT_CHARS = 320
_MAX_LIST_ITEMS = 8

_SENSITIVITY_LEVELS = {"low", "medium", "high", "unknown"}
_CONFIDENCE_LEVELS = {"low", "medium", "high", "unknown"}
_RISK_LEVELS = {"low", "medium", "warning", "high", "critical", "unknown"}

_SENSITIVE_RE = re.compile(
    r"(?i)(api[_-]?key|secret|password|passwd|access[_-]?token|refresh[_-]?token|"
    r"authorization|bearer\s+|private[_-]?key|-----begin [^-]+ private key-----|"
    r"\bsk-[a-z0-9_-]{8,}|\bgh[pousr]_[a-z0-9]{8,}|\beyj[a-z0-9_-]{8,}\.)"
)
_PRIVATE_PATH_RE = re.compile(
    r"(?i)(?:^|[\s\"'`])(?:/users/|/home/|/private/|/var/|/tmp/|~/|\.\.?/|"
    r"[a-z]:\\)|(?:^|[/\\])\.(?:env|ayex)(?:$|[/\\\s])"
)
_RAW_CONTENT_RE = re.compile(r"(?im)(^diff --git\b|^@@\s|^\+\+\+\s|^---\s|<script\b|\x00)")


class ReaderAgent:
    """Bounded reader reasoning over pre-sanitized repository metadata."""

    def __init__(self, model: ModelCallable | None = None) -> None:
        self._model = model if callable(model) else None

    def run(self, metadata: Mapping[str, Any] | None) -> dict[str, Any]:
        safe_input = _reader_input(metadata)
        fallback = _reader_fallback(safe_input)
        candidate = _invoke_model(self._model, _reader_prompt(safe_input))
        if candidate is None:
            return fallback

        purpose = _clean_text(candidate.get("purpose")) or fallback["purpose"]
        interfaces = _clean_list(candidate.get("interfaces") or candidate.get("public_interfaces"))
        risks = _clean_list(candidate.get("risks"))
        sensitivity = _enum(candidate.get("change_sensitivity"), _SENSITIVITY_LEVELS)
        confidence = _enum(candidate.get("confidence"), _CONFIDENCE_LEVELS)
        return {
            "ok": True,
            "read_only": True,
            "mode": "model",
            "purpose": purpose,
            "interfaces": interfaces or fallback["interfaces"],
            "risks": risks or fallback["risks"],
            "change_sensitivity": sensitivity or fallback["change_sensitivity"],
            "confidence": confidence or fallback["confidence"],
        }


class ArchitectAgent:
    """Proposal-only architecture reasoning over bounded system metadata."""

    def __init__(self, model: ModelCallable | None = None) -> None:
        self._model = model if callable(model) else None

    def run(self, metadata: Mapping[str, Any] | None) -> dict[str, Any]:
        safe_input = _architect_input(metadata)
        fallback = _architect_fallback(safe_input)
        candidate = _invoke_model(self._model, _architect_prompt(safe_input))
        if candidate is None:
            return fallback

        return {
            "ok": True,
            "read_only": True,
            "mode": "model",
            "system_state": _clean_text(candidate.get("system_state")) or fallback["system_state"],
            "top_risk": _clean_text(candidate.get("top_risk")) or fallback["top_risk"],
            "recommended_change": (
                _clean_text(candidate.get("recommended_change")) or fallback["recommended_change"]
            ),
            "why": _clean_text(candidate.get("why")) or fallback["why"],
            "affected_areas": _clean_list(candidate.get("affected_areas")) or fallback["affected_areas"],
            "verification_plan": (
                _clean_list(candidate.get("verification_plan")) or fallback["verification_plan"]
            ),
            "risk_level": _enum(candidate.get("risk_level"), _RISK_LEVELS) or fallback["risk_level"],
            "proposal_only": True,
            "apply_enabled": False,
        }


def run_reader_agent(
    metadata: Mapping[str, Any] | None,
    *,
    model: ModelCallable | None = None,
) -> dict[str, Any]:
    return ReaderAgent(model=model).run(metadata)


def run_architect_agent(
    metadata: Mapping[str, Any] | None,
    *,
    model: ModelCallable | None = None,
) -> dict[str, Any]:
    return ArchitectAgent(model=model).run(metadata)


def _reader_input(metadata: Mapping[str, Any] | None) -> dict[str, Any]:
    source = metadata if isinstance(metadata, Mapping) else {}
    return {
        "area": _clean_text(source.get("area"), max_chars=80) or "unknown",
        "kind": _clean_text(source.get("kind"), max_chars=40) or "unknown",
        "purpose": _clean_text(source.get("purpose")) or "Purpose not established from safe metadata.",
        "interfaces": _clean_list(source.get("interfaces") or source.get("public_interfaces")),
        "dependencies": _clean_list(source.get("dependencies")),
        "risks": _clean_list(source.get("risks")),
        "change_sensitivity": (
            _enum(source.get("change_sensitivity"), _SENSITIVITY_LEVELS) or "unknown"
        ),
        "confidence": (
            _enum(source.get("confidence") or source.get("recommended_reader_confidence"), _CONFIDENCE_LEVELS)
            or "unknown"
        ),
    }


def _architect_input(metadata: Mapping[str, Any] | None) -> dict[str, Any]:
    source = metadata if isinstance(metadata, Mapping) else {}
    area_counts = source.get("area_counts")
    safe_counts: dict[str, int] = {}
    if isinstance(area_counts, Mapping):
        for key in sorted(area_counts, key=lambda item: str(item))[:12]:
            safe_key = _clean_text(key, max_chars=40)
            if safe_key:
                safe_counts[safe_key] = _safe_count(area_counts.get(key))

    return {
        "system_state": _clean_text(source.get("system_state")) or "System state is not established.",
        "primary_focus": _clean_text(source.get("primary_focus")) or "Stabilize the operator foundation.",
        "top_risk": _clean_text(source.get("top_risk")) or "Repository risk is not established.",
        "recommended_next_step": (
            _clean_text(source.get("recommended_next_step") or source.get("next_architecture_move"))
            or "Review the latest bounded observation before proposing a change."
        ),
        "strongest_layer": _clean_text(source.get("strongest_layer")) or "unknown",
        "weakest_layer": _clean_text(source.get("weakest_layer")) or "unknown",
        "risk_level": _enum(source.get("risk_level"), _RISK_LEVELS) or "unknown",
        "counts": {
            "total_files_indexed": _safe_count(source.get("total_files_indexed")),
            "central_files_count": _safe_count(source.get("central_files_count")),
            "reader_summary_count": _safe_count(source.get("reader_summary_count")),
            "changed_count": _safe_count(source.get("changed_count")),
        },
        "area_counts": safe_counts,
        "risk_flags": _clean_list(source.get("risk_flags")),
    }


def _reader_prompt(safe_input: Mapping[str, Any]) -> str:
    return _prompt(
        role="AYEX-IA bounded repository Reader",
        contract=(
            "Return one JSON object with purpose, interfaces, risks, change_sensitivity, and confidence. "
            "Use only supplied metadata. Do not infer omitted content. Keep lists short."
        ),
        safe_input=safe_input,
    )


def _architect_prompt(safe_input: Mapping[str, Any]) -> str:
    return _prompt(
        role="AYEX-IA proposal-only Architect",
        contract=(
            "Return one JSON object with system_state, top_risk, recommended_change, why, affected_areas, "
            "verification_plan, and risk_level. Use only supplied metadata. Recommend but never apply changes."
        ),
        safe_input=safe_input,
    )


def _prompt(*, role: str, contract: str, safe_input: Mapping[str, Any]) -> str:
    payload = json.dumps(safe_input, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    prompt = f"Role: {role}\nContract: {contract}\nSafe metadata: {payload}\nJSON only."
    return prompt[:_MAX_PROMPT_CHARS]


def _invoke_model(model: ModelCallable | None, prompt: str) -> Mapping[str, Any] | None:
    if model is None:
        return None
    try:
        response = model(prompt)
    except Exception:
        return None
    if isinstance(response, Mapping):
        return response
    if not isinstance(response, str) or len(response) > _MAX_MODEL_RESPONSE_CHARS:
        return None
    try:
        parsed = json.loads(response)
    except (TypeError, ValueError, json.JSONDecodeError):
        return None
    return parsed if isinstance(parsed, Mapping) else None


def _reader_fallback(safe_input: Mapping[str, Any]) -> dict[str, Any]:
    risks = list(safe_input.get("risks") or [])
    return {
        "ok": True,
        "read_only": True,
        "mode": "deterministic_fallback",
        "purpose": str(safe_input.get("purpose") or "Purpose not established from safe metadata."),
        "interfaces": list(safe_input.get("interfaces") or ["No safe interface metadata supplied."]),
        "risks": risks or ["Model reasoning unavailable; deterministic metadata only."],
        "change_sensitivity": str(safe_input.get("change_sensitivity") or "unknown"),
        "confidence": str(safe_input.get("confidence") or "unknown"),
    }


def _architect_fallback(safe_input: Mapping[str, Any]) -> dict[str, Any]:
    areas = [str(item) for item in (safe_input.get("area_counts") or {}).keys()][:_MAX_LIST_ITEMS]
    return {
        "ok": True,
        "read_only": True,
        "mode": "deterministic_fallback",
        "system_state": str(safe_input.get("system_state") or "System state is not established."),
        "top_risk": str(safe_input.get("top_risk") or "Repository risk is not established."),
        "recommended_change": str(
            safe_input.get("recommended_next_step")
            or "Review the latest bounded observation before proposing a change."
        ),
        "why": "The recommendation is derived only from bounded deterministic system metadata.",
        "affected_areas": areas or ["self_observation"],
        "verification_plan": [
            "Review the proposal against the latest observation.",
            "Run scoped verification before any approved implementation.",
        ],
        "risk_level": str(safe_input.get("risk_level") or "unknown"),
        "proposal_only": True,
        "apply_enabled": False,
    }


def _clean_list(value: Any) -> list[str]:
    if not isinstance(value, (list, tuple)):
        return []
    clean: list[str] = []
    for item in value[:_MAX_LIST_ITEMS]:
        text = _clean_text(item)
        if text and text not in clean:
            clean.append(text)
    return clean


def _clean_text(value: Any, *, max_chars: int = _MAX_TEXT_CHARS) -> str | None:
    if not isinstance(value, (str, int, float, bool)):
        return None
    raw = str(value).strip()
    if not raw or "\n" in raw or "\r" in raw:
        return None
    if _SENSITIVE_RE.search(raw) or _PRIVATE_PATH_RE.search(raw) or _RAW_CONTENT_RE.search(raw):
        return None
    return re.sub(r"\s+", " ", raw)[:max_chars]


def _enum(value: Any, allowed: set[str]) -> str | None:
    candidate = str(value or "").strip().lower()
    return candidate if candidate in allowed else None


def _safe_count(value: Any) -> int:
    try:
        return max(0, min(1_000_000, int(value or 0)))
    except (TypeError, ValueError):
        return 0
