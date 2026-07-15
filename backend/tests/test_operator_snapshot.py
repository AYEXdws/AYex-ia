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
            "purpose": "Personal operating system",
            "current_phase": "v0.4 Project State",
            "current_focus": "Canonical project state",
            "freshness": "stale",
            "next_action": "Refresh canonical project state.",
            "summary": "Operator core",
            "updated_at": "2026-04-27T16:35:19Z",
        },
        "project_summary": "Aktif proje AYEX-IA.",
        "recommended_next_step": "Project state guncelle.",
    }
    memory = {"total_pending": 1, "total_approved_pending_apply": 0}
    actions = {
        "ok": True,
        "read_only": True,
        "approvals_count": 0,
        "patch_proposals_count": 3,
        "audit_events_count": 52,
        "patch_apply_events_count": 1,
        "patch_recovery_events_count": 1,
        "low_risk_proposals_count": 2,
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
    assert out["focus"]["purpose"] == "Personal operating system"
    assert out["focus"]["current_phase"] == "v0.4 Project State"
    assert out["focus"]["current_focus"] == "Canonical project state"
    assert out["focus"]["project_freshness"] == "stale"
    assert out["focus"]["next_action"] == "Refresh canonical project state."
    assert out["focus"]["today_focus"] == "AYEX-IA projesinin durumunu güncelle ve bugünkü tek hamleyi doğrula."
    assert "77 gündür güncellenmedi" in out["focus"]["top_risk"]
    assert "eski kaydı güncel gerçek sayma" in out["focus"]["next_step"]
    assert "yalnızca tarihsel kayıt" in out["focus"]["project_summary"]
    assert "truth_baseline" not in str(out)
    assert out["pending"] == {
        "due_tasks": 0,
        "due_routines": 0,
        "personal_proposals": 0,
        "memory": 1,
        "approvals": 0,
        "patch_proposals": 3,
        "audit_events": 52,
        "patch_apply_events": 1,
        "patch_recovery_events": 1,
        "low_risk_action_proposals": 2,
    }
    assert out["repo"]["working_tree_state"] == "clean"
    assert out["freshness"]["project_age_days"] == 77
    assert out["freshness"]["stale_sources"] == ["project_state"]
    sources = {source["name"]: source for source in out["sources"]}
    assert list(sources) == [
        "operator",
        "today",
        "projects",
        "personal",
        "memory",
        "actions",
        "performance",
    ]
    assert sources["projects"] == {
        "name": "projects",
        "available": True,
        "read_only": True,
        "state": "stale",
        "observed_at": "2026-04-27T16:35:19Z",
    }


def test_snapshot_counts_prefer_canonical_action_and_memory_provider_fields():
    operator, today, projects, memory, actions = _sources()
    operator.update(
        {
            "memory_review_pending_count": 91,
            "action_approval_count": 92,
            "patch_proposal_count": 93,
            "action_audit_count": 94,
            "patch_apply_event_count": 95,
            "patch_recovery_event_count": 96,
            "low_risk_action_proposal_count": 97,
        }
    )
    memory["total_pending"] = 4
    memory["total_approved_pending_apply"] = 3
    actions.update(
        {
            "approvals_count": 5,
            "patch_proposals_count": 6,
            "audit_events_count": 7,
            "patch_apply_events_count": 8,
            "patch_recovery_events_count": 9,
            "low_risk_proposals_count": 10,
        }
    )

    out = build_system_snapshot(
        operator=operator,
        today=today,
        projects=projects,
        memory=memory,
        actions=actions,
        now=datetime(2026, 7, 14, tzinfo=timezone.utc),
    )

    assert out["pending"] == {
        "due_tasks": 0,
        "due_routines": 0,
        "personal_proposals": 0,
        "memory": 7,
        "approvals": 5,
        "patch_proposals": 6,
        "audit_events": 7,
        "patch_apply_events": 8,
        "patch_recovery_events": 9,
        "low_risk_action_proposals": 10,
    }


def test_snapshot_marks_fail_soft_and_unavailable_required_sources_unhealthy():
    operator, today, projects, memory, actions = _sources()
    memory.update({"ok": False, "read_only": True})

    out = build_system_snapshot(
        operator=operator,
        today=today,
        projects=projects,
        memory=memory,
        actions=None,
        degraded_sources=["actions"],
        now=datetime(2026, 7, 14, tzinfo=timezone.utc),
    )

    sources = {source["name"]: source for source in out["sources"]}
    assert out["ok"] is False
    assert sources["memory"]["available"] is True
    assert sources["memory"]["state"] == "degraded"
    assert sources["actions"]["available"] is False
    assert sources["actions"]["state"] == "unavailable"
    assert out["freshness"]["degraded_sources"] == ["actions", "memory"]
    assert out["pending"]["memory"] == 1
    assert out["pending"]["approvals"] == 0


def test_optional_performance_unavailability_keeps_required_truth_usable():
    operator, today, projects, memory, actions = _sources()
    out = build_system_snapshot(
        operator=operator,
        today=today,
        projects=projects,
        memory=memory,
        actions=actions,
        performance={"status": "chat_metadata_unavailable"},
        now=datetime(2026, 7, 14, tzinfo=timezone.utc),
    )

    performance = next(source for source in out["sources"] if source["name"] == "performance")
    assert out["ok"] is True
    assert performance == {
        "name": "performance",
        "available": False,
        "read_only": True,
        "state": "unavailable",
        "observed_at": "",
    }
    assert out["freshness"]["degraded_sources"] == []


def test_snapshot_source_metadata_is_bounded_and_contains_no_private_payloads():
    operator, today, projects, memory, actions = _sources()
    memory["items"] = [{"raw_evidence": "private message", "token": "sensitive-looking value"}]
    actions["raw_payload"] = {"diff": "private patch content"}
    actions["patch_proposals"] = [{"content": "private patch content"}]
    projects["active_project"].update(
        {
            "purpose": "token=example-sensitive-marker",
            "current_phase": "/Users/example/private/phase",
            "current_focus": "Inspect .ayex/private.json",
            "next_action": "Read /private/example/notes.txt",
        }
    )

    out = build_system_snapshot(
        operator=operator,
        today=today,
        projects=projects,
        memory=memory,
        actions=actions,
        now=datetime(2026, 7, 14, tzinfo=timezone.utc),
    )

    assert {tuple(source) for source in out["sources"]} == {
        ("name", "available", "read_only", "state", "observed_at")
    }
    serialized = str(out).lower()
    for forbidden in (
        "raw_evidence",
        "private message",
        "raw_payload",
        "private patch content",
        "example-sensitive-marker",
        "/users/example",
        ".ayex/private.json",
        "/private/example",
    ):
        assert forbidden not in serialized


def test_snapshot_missing_canonical_state_does_not_fall_back_to_operator_script_phase():
    operator, today, projects, memory, actions = _sources()
    projects["active_project"] = {
        "id": "legacy",
        "name": "Legacy project",
        "status": "active",
        "summary": "Safe fallback summary",
        "updated_at": "",
    }

    out = build_system_snapshot(
        operator=operator,
        today=today,
        projects=projects,
        memory=memory,
        actions=actions,
        now=datetime(2026, 7, 14, tzinfo=timezone.utc),
    )

    assert out["focus"]["current_phase"] == ""
    assert out["focus"]["current_focus"] == ""
    assert out["focus"]["project_freshness"] == "unknown"
    assert out["focus"]["today_focus"] == "Legacy project projesinin durumunu güncelle ve bugünkü tek hamleyi doğrula."
    assert "güncelliği doğrulanamadı" in out["focus"]["top_risk"]
    assert "eski kaydı güncel gerçek sayma" in out["focus"]["next_step"]
    assert "truth_baseline" not in str(out)


def test_snapshot_route_fails_soft_when_one_source_breaks(monkeypatch):
    operator, today, projects, memory, actions = _sources()
    monkeypatch.setattr(snapshot_route, "operator_status", lambda: SimpleNamespace(**operator))
    monkeypatch.setattr(snapshot_route, "operator_today", lambda: SimpleNamespace(**today))
    monkeypatch.setattr(snapshot_route, "projects_cockpit", lambda: SimpleNamespace(**projects))
    monkeypatch.setattr(snapshot_route, "memory_review", lambda _services=None: SimpleNamespace(**memory))
    monkeypatch.setattr(snapshot_route, "review_actions", lambda: (_ for _ in ()).throw(RuntimeError("unavailable")))

    out = snapshot_route.operator_snapshot()

    assert out.ok is False
    assert out.read_only is True
    assert out.pending.approvals == 0
    assert out.freshness.degraded_sources == ["actions"]
    action_source = next(source for source in out.sources if source.name == "actions")
    assert action_source.state == "unavailable"


def test_live_snapshot_endpoint_function_returns_safe_metadata_only():
    out = snapshot_route.operator_snapshot()

    assert out.read_only is True
    assert out.version == "v0.5"
    assert out.pending.approvals >= 0
    assert len(out.sources) == 7
    assert not hasattr(out, "raw_payload")


def test_snapshot_route_passes_runtime_services_to_memory_provider(monkeypatch):
    services = SimpleNamespace(settings=SimpleNamespace(data_dir="/safe-data"))
    seen = []

    def fake_memory(runtime_services=None):
        seen.append(runtime_services)
        return {"ok": True, "read_only": True, "total_pending": 0}

    monkeypatch.setattr(snapshot_route, "memory_review", fake_memory)
    monkeypatch.setattr(snapshot_route, "operator_status", lambda: {"ok": True, "read_only": True})
    monkeypatch.setattr(snapshot_route, "operator_today", lambda: {"ok": True, "read_only": True})
    monkeypatch.setattr(snapshot_route, "projects_cockpit", lambda: {"ok": True, "read_only": True})
    monkeypatch.setattr(snapshot_route, "review_actions", lambda: {"ok": True, "read_only": True})
    monkeypatch.setattr(snapshot_route, "build_chat_performance_summary", lambda: {"status": "ok"})

    snapshot_route.operator_snapshot(services)

    assert seen == [services]
