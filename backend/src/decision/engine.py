from __future__ import annotations

from typing import Any


class DecisionEngine:
    def build(
        self,
        *,
        text: str,
        response_mode: str,
        core_context: Any,
        market_decision: dict[str, Any] | None = None,
        intent_category: str = "",
    ) -> dict[str, Any]:
        market_decision = dict(market_decision or {})
        if market_decision.get("active"):
            reasons = [str(item).strip() for item in (market_decision.get("reasons") or []) if str(item).strip()]
            risks = [str(item).strip() for item in (market_decision.get("risks") or []) if str(item).strip()]
            return {
                "active": True,
                "decision_type": "market",
                "verdict": str(market_decision.get("summary") or "").strip(),
                "why": reasons[0] if reasons else "",
                "risks": risks[:2],
                "next_step": "Bu karari proje veya portfoy baglamina yerlestir ve teyit et.",
                "confidence": float(market_decision.get("score") or 0.72),
                "metadata": {
                    "asset": str(market_decision.get("asset") or "").strip(),
                    "stance": str(market_decision.get("stance") or "").strip(),
                    "response_mode": response_mode,
                },
            }

        active_projects = list(getattr(core_context, "active_projects", []) or [])
        relevant_memory = list(getattr(core_context, "relevant_memory", []) or [])
        if response_mode == "decision":
            if active_projects:
                top = active_projects[0]
                return {
                    "active": True,
                    "decision_type": "project",
                    "verdict": f"Ilk odak {top.get('name')} olmali.",
                    "why": str(top.get("current_focus") or top.get("goal") or "Bu proje en yuksek oncelikte duruyor."),
                    "risks": [str(top.get("blocked_by") or ["Bloke nedeni belirtilmedi."])[0]],
                    "next_step": str((top.get("next_actions") or ["Bir sonraki adimi netlestir."])[0]),
                    "confidence": 0.68,
                    "metadata": {"project_id": top.get("id"), "response_mode": response_mode},
                }
            if relevant_memory:
                top = relevant_memory[0]
                return {
                    "active": True,
                    "decision_type": "memory",
                    "verdict": "Karar vermeden once mevcut baglami koru.",
                    "why": str(top.get("content") or "")[:200],
                    "risks": ["Eksik baglamla hizli karar almak yone kaydirabilir."],
                    "next_step": "Soruyu aktif hedef veya proje ile bagla.",
                    "confidence": 0.56,
                    "metadata": {"response_mode": response_mode, "intent_category": intent_category},
                }
        return {
            "active": False,
            "decision_type": intent_category or "general",
            "verdict": "",
            "why": "",
            "risks": [],
            "next_step": "",
            "confidence": 0.0,
            "metadata": {"response_mode": response_mode},
        }
