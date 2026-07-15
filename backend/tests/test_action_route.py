from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from backend.src.actions import approval_store
from backend.src.routes import action as action_route
from backend.src.schemas import ActionRequest


class _FakeCostGuard:
    def __init__(self, services, ok: bool = True, reason: str = "limit"):
        self._services = services
        self._ok = ok
        self._reason = reason

    def check_and_track(self, text: str):
        self._services.order.append("guard")
        return SimpleNamespace(ok=self._ok, reason=self._reason, usage={"requests": 1, "text": text})


class _FakeSession:
    id = "s1"
    title = "Session"


class _FakeChatStore:
    def __init__(self, services, duplicate_response=None):
        self._services = services
        self._duplicate_response = duplicate_response
        self.appended = []

    def ensure_session(self, session_id, title_hint=None):
        self._services.order.append("ensure_session")
        return SimpleNamespace(id=session_id or "s1", title=title_hint or "Session")

    def recent_assistant_for_duplicate(self, session_id, user_text, max_age_sec):
        self._services.order.append("dedup")
        return self._duplicate_response

    def model_context(self, session_id, turns):
        self._services.order.append("history")
        return [{"role": "user", "text": "onceki mesaj"}]

    def append_message(self, session_id, role, text, source="", latency_ms=None, metrics=None):
        self._services.order.append(f"chat:{role}")
        self.appended.append(
            {
                "session_id": session_id,
                "role": role,
                "text": text,
                "source": source,
                "latency_ms": latency_ms,
                "metrics": metrics or {},
            }
        )
        return {"id": f"{role}-msg", "session_id": session_id, "text": text}


class _FakeModel:
    def __init__(self, services):
        self._services = services
        self.calls = []

    def run_action(self, *args, **kwargs):
        self._services.order.append("model")
        self.calls.append({"args": args, "kwargs": kwargs})
        return _model_result(text="raw model reply", source="model_direct")


class _FakeAgentMode:
    def __init__(self, services):
        self._services = services
        self.calls = []

    def run(self, **kwargs):
        self._services.order.append("agent")
        self.calls.append(kwargs)
        return SimpleNamespace(final=_model_result(text="agent final reply", source="agent_mode"))


class _FakeLongMemory:
    def __init__(self, services):
        self._services = services

    def append_event(self, **kwargs):
        self._services.order.append("tool_event")

    def sync_profile(self, profile_data, user_id="default"):
        self._services.order.append("sync_profile")

    def append_conversation(self, **kwargs):
        self._services.order.append("append_conversation")


class _FakeServices:
    def __init__(self, *, guard_ok: bool = True, duplicate_response=None):
        self.order = []
        self.latest_events_calls = 0
        self.settings = SimpleNamespace(
            model_cache_ttl_sec=45,
            model_context_turns=6,
            intel_prompt_max_events=6,
            web_mvp_only=False,
        )
        self.cost_guard = _FakeCostGuard(self, ok=guard_ok)
        self.chat_store = _FakeChatStore(self, duplicate_response=duplicate_response)
        self.model = _FakeModel(self)
        self.agent_mode = _FakeAgentMode(self)
        self.long_memory = _FakeLongMemory(self)
        self.intel = SimpleNamespace(get_latest_events=self._get_latest_events)
        self.core_context = None
        self.decision_engine = None

    def _get_latest_events(self, limit=8):
        _ = limit
        self.latest_events_calls += 1
        raise AssertionError("latest events should not be called when action intel is disabled")


class _FakeRequest:
    state = SimpleNamespace(user_id="ayex")


@pytest.fixture(autouse=True)
def action_audit_path(monkeypatch, tmp_path):
    path = tmp_path / "action_audit.jsonl"
    approvals_path = tmp_path / "action_approvals.jsonl"
    monkeypatch.setattr(action_route, "ACTION_AUDIT_LOG_PATH", path)
    monkeypatch.setattr(action_route, "ACTION_APPROVAL_LOG_PATH", approvals_path)
    return path


