from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from backend.src.services.market_decision import (
    _freshness_multiplier,
    build_asset_signal_board,
    build_market_decision,
    enforce_decision_reply,
)
from backend.src.services.proactive_briefing import build_proactive_briefing


def test_market_decision_prefers_asset_with_cleaner_positive_flow():
    intel_context = {
        "key_events": [
            {
                "title": "Solana sees strong inflow and breakout",
                "summary": "SOL continues rally with fresh accumulation",
                "tags": ["sol", "market"],
                "importance": 8,
                "effective_score": 0.92,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
            {
                "title": "XRP faces lawsuit volatility",
                "summary": "XRP remains under pressure after weak reaction",
                "tags": ["xrp"],
                "importance": 7,
                "effective_score": 0.71,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        ]
    }

    out = build_market_decision(text="1 ay icin hangi coin daha mantikli", intel_context=intel_context)

    assert out.active is True
    assert out.asset == "SOL"
    assert out.stance in {"buy", "watch"}


def test_market_decision_parses_aggregate_crypto_snapshot():
    latest_events = [
        SimpleNamespace(
            title="Kripto Piyasasi: BTC $70.91K | +2.96% (24s)",
            summary=(
                "Top 5: BTC: $70.91K (+2.96%) | ETH: $2.16K (+4.09%) | XRP: $1.4600 (+4.55%) | "
                "BNB: $643.3800 (+2.04%) | SOL: $91.2000 (+4.46%). "
                "En cok yukselen: XRP +4.55%. En cok dusen: TRX -2.99%."
            ),
            tags=["kripto", "btc", "piyasa"],
            importance=7,
            final_score=0.67,
            timestamp=datetime.now(timezone.utc),
        )
    ]

    out = build_market_decision(text="1 ay icin hangi coin daha mantikli", latest_events=latest_events)

    assert out.active is True
    assert out.asset in {"XRP", "SOL", "ETH"}
    assert out.summary.startswith("Ahmet, su an")


def test_market_decision_parses_stock_snapshot_in_equity_scope():
    latest_events = [
        SimpleNamespace(
            title="Hisse Senetleri: ASML: $1.4K (+4.08%) | TSLA: $379.47 (+3.13%) | AMZN: $211.48 (+2.98%)",
            summary=(
                "Tech/global hisseler: ASML: $1.4K +4.08%, TSLA: $379.47 +3.13%, AMZN: $211.48 +2.98%, CRM: $193.40 -1.01%. "
                "En buyuk hareket: ASML +4.08%. Yukselenler: ASML, TSLA, AMZN. Dusenler: CRM."
            ),
            tags=["hisse", "borsa", "tech", "asml"],
            importance=6,
            final_score=0.62,
            timestamp=datetime.now(timezone.utc),
        )
    ]

    out = build_market_decision(text="1 ay icin hangi hisse daha mantikli", latest_events=latest_events)

    assert out.active is True
    assert out.asset == "ASML"
    assert out.stance in {"buy", "watch"}


def test_market_decision_uses_equity_breadth_and_ai_leadership():
    latest_events = [
        SimpleNamespace(
            title="Hisse Senetleri: ASML: $1.4K (+4.08%) | NVDA: $175.60 (+3.55%) | TSM: $338.13 (+2.70%)",
            summary=(
                "Tech/global hisseler: ASML: $1.4K +4.08%, NVDA: $175.60 +3.55%, TSM: $338.13 +2.70%, "
                "MSFT: $384.59 +0.72%, CRM: $193.40 -1.01%. En buyuk hareket: ASML +4.08%. "
                "Yukselenler: ASML, NVDA, TSM. Dusenler: CRM."
            ),
            tags=["hisse", "borsa", "tech", "asml", "nvda"],
            source="yahoo_finance",
            importance=7,
            final_score=0.67,
            timestamp=datetime.now(timezone.utc),
        )
    ]

    board = build_asset_signal_board(text="1 ay icin hangi hisse daha mantikli", latest_events=latest_events, limit=4)

    top = board[0]
    assert top["asset"] in {"ASML", "NVDA", "TSM"}
    assert any(
        "breadth" in item.lower() or "ai breadth" in item.lower() or "ai/semiconductor" in item.lower()
        for row in board[:3]
        for item in [*(row["reasons"] or []), *(row["evidence"] or [])]
    )


def test_market_decision_understands_named_crypto_movers():
    latest_events = [
        SimpleNamespace(
            title="Kripto Piyasasi: BTC $70.91K | +2.96% (24s)",
            summary=(
                "Top 5: BTC: $70.91K (+2.96%) | ETH: $2.16K (+4.09%) | XRP: $1.4600 (+4.55%) | "
                "BNB: $643.3800 (+2.04%) | SOL: $91.2000 (+4.46%). "
                "En cok yukselen: SHIB +5.66%. En cok dusen: TRX -2.99%."
            ),
            tags=["kripto", "btc", "piyasa"],
            importance=7,
            final_score=0.67,
            timestamp=datetime.now(timezone.utc),
        )
    ]

    out = build_market_decision(text="1 ay icin hangi coin daha mantikli", latest_events=latest_events)

    assert out.active is True
    assert out.asset in {"SHIB", "XRP", "SOL", "ETH"}


def test_build_asset_signal_board_returns_ranked_assets():
    latest_events = [
        SimpleNamespace(
            title="Kripto Piyasasi: BTC $70.91K | +2.96% (24s)",
            summary=(
                "Top 5: BTC: $70.91K (+2.96%) | ETH: $2.16K (+4.09%) | XRP: $1.4600 (+4.55%) | "
                "BNB: $643.3800 (+2.04%) | SOL: $91.2000 (+4.46%). En cok yukselen: XRP +4.55%."
            ),
            tags=["kripto", "btc", "piyasa"],
            importance=7,
            final_score=0.67,
            timestamp=datetime.now(timezone.utc),
        )
    ]

    out = build_asset_signal_board(text="1 ay icin hangi coin daha mantikli", latest_events=latest_events, limit=3)

    assert len(out) == 3
    assert out[0]["asset"] in {"XRP", "SOL", "ETH"}
    assert out[0]["stance"] in {"buy", "watch"}
    assert out[0]["reasons"]


def test_market_decision_uses_crypto_regime_bias_for_core_assets():
    latest_events = [
        SimpleNamespace(
            title="Kripto Piyasasi: BTC $70.91K | +2.96% (24s)",
            summary=(
                "Top 5: BTC: $70.91K (+2.96%) | ETH: $2.16K (+4.09%) | SOL: $91.20 (+4.46%) | "
                "BNB: $643.38 (+2.04%) | XRP: $1.46 (+4.55%). Fear&Greed: Extreme Fear (8). "
                "BTC dominance: 71.2%. En cok yukselen: SHIB +5.66%."
            ),
            tags=["kripto", "btc", "piyasa"],
            importance=8,
            final_score=0.71,
            timestamp=datetime.now(timezone.utc),
        )
    ]

    board = build_asset_signal_board(text="1 ay icin hangi coin daha mantikli", latest_events=latest_events, limit=4)

    assert any(row["asset"] == "BTC" for row in board)
    btc_row = next(row for row in board if row["asset"] == "BTC")
    assert any("btc dominance" in item.lower() or "fear&greed" in item.lower() for item in btc_row["reasons"])


def test_market_decision_uses_profile_preference_as_light_tiebreaker():
    latest_events = [
        SimpleNamespace(
            title="Kripto Piyasasi: BTC $70.91K | +3.10% (24s)",
            summary="Top 5: BTC: $70.91K (+3.10%) | XRP: $1.46 (+3.05%). Tum coinler: BTC: $70.91K +3.10%, XRP: $1.46 +3.05%.",
            tags=["kripto", "btc", "piyasa"],
            importance=7,
            final_score=0.67,
            timestamp=datetime.now(timezone.utc),
        )
    ]

    out = build_market_decision(
        text="1 ay icin hangi coin daha mantikli",
        latest_events=latest_events,
        profile_data={"topics": ["btc"], "preferences": ["kripto"]},
    )

    assert out.active is True
    assert out.asset == "BTC"
    assert any("odaklandigin piyasa ekseni" in item.lower() for item in out.reasons)


def test_market_decision_penalizes_avoided_assets():
    intel_context = {
        "key_events": [
            {
                "title": "Tesla sees strong breakout",
                "summary": "TSLA rally continues with fresh accumulation",
                "tags": ["tsla", "market"],
                "importance": 8,
                "effective_score": 0.9,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
            {
                "title": "ASML sees strong breakout",
                "summary": "ASML rally continues with fresh accumulation",
                "tags": ["asml", "market"],
                "importance": 8,
                "effective_score": 0.88,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        ]
    }

    out = build_market_decision(
        text="1 ay icin hangi hisse daha mantikli",
        intel_context=intel_context,
        profile_data={"avoid_assets": ["tsla"], "preferences": ["yapay zeka"]},
    )

    assert out.active is True
    assert out.asset == "ASML"


def test_enforce_decision_reply_prepends_clear_headline():
    decision = {
        "active": True,
        "asset": "SOL",
        "stance": "buy",
        "summary": "Ahmet, su an en mantikli secenek SOL.",
        "reasons": ["Momentum daha temiz.", "Kanit daha taze."],
        "risks": ["Ani geri cekilme riski var."],
    }

    out = enforce_decision_reply(decision=decision, reply="Momentum daha temiz ve kanit daha taze duruyor.", strict=True)

    assert out.startswith("Ahmet, su an en mantikli secenek SOL.")
    assert "Neden:" in out
    assert "Risk:" in out


def test_enforce_decision_reply_strips_repeated_headline_from_model_text():
    decision = {
        "active": True,
        "asset": "SOL",
        "stance": "buy",
        "summary": "Ahmet, su an en mantikli secenek SOL.",
        "reasons": ["Momentum daha temiz."],
        "risks": ["Ani geri cekilme riski var."],
    }

    out = enforce_decision_reply(
        decision=decision,
        reply=(
            "Ahmet, su an en mantikli secenek SOL.\n\n"
            "SOL 1 aylik pencerede daha guclu momentum tasiyor."
        ),
        strict=True,
    )

    assert out.count("Ahmet, su an en mantikli secenek SOL.") == 1
    assert "SOL 1 aylik pencerede daha guclu momentum tasiyor." not in out
    assert "Neden:" in out
    assert "Risk:" in out


def test_proactive_briefing_returns_compare_and_priorities():
    now = datetime.now(timezone.utc)
    intel = SimpleNamespace(
        get_latest_events=lambda limit=6: [
            SimpleNamespace(
                title="BTC jumps after ETF inflow",
                timestamp=now,
                category="economy",
                tags=["btc"],
            ),
            SimpleNamespace(
                title="NVIDIA chip update shifts AI pricing",
                timestamp=now,
                category="tech",
                tags=["ai", "nvda"],
            ),
        ],
        get_daily_brief=lambda user_id="default": {
            "daily_brief": "Bugun macro ve AI tarafinda hareket var.",
            "insights": [],
        },
    )

    out = build_proactive_briefing(intel, user_id="ayex", limit=6)

    assert out["summary"]
    assert out["priorities"]


def test_market_freshness_normalizes_offset_timestamp_to_utc():
    observed = (datetime.now(timezone.utc) - timedelta(hours=10)).astimezone(
        timezone(timedelta(hours=3))
    )

    assert _freshness_multiplier(observed.isoformat()) == 1.08


def test_proactive_briefing_normalizes_offset_timestamp_to_utc_window():
    observed = (datetime.now(timezone.utc) - timedelta(hours=25)).astimezone(
        timezone(timedelta(hours=3))
    )
    intel = SimpleNamespace(
        get_latest_events=lambda limit=6: [
            SimpleNamespace(
                title="Offset timestamp event",
                timestamp=observed,
                category="tech",
                tags=[],
            )
        ],
        get_daily_brief=lambda user_id="default": {"daily_brief": "", "insights": []},
    )

    out = build_proactive_briefing(intel, user_id="ayex", limit=6)

    assert out["count_24h"] == 0
    assert out["count_prev_24_72h"] == 1
