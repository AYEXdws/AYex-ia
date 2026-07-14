from __future__ import annotations

from backend.src.services.model_router import select_model


def _select(text: str, **kwargs):
    return select_model(
        text,
        chat_model="chat-model",
        reasoning_model="reasoning-model",
        power_model="power-model",
        fast_model="fast-model",
        **kwargs,
    )


def test_router_is_deterministic_without_latency_signal():
    baseline = _select("Gunun genel durumunu soyle")
    repeated = _select("Gunun genel durumunu soyle")

    assert baseline == repeated
    assert "latency_pressure" not in baseline.signals


def test_router_uses_bounded_latency_pressure_for_light_request():
    selected = _select(
        "Gunun genel durumunu soyle",
        observed_p95_latency_ms=6000,
        latency_budget_ms=2500,
    )

    assert selected.route == "fast"
    assert "latency_pressure" in selected.signals


def test_router_does_not_downgrade_clear_reasoning_intent_under_pressure():
    selected = _select(
        "Bu iki mimariyi detayli analiz et ve nedenlerini acikla",
        observed_p95_latency_ms=6000,
        latency_budget_ms=2500,
    )

    assert selected.route == "reasoning"
    assert "latency_pressure" in selected.signals


def test_router_ignores_invalid_latency_values():
    baseline = _select("Gunun genel durumunu soyle")
    selected = _select(
        "Gunun genel durumunu soyle",
        observed_p95_latency_ms=-10,
        latency_budget_ms=0,
    )

    assert selected == baseline