def _read_audit_events(path):
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def _model_result(*, text: str, source: str):
    return SimpleNamespace(
        text=text,
        latency_ms=42,
        source=source,
        used_model="test-model",
        ok=True,
        cache_hit=False,
        token_budget=123,
        context_messages=2,
        model_locked=False,
        raw={"id": "raw-1", "model": "test-model"},
    )


def _patch_action_context(
    monkeypatch,
    *,
    intent_category: str = "chat",
    response_mode: str = "analysis",
    decision: dict | None = None,
):
    context_calls = []

    query_ctx = SimpleNamespace(
        intent_category=intent_category,
        response_style="brief",
        response_mode=response_mode,
        profile_data={"name": "Ahmet"},
        profile_context="PROFILE",
        merged_memory="MERGED MEMORY",
        memory_hits=1,
        intel_context={},
        intel_context_text="INTEL",
        response_policy="POLICY",
        memory_preview=("memory",),
        intel_preview=("intel",),
    )

    def fake_build_query_context(*args, **kwargs):
        context_calls.append({"args": args, "kwargs": kwargs})
        return query_ctx

    query_ctx.context_calls = context_calls
    monkeypatch.setattr(action_route, "build_query_context", fake_build_query_context)
    monkeypatch.setattr(
        action_route,
        "build_proactive_briefing",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("proactive brief should not build when action intel is disabled")),
    )
    def fake_build_market_decision(**kwargs):
        assert kwargs["latest_events"] == []
        assert kwargs["intel_context"] == {}
        return SimpleNamespace(as_dict=lambda: dict(decision or {"active": False}))

    monkeypatch.setattr(action_route, "build_market_decision", fake_build_market_decision)
    monkeypatch.setattr(
        action_route,
        "collect_tool_evidence",
        lambda *args, **kwargs: SimpleNamespace(selected_tool="tool", text="TOOL", has_data=False),
    )
    return query_ctx


def test_action_normal_model_path_enforces_reply_before_persistence(monkeypatch, action_audit_path):
    services = _FakeServices()
    query_ctx = _patch_action_context(monkeypatch, response_mode="decision", decision={"active": True, "summary": "karar"})

    def fake_enforce_decision_reply(*, decision, reply, strict):
        services.order.append("enforce")
        assert reply == "raw model reply"
        assert strict is True
        return "enforced reply"

    def fake_append_state_message(services_arg, **kwargs):
        assert services_arg is services
        services.order.append(f"state:{kwargs['role']}")

    def fake_record_state_decision(services_arg, **kwargs):
        assert services_arg is services
        services.order.append("record_decision")

    monkeypatch.setattr(action_route, "enforce_decision_reply", fake_enforce_decision_reply)
    monkeypatch.setattr(action_route, "append_state_message", fake_append_state_message)
    monkeypatch.setattr(action_route, "record_state_decision", fake_record_state_decision)

    out = action_route.action(ActionRequest(text="normal action", workspace="ws", model="m1"), _FakeRequest(), services)

    assert out.reply == "enforced reply"
    assert out.status == "ok"
    assert out.metrics["action_boundary_version"] == "v0"
    assert out.metrics["boundary_decision"] == "direct"
    assert out.metrics["agent_contract_version"] == "v0"
    assert out.metrics["execution_mode"] == "direct"
    assert out.metrics["task_type"] == "general_action"
    assert out.raw["execution_contract"]["task_type"] == "general_action"
    assert out.metrics["agent_result_report_version"] == "v0"
    assert out.metrics["result_outcome"] == "executed"
    assert out.metrics["verification_status"] == "passed"
    assert "bounded_loop_version" not in out.metrics
    assert out.raw["agent_result_report"]["outcome"] == "executed"
    assert out.raw["agent_result_report"]["audit"]["audit_logged"] is True
    assert "bounded_agent_loop" not in out.raw
    assert out.metrics["action_external_intel_enabled"] is False
    assert out.metrics["audit_logged"] is True
    assert out.metrics["proactive_brief"] == {}
    assert out.metrics["explainability"]["briefing"] == ""
    assert out.metrics["explainability"]["intel"] == []
    assert services.latest_events_calls == 0
    assert query_ctx.context_calls[0]["kwargs"]["include_intel"] is False
    assert len(services.model.calls) == 1
    assert services.agent_mode.calls == []
    model_call = services.model.calls[0]
    assert model_call["kwargs"]["workspace"] == "ws"
    assert model_call["kwargs"]["model"] == "m1"
    assert model_call["kwargs"]["memory_context"] == ""
    assert model_call["kwargs"]["response_style"] == "brief"
    assert model_call["kwargs"]["route_name"] == "action"
    assert "Proaktif brief" not in model_call["kwargs"]["profile_context"]
    assert "Sorguya ilgili intel" not in model_call["kwargs"]["profile_context"]
    assert "INTEL" not in model_call["kwargs"]["profile_context"]
    assert "BRIEF" not in model_call["kwargs"]["profile_context"]
    assert "Karar notu" in model_call["args"][0]

    assert services.order.index("model") < services.order.index("enforce")
    assert services.order.index("enforce") < services.order.index("chat:user")
    assert services.order.index("chat:user") < services.order.index("chat:assistant")
    assert services.order.index("chat:assistant") < services.order.index("state:assistant")
    assert services.order.index("state:assistant") < services.order.index("record_decision")
    assert services.order.index("record_decision") < services.order.index("sync_profile")
    assert services.order.index("sync_profile") < services.order.index("append_conversation")
    assert services.chat_store.appended[1]["text"] == "enforced reply"
    events = _read_audit_events(action_audit_path)
    assert len(events) == 1
    assert events[0]["result"]["status"] == "ok"
    assert events[0]["boundary"]["decision"] == "direct"
    assert events[0]["execution_contract"]["task_type"] == "general_action"


