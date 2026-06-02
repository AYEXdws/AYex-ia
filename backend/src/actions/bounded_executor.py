from __future__ import annotations

import hashlib
import shlex
import subprocess
import sys
import time
from pathlib import Path


EXECUTOR_VERSION = "v0"
OUTPUT_LIMIT = 8192
READ_LIMIT = 20_000
LIST_LIMIT = 100
SECRET_MARKERS = (
    ".env",
    "secret",
    "token",
    "api_key",
    "apikey",
    "password",
    "private",
    "id_rsa",
    ".pem",
    ".key",
    "credentials",
    "authorization",
    "bearer",
)
SHELL_METACHARS = (";", "&&", "|", ">", "<", "`", "$(")


def parse_bounded_executor_request(text: str) -> dict | None:
    raw = str(text or "").strip()
    low = raw.lower()
    if not raw:
        return None
    if any(marker in raw for marker in SHELL_METACHARS):
        return _request_blocked("shell_metacharacters_rejected")
    try:
        tokens = shlex.split(raw)
    except ValueError:
        return _request_blocked("unparseable_request")
    lowered = [token.lower() for token in tokens]

    if "py_compile" in lowered:
        idx = lowered.index("py_compile")
        target = _single_target_after(tokens, idx)
        if not target:
            return _request_blocked("py_compile_requires_single_target")
        return {"operation": "py_compile", "target": target}

    if "pytest" in lowered:
        idx = lowered.index("pytest")
        target = _single_pytest_target_after(tokens, idx)
        if not target:
            return _request_blocked("pytest_requires_explicit_test_file_or_selector")
        return {"operation": "pytest", "target": target, "quiet": "-q" in lowered}

    if "read file" in low:
        target = _target_after_phrase(raw, "read file")
        if not target:
            return _request_blocked("read_file_requires_single_target")
        return {"operation": "file_read", "target": target}

    if "list files" in low:
        target = _target_after_phrase(raw, "list files") or "."
        return {"operation": "file_list", "target": target}

    return None


def run_bounded_executor(request: dict | None, project_root: str | Path = ".") -> dict:
    if not request:
        return _result(operation="", status="skipped", blocked_reason="no_supported_executor_intent")
    if request.get("status") == "blocked":
        return _result(operation="", status="blocked", blocked_reason=str(request.get("blocked_reason") or "blocked"))

    operation = str(request.get("operation") or "")
    target = str(request.get("target") or "")
    if operation == "py_compile":
        return _run_py_compile(target, project_root)
    if operation == "pytest":
        return _run_pytest(target, project_root, quiet=bool(request.get("quiet", True)))
    if operation == "file_read":
        return _read_file(target, project_root)
    if operation == "file_list":
        return _list_files(target, project_root)
    return _result(operation=operation, status="skipped", target=target, blocked_reason="unsupported_operation")


def safe_resolve_project_path(path: str | Path, project_root: str | Path):
    root = Path(project_root).resolve()
    raw = str(path or "")
    if _is_secret_path(raw):
        return None, "secret_path_rejected"
    target = Path(raw)
    if not target.is_absolute():
        target = root / target
    resolved = target.resolve()
    try:
        resolved.relative_to(root)
    except ValueError:
        return None, "outside_project_root_rejected"
    return resolved, ""


def redact_and_cap_output(text: str, limit: int = OUTPUT_LIMIT) -> dict:
    raw = str(text or "")
    redacted_lines = []
    reasons = []
    for line in raw.splitlines():
        low = line.lower()
        matched = [marker for marker in SECRET_MARKERS if marker in low]
        if matched:
            redacted_lines.append("[redacted line]")
            reasons.extend(matched)
        else:
            redacted_lines.append(line)
    redacted = "\n".join(redacted_lines)
    truncated = len(redacted) > limit
    return {
        "text": redacted[:limit],
        "truncated": truncated,
        "redaction": {
            "applied": bool(reasons),
            "reasons": sorted(set(reasons)),
        },
    }


