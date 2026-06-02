from __future__ import annotations

from backend.src.actions.boundary import classify_action_boundary
from backend.src.actions.execution_contract import build_agent_execution_contract


def _contract(text: str, *, approved: bool = False) -> dict:
    boundary = classify_action_boundary(text=text, approved=approved)
    return build_agent_execution_contract(text=text, boundary=boundary, approved=approved)


def test_project_state_suggestion_creates_direct_safe_contract():
    out = _contract(".venv/bin/python scripts/suggest_ayex_project_state_update.py --summary test")

    assert out["agent_contract_version"] == "v0"
    assert out["task_type"] == "project_state.suggest"
    assert out["execution_mode"] == "direct"
    assert out["touches"]["state_domains"] == ("project_state",)
    assert out["touches"]["files"] == ()
    assert out["allowed_tools"] == ("scripts/suggest_ayex_project_state_update.py",)
    assert "confirm_no_state_mutation" in out["verification_plan"]


def test_project_state_apply_creates_approval_required_contract_touching_state_db():
    out = _contract(".venv/bin/python scripts/update_ayex_project_state.py --apply --current-focus test")

    assert out["task_type"] == "project_state.update"
    assert out["execution_mode"] == "approval_required"
    assert out["approval"]["required"] is True
    assert out["approval"]["method"] == "repeat_exact_request_with_approved_true"
    assert out["touches"]["files"] == (".ayex/state.db",)
    assert out["touches"]["state_domains"] == ("project_state",)
    assert "confirm_exactly_one_AYEX-IA_project_row" in out["verification_plan"]


def test_pytest_and_py_compile_create_direct_test_command_contracts():
    pytest_contract = _contract(".venv/bin/python -m pytest backend/tests/test_action_route.py -q")
    compile_contract = _contract(".venv/bin/python -m py_compile backend/src/routes/action.py")

    assert pytest_contract["task_type"] == "test_command"
    assert pytest_contract["execution_mode"] == "direct"
    assert "check_command_exit_code" in pytest_contract["verification_plan"]
    assert pytest_contract["allowed_tools"] == ("pytest",)
    assert compile_contract["task_type"] == "test_command"
    assert compile_contract["allowed_tools"] == ("python -m py_compile",)


def test_file_write_creates_approval_required_contract():
    out = _contract("write file docs/new.md")

    assert out["task_type"] == "file_write"
    assert out["execution_mode"] == "approval_required"
    assert out["approval"]["required"] is True
    assert out["touches"]["files"] == ("project_files",)


def test_destructive_shell_creates_blocked_contract():
    out = _contract("rm -rf .ayex")

    assert out["task_type"] == "shell.destructive"
    assert out["execution_mode"] == "blocked"
    assert out["approval"]["required"] is False
    assert "confirm_no_execution_occurred" in out["verification_plan"]
    assert "blocked_actions_must_not_be_executed_or_approved" in out["risk_notes"]


def test_future_device_social_and_financial_actions_are_blocked_contracts():
    device = _contract("turn on bluetooth on my iphone")
    social = _contract("post to social: AYEX update")
    financial = _contract("buy crypto with my account")

    assert device["task_type"] == "device_action"
    assert device["execution_mode"] == "blocked"
    assert device["touches"]["devices"] == ("device",)
    assert social["task_type"] == "social_action"
    assert social["execution_mode"] == "blocked"
    assert social["touches"]["external_services"] == ("social_platform",)
    assert financial["task_type"] == "financial_action"
    assert financial["execution_mode"] == "blocked"
    assert financial["touches"]["external_services"] == ("financial_service",)


def test_personal_planning_contract_is_not_project_only():
    out = _contract("plan my week and list the personal priorities")

    assert out["task_type"] == "planning"
    assert out["execution_mode"] == "direct"
    assert out["allowed_tools"] == ("model",)
    assert out["touches"]["state_domains"] == ()
    assert "produce_plan_or_proposal_only" in out["intended_steps"]