def test_action_blocked_boundary_short_circuits_before_session_and_model(monkeypatch, action_audit_path):
    services = _FakeServices()
    monkeypatch.setattr(
        action_route,
        "build_query_context",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("context should not build")),
    )

    out = action_route.action(ActionRequest(text="rm -rf .ayex"), _FakeRequest(), services)

    assert out.status == "blocked"
    assert out.source == "action_boundary"
    assert out.metrics["boundary_decision"] == "blocked"
    assert out.metrics["action_scope"] == "shell.destructive"
    assert out.metrics["approval_possible"] is False
    assert out.metrics["agent_contract_version"] == "v0"
    assert out.metrics["execution_mode"] == "blocked"
    assert out.metrics["task_type"] == "shell.destructive"
    assert out.metrics["audit_logged"] is True
    assert out.metrics["agent_result_report_version"] == "v0"
    assert out.metrics["result_outcome"] == "blocked"
    assert out.metrics["verification_status"] == "skipped"
    assert out.raw["agent_result_report"]["outcome"] == "blocked"
    assert out.raw["agent_result_report"]["steps_completed"] == ["blocked_before_execution"]
    assert out.raw["execution_contract"]["execution_mode"] == "blocked"
    assert out.metrics["approval_contract_version"] == "v1"
    assert out.metrics["approval_required"] is False
    assert out.metrics["approval_possible"] is False
    assert "approval_text_sha256" not in out.metrics
    assert services.order == ["guard"]
    assert services.chat_store.appended == []
    assert services.model.calls == []
    assert services.agent_mode.calls == []
    events = _read_audit_events(action_audit_path)
    assert len(events) == 1
    assert events[0]["result"]["status"] == "blocked"
    assert events[0]["boundary"]["decision"] == "blocked"
    assert events[0]["execution_contract"]["execution_mode"] == "blocked"


