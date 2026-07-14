from __future__ import annotations

from types import SimpleNamespace

import backend.src.routes.chat as chat_route


def _snapshot(**overrides):
    data = {
        "ok": True,
        "read_only": True,
        "health": {
            "label": "Dikkat gerekiyor",
            "reason": "Çalışma ağacında bekleyen değişiklikler var.",
            "risk_level": "warning",
        },
        "focus": {
            "active_project_name": "AYEX-IA",
            "today_focus": "Tek güvenilir operatör özetini tamamlamak.",
            "project_summary": "AYEX-IA doğruluk temeli aşamasında.",
            "top_risk": "Durum kaynaklarının ayrışması.",
            "next_step": "Tek durum özeti sözleşmesini doğrula.",
        },
        "pending": {"memory": 2, "approvals": 3, "patch_proposals": 4, "low_risk_action_proposals": 5},
        "freshness": {"stale_sources": [], "degraded_sources": []},
    }
    data.update(overrides)
    return data


def test_cockpit_summary_uses_canonical_operator_snapshot_once(monkeypatch):
    calls = []

    def fake_snapshot(_services=None):
        calls.append("operator_snapshot")
        return _snapshot()

    monkeypatch.setattr(chat_route, "operator_snapshot", fake_snapshot)

    summary = chat_route._build_cockpit_chat_summary()
    reply = chat_route._render_cockpit_chat_reply(summary)

    assert calls == ["operator_snapshot"]
    assert summary.source_status["operator_snapshot"] is True
    assert all(summary.source_status[name] is False for name in ("insights", "operator", "projects", "memory", "actions"))
    assert "AYEX-IA doğruluk temeli aşamasında." in reply
    assert "Tek güvenilir operatör özetini tamamlamak." in reply


def test_cockpit_summary_fails_soft_when_snapshot_breaks(monkeypatch):
    def fail_snapshot(_services=None):
        raise RuntimeError("private backend detail")

    monkeypatch.setattr(chat_route, "operator_snapshot", fail_snapshot)

    summary = chat_route._build_cockpit_chat_summary()
    reply = chat_route._render_cockpit_chat_reply(summary)

    assert summary.ok is False
    assert summary.source_status["operator_snapshot"] is False
    assert "Ana operatör özeti şu an okunamadı" in reply
    assert "private backend detail" not in reply
    assert len(reply) < 900


def test_cockpit_reply_renders_pending_counts_in_turkish(monkeypatch):
    monkeypatch.setattr(chat_route, "operator_snapshot", lambda _services=None: _snapshot())

    reply = chat_route._render_cockpit_chat_reply(chat_route._build_cockpit_chat_summary())

    assert "2 hafıza adayı, 3 onay, 4 yama teklifi ve 5 düşük riskli aksiyon teklifi bekliyor." in reply
    assert " memory" not in reply
    assert " approval" not in reply
    assert "patch proposal" not in reply


def test_cockpit_reply_reports_stale_and_degraded_snapshot_sources(monkeypatch):
    freshness = {
        "project_age_days": 46,
        "stale_sources": ["project_state"],
        "degraded_sources": ["actions", "unknown_private_source"],
    }
    monkeypatch.setattr(
        chat_route,
        "operator_snapshot",
        lambda _services=None: _snapshot(ok=False, freshness=freshness),
    )

    summary = chat_route._build_cockpit_chat_summary()
    reply = chat_route._render_cockpit_chat_reply(summary)

    assert summary.ok is False
    assert "Proje durumu 46 gündür güncellenmemiş olabilir." in reply
    assert "Kısmi çalışan kaynaklar: aksiyon incelemesi." in reply
    assert "unknown_private_source" not in reply


