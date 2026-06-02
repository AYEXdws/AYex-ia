from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter

from backend.src.schemas import VoiceStatusResponse

router = APIRouter()

PROJECT_ROOT = Path(__file__).resolve().parents[3]


@router.get("/voice/status", response_model=VoiceStatusResponse)
def voice_status() -> VoiceStatusResponse:
    """Read-only status for physical and voice surfaces."""

    esp32_count = _count_files(PROJECT_ROOT / "esp32-client")
    surfaces = [
        surface
        for surface, exists in (
            ("esp32-client", esp32_count > 0),
            ("audio_route", (PROJECT_ROOT / "backend" / "src" / "routes" / "audio.py").exists()),
            ("tts_route", (PROJECT_ROOT / "backend" / "src" / "routes" / "tts.py").exists()),
            ("stt_service", (PROJECT_ROOT / "backend" / "src" / "services" / "stt_service.py").exists()),
            ("tts_service", (PROJECT_ROOT / "backend" / "src" / "services" / "tts_service.py").exists()),
        )
        if exists
    ]
    missing = [
        item
        for item in (
            "verified_live_microphone_flow",
            "verified_live_speaker_flow",
            "device_session_binding",
            "voice_daily_loop_mode",
        )
    ]
    voice_ready = "partial" if {"audio_route", "tts_route", "stt_service", "tts_service"}.issubset(set(surfaces)) else "not_ready"
    physical_ready = "partial" if esp32_count else "not_ready"
    return VoiceStatusResponse(
        ok=True,
        read_only=True,
        physical_axis_status=physical_ready,
        voice_backend_status=voice_ready,
        esp32_files_count=esp32_count,
        available_surfaces=surfaces,
        missing_pieces=missing,
        recommended_next_step="Voice/physical katmani icin once canli microphone->chat->tts smoke testi ve device session binding tasarla.",
    )


def _count_files(path: Path) -> int:
    if not path.exists():
        return 0
    return sum(1 for item in path.rglob("*") if item.is_file())
