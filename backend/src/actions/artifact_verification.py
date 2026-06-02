from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any


ARTIFACT_VERIFICATION_VERSION = "v0"
REDACTED_PREVIEW = "[redacted artifact preview]"
SECRET_PATH_MARKERS = (".env", "token", "key", "password", "secret", "private key", "id_rsa", ".pem")
OUTSIDE_PROJECT_MARKERS = ("/etc/", "/var/", "/usr/", "/bin/", "/sbin/", "/private/")


def build_artifact_verification_plan(contract: dict, project_root: str | Path = ".") -> dict:
    task_type = str(contract.get("task_type") or "")
    plan = {
        "artifact_verification_version": ARTIFACT_VERIFICATION_VERSION,
        "task_type": task_type,
        "project_root": str(Path(project_root)),
        "watch_files": [],
        "path_checks": [],
        "output_markers": [],
    }
    if task_type in {"project_state.suggest", "project_state.update"}:
        plan["watch_files"].append(".ayex/state.db")
        if task_type == "project_state.suggest":
            plan["output_markers"].append("proposed_payload")
        else:
            plan["output_markers"].extend(["dry-run", "planned"])
    elif task_type in {"file_read", "file_list"}:
        target = _extract_requested_path(str(contract.get("task_text") or ""))
        plan["path_checks"].append(target or ".")
    elif task_type == "test_command":
        plan["output_markers"].extend(["passed", "failed", "error"])
    return plan


def collect_pre_artifacts(plan: dict) -> dict:
    return _collect_artifacts(plan, phase="pre")


def collect_post_artifacts(plan: dict) -> dict:
    return _collect_artifacts(plan, phase="post")


def verify_artifacts(pre: dict, post: dict, result: dict, contract: dict) -> dict:
    evidence: list[dict] = []
    checks: list[str] = []
    passed = True
    pre_hashes = _hashes_by_target(pre.get("evidence") or [])
    post_hashes = _hashes_by_target(post.get("evidence") or [])
    for target in sorted(set(pre_hashes) | set(post_hashes)):
        before = pre_hashes.get(target, "")
        after = post_hashes.get(target, "")
        changed = bool(before and after and before != after)
        evidence.append(
            {
                "type": "file_hash",
                "target": target,
                "before_sha256": before,
                "after_sha256": after,
                "changed": changed,
            }
        )
        evidence.append(
            {
                "type": "no_mutation_check",
                "target": target,
                "passed": not changed,
            }
        )
        checks.append(f"no_mutation:{target}")
        if changed:
            passed = False

    for item in list(pre.get("evidence") or []) + list(post.get("evidence") or []):
        if item.get("type") in {"file_exists", "path_scope"}:
            evidence.append(item)
            if item.get("safe") is False:
                passed = False

    output = str(result.get("output") or "")
    executor_operation = str(result.get("executor_operation") or "")
    for marker in post.get("plan", {}).get("output_markers") or []:
        present = detect_output_marker(output, str(marker))
        if output:
            evidence.append({"type": "output_marker", "marker": str(marker), "present": present})
            checks.append(f"output_marker:{marker}")
            if not present and str(marker) not in {"failed", "error"}:
                passed = False

    if executor_operation in {"pytest", "py_compile"} and result.get("exit_code") is not None:
        exit_code = result.get("exit_code")
        evidence.append({"type": "command_exit", "exit_code": exit_code})
        checks.append("command_exit")
        if executor_operation == "py_compile":
            evidence.append({"type": "compile_summary", "exit_code": exit_code})
        if exit_code != 0:
            passed = False
    if output:
        test_summary = _parse_test_summary(output) if executor_operation == "pytest" else {}
        if test_summary:
            evidence.append({"type": "test_summary", **test_summary})
        evidence.append({"type": "redacted_preview", "preview": _redacted_preview(output)})

    return {
        "artifact_verification_version": ARTIFACT_VERIFICATION_VERSION,
        "verification_status": "passed" if passed else "failed",
        "checks": checks,
        "evidence": evidence,
        "summary": summarize_artifact_evidence(evidence),
    }


def safe_project_path(path: str | Path, project_root: str | Path = ".") -> bool:
    raw = str(path or "")
    low = raw.lower()
    if any(marker in low for marker in SECRET_PATH_MARKERS):
        return False
    if any(low.startswith(marker) for marker in OUTSIDE_PROJECT_MARKERS):
        return False
    root = Path(project_root).resolve()
    candidate = Path(raw)
    if not candidate.is_absolute():
        candidate = root / candidate
    try:
        candidate.resolve().relative_to(root)
    except ValueError:
        return False
    return True


def hash_file(path: str | Path) -> str:
    target = Path(path)
    if not target.exists() or not target.is_file():
        return ""
    h = hashlib.sha256()
    with target.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def detect_output_marker(output: str, marker: str) -> bool:
    return str(marker or "").lower() in str(output or "").lower()


def summarize_artifact_evidence(evidence: list[dict]) -> dict:
    types = []
    for item in evidence:
        kind = str(item.get("type") or "")
        if kind and kind not in types:
            types.append(kind)
    return {
        "artifact_verification_version": ARTIFACT_VERIFICATION_VERSION,
        "verification_evidence_count": len(evidence),
        "verification_evidence_types": types,
    }


def _collect_artifacts(plan: dict, *, phase: str) -> dict:
    root = Path(plan.get("project_root") or ".").resolve()
    evidence: list[dict] = []
    for rel in plan.get("watch_files") or []:
        safe = safe_project_path(rel, root)
        target = root / rel
        exists = safe and target.exists()
        evidence.append({"type": "file_exists", "phase": phase, "target": rel, "exists": exists, "safe": safe})
        if safe and exists and target.is_file():
            evidence.append({"type": "file_hash", "phase": phase, "target": rel, "sha256": hash_file(target)})
    for rel in plan.get("path_checks") or []:
        safe = safe_project_path(rel, root)
        target = root / rel
        item: dict[str, Any] = {"type": "path_scope", "phase": phase, "target": rel, "safe": safe}
        if safe:
            item["exists"] = target.exists()
            if target.is_file():
                item["sha256"] = hash_file(target)
            elif target.is_dir():
                item["count"] = len(list(target.iterdir()))
        evidence.append(item)
    return {"artifact_verification_version": ARTIFACT_VERIFICATION_VERSION, "phase": phase, "plan": plan, "evidence": evidence}


def _hashes_by_target(evidence: list[dict]) -> dict[str, str]:
    return {str(item.get("target")): str(item.get("sha256") or "") for item in evidence if item.get("type") == "file_hash"}


def _extract_requested_path(text: str) -> str:
    low = str(text or "")
    for marker in ("read file", "list files", "cat ", "sed ", "head ", "tail ", "ls "):
        idx = low.lower().find(marker)
        if idx >= 0:
            rest = low[idx + len(marker) :].strip().split()
            return rest[0] if rest else "."
    return "."


def _parse_test_summary(output: str) -> dict:
    match = re.search(r"(\d+)\s+passed", output)
    if not match:
        return {}
    return {"passed": int(match.group(1))}


def _parse_compile_summary(output: str, exit_code) -> dict:
    if "py_compile" not in str(output) and exit_code is None:
        return {}
    return {"exit_code": exit_code}


def _redacted_preview(output: str, max_chars: int = 300) -> str:
    low = str(output or "").lower()
    if any(marker in low for marker in SECRET_PATH_MARKERS):
        return REDACTED_PREVIEW
    return str(output or "")[:max_chars]
