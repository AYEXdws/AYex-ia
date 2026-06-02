from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class MemoryRelevanceInput:
    text: str = ""
    message_mode: str = ""
    message_domain: str = ""
    message_intent: str = ""
    profile_context: str = ""
    core_project_context: str = ""
    merged_memory: str = ""
    max_profile_chars: int = 1400
    max_memory_chars: int = 1200


@dataclass(frozen=True)
class MemoryRelevanceResult:
    profile_context: str
    memory_context: str
    formatted_context: str
    project_context: str
    recalled_memory_context: str
    preview: tuple[str, ...]
    memory_relevance_version: str = "v0.2"
    selected_memory_count: int = 0
    suppressed_memory_count: int = 0
    suppressed_reasons: tuple[str, ...] = ()


@dataclass(frozen=True)
class _MemoryCandidate:
    source: str
    text: str
    score: float
    reasons: tuple[str, ...]
    order: int
    suppressed: bool = False
    suppressed_reason: str = ""


def build_memory_relevance(payload: MemoryRelevanceInput) -> MemoryRelevanceResult:
    """Format already-built memory strings without querying or inferring new facts."""
    seen: set[str] = set()
    project_candidates = _build_candidates(payload.core_project_context, source="project_context", payload=payload, seen=seen)
    profile_candidates = _build_candidates(payload.profile_context, source="profile_context", payload=payload, seen=seen)
    recalled_candidates = _build_candidates(payload.merged_memory, source="recalled_memory", payload=payload, seen=seen)

    all_candidates = [*project_candidates, *profile_candidates, *recalled_candidates]
    selected_candidates = [candidate for candidate in all_candidates if not candidate.suppressed]
    suppressed_candidates = [candidate for candidate in all_candidates if candidate.suppressed]

    project_context = _format_candidates(project_candidates, max_lines=12)
    profile_context = _format_candidates(profile_candidates, max_lines=10)
    recalled_memory = _format_candidates(recalled_candidates, max_lines=12)
    suppressed_reasons = tuple(_dedupe_reasons([candidate.suppressed_reason for candidate in suppressed_candidates]))

    project_work = str(payload.message_mode or "").strip().lower() == "project_work"
    profile_parts: list[str] = []
    memory_parts: list[str] = []

    if project_work:
        if project_context:
            profile_parts.append("Proje baglami:\n" + _cap_block(project_context, max_chars=900, max_lines=12))
        if profile_context:
            profile_parts.append("Profil baglami:\n" + _cap_block(profile_context, max_chars=520, max_lines=8))
        if recalled_memory:
            memory_parts.append("Hatirlanan baglam:\n" + _cap_block(recalled_memory, max_chars=900, max_lines=10))
    else:
        if profile_context:
            profile_parts.append("Profil baglami:\n" + _cap_block(profile_context, max_chars=620, max_lines=8))
        if recalled_memory:
            memory_parts.append("Hatirlanan baglam:\n" + _cap_block(recalled_memory, max_chars=820, max_lines=10))
        if project_context:
            memory_parts.append("Proje baglami (kisa):\n" + _cap_block(project_context, max_chars=420, max_lines=6))

    safe_profile_cap = max(400, min(2600, int(payload.max_profile_chars or 1400)))
    safe_memory_cap = max(300, min(2200, int(payload.max_memory_chars or 1200)))
    out_profile = _cap_block("\n\n".join(profile_parts), max_chars=safe_profile_cap, max_lines=28)
    out_memory = _cap_block("\n\n".join(memory_parts), max_chars=safe_memory_cap, max_lines=24)
    formatted = "\n\n".join([part for part in (out_profile, out_memory) if part.strip()])
    if formatted:
        formatted = "Memory relevance:\n" + formatted
    if out_profile:
        out_profile = "Memory relevance:\n" + out_profile

    return MemoryRelevanceResult(
        profile_context=out_profile,
        memory_context=out_memory,
        formatted_context=formatted,
        project_context=project_context,
        recalled_memory_context=recalled_memory,
        preview=tuple(_preview_lines(formatted)),
        selected_memory_count=len(selected_candidates),
        suppressed_memory_count=len(suppressed_candidates),
        suppressed_reasons=suppressed_reasons,
    )


def _build_candidates(text: str, *, source: str, payload: MemoryRelevanceInput, seen: set[str]) -> list[_MemoryCandidate]:
    out: list[_MemoryCandidate] = []
    for order, raw_line in enumerate(str(text or "").splitlines()):
        line = raw_line.strip()
        if not line:
            continue
        key = _line_key(line)
        if not key:
            continue
        score, reasons = _score_line(line, source=source, payload=payload)
        stale_reason = _stale_contamination_reason(line)
        if stale_reason:
            out.append(
                _MemoryCandidate(
                    source=source,
                    text=line,
                    score=score,
                    reasons=tuple(reasons),
                    order=order,
                    suppressed=True,
                    suppressed_reason=stale_reason,
                )
            )
            continue
        if key in seen or _near_seen(key, seen):
            out.append(
                _MemoryCandidate(
                    source=source,
                    text=line,
                    score=score,
                    reasons=tuple(reasons),
                    order=order,
                    suppressed=True,
                    suppressed_reason="duplicate",
                )
            )
            continue
        seen.add(key)
        out.append(_MemoryCandidate(source=source, text=line, score=score, reasons=tuple(reasons), order=order))
    return out


