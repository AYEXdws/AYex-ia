from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class StyleDecision:
    style: str
    reason: str


class ResponseStyleService:
    """Detects response style from user input and profile preference."""

    def detect(
        self,
        text: str,
        profile_style: str | None = None,
        *,
        request_style: str | None = None,
    ) -> StyleDecision:
        normalized = self._normalize(text)
        explicit_request_style = self._explicit_style(request_style)
        if explicit_request_style:
            return StyleDecision(
                style=explicit_request_style, reason="explicit_request_style"
            )

        if any(
            k in normalized
            for k in (
                "kisa anlat",
                "kisaca",
                "ozetle",
                "ozet gec",
                "kisa gec",
                "kisa yaz",
                "tek cumle",
            )
        ):
            return StyleDecision(style="brief", reason="keyword")
        if any(
            k in normalized
            for k in ("detayli anlat", "derin analiz", "ayrintili", "adim adim detay")
        ):
            return StyleDecision(style="deep", reason="keyword")

        explicit_profile_style = self._explicit_style(profile_style)
        if explicit_profile_style:
            return StyleDecision(
                style=explicit_profile_style, reason="explicit_profile_style"
            )
        return StyleDecision(style="normal", reason="default")

    def instruction_for(self, style: str) -> str:
        s = (style or "normal").strip().lower()
        if s == "brief":
            return "Yanitini 2-4 cumle araliginda, net ve islevsel tut."
        if s == "deep":
            return "Detayli bir analiz yaz. Gerektiginde basliklar ve maddeler kullan."
        return "Net ve anlasilir yaz. Gerekli detaylari 1-2 paragrafta ver."

    def _normalize(self, text: str) -> str:
        out = (text or "").strip().lower()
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
        return " ".join(out.split())

    def _explicit_style(self, value: str | None) -> str:
        normalized = self._normalize(value or "")
        if normalized in {"brief", "short", "kisa", "ozet", "summary"}:
            return "brief"
        if normalized in {"deep", "detailed", "detayli", "derin"}:
            return "deep"
        if normalized in {"normal", "natural", "dogal"}:
            return "normal"
        return ""
