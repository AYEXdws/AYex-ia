#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import shlex
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DOCS_DIR = ROOT / "docs"
UPDATER = "scripts/update_ayex_project_state.py"
UPDATED_BY = "suggest_ayex_project_state_update_v0"


PAYLOAD_FIELDS = (
    "current_focus",
    "next_actions",
    "blocked_by",
    "metadata.current_phase",
    "metadata.current_stage",
    "metadata.last_technical_work",
    "metadata.last_checkpoint",
    "metadata.state_confidence",
    "metadata.state_updated_by",
)


@dataclass(frozen=True)
class FieldProposal:
    value: Any
    confidence: str
    reason: str


def _normalize_key(text: str) -> str:
    out = str(text or "").strip().lower()
    out = out.replace("ı", "i").replace("ğ", "g").replace("ü", "u").replace("ş", "s").replace("ö", "o").replace("ç", "c")
    out = re.sub(r"[^a-z0-9_. -]+", " ", out)
    return " ".join(out.split())


def _strip_markdown_value(value: str) -> str:
    clean = str(value or "").strip()
    clean = clean.replace("`", "").strip()
    clean = re.sub(r"^['\"]|['\"]$", "", clean).strip()
    clean = clean.rstrip(".").strip()
    return clean


def _clean_item(value: str) -> str:
    clean = _strip_markdown_value(value)
    clean = re.sub(r"^[*-]\s*", "", clean).strip()
    clean = re.sub(r"^\d+[.)]\s*", "", clean).strip()
    return clean


def _dedupe(items: list[str], *, limit: int = 6) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for item in items:
        clean = _clean_item(item)
        if not clean:
            continue
        key = _normalize_key(clean)
        if key in seen:
            continue
        seen.add(key)
        out.append(clean)
        if len(out) >= limit:
            break
    return out


def _read_checkpoint(path_text: str, *, root: Path = ROOT) -> tuple[Path, str]:
    raw_path = Path(path_text).expanduser()
    path = raw_path if raw_path.is_absolute() else root / raw_path
    path = path.resolve()
    docs_dir = (root / "docs").resolve()
    try:
        path.relative_to(docs_dir)
    except ValueError as exc:
        raise SystemExit(f"Checkpoint path must be under docs/: {path_text}") from exc
    if not path.is_file():
        raise SystemExit(f"Checkpoint file not found: {path}")
    return path, path.read_text(encoding="utf-8")


def _extract_explicit_fields(text: str) -> dict[str, str]:
    aliases = {
        "current_focus": "current_focus",
        "current focus": "current_focus",
        "odak": "current_focus",
        "metadata.current_phase": "metadata.current_phase",
        "current_phase": "metadata.current_phase",
        "current phase": "metadata.current_phase",
        "metadata.current_stage": "metadata.current_stage",
        "current_stage": "metadata.current_stage",
        "current stage": "metadata.current_stage",
        "metadata.last_technical_work": "metadata.last_technical_work",
        "last_technical_work": "metadata.last_technical_work",
        "last technical work": "metadata.last_technical_work",
        "metadata.last_checkpoint": "metadata.last_checkpoint",
        "last_checkpoint": "metadata.last_checkpoint",
        "last checkpoint": "metadata.last_checkpoint",
        "metadata.state_confidence": "metadata.state_confidence",
        "state_confidence": "metadata.state_confidence",
        "state confidence": "metadata.state_confidence",
    }
    out: dict[str, str] = {}
    for raw_line in str(text or "").splitlines():
        line = raw_line.strip().lstrip("-").strip()
        if not line:
            continue
        match = re.match(r"`?([A-Za-z0-9_. -]+)`?\s*[:=]\s*(.+)$", line)
        if not match:
            continue
        key = aliases.get(_normalize_key(match.group(1)))
        if key:
            out[key] = _strip_markdown_value(match.group(2))
    return out


def _extract_heading(text: str) -> str:
    for raw_line in str(text or "").splitlines():
        line = raw_line.strip()
        if line.startswith("#"):
            clean = line.lstrip("#").strip()
            if clean:
                return clean
    return ""


