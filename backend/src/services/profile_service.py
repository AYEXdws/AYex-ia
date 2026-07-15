from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

from backend.src.config.env import BackendSettings


class ProfileService:
    DEFAULT_PROFILE = {
        "name": "Ahmet",
        "assistant_name": "AYEX",
        "communication_tone": "net, profesyonel, dogal",
        "response_style": "kisa ve etkili",
        "feedback_style": "net",
        "risk_mode": "balanced",
        "time_horizon": "medium",
        "preferences": [],
        "focus_projects": [],
        "preferred_categories": [],
    }

    def __init__(self, settings: BackendSettings, state_store: Any | None = None):
        self.profile_path = Path(settings.profile_path)
        self.state_store = state_store
        self.profile_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.profile_path.exists():
            self.profile_path.write_text(json.dumps(self.DEFAULT_PROFILE, indent=2), encoding="utf-8")

        if self.state_store is not None:
            seeded = self._load_json_profile()
            self.state_store.seed_profile(seeded)

    def _load_json_profile(self) -> Dict[str, Any]:
        try:
            payload = json.loads(self.profile_path.read_text(encoding="utf-8"))
            return {**self.DEFAULT_PROFILE, **dict(payload or {})}
        except (json.JSONDecodeError, OSError):
            return dict(self.DEFAULT_PROFILE)

    def load(self) -> Dict[str, Any]:
        if self.state_store is not None:
            current = dict(self.state_store.load_profile_state() or {})
            if current:
                return {**self.DEFAULT_PROFILE, **current}
        return self._load_json_profile()

    def update(self, updates: Dict[str, Any]) -> Dict[str, Any]:
        profile = self.load()
        profile.update(updates)
        if self.state_store is not None:
            profile = self.state_store.update_profile_state(profile)
        else:
            self.profile_path.write_text(json.dumps(profile, indent=2), encoding="utf-8")
        return profile

    def prompt_context(self) -> str:
        p = self.load()
        name = str(p.get("name") or "Ahmet").strip()
        aliases = p.get("aliases") or []
        calls = p.get("preferred_calls") or []
        tone = str(p.get("communication_tone") or p.get("tone") or "net ve profesyonel")
        style = self._prompt_response_style(p.get("response_style"))
        goal = str(p.get("goal") or "")
        location = str(p.get("location") or "")
        prefs = p.get("preferences") or []
        focus_projects = p.get("focus_projects") or []

        aliases_text = ", ".join([str(x).strip() for x in aliases if str(x).strip()][:4]) or "yok"
        calls_text = ", ".join([str(x).strip() for x in calls if str(x).strip()][:4]) or name
        prefs_text = ", ".join([str(x).strip() for x in prefs if str(x).strip()][:5]) or "belirtilmedi"
        focus_text = ", ".join([str(x).strip() for x in focus_projects if str(x).strip()][:3]) or "AYEX"

        parts = [
            f"Kullanici profili: ad={name}, takma adlar={aliases_text}, tercih edilen hitap={calls_text}.",
            f"Iletisim tonu={tone}; cevap stili={style}.",
            f"Ilgi alanlari={prefs_text}; odak projeler={focus_text}.",
        ]
        if goal:
            parts.append(f"Ana hedef: {goal}.")
        if location:
            parts.append(f"Konum bilgisi: {location}.")
        return " ".join(parts)

    @staticmethod
    def _prompt_response_style(value: Any) -> str:
        style = " ".join(str(value or "kisa, dogal, odakli").strip().lower().split())
        legacy_natural_defaults = {
            "kisa ve etkili",
            "kisa, dogal, odakli",
            "kısa ve etkili",
            "kısa, doğal, odaklı",
        }
        if style in legacy_natural_defaults:
            return "dogal ve etkili; kisa sorulari gereksiz uzatma"
        return str(value or "dogal ve etkili").strip()
