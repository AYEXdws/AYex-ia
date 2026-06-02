from __future__ import annotations

from fastapi import APIRouter

from backend.src.routes.insights import insights_overview
from backend.src.schemas import PublicInsightPreviewCardResponse, PublicInsightPreviewResponse

router = APIRouter()


@router.get("/public/insights/preview", response_model=PublicInsightPreviewResponse)
def public_insights_preview() -> PublicInsightPreviewResponse:
    """Protected read-only preview for future public insight surface."""

    insight = _safe_insight()
    cards = []
    for card in list(getattr(insight, "insight_cards", []) or [])[:5]:
        cards.append(
            PublicInsightPreviewCardResponse(
                id=str(getattr(card, "id", "") or "insight"),
                title=str(getattr(card, "title", "") or "Insight"),
                status="internal_only",
                summary=str(getattr(card, "summary", "") or ""),
                source_type=str(getattr(card, "type", "") or "system"),
                publish_ready=False,
                blocker="Public publishing gate henuz tasarlanmadi; private cockpit verisi dogrudan yayinlanmaz.",
            )
        )
    if not cards:
        cards.append(
            PublicInsightPreviewCardResponse(
                id="public-axis-not-ready",
                title="Public axis not ready",
                status="not_ready",
                summary="Public insight surface icin yayinlanabilir kart yok.",
                source_type="system",
                publish_ready=False,
                blocker="Once private insight, redaction ve publish approval akisi tasarlanmali.",
            )
        )
    return PublicInsightPreviewResponse(
        ok=True,
        read_only=True,
        publish_enabled=False,
        public_axis_status="preview_only",
        summary="Public insight surface su an sadece protected preview; gercek yayin veya public endpoint acilmadi.",
        cards=cards[:5],
        recommended_next_step="Public publish oncesi redaction, approval ve curated output standardi tasarla.",
    )


def _safe_insight():
    try:
        return insights_overview()
    except Exception:
        return None
