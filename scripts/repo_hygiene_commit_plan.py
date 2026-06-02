#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import repo_hygiene_inventory


COMMIT_PLAN_VERSION = "v0"
GROUP_ORDER = (
    "patch_core_runtime",
    "patch_core_tests",
    "patch_tools_scripts",
    "restore_runtime",
    "restore_tests",
    "restore_tools_scripts",
    "operator_runtime",
    "operator_tests",
    "repo_hygiene_tools",
    "repo_hygiene_docs",
    "docs_checkpoints",
    "frontend",
    "cleanup_review",
    "local_ayex_runtime_data",
    "unknown_review",
)
REVIEW_ONLY_GROUPS = {"cleanup_review", "local_ayex_runtime_data", "unknown_review"}


def build_commit_plan(
    *,
    project_root: str | Path = ".",
    group: str = "",
    include_review_only: bool = True,
    limit_per_group: int = 50,
    inventory_data: dict | None = None,
) -> dict:
    root = Path(project_root)
    inventory = inventory_data or repo_hygiene_inventory.build_inventory(project_root=project_root, limit=100000)
    repo_level_warnings = _repo_level_warnings(root)
    items = list(inventory.get("items") or [])
    grouped = _group_items(items)
    groups = [
        _build_group(group_name, grouped.get(group_name, []), limit_per_group=limit_per_group)
        for group_name in GROUP_ORDER
        if grouped.get(group_name)
    ]
    if group:
        groups = [item for item in groups if item["group_name"] == group]
    if not include_review_only:
        groups = [item for item in groups if item["group_name"] not in REVIEW_ONLY_GROUPS]

    summary = {
        "changed_count": int(inventory.get("changed_count") or len(items)),
        "group_count": len(groups),
        "commit_candidate_count": sum(int(item.get("commit_candidate_count") or 0) for item in groups),
        "review_required_count": sum(int(item.get("review_required_count") or 0) for item in groups),
        "high_risk_group_count": sum(1 for item in groups if item.get("risk") == "high"),
        "repo_level_warning_count": len(repo_level_warnings),
    }
    return {
        "ok": bool(inventory.get("ok", True)),
        "read_only": True,
        "commit_plan_version": COMMIT_PLAN_VERSION,
        "summary": summary,
        "repo_level_warnings": repo_level_warnings,
        "groups": groups,
        "next_steps": [
            "Review all warning-bearing files before staging.",
            "Keep runtime changes and docs-only checkpoints in separate commits when practical.",
            "Run focused tests for each selected group before manual staging.",
            "Resolve or explicitly defer the known repo-wide diff check issue.",
        ],
    }


def render_table(data: dict) -> str:
    summary = _dict(data.get("summary"))
    lines = [
        "Repo Hygiene Commit Plan",
        f"Changed files: {summary.get('changed_count', 0)}",
        f"Commit candidates: {summary.get('commit_candidate_count', 0)}",
        f"Review required: {summary.get('review_required_count', 0)}",
        f"Repo warnings: {summary.get('repo_level_warning_count', 0)}",
        "",
    ]
    warnings = data.get("repo_level_warnings") or []
    if warnings:
        lines.append("Repo-level warnings:")
        for warning in warnings:
            lines.append(f"- {warning}")
        lines.append("")
    lines.append("Groups:")
    for index, item in enumerate(data.get("groups") or [], start=1):
        verify = "; ".join(item.get("verification_suggestion") or [])
        lines.extend(
            [
                (
                    f"{index}. {item.get('group_name')} | risk={item.get('risk')} "
                    f"| files={len(item.get('files') or [])} "
                    f"| review={item.get('review_required_count', 0)}"
                ),
                f"   commit: {item.get('suggested_commit_message')}",
                f"   verify: {verify or '-'}",
            ]
        )
    review_only = [item["group_name"] for item in data.get("groups") or [] if item.get("group_name") in REVIEW_ONLY_GROUPS]
    if review_only:
        lines.extend(["", "Review-only:"])
        lines.extend(f"- {name}" for name in review_only)
    return "\n".join(lines)


