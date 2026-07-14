from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace

import backend.src.routes.operator_snapshot as snapshot_route
from backend.src.operator.snapshot import build_system_snapshot


def _sources():
    operator = {
        "health_label": "Stabil",
        "health_reason": "Kaynaklar tutarli.",
        "risk_level": "low",
        "system_health_verdict": "stable",
        "branch": "codex/test",
        "changed_entries": 0,
        "git": {"working_tree_state": "clean"},
        "operator": {"current_phase": "truth_baseline"},
    }
    today = {
        "focus_items": ["Canonical snapshot tamamla."],
        "blockers": ["Proje state eski."],
        "recommended_sequence": ["Project State v1'e gec."],
    }
    projects = {
        "active_project": {
            "id": "ayex",
            "name": "AYEX-IA",
            "status": "active",
            "summary": "Operator core",
            "updated_at": "2026-04-27T16:35:19Z",
        },
        "project_summary": "Aktif proje AYEX-IA.",
        "recommended_next_step": "Project state guncelle.",
    }
    memory = {"total_pending": 1}
    actions = {
        "approvals_count": 0,
        "patch_proposals_count": 3,
        "audit_events_count": 52,
        "patch_apply_events_count": 1,
        "patch_recovery_events_count": 1,
    }
    return operator, today, projects, memory, actions


def test_system_snapshot_has_one_consistent_truth_packet():
    operator, today, projects, memory, actions = _sources()
    out = build_system_snapshot(
        operator=operator,
        today=today,
        projects=projects,
        memory=memory,
        actions=actions,
        now=datetime(2026, 7, 14, tzinfo=timezone.utc),
    )

    assert out["version"] == "v0.5"
    assert out["focus"]["active_project_name"] == "AYEX-IA"
    assert out["focus"]["today_focus"] == "Canonical snapshot tamamla."
    assert out["pending"] == {
        "memory": 1,
        "approvals": 0,
        "patch_proposals": 3,
        "audit_events": 52,
        "patch_apply_events": 1,
        "patch_recovery_events": 1,
        "low_risk_action_proposals": 0,
    }
    assert out["repo"]["working_tree_state"] == "clean"
    assert out["freshness"]["project_age_days"] == 77
    assert out["freshness"]["stale_sources"] == ["project_state"]


def test_snapshot_route_fails_soft_when_one_source_breaks(monkeypatch):
    operator, today, projects, memory, actions = _sources()
    monkeypatch.setattr(snapshot_route, "operator_status", lambda: SimpleNamespace(**operator))
    monkeypatch.setattr(snapshot_route, "operator_today", lambda: SimpleNamespace(**today))
    monkeypatch.setattr(snapshot_route, "projects_cockpit", lambda: SimpleNamespace(**projects))
    monkeypatch.setattr(snapshot_route, "memory_review", lambda: SimpleNamespace(**memory))
    monkeypatch.setattr(snapshot_route, "review_actions", lambda: (_ for _ in ()).throw(RuntimeError("unavailable")))

    out = snapshot_route.operator_snapshot()

    assert out.ok is False
    assert out.read_only is True
    assert out.pending.approvals == 0
    assert out.freshness.degraded_sources == ["actions"]


def test_live_snapshot_endpoint_function_returns_safe_metadata_only():
    out = snapshot_route.operator_snapshot()

    assert out.read_only is True
    assert out.version == "v0.5"
    assert out.pending.approvals >= 0
    assert not hasattr(out, "raw_payload")