def _format_candidates(candidates: list[_MemoryCandidate], *, max_lines: int) -> str:
    selected = [candidate for candidate in candidates if not candidate.suppressed]
    if not selected:
        return ""
    ranked = sorted(selected, key=lambda item: (-item.score, item.order))[: max(1, int(max_lines or 1))]
    readable = sorted(ranked, key=lambda item: item.order)
    return "\n".join(candidate.text for candidate in readable)


def _score_line(line: str, *, source: str, payload: MemoryRelevanceInput) -> tuple[float, list[str]]:
    project_work = str(payload.message_mode or "").strip().lower() == "project_work"
    domain = str(payload.message_domain or "").strip().lower()
    intent = str(payload.message_intent or "").strip().lower()
    low = _line_key(line)
    query_tokens = _tokens(payload.text)
    line_tokens = _tokens(line)
    overlap = min(10, len(query_tokens & line_tokens))
    score = 0.0
    reasons: list[str] = []

    if source == "project_context":
        score += 100.0 if project_work else 20.0
        reasons.append("source:project")
    elif source == "profile_context":
        score += 25.0 if project_work else 55.0
        reasons.append("source:profile")
    else:
        score += 35.0
        reasons.append("source:recalled")

    if overlap:
        score += float(overlap * 2)
        reasons.append("query_overlap")

    if project_work and _contains_any(
        low,
        (
            "ayex",
            "proje",
            "project",
            "checkpoint",
            "script",
            "test",
            "pytest",
            "route",
            "chat",
            "memory relevance",
        ),
    ):
        score += 40.0
        reasons.append("project_term")

    if domain == "project" and intent in {"next_step", "project_status", "explanation"} and _contains_any(
        low,
        (
            "faz",
            "phase",
            "asama",
            "stage",
            "son teknik",
            "last technical",
            "siradaki",
            "next",
            "checkpoint",
            "dogrula",
            "verified",
            "risk",
            "eksik",
        ),
    ):
        score += 35.0
        reasons.append("project_status_term")

    if _contains_any(low, ("updated_at", "created_at", "metadata", "conversation memory")):
        score -= 10.0
        reasons.append("noisy_line")

    return score, reasons


def _stale_contamination_reason(line: str) -> str:
    low = _line_key(line)
    marker_groups = (
        ("coingecko", "stale_external_source"),
        ("bbc", "stale_external_source"),
        ("the hacker news", "stale_external_source"),
        ("hacker news", "stale_external_source"),
        ("bitcoin rises", "stale_external_source"),
        ("intel brief", "stale_intel"),
        ("intelligence brief", "stale_intel"),
        ("guncel veri var", "stale_live_data"),
        ("kripto piyasa analizi", "stale_live_data"),
        ("proaktif brief", "stale_intel"),
        ("sorguya ilgili intel", "stale_intel"),
        ("live inventory", "stale_live_data"),
        ("canli sinyal", "stale_live_data"),
        ("canli veri", "stale_live_data"),
    )
    for marker, reason in marker_groups:
        if marker in low:
            return reason
    return ""


def _near_seen(key: str, seen: set[str]) -> bool:
    if len(key) < 32:
        return False
    probe = key[:96]
    return any(probe.startswith(item[:96]) or item[:96].startswith(probe) for item in seen if len(item) >= 32)


def _line_key(line: str) -> str:
    out = line.lower()
    repl = {
        "ı": "i",
        "ğ": "g",
        "ü": "u",
        "ş": "s",
        "ö": "o",
        "ç": "c",
    }
    for src, dst in repl.items():
        out = out.replace(src, dst)
    out = out.replace("\u0307", "")
    out = re.sub(r"[^a-z0-9]+", " ", out)
    return " ".join(out.split())[:160]


def _tokens(text: str) -> set[str]:
    return {token for token in _line_key(text).split() if len(token) >= 3}


def _contains_any(text: str, needles: tuple[str, ...]) -> bool:
    return any(_line_key(needle) in text for needle in needles)


def _dedupe_reasons(reasons: list[str]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for reason in reasons:
        clean = str(reason or "").strip()
        if not clean or clean in seen:
            continue
        seen.add(clean)
        out.append(clean)
    return out


def _cap_block(text: str, *, max_chars: int, max_lines: int) -> str:
    lines: list[str] = []
    used = 0
    for line in str(text or "").splitlines():
        clean = line.strip()
        if not clean:
            continue
        add_len = len(clean) + (1 if lines else 0)
        if lines and len(lines) >= max(1, int(max_lines or 1)):
            break
        if used + add_len > max(1, int(max_chars or 1)):
            remaining = max(0, int(max_chars) - used - (1 if lines else 0))
            if remaining >= 40:
                lines.append(clean[:remaining].rstrip())
            break
        lines.append(clean)
        used += add_len
    return "\n".join(lines).strip()


def _preview_lines(text: str) -> list[str]:
    return [line[:120] for line in str(text or "").splitlines() if line.strip()][:6]