def _run_py_compile(target: str, project_root: str | Path) -> dict:
    resolved, reason = safe_resolve_project_path(target, project_root)
    if reason:
        return _result(operation="py_compile", status="blocked", target=target, blocked_reason=reason)
    if not str(resolved).endswith(".py"):
        return _result(operation="py_compile", status="blocked", target=target, blocked_reason="py_compile_requires_python_file")
    if not resolved.exists() or not resolved.is_file():
        return _result(operation="py_compile", status="error", target=target, blocked_reason="target_file_not_found")
    rel = str(resolved.relative_to(Path(project_root).resolve()))
    return _run_command(
        operation="py_compile",
        target=rel,
        command=[
            sys.executable,
            "-c",
            "import sys, tokenize; path=sys.argv[1]; fh=tokenize.open(path); source=fh.read(); fh.close(); compile(source, path, 'exec')",
            rel,
        ],
        timeout=10,
        project_root=project_root,
    )


def _run_pytest(target: str, project_root: str | Path, *, quiet: bool) -> dict:
    selector_path = target.split("::", 1)[0]
    resolved, reason = safe_resolve_project_path(selector_path, project_root)
    if reason:
        return _result(operation="pytest", status="blocked", target=target, blocked_reason=reason)
    if not str(resolved).endswith(".py"):
        return _result(operation="pytest", status="blocked", target=target, blocked_reason="pytest_requires_explicit_python_test_file")
    rel = str(resolved.relative_to(Path(project_root).resolve()))
    if not (Path(rel).name.startswith("test_") or "/tests/" in f"/{rel}"):
        return _result(operation="pytest", status="blocked", target=target, blocked_reason="pytest_target_must_be_focused_test_file")
    final_target = rel + ("::" + target.split("::", 1)[1] if "::" in target else "")
    command = [sys.executable, "-m", "pytest", final_target]
    if quiet:
        command.append("-q")
    return _run_command(operation="pytest", target=final_target, command=command, timeout=30, project_root=project_root)


def _read_file(target: str, project_root: str | Path) -> dict:
    resolved, reason = safe_resolve_project_path(target, project_root)
    if reason:
        return _result(operation="file_read", status="blocked", target=target, blocked_reason=reason)
    if not resolved.exists() or not resolved.is_file():
        return _result(operation="file_read", status="error", target=target, blocked_reason="target_file_not_found")
    raw = resolved.read_bytes()
    preview = redact_and_cap_output(raw[:READ_LIMIT].decode("utf-8", errors="replace"), limit=OUTPUT_LIMIT)
    rel = str(resolved.relative_to(Path(project_root).resolve()))
    return _result(
        operation="file_read",
        status="ok",
        target=rel,
        stdout_preview=preview["text"],
        output_truncated=preview["truncated"] or len(raw) > READ_LIMIT,
        artifacts={"file_exists": True, "file_sha256": _hash_bytes(raw), "file_size": len(raw)},
        redaction=preview["redaction"],
    )


def _list_files(target: str, project_root: str | Path) -> dict:
    resolved, reason = safe_resolve_project_path(target, project_root)
    if reason:
        return _result(operation="file_list", status="blocked", target=target, blocked_reason=reason)
    if not resolved.exists() or not resolved.is_dir():
        return _result(operation="file_list", status="error", target=target, blocked_reason="target_directory_not_found")
    root = Path(project_root).resolve()
    entries = []
    for child in sorted(resolved.iterdir(), key=lambda item: item.name):
        rel = str(child.resolve().relative_to(root))
        if _is_secret_path(rel):
            continue
        entries.append(rel + ("/" if child.is_dir() else ""))
    preview = entries[:LIST_LIMIT]
    return _result(
        operation="file_list",
        status="ok",
        target=str(resolved.relative_to(root)),
        stdout_preview="\n".join(preview),
        output_truncated=len(entries) > LIST_LIMIT,
        artifacts={"entry_count": len(entries), "entries_preview": preview},
    )


