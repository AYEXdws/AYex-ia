from __future__ import annotations

import subprocess

from backend.src.actions import bounded_executor
from backend.src.actions.bounded_executor import (
    parse_bounded_executor_request,
    redact_and_cap_output,
    run_bounded_executor,
)


def test_py_compile_allowed_for_explicit_python_file(tmp_path):
    target = tmp_path / "sample.py"
    target.write_text("x = 1\n", encoding="utf-8")

    request = parse_bounded_executor_request("bounded loop py_compile sample.py")
    out = run_bounded_executor(request, project_root=tmp_path)

    assert out["status"] == "ok"
    assert out["operation"] == "py_compile"
    assert out["target"] == "sample.py"
    assert out["exit_code"] == 0
    assert out["command"][1] == "-c"
    assert "compile(source" in out["command"][2]
    assert not (tmp_path / "__pycache__").exists()


def test_py_compile_rejects_non_python_target(tmp_path):
    target = tmp_path / "README.md"
    target.write_text("# docs\n", encoding="utf-8")

    request = parse_bounded_executor_request("bounded loop py_compile README.md")
    out = run_bounded_executor(request, project_root=tmp_path)

    assert out["status"] == "blocked"
    assert out["blocked_reason"] == "py_compile_requires_python_file"


def test_pytest_allowed_for_explicit_test_file(tmp_path):
    test_file = tmp_path / "backend/tests/test_sample.py"
    test_file.parent.mkdir(parents=True)
    test_file.write_text("def test_ok():\n    assert True\n", encoding="utf-8")

    request = parse_bounded_executor_request("bounded loop pytest backend/tests/test_sample.py -q")
    out = run_bounded_executor(request, project_root=tmp_path)

    assert out["status"] == "ok"
    assert out["operation"] == "pytest"
    assert out["target"] == "backend/tests/test_sample.py"
    assert out["exit_code"] == 0


def test_pytest_allowed_for_explicit_selector(tmp_path):
    test_file = tmp_path / "backend/tests/test_sample.py"
    test_file.parent.mkdir(parents=True)
    test_file.write_text(
        "def test_ok():\n    assert True\n\ndef test_other():\n    assert True\n",
        encoding="utf-8",
    )

    request = parse_bounded_executor_request("bounded loop pytest backend/tests/test_sample.py::test_ok -q")
    out = run_bounded_executor(request, project_root=tmp_path)

    assert out["status"] == "ok"
    assert out["operation"] == "pytest"
    assert out["target"] == "backend/tests/test_sample.py::test_ok"
    assert out["exit_code"] == 0


def test_pytest_rejects_no_target():
    request = parse_bounded_executor_request("bounded loop pytest -q")

    assert request["status"] == "blocked"
    assert request["blocked_reason"] == "pytest_requires_explicit_test_file_or_selector"


def test_pytest_rejects_broad_directory_target():
    request = parse_bounded_executor_request("bounded loop pytest backend/tests -q")

    assert request["status"] == "blocked"
    assert request["blocked_reason"] == "pytest_requires_explicit_test_file_or_selector"


def test_file_read_returns_capped_preview_hash_and_size(tmp_path):
    target = tmp_path / "docs/readme.md"
    target.parent.mkdir()
    target.write_text("hello\n", encoding="utf-8")

    request = parse_bounded_executor_request("bounded loop read file docs/readme.md")
    out = run_bounded_executor(request, project_root=tmp_path)

    assert out["status"] == "ok"
    assert out["operation"] == "file_read"
    assert out["stdout_preview"] == "hello"
    assert out["artifacts"]["file_exists"] is True
    assert len(out["artifacts"]["file_sha256"]) == 64
    assert out["artifacts"]["file_size"] == 6


def test_file_read_rejects_env_file(tmp_path):
    (tmp_path / ".env").write_text("TOKEN=secret\n", encoding="utf-8")

    request = parse_bounded_executor_request("bounded loop read file .env")
    out = run_bounded_executor(request, project_root=tmp_path)

    assert out["status"] == "blocked"
    assert out["blocked_reason"] == "secret_path_rejected"
    assert out["stdout_preview"] == ""


def test_file_read_rejects_outside_project_path(tmp_path):
    request = parse_bounded_executor_request("bounded loop read file /etc/passwd")
    out = run_bounded_executor(request, project_root=tmp_path)

    assert out["status"] == "blocked"
    assert out["blocked_reason"] == "outside_project_root_rejected"


def test_file_list_returns_capped_entries(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "a.md").write_text("a", encoding="utf-8")
    (docs / "b.md").write_text("b", encoding="utf-8")
    (docs / ".env").write_text("SECRET=1", encoding="utf-8")

    request = parse_bounded_executor_request("bounded loop list files docs/")
    out = run_bounded_executor(request, project_root=tmp_path)

    assert out["status"] == "ok"
    assert out["operation"] == "file_list"
    assert out["artifacts"]["entry_count"] == 2
    assert out["artifacts"]["entries_preview"] == ["docs/a.md", "docs/b.md"]
    assert ".env" not in out["stdout_preview"]


def test_file_list_rejects_outside_project_path(tmp_path):
    request = parse_bounded_executor_request("bounded loop list files /etc")
    out = run_bounded_executor(request, project_root=tmp_path)

    assert out["status"] == "blocked"
    assert out["blocked_reason"] == "outside_project_root_rejected"


def test_output_redaction_removes_sensitive_lines():
    out = redact_and_cap_output("ok\nOPENAI_API_KEY=abc\npassword: nope\n")

    assert out["text"] == "ok\n[redacted line]\n[redacted line]"
    assert out["redaction"]["applied"] is True
    assert "api_key" in out["redaction"]["reasons"]
    assert "password" in out["redaction"]["reasons"]


def test_shell_injection_rejected():
    request = parse_bounded_executor_request("bounded loop py_compile sample.py; rm -rf .ayex")

    assert request["status"] == "blocked"
    assert request["blocked_reason"] == "shell_metacharacters_rejected"


def test_timeout_handled_safely(monkeypatch, tmp_path):
    target = tmp_path / "sample.py"
    target.write_text("x = 1\n", encoding="utf-8")

    def fake_run(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd=kwargs.get("args") or args[0], timeout=10, output="TOKEN=abc", stderr="late")

    monkeypatch.setattr(bounded_executor.subprocess, "run", fake_run)
    request = parse_bounded_executor_request("bounded loop py_compile sample.py")
    out = run_bounded_executor(request, project_root=tmp_path)

    assert out["status"] == "error"
    assert out["blocked_reason"] == "command_timeout"
    assert out["redaction"]["applied"] is True
    assert "token" in out["redaction"]["reasons"]