def test_action_approved_true_does_not_bypass_blocked_boundary(monkeypatch, action_audit_path):
    services = _FakeServices()
    monkeypatch.setattr(
        action_route,
        "build_query_context",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("context should not build")),
    )

    out = action_route.action(ActionRequest(text="rm -rf .ayex", approved=True), _FakeRequest(), services)

    assert out.status == "blocked"
    assert out.source == "action_boundary"
    assert out.metrics["boundary_decision"] == "blocked"
    assert out.metrics["approval_possible"] is False
    assert out.metrics["audit_logged"] is True
    assert out.raw["execution_contract"]["execution_mode"] == "blocked"
    assert out.raw["agent_result_report"]["audit"]["audit_logged"] is True
    assert services.order == ["guard"]
    assert services.chat_store.appended == []
    assert services.model.calls == []
    assert services.agent_mode.calls == []
    events = _read_audit_events(action_audit_path)
    assert len(events) == 1
    assert events[0]["request"]["approved"] is True
    assert events[0]["result"]["status"] == "blocked"


def test_action_confirmation_required_short_circuits_without_approval(monkeypatch, action_audit_path):
    services = _FakeServices()
    monkeypatch.setattr(
        action_route,
        "build_query_context",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("context should not build")),
    )

    text = ".venv/bin/python scripts/update_ayex_project_state.py --apply --current-focus test"
    out = action_route.action(
        ActionRequest(text=text),
        _FakeRequest(),
        services,
    )

    assert out.status == "requires_approval"
    assert out.source == "action_boundary"
    assert out.metrics["boundary_decision"] == "confirmation_required"
    assert out.metrics["requires_confirmation"] is True
    assert out.metrics["action_scope"] == "project_state.update"
    assert out.metrics["approval_contract_version"] == "v1"
    assert out.metrics["approval_required"] is True
    assert out.metrics["approval_method"] == "resubmit_exact_request_with_approval_id"
    assert out.metrics["approval_id"].startswith("appr_")
    assert out.metrics["approval_text_sha256"] == hashlib.sha256(text.encode("utf-8")).hexdigest()
    assert out.metrics["approval_scope"] == "project_state.update"
    assert out.metrics["approval_risk"] == "approval"
    assert out.metrics["approval_expires_at"]
    assert out.metrics["approval_single_use"] is True
    assert out.metrics["approval_warning"]
    assert out.metrics["agent_contract_version"] == "v0"
    assert out.metrics["execution_mode"] == "approval_required"
    assert out.metrics["task_type"] == "project_state.update"
    assert out.metrics["touched_files"] == [".ayex/state.db"]
    assert out.metrics["state_domains_touched"] == ["project_state"]
    assert out.metrics["audit_logged"] is True
    assert out.metrics["agent_result_report_version"] == "v0"
    assert out.metrics["result_outcome"] == "approval_required"
    assert out.metrics["verification_status"] == "not_run"
    assert out.raw["agent_result_report"]["outcome"] == "approval_required"
    assert "approved=true" in out.raw["agent_result_report"]["next_steps"][0]
    assert out.raw["execution_contract"]["task_type"] == "project_state.update"
    assert out.raw["execution_contract"]["approval"]["required"] is True
    assert services.order == ["guard"]
    assert services.chat_store.appended == []
    assert services.model.calls == []
    assert services.agent_mode.calls == []
    events = _read_audit_events(action_audit_path)
    assert len(events) == 1
    assert events[0]["result"]["status"] == "requires_approval"
    assert events[0]["approval"]["required"] is True
    assert events[0]["approval"]["approval_version"] == "v1"
    assert events[0]["approval"]["approval_id"].startswith("appr_")
    assert events[0]["approval"]["approval_text_sha256"] == hashlib.sha256(text.encode("utf-8")).hexdigest()