def render_json(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Read-only AYEX-IA repo hygiene commit grouping plan.")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--group", choices=GROUP_ORDER, default="")
    parser.add_argument("--include-review-only", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--limit-per-group", type=int, default=50)
    parser.add_argument("--project-root", default=".")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    data = build_commit_plan(
        project_root=args.project_root,
        group=args.group,
        include_review_only=args.include_review_only,
        limit_per_group=args.limit_per_group,
    )
    print(render_json(data) if args.json else render_table(data))
    return 0


def _group_items(items: list[dict]) -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = {name: [] for name in GROUP_ORDER}
    for item in items:
        group_name = _plan_group_for_item(item)
        grouped.setdefault(group_name, []).append(item)
    return grouped


def _plan_group_for_item(item: dict) -> str:
    path = str(item.get("path") or "")
    status = str(item.get("status") or "")
    area = str(item.get("area") or "")
    suggested = str(item.get("suggested_group") or "")
    lower = path.lower()
    name = Path(path).name.lower()

    if area == "ayex" or suggested == "local_ayex_runtime_data":
        return "local_ayex_runtime_data"
    if status == "deleted":
        return "cleanup_review"
    if area == "docs":
        if name.startswith("repo-hygiene"):
            return "repo_hygiene_docs"
        return "docs_checkpoints"
    if area == "frontend":
        return "frontend"
    if area == "scripts":
        if name.startswith("repo_hygiene_"):
            return "repo_hygiene_tools"
        if "operator" in name:
            return "operator_runtime"
        if any(marker in name for marker in ("restore", "recovery")):
            return "restore_tools_scripts"
        if "patch" in name:
            return "patch_tools_scripts"
        return "unknown_review"
    if area == "backend/tests":
        if "repo_hygiene" in name or "operator" in name:
            return "operator_tests"
        if any(marker in lower for marker in ("restore", "recovery", "backup")):
            return "restore_tests"
        if "patch" in lower or "approval" in lower or "action" in lower:
            return "patch_core_tests"
        return "unknown_review"
    if area == "backend/src":
        if any(marker in lower for marker in ("restore", "recovery", "patch_backup")):
            return "restore_runtime"
        if "operator" in lower:
            return "operator_runtime"
        if any(marker in lower for marker in ("patch_", "approval", "action", "boundary", "execution_contract", "audit_log", "result_report")):
            return "patch_core_runtime"
        return "unknown_review"
    return "unknown_review"


def _build_group(group_name: str, items: list[dict], *, limit_per_group: int) -> dict:
    risk = _group_risk(group_name, items)
    warnings = _group_warnings(group_name, items)
    limited_files = [str(item.get("path") or "") for item in items[: max(0, int(limit_per_group))]]
    if len(items) > len(limited_files):
        warnings.append(f"files_truncated:{len(items) - len(limited_files)}")
    return {
        "group_name": group_name,
        "priority": _group_priority(group_name),
        "risk": risk,
        "commit_candidate_count": sum(1 for item in items if item.get("commit_candidate") is True),
        "review_required_count": sum(1 for item in items if item.get("commit_warning")),
        "warnings": warnings,
        "suggested_commit_message": _suggested_commit_message(group_name),
        "prerequisites": _group_prerequisites(group_name),
        "verification_suggestion": _verification_suggestion(group_name),
        "files": limited_files,
    }


def _group_risk(group_name: str, items: list[dict]) -> str:
    if group_name == "local_ayex_runtime_data":
        return "special"
    risks = {str(item.get("risk") or "") for item in items}
    if "special" in risks:
        return "special"
    if group_name in {"patch_core_runtime", "restore_runtime"} or "high" in risks:
        return "high"
    if group_name in {"docs_checkpoints", "repo_hygiene_docs"}:
        return "low"
    return "medium"


def _group_priority(group_name: str) -> int:
    if group_name in {"local_ayex_runtime_data", "cleanup_review", "unknown_review"}:
        return 5
    if group_name in {"patch_core_runtime", "restore_runtime"}:
        return 1
    if group_name in {"patch_core_tests", "restore_tests", "patch_tools_scripts", "restore_tools_scripts"}:
        return 2
    if group_name in {"operator_runtime", "operator_tests", "repo_hygiene_tools"}:
        return 3
    return 4


def _group_warnings(group_name: str, items: list[dict]) -> list[str]:
    warnings = sorted({warning for item in items for warning in _split_warnings(item.get("commit_warning"))})
    if group_name in REVIEW_ONLY_GROUPS:
        warnings.append("review_only_group")
    if any(item.get("status") == "untracked" for item in items):
        warnings.append("contains_untracked_files")
    if any(item.get("status") == "deleted" for item in items):
        warnings.append("contains_deleted_files")
    return sorted(set(warnings))


def _suggested_commit_message(group_name: str) -> str:
    messages = {
        "patch_core_runtime": "Implement patch core runtime",
        "patch_core_tests": "Add patch core tests",
        "patch_tools_scripts": "Add patch tooling scripts",
        "restore_runtime": "Implement restore runtime helpers",
        "restore_tests": "Add restore and recovery tests",
        "restore_tools_scripts": "Add restore tooling scripts",
        "operator_runtime": "Add operator mode runtime tooling",
        "operator_tests": "Add operator and hygiene tests",
        "repo_hygiene_tools": "Add repo hygiene tooling",
        "repo_hygiene_docs": "Document repo hygiene plan",
        "docs_checkpoints": "Add implementation checkpoint docs",
        "frontend": "Update frontend surface",
        "cleanup_review": "Review cleanup and deletions",
        "local_ayex_runtime_data": "Review local AYEX runtime data",
        "unknown_review": "Review uncategorized working tree changes",
    }
    return messages.get(group_name, "Review working tree changes")


def _group_prerequisites(group_name: str) -> list[str]:
    base = ["review warnings before staging"]
    if group_name in {"patch_core_runtime", "restore_runtime"}:
        return base + ["pair with focused tests in a separate or adjacent commit"]
    if group_name == "local_ayex_runtime_data":
        return ["do not commit unless deliberately intended", "confirm no secrets or local runtime data"]
    if group_name == "cleanup_review":
        return ["confirm each deletion is intentional"]
    if group_name == "unknown_review":
        return ["manually classify before staging"]
    return base


def _verification_suggestion(group_name: str) -> list[str]:
    suggestions = {
        "patch_core_runtime": [".venv/bin/python -m pytest backend/tests/test_patch_apply.py backend/tests/test_patch_approval_binding.py -q"],
        "patch_core_tests": [".venv/bin/python -m pytest backend/tests/test_patch_apply.py backend/tests/test_patch_proposal.py -q"],
        "patch_tools_scripts": [".venv/bin/python -m pytest backend/tests/test_patch_apply_viewers.py backend/tests/test_patch_proposal_viewer.py -q"],
        "restore_runtime": [".venv/bin/python -m pytest backend/tests/test_patch_restore_cli.py backend/tests/test_patch_recovery_events.py -q"],
        "restore_tests": [".venv/bin/python -m pytest backend/tests/test_patch_restore_cli.py backend/tests/test_patch_restore_planner.py -q"],
        "restore_tools_scripts": [".venv/bin/python -m pytest backend/tests/test_patch_restore_cli.py backend/tests/test_patch_restore_planner.py -q"],
        "operator_runtime": [".venv/bin/python -m pytest backend/tests/test_operator_status.py -q"],
        "operator_tests": [".venv/bin/python -m pytest backend/tests/test_operator_status.py backend/tests/test_repo_hygiene_inventory.py -q"],
        "repo_hygiene_tools": [".venv/bin/python -m pytest backend/tests/test_repo_hygiene_inventory.py backend/tests/test_repo_hygiene_commit_plan.py -q"],
        "repo_hygiene_docs": [".venv/bin/python scripts/operator_status.py --include-integrity"],
        "docs_checkpoints": [".venv/bin/python scripts/operator_status.py --include-integrity"],
        "frontend": ["run the relevant frontend checks before staging"],
        "cleanup_review": ["git diff --name-status", "git diff --check"],
        "local_ayex_runtime_data": ["verify local runtime files remain unstaged"],
        "unknown_review": ["git status --short", "git diff --name-status"],
    }
    return suggestions.get(group_name, ["git diff --check"])


def _split_warnings(value: Any) -> list[str]:
    return [part for part in str(value or "").split(",") if part]


def _repo_level_warnings(project_root: Path) -> list[str]:
    try:
        result = subprocess.run(
            ["git", "-C", str(project_root), "diff", "--check"],
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return ["repo_wide_diff_check_unavailable"]
    if result.returncode == 0:
        return []
    details = _summarize_diff_check_output(result.stdout) or _summarize_diff_check_output(result.stderr)
    if details:
        return [f"repo_wide_diff_check_failed: {', '.join(details)}"]
    return ["repo_wide_diff_check_failed"]


def _summarize_diff_check_output(output: str) -> list[str]:
    details: list[str] = []
    for line in output.splitlines():
        summary = _safe_diff_check_line(line)
        if summary and summary not in details:
            details.append(summary)
        if len(details) >= 5:
            break
    return details


def _safe_diff_check_line(line: str) -> str:
    raw = line.strip()
    if not raw or raw.startswith("+") or raw.startswith("-") or raw.startswith("@@"):
        return ""
    parts = raw.split(":", 2)
    if len(parts) < 2:
        return "unknown"
    path = _safe_relative_path(parts[0])
    line_no = parts[1].strip()
    if line_no.isdigit():
        return f"{path}:{line_no}"
    return path


def _safe_relative_path(path: str) -> str:
    normalized = path.strip().strip('"').replace("\\", "/")
    if not normalized:
        return "unknown"
    if normalized.startswith(str(ROOT).replace("\\", "/")):
        normalized = normalized[len(str(ROOT).replace("\\", "/")) :].lstrip("/")
    while normalized.startswith("../"):
        normalized = normalized[3:]
    if normalized.startswith("/"):
        return Path(normalized).name or "unknown"
    return normalized


def _dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


if __name__ == "__main__":
    raise SystemExit(main())