def test_cockpit_reply_whitelists_fields_and_redacts_sensitive_text(monkeypatch):
    snapshot = _snapshot()
    snapshot["health"]["reason"] = "token=do-not-render /Users/private/operator.txt"
    snapshot["focus"]["project_summary"] = ".ayex/private-state ham içerik"
    snapshot["raw_memory_evidence"] = "raw-memory-evidence-must-not-render"
    snapshot["action_payload"] = "raw-action-payload-must-not-render"
    snapshot["patch_content"] = "raw-patch-content-must-not-render"
    snapshot["project_raw_notes"] = "raw-project-note-must-not-render"
    monkeypatch.setattr(chat_route, "operator_snapshot", lambda _services=None: snapshot)

    reply = chat_route._render_cockpit_chat_reply(chat_route._build_cockpit_chat_summary())

    assert "do-not-render" not in reply
    assert "/Users/private" not in reply
    assert ".ayex" not in reply
    assert "raw-memory-evidence-must-not-render" not in reply
    assert "raw-action-payload-must-not-render" not in reply
    assert "raw-patch-content-must-not-render" not in reply
    assert "raw-project-note-must-not-render" not in reply
    assert "[hassas değer gizlendi]" in reply
    assert "[özel kaynak gizlendi]" in reply


def test_cockpit_summary_tolerates_missing_optional_snapshot_fields(monkeypatch):
    monkeypatch.setattr(
        chat_route,
        "operator_snapshot",
        lambda _services=None: {"ok": True, "read_only": True},
    )

    summary = chat_route._build_cockpit_chat_summary()
    reply = chat_route._render_cockpit_chat_reply(summary)

    assert summary.memory_pending == 0
    assert summary.approvals == 0
    assert summary.patch_proposals == 0
    assert summary.low_risk_action_proposals == 0
    assert "Bekleyen operatör kaydı görünmüyor." in reply


def test_self_observation_chat_prefers_latest_safe_observation(monkeypatch):
    row = {
        "status": "completed",
        "summary": "Safe persisted summary",
        "result": {
            "freshness_status": "fresh",
            "total_files_indexed": 123,
            "central_files_count": 8,
            "reader_summary_count": 4,
            "area_counts": {"backend": 70, "frontend": 53},
            "architecture_label": "operator_os",
            "strongest_layer": "Güvenli operator özeti.",
            "weakest_layer": "Güncel proje durumu.",
            "next_architecture_move": "Proje durumunu güncelle.",
            "reader_items": [{"path": "backend/src/routes/chat.py"}],
        },
    }
    services = SimpleNamespace(repo_observation=SimpleNamespace(latest=lambda: row))
    monkeypatch.setattr(chat_route, "build_repo_map", lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError()))

    summary = chat_route._build_self_observation_chat_summary(services)
    reply = chat_route._render_self_observation_chat_reply(summary, compact=True)

    assert summary.ok is True
    assert "123 dosyayı 2 alanda" in reply
    assert "Proje durumunu güncelle." in reply
    assert "Safe persisted summary" not in reply


def test_self_observation_chat_marks_stale_observation_without_rescanning():
    row = {
        "status": "completed",
        "result": {
            "freshness_status": "stale",
            "total_files_indexed": 100,
            "area_counts": {"backend": 100},
        },
    }
    services = SimpleNamespace(repo_observation=SimpleNamespace(latest=lambda: row))

    summary = chat_route._build_self_observation_chat_summary(services)
    reply = chat_route._render_self_observation_chat_reply(summary, compact=True)

    assert summary.ok is False
    assert "gözlem güncel değil" in reply
    assert "son değişiklikleri temsil etmiyor" in reply
    assert "gözlemini yenile" in reply


def test_self_observation_chat_accepts_current_bounded_partial_observation():
    row = {
        "status": "partial",
        "result": {
            "freshness_status": "partial",
            "total_files_indexed": 100,
            "area_counts": {"backend": 100},
            "weakest_layer": "Güncel proje durumu.",
            "next_architecture_move": "Proje durumunu gözden geçir.",
        },
    }
    services = SimpleNamespace(repo_observation=SimpleNamespace(latest=lambda: row))

    summary = chat_route._build_self_observation_chat_summary(services)
    reply = chat_route._render_self_observation_chat_reply(summary, compact=True)

    assert summary.ok is True
    assert "gözlem kısmi" in reply
    assert "gözlemini yenile" not in reply
    assert "Proje durumunu gözden geçir." in reply