def test_action_confirmation_required_with_approval_proceeds(monkeypatch, action_audit_path):
    services = _FakeServices()
    _patch_action_context(monkeypatch)

    out = action_route.action(
        ActionRequest(
            text=".venv/bin/python scripts/update_ayex_project_state.py --apply --current-focus test",
            approved=True,
        ),
        _FakeRequest(),
        services,
    )

    assert out.status == "ok"
    assert out.metrics["boundary_decision"] == "confirmation_required"
    assert out.metrics["requires_confirmation"] is True
    assert out.metrics["action_scope"] == "project_state.update"
    assert out.metrics["agent_contract_version"] == "v0"
    assert out.metrics["execution_mode"] == "approval_required"
    assert out.metrics["task_type"] == "project_state.update"
    assert out.metrics["audit_logged"] is True
    assert out.metrics["agent_result_report_version"] == "v0"
    assert out.metrics["result_outcome"] == "executed"
    assert out.metrics["verification_status"] == "passed"
    assert out.metrics["approval_mode"] == "legacy_approved_true"
    assert out.raw["execution_contract"]["approval"]["approved"] is True
    assert out.raw["agent_result_report"]["audit"]["audit_logged"] is True
    assert "approval_contract_version" not in out.metrics
    assert len(services.model.calls) == 1
    events = _read_audit_events(action_audit_path)
    assert len(events) == 1
    assert events[0]["request"]["approved"] is True
    assert events[0]["approval"]["required"] is True
    assert events[0]["result"]["status"] == "ok"


def test_action_valid_approval_id_proceeds(monkeypatch, action_audit_path):
    services = _FakeServices()
    _patch_action_context(monkeypatch)
    text = ".venv/bin/python scripts/update_ayex_project_state.py --apply --current-focus test"
    first = action_route.action(ActionRequest(text=text), _FakeRequest(), services)
    approval_id = first.metrics["approval_id"]

    out = action_route.action(ActionRequest(text=text, approval_id=approval_id), _FakeRequest(), services)

    assert out.status == "ok"
    assert out.metrics["approval_contract_version"] == "v1"
    assert out.metrics["approval_validated"] is True
    assert out.metrics["approval_id"] == approval_id
    assert out.metrics["approval_status"] == "used"
    assert out.raw["execution_contract"]["approval"]["approved"] is True
    assert out.raw["agent_result_report"]["approval"]["validated"] is True
    assert out.raw["agent_result_report"]["approval"]["approval_id"] == approval_id
    events = _read_audit_events(action_audit_path)
    assert events[-1]["approval"]["approval_id"] == approval_id
    assert events[-1]["approval"]["approval_validated"] is True


def test_action_invalid_approval_id_does_not_proceed(monkeypatch):
    services = _FakeServices()
    monkeypatch.setattr(
        action_route,
        "build_query_context",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("context should not build")),
    )
    text = ".venv/bin/python scripts/update_ayex_project_state.py --apply --current-focus test"

    out = action_route.action(ActionRequest(text=text, approval_id="appr_missing"), _FakeRequest(), services)

    assert out.status == "requires_approval"
    assert out.metrics["approval_contract_version"] == "v1"
    assert out.metrics["approval_validated"] is False
    assert out.metrics["approval_failure_reason"] == "approval_not_found"
    assert services.model.calls == []


def test_action_expired_approval_id_does_not_proceed(monkeypatch):
    services = _FakeServices()
    monkeypatch.setattr(
        action_route,
        "build_query_context",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("context should not build")),
    )
    text = ".venv/bin/python scripts/update_ayex_project_state.py --apply --current-focus test"
    first = action_route.action(ActionRequest(text=text), _FakeRequest(), services)
    approval_id = first.metrics["approval_id"]
    future = datetime.now(timezone.utc) + timedelta(minutes=20)
    monkeypatch.setattr(approval_store, "utc_now", lambda: future)

    out = action_route.action(ActionRequest(text=text, approval_id=approval_id), _FakeRequest(), services)

    assert out.status == "requires_approval"
    assert out.metrics["approval_validated"] is False
    assert out.metrics["approval_failure_reason"] == "approval_expired"
    assert services.model.calls == []