def _section_items(text: str, headings: tuple[str, ...]) -> list[str]:
    wanted = tuple(_normalize_key(h) for h in headings)
    active = False
    items: list[str] = []
    for raw_line in str(text or "").splitlines():
        line = raw_line.rstrip()
        clean = line.strip()
        if not clean:
            continue
        heading_text = clean.rstrip(":").lstrip("#").strip()
        is_heading = clean.startswith("#") or (clean.endswith(":") and not clean.startswith(("-", "*")))
        if is_heading:
            key = _normalize_key(heading_text)
            active = any(key == h or key.startswith(h) for h in wanted)
            continue
        if not active:
            continue
        if clean.startswith(("-", "*")):
            items.append(_clean_item(clean))
        elif items:
            break
    return _dedupe(items)


def _command_for(payload: dict[str, Any], *, apply: bool) -> str:
    args = [".venv/bin/python", UPDATER]
    if apply:
        args.append("--apply")
    if payload.get("current_focus"):
        args.extend(["--current-focus", str(payload["current_focus"])])
    for item in payload.get("next_actions") or []:
        args.extend(["--next-action", str(item)])
    for item in payload.get("blocked_by") or []:
        args.extend(["--blocked-by", str(item)])
    metadata = dict(payload.get("metadata") or {})
    metadata_args = (
        ("current_phase", "--metadata-current-phase"),
        ("current_stage", "--metadata-current-stage"),
        ("last_technical_work", "--metadata-last-technical-work"),
        ("last_checkpoint", "--metadata-last-checkpoint"),
        ("state_confidence", "--metadata-state-confidence"),
        ("state_updated_by", "--metadata-state-updated-by"),
    )
    for key, flag in metadata_args:
        value = metadata.get(key)
        if value:
            args.extend([flag, str(value)])
    return " ".join(shlex.quote(part) for part in args)


def _confidence_from_text(text: str) -> str:
    explicit = _extract_explicit_fields(text).get("metadata.state_confidence", "").strip().lower()
    if explicit in {"low", "medium", "high"}:
        return explicit
    return "medium"


def _phase_from_heading(heading: str) -> str:
    clean = re.sub(r"\bcheckpoint\b", "", heading, flags=re.I)
    clean = re.sub(r"\s+", " ", clean).strip(" -")
    if not clean:
        return ""
    if "stabilization" in clean.lower():
        return clean
    return f"{clean} stabilization"


def _checkpoint_id(path: Path | None, explicit: str | None, text: str) -> str:
    if explicit and explicit.strip():
        return explicit.strip()
    fields = _extract_explicit_fields(text)
    if fields.get("metadata.last_checkpoint"):
        return fields["metadata.last_checkpoint"]
    if path is not None:
        return path.stem
    return ""


