from __future__ import annotations

from datetime import datetime, timedelta, timezone

from backend.src.routes.projects_cockpit import (
    _project_meaning,
    _project_state_freshness,
    _project_state_is_stale,
)
from backend.src.schemas import ProjectCockpitItemResponse


def _project(*, updated_at: str, open_loops: int = 1, decisions: int = 1, risks: int = 1, actions: int = 1):
    return ProjectCockpitItemResponse(
        id="ayex",
        name="AYEX-IA",
        status="active",
        priority=5,
        updated_at=updated_at,
        freshness=_project_state_freshness(updated_at),
        summary="Operator state",
        open_loops_count=open_loops,
        decisions_count=decisions,
        risks_count=risks,
        next_actions_count=actions,
        redacted_note="Safe note",
    )


def test_project_meaning_reports_stale_state_instead_of_completed_cockpit_phase():
    project = _project(updated_at="2026-04-27T16:35:19", open_loops=0, decisions=0, risks=2, actions=4)

    summary, next_step, risk = _project_meaning([project], project)

    assert "Proje durumu guncel degil" in summary
    assert "mevcut fazini" in next_step
    assert "gorunurlugunu tamamla" not in next_step
    assert risk == "warning"


def test_project_meaning_uses_current_state_counts_when_fresh():
    updated_at = datetime.now(timezone.utc).isoformat()
    project = _project(updated_at=updated_at)

    summary, next_step, risk = _project_meaning([project], project)

    assert "1 acik dongu, 1 karar, 1 risk ve 1 siradaki aksiyon" in summary
    assert "en yuksek oncelikli" in next_step
    assert risk == "low"


def test_project_state_freshness_is_bounded():
    now = datetime(2026, 7, 14, tzinfo=timezone.utc)

    assert _project_state_is_stale((now - timedelta(days=31)).isoformat(), now=now)
    assert not _project_state_is_stale((now - timedelta(days=1)).isoformat(), now=now)
    assert _project_state_freshness("", now=now) == "unknown"
    assert _project_state_freshness((now - timedelta(days=1)).isoformat(), now=now) == "fresh"
    assert _project_state_freshness((now - timedelta(days=14)).isoformat(), now=now) == "aging"
    assert _project_state_freshness((now - timedelta(days=31)).isoformat(), now=now) == "stale"