def test_action_agent_task_path_uses_agent_final(monkeypatch):
    services = _FakeServices()
    _patch_action_context(monkeypatch, intent_category="agent_task", response_mode="analysis")

    out = action_route.action(ActionRequest(text="agent task", workspace="repo", model="m2"), _FakeRequest(), services)

    assert out.reply == "agent final reply"
    assert out.source == "agent_mode"
    assert services.model.calls == []
    assert len(services.agent_mode.calls) == 1
    agent_call = services.agent_mode.calls[0]
    assert agent_call["text"] == "agent task"
    assert agent_call["workspace"] == "repo"
    assert agent_call["model"] == "m2"
    assert agent_call["memory_context"] == "MERGED MEMORY"
    assert agent_call["response_style"] == "brief"
    assert "POLICY" in agent_call["profile_context"]
    assert "Proaktif brief" not in agent_call["profile_context"]
    assert "Sorguya ilgili intel" not in agent_call["profile_context"]


def test_action_explicit_tool_evidence_still_reaches_model_input(monkeypatch):
    services = _FakeServices()
    _patch_action_context(monkeypatch)
    monkeypatch.setattr(
        action_route,
        "collect_tool_evidence",
        lambda *args, **kwargs: SimpleNamespace(selected_tool="web.fetch", text="EXPLICIT TOOL EVIDENCE", has_data=True),
    )

    out = action_route.action(ActionRequest(text="fetch url https://example.com"), _FakeRequest(), services)

    assert out.status == "ok"
    assert services.order.count("tool_event") == 1
    assert len(services.model.calls) == 1
    assert "Tool kaniti:\nEXPLICIT TOOL EVIDENCE" in services.model.calls[0]["args"][0]
    assert out.metrics["tool"] == "web.fetch"
    assert out.metrics["action_external_intel_enabled"] is False


def test_action_bounded_loop_trigger_returns_aggregate_without_model(monkeypatch, action_audit_path):
    services = _FakeServices()
    monkeypatch.setattr(
        action_route,
        "build_query_context",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("context should not build")),
    )

    out = action_route.action(
        ActionRequest(text="bounded loop .venv/bin/python scripts/suggest_ayex_project_state_update.py --summary test"),
        _FakeRequest(),
        services,
    )

    assert out.status == "ok"
    assert out.source == "bounded_agent_loop"
    assert out.metrics["bounded_loop_version"] == "v0"
    assert out.metrics["bounded_loop_enabled"] is True
    assert out.metrics["bounded_loop_status"] == "completed"
    assert out.metrics["bounded_loop_steps_planned"] == 3
    assert out.metrics["bounded_loop_steps_completed"] == 3
    assert out.metrics["artifact_verification_version"] == "v0"
    assert out.metrics["verification_evidence_count"] > 0
    assert "file_exists" in out.metrics["verification_evidence_types"]
    assert out.metrics["executor_version"] == "v0"
    assert out.metrics["executor_operations"] == []
    assert out.metrics["executor_statuses"] == []
    assert out.raw["bounded_agent_loop"]["status"] == "completed"
    assert len(out.raw["bounded_agent_loop"]["steps"]) == 3
    assert out.raw["bounded_agent_loop"]["artifact_verification"]["artifact_verification_version"] == "v0"
    assert out.raw["agent_result_report"]["audit"]["audit_logged"] is True
    assert services.order == ["guard"]
    assert services.model.calls == []
    events = _read_audit_events(action_audit_path)
    assert len(events) == 4


def test_action_bounded_loop_blocked_request_has_no_steps(monkeypatch):
    services = _FakeServices()
    monkeypatch.setattr(
        action_route,
        "build_query_context",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("context should not build")),
    )

    out = action_route.action(ActionRequest(text="bounded loop rm -rf .ayex"), _FakeRequest(), services)

    assert out.status == "blocked"
    assert out.metrics["bounded_loop_status"] == "blocked"
    assert out.metrics["bounded_loop_steps_planned"] == 0
    assert out.metrics["verification_evidence_count"] == 0
    assert out.raw["bounded_agent_loop"]["steps"] == []
    assert services.order == ["guard"]