def suggest_update(*, summary: str = "", checkpoint_path: str = "", last_checkpoint: str = "", root: Path = ROOT) -> dict[str, Any]:
    sources: dict[str, Any] = {"summary": bool(summary.strip()), "checkpoint": ""}
    parts: list[str] = []
    checkpoint_file: Path | None = None
    if summary.strip():
        parts.append(summary.strip())
    if checkpoint_path.strip():
        checkpoint_file, checkpoint_text = _read_checkpoint(checkpoint_path, root=root)
        sources["checkpoint"] = str(checkpoint_file.relative_to(root))
        parts.append(checkpoint_text)
    text = "\n\n".join(parts).strip()
    if not text:
        return {"ok": False, "reason": "No input provided.", "missing": list(PAYLOAD_FIELDS)}

    explicit = _extract_explicit_fields(text)
    heading = _extract_heading(text)
    next_actions = _section_items(text, ("next_actions", "next actions", "current next actions", "sonraki adimlar", "siradaki adimlar"))
    blocked_by = _section_items(text, ("blocked_by", "blocked by", "remaining risks", "remaining risk", "risks", "open risks"))
    changed = _section_items(text, ("what changed", "utility added", "verified behavior", "project-state update", "related project-state update"))

    proposals: dict[str, FieldProposal] = {}
    if explicit.get("current_focus"):
        proposals["current_focus"] = FieldProposal(explicit["current_focus"], "high", "Found explicit current_focus field.")
    elif explicit.get("metadata.current_phase") and next_actions:
        focus_bits = [explicit["metadata.current_phase"], *next_actions[:2]]
        proposals["current_focus"] = FieldProposal(", ".join(_dedupe(focus_bits, limit=3)), "medium", "Derived from explicit phase and next actions.")

    if next_actions:
        proposals["next_actions"] = FieldProposal(next_actions, "high", "Extracted from explicit next-actions section.")

    if blocked_by:
        proposals["blocked_by"] = FieldProposal(blocked_by, "medium", "Extracted from explicit risks/blockers section.")

    current_phase = explicit.get("metadata.current_phase") or (_phase_from_heading(heading) if heading else "")
    if current_phase:
        reason = "Found explicit metadata.current_phase." if explicit.get("metadata.current_phase") else "Derived cautiously from checkpoint heading."
        proposals["metadata.current_phase"] = FieldProposal(current_phase, "high" if explicit.get("metadata.current_phase") else "medium", reason)

    if explicit.get("metadata.current_stage"):
        proposals["metadata.current_stage"] = FieldProposal(explicit["metadata.current_stage"], "high", "Found explicit metadata.current_stage.")
    elif heading and ("verification" in _normalize_key(text) or "verified" in _normalize_key(text)):
        proposals["metadata.current_stage"] = FieldProposal(
            f"{_phase_from_heading(heading)} live verification and project-state update review",
            "medium",
            "Derived from checkpoint heading and explicit verification language.",
        )

    if explicit.get("metadata.last_technical_work"):
        proposals["metadata.last_technical_work"] = FieldProposal(
            explicit["metadata.last_technical_work"],
            "high",
            "Found explicit metadata.last_technical_work.",
        )
    elif changed:
        proposals["metadata.last_technical_work"] = FieldProposal(
            "; ".join(changed[:2]),
            "medium",
            "Summarized concrete bullets from changed/verified sections.",
        )

    checkpoint = _checkpoint_id(checkpoint_file, last_checkpoint, text)
    if checkpoint:
        proposals["metadata.last_checkpoint"] = FieldProposal(
            checkpoint,
            "high" if last_checkpoint.strip() or explicit.get("metadata.last_checkpoint") else "medium",
            "Used --last-checkpoint or explicit checkpoint id." if last_checkpoint.strip() else "Derived from explicit field or checkpoint filename.",
        )

    confidence = _confidence_from_text(text)
    proposals["metadata.state_confidence"] = FieldProposal(
        confidence,
        "medium",
        "Defaulted to medium unless an explicit low/medium/high confidence was provided.",
    )
    proposals["metadata.state_updated_by"] = FieldProposal(
        UPDATED_BY,
        "high",
        "Fixed utility identifier.",
    )

    missing = [field for field in PAYLOAD_FIELDS if field not in proposals]
    if missing:
        return {
            "ok": False,
            "reason": "Insufficient explicit project-state context for a complete update proposal.",
            "source": sources,
            "missing": missing,
            "field_reasons": {
                field: {"confidence": proposal.confidence, "reason": proposal.reason}
                for field, proposal in proposals.items()
            },
        }

    metadata = {
        "current_phase": proposals["metadata.current_phase"].value,
        "current_stage": proposals["metadata.current_stage"].value,
        "last_technical_work": proposals["metadata.last_technical_work"].value,
        "last_checkpoint": proposals["metadata.last_checkpoint"].value,
        "state_confidence": proposals["metadata.state_confidence"].value,
        "state_updated_by": proposals["metadata.state_updated_by"].value,
    }
    payload = {
        "current_focus": proposals["current_focus"].value,
        "next_actions": proposals["next_actions"].value,
        "blocked_by": proposals["blocked_by"].value,
        "metadata": metadata,
    }
    return {
        "ok": True,
        "source": sources,
        "proposed_payload": payload,
        "field_reasons": {
            field: {"confidence": proposal.confidence, "reason": proposal.reason}
            for field, proposal in proposals.items()
        },
        "dry_run_command": _command_for(payload, apply=False),
        "apply_command_review_required": _command_for(payload, apply=True),
    }


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Suggest a reviewable AYEX-IA project-state update payload without writing.")
    parser.add_argument("--summary", default="", help="Explicit checkpoint/project-state summary text.")
    parser.add_argument("--checkpoint", default="", help="Explicit checkpoint path under docs/.")
    parser.add_argument("--last-checkpoint", default="", help="Optional checkpoint id override.")
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    out = suggest_update(summary=args.summary, checkpoint_path=args.checkpoint, last_checkpoint=args.last_checkpoint)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 2


if __name__ == "__main__":
    raise SystemExit(main())
