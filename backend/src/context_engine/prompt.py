from __future__ import annotations

from backend.src.context_engine.retrieval import ContextPacket, RetrievalDomain


def format_context_packet_for_prompt(packet: ContextPacket) -> str:
    if not packet.items:
        return ""

    lines: list[str] = [
        "AYEX CONTEXT PACKET",
        f"intent: {packet.intent.value}",
        "domains: " + ", ".join(domain.value for domain in packet.selected_domains),
    ]
    if packet.candidate_pattern_count:
        lines.append(
            "candidate_pattern_warning: behavioral pattern items are hypotheses for review, not confirmed permanent truths."
        )

    lines.append("selected_context:")
    for item in packet.items:
        label = item.domain.value
        if item.domain == RetrievalDomain.BEHAVIORAL_PATTERN and item.approval_status == "candidate":
            label = "behavioral_pattern_candidate_hypothesis"
        status = f"; approval={item.approval_status}" if item.approval_status else ""
        freshness = f"; freshness={item.freshness_state}" if item.freshness_state else ""
        project = f"; project={item.project_id}" if item.project_id else ""
        lines.append(f"- {label}: {item.summary}{status}{freshness}{project}")

    if packet.retrieval_notes:
        lines.append("notes: " + ", ".join(packet.retrieval_notes[:4]))
    return "\n".join(lines).strip()