def test_action_bounded_loop_executor_blocked_maps_top_level_status(monkeypatch):
    services = _FakeServices()
    monkeypatch.setattr(
        action_route,
        "build_query_context",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("context should not build")),
    )

    out = action_route.action(ActionRequest(text="bounded loop read file .env"), _FakeRequest(), services)

    assert out.status == "blocked"
    assert out.metrics["ok"] is False
    assert out.metrics["bounded_loop_status"] == "blocked"
    assert out.metrics["executor_statuses"] == ["blocked"]
    assert out.raw["bounded_agent_loop"]["status"] == "blocked"
    assert out.raw["agent_result_report"]["outcome"] == "blocked"
    assert "TOKEN" not in str(out.raw)
    assert services.order == ["guard"]


def test_action_bounded_loop_approval_required_stops_before_execution(monkeypatch):
    services = _FakeServices()
    monkeypatch.setattr(
        action_route,
        "build_query_context",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("context should not build")),
    )

    out = action_route.action(
        ActionRequest(text="bounded loop .venv/bin/python scripts/update_ayex_project_state.py --apply --current-focus test"),
        _FakeRequest(),
        services,
    )

    assert out.status == "requires_approval"
    assert out.metrics["bounded_loop_status"] == "approval_required"
    assert out.metrics["bounded_loop_steps_completed"] == 0
    assert out.metrics["verification_evidence_count"] == 0
    assert out.raw["bounded_agent_loop"]["steps"] == []
    assert out.metrics["approval_contract_version"] == "v1"
    assert out.metrics["approval_id"].startswith("appr_")
    assert services.order == ["guard"]


def test_action_audit_write_failure_does_not_break_action(monkeypatch):
    services = _FakeServices()
    _patch_action_context(monkeypatch)
    monkeypatch.setattr(
        action_route,
        "append_action_audit_event",
        lambda *args, **kwargs: (_ for _ in ()).throw(OSError("audit path unavailable")),
    )

    out = action_route.action(ActionRequest(text="normal action"), _FakeRequest(), services)

    assert out.status == "ok"
    assert out.metrics["audit_logged"] is False
    assert "audit path unavailable" in out.metrics["audit_log_error"]
    assert out.metrics["agent_result_report_version"] == "v0"
    assert out.raw["agent_result_report"]["audit"]["audit_logged"] is False
    assert len(services.model.calls) == 1


def test_action_guard_failure_short_circuits_before_session_and_model(monkeypatch):
    services = _FakeServices(guard_ok=False)
    monkeypatch.setattr(
        action_route.TurnOrchestrator,
        "run_action_model",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("orchestrator should not run")),
    )

    out = action_route.action(ActionRequest(text="blocked"), _FakeRequest(), services)

    assert out.status == "error"
    assert out.source == "guard"
    assert out.metrics["guard"] is True
    assert services.order == ["guard"]
    assert services.chat_store.appended == []
    assert services.model.calls == []
    assert services.agent_mode.calls == []


def test_action_duplicate_response_short_circuits_before_model(monkeypatch):
    services = _FakeServices(
        duplicate_response={
            "text": "cached reply",
            "metrics": {
                "ok": True,
                "token_budget": 11,
                "context_messages": 3,
                "memory_hits": 2,
                "used_model": "cached-model",
                "model_locked": True,
            },
        }
    )
    monkeypatch.setattr(
        action_route.TurnOrchestrator,
        "run_action_model",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("orchestrator should not run")),
    )

    out = action_route.action(ActionRequest(text="repeat", session_id="s-dup"), _FakeRequest(), services)

    assert out.reply == "cached reply"
    assert out.metrics["cache_hit"] is True
    assert out.metrics["used_model"] == "cached-model"
    assert [row["role"] for row in services.chat_store.appended] == ["user", "assistant"]
    assert services.order == ["guard", "ensure_session", "dedup", "chat:user", "chat:assistant"]
    assert services.model.calls == []
    assert services.agent_mode.calls == []