def _run_command(*, operation: str, target: str, command: list[str], timeout: int, project_root: str | Path) -> dict:
    start = time.monotonic()
    try:
        completed = subprocess.run(
            command,
            cwd=str(Path(project_root).resolve()),
            timeout=timeout,
            capture_output=True,
            text=True,
            shell=False,
        )
    except subprocess.TimeoutExpired as exc:
        duration_ms = int((time.monotonic() - start) * 1000)
        stdout = redact_and_cap_output(exc.stdout or "")
        stderr = redact_and_cap_output(exc.stderr or "")
        return _result(
            operation=operation,
            status="error",
            target=target,
            command=command,
            exit_code=None,
            stdout_preview=stdout["text"],
            stderr_preview=stderr["text"],
            output_truncated=stdout["truncated"] or stderr["truncated"],
            duration_ms=duration_ms,
            blocked_reason="command_timeout",
            redaction=_merge_redaction(stdout["redaction"], stderr["redaction"]),
        )
    duration_ms = int((time.monotonic() - start) * 1000)
    stdout = redact_and_cap_output(completed.stdout or "")
    stderr = redact_and_cap_output(completed.stderr or "")
    return _result(
        operation=operation,
        status="ok" if completed.returncode == 0 else "error",
        target=target,
        command=command,
        exit_code=completed.returncode,
        stdout_preview=stdout["text"],
        stderr_preview=stderr["text"],
        output_truncated=stdout["truncated"] or stderr["truncated"],
        duration_ms=duration_ms,
        redaction=_merge_redaction(stdout["redaction"], stderr["redaction"]),
    )


def _result(
    *,
    operation: str,
    status: str,
    ok: bool | None = None,
    target: str = "",
    command: list[str] | None = None,
    exit_code=None,
    stdout_preview: str = "",
    stderr_preview: str = "",
    output_truncated: bool = False,
    duration_ms: int = 0,
    artifacts: dict | None = None,
    blocked_reason: str = "",
    redaction: dict | None = None,
) -> dict:
    return {
        "executor_version": EXECUTOR_VERSION,
        "operation": operation,
        "status": status,
        "ok": status == "ok" if ok is None else bool(ok),
        "target": target,
        "command": list(command or []),
        "exit_code": exit_code,
        "stdout_preview": stdout_preview,
        "stderr_preview": stderr_preview,
        "output_truncated": bool(output_truncated),
        "duration_ms": duration_ms,
        "artifacts": dict(artifacts or {}),
        "blocked_reason": blocked_reason,
        "redaction": redaction or {"applied": False, "reasons": []},
    }


def _request_blocked(reason: str) -> dict:
    return {"status": "blocked", "blocked_reason": reason}


def _single_target_after(tokens: list[str], idx: int) -> str:
    candidates = [token for token in tokens[idx + 1 :] if not token.startswith("-")]
    return candidates[0] if len(candidates) == 1 else ""


def _single_pytest_target_after(tokens: list[str], idx: int) -> str:
    candidates = [token for token in tokens[idx + 1 :] if not token.startswith("-")]
    if len(candidates) != 1:
        return ""
    target = candidates[0]
    path = target.split("::", 1)[0]
    if not path.endswith(".py"):
        return ""
    return target


def _target_after_phrase(raw: str, phrase: str) -> str:
    idx = raw.lower().find(phrase)
    if idx < 0:
        return ""
    rest = raw[idx + len(phrase) :].strip().split()
    return rest[0] if len(rest) == 1 else ""


def _is_secret_path(path: str) -> bool:
    low = str(path or "").lower()
    return any(marker in low for marker in SECRET_MARKERS)


def _hash_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _merge_redaction(left: dict, right: dict) -> dict:
    reasons = sorted(set(list(left.get("reasons") or []) + list(right.get("reasons") or [])))
    return {"applied": bool(left.get("applied") or right.get("applied")), "reasons": reasons}
