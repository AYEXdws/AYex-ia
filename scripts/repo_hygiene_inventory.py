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


INVENTORY_VERSION = "v0"
AREAS = ("docs", "backend/src", "backend/tests", "scripts", "frontend", "ayex", "other")
STATUSES = ("modified", "added", "deleted", "renamed", "untracked", "other")
RISK_LEVELS = ("high", "medium", "low", "special")
SECRET_PATH_MARKERS = (
    ".env",
    "secret",
    "token",
    "api_key",
    "password",
    "private",
    "id_rsa",
    ".pem",
    ".key",
    "credentials",
)


def build_inventory(
    *,
    project_root: str | Path = ".",
    area: str = "",
    status: str = "",
    limit: int = 200,
    include_risk: bool = True,
) -> dict:
    root = Path(project_root)
    lines, git_error = _git_status_lines(root)
    diff_name_status_available, diff_name_status_count = _git_diff_name_status_summary(root)
    if git_error:
        return {
            "ok": False,
            "read_only": True,
            "inventory_version": INVENTORY_VERSION,
            "changed_count": 0,
            "summary": _empty_summary(),
            "items": [],
            "git_error": git_error,
            "diff_name_status_available": diff_name_status_available,
            "diff_name_status_count": diff_name_status_count,
        }

    items = [classify_change(line, include_risk=include_risk) for line in lines]
    filtered = filter_items(items, area=area, status=status)
    limited = filtered[: max(0, int(limit))]
    return {
        "ok": True,
        "read_only": True,
        "inventory_version": INVENTORY_VERSION,
        "changed_count": len(filtered),
        "summary": summarize_items(filtered),
        "items": limited,
        "diff_name_status_available": diff_name_status_available,
        "diff_name_status_count": diff_name_status_count,
    }


def classify_change(line: str, *, include_risk: bool = True) -> dict:
    raw_status = line[:2] if len(line) >= 2 else line
    path = _git_status_path(line)
    status = _git_status_category(raw_status)
    area = classify_area(path)
    secret_path = is_secret_path(path)
    risk = classify_risk(path, area=area, secret_path=secret_path) if include_risk else ""
    suggested_group = classify_suggested_group(path, area=area)
    commit_candidate, warning = classify_commit_candidate(
        path,
        status=status,
        area=area,
        secret_path=secret_path,
    )
    return {
        "path": path,
        "git_status_raw": raw_status,
        "status": status,
        "area": area,
        "risk": risk,
        "suggested_group": suggested_group,
        "commit_candidate": commit_candidate,
        "commit_warning": warning,
    }


def filter_items(items: list[dict], *, area: str = "", status: str = "") -> list[dict]:
    out = []
    for item in items:
        if area and item.get("area") != area:
            continue
        if status and item.get("status") != status:
            continue
        out.append(item)
    return out


def summarize_items(items: list[dict]) -> dict:
    return {
        "by_status": _count_by(items, "status", STATUSES),
        "by_area": _count_by(items, "area", AREAS),
        "by_risk": _count_by(items, "risk", RISK_LEVELS),
        "by_suggested_group": _count_dynamic(items, "suggested_group"),
        "commit_candidate_count": sum(1 for item in items if item.get("commit_candidate") is True),
        "review_required_count": sum(1 for item in items if item.get("commit_warning")),
    }


def render_table(data: dict) -> str:
    summary = _dict(data.get("summary"))
    lines = ["Repo Hygiene Inventory"]
    if not data.get("ok"):
        lines.append(f"Git status unavailable: {data.get('git_error') or 'unknown'}")
        return "\n".join(lines)

    lines.extend(
        [
            f"Changed files: {data.get('changed_count', 0)}",
            f"Commit candidates: {summary.get('commit_candidate_count', 0)}",
            f"Review required: {summary.get('review_required_count', 0)}",
            "",
            "By area:",
        ]
    )
    for area, count in _dict(summary.get("by_area")).items():
        if count:
            lines.append(f"- {area}: {count}")
    lines.extend(["", "Suggested groups:"])
    for group, count in _dict(summary.get("by_suggested_group")).items():
        if count:
            lines.append(f"- {group}: {count}")
    lines.extend(["", f"{'STATUS':10} {'AREA':13} {'RISK':7} {'CANDIDATE':9} {'GROUP':26} {'PATH':42} WARNING"])
    for item in data.get("items") or []:
        lines.append(
            f"{_clip(item.get('status'), 10):10} "
            f"{_clip(item.get('area'), 13):13} "
            f"{_clip(item.get('risk'), 7):7} "
            f"{'yes' if item.get('commit_candidate') else 'no':9} "
            f"{_clip(item.get('suggested_group'), 26):26} "
            f"{_clip(item.get('path'), 42):42} "
            f"{item.get('commit_warning') or ''}"
        )
    return "\n".join(lines)


def render_json(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Read-only AYEX-IA repo hygiene changed-file inventory.")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--area", choices=AREAS, default="")
    parser.add_argument("--status", choices=STATUSES, default="")
    parser.add_argument("--limit", type=int, default=200)
    parser.add_argument("--include-risk", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--project-root", default=".")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    data = build_inventory(
        project_root=args.project_root,
        area=args.area,
        status=args.status,
        limit=args.limit,
        include_risk=args.include_risk,
    )
    print(render_json(data) if args.json else render_table(data))
    return 0


def classify_area(path: str) -> str:
    if path.startswith("docs/"):
        return "docs"
    if path.startswith("backend/src/"):
        return "backend/src"
    if path.startswith("backend/tests/"):
        return "backend/tests"
    if path.startswith("scripts/"):
        return "scripts"
    if path.startswith("frontend/"):
        return "frontend"
    if path.startswith(".ayex/"):
        return "ayex"
    return "other"


def classify_risk(path: str, *, area: str, secret_path: bool) -> str:
    if secret_path or area == "ayex":
        return "special"
    if area == "docs":
        return "low"
    if area == "backend/src":
        return "high"
    if area in {"backend/tests", "scripts", "frontend"}:
        return "medium"
    return "medium"


def classify_suggested_group(path: str, *, area: str) -> str:
    lower = path.lower()
    name = Path(path).name.lower()
    if area == "ayex":
        return "local_ayex_runtime_data"
    if area == "docs":
        if name.startswith("repo-hygiene"):
            return "repo_hygiene_docs"
        return "docs_checkpoints"
    if area == "backend/src":
        if any(marker in lower for marker in ("restore", "recovery", "patch_backup")):
            return "restore_runtime"
        if any(marker in lower for marker in ("patch_", "approval", "action", "boundary", "execution_contract", "audit_log", "result_report")):
            return "patch_core_runtime"
        if "operator" in lower:
            return "operator_runtime"
        return "unknown_review"
    if area == "backend/tests":
        if "repo_hygiene" in name or "operator" in name:
            return "operator_tests"
        if any(marker in lower for marker in ("restore", "recovery", "backup")):
            return "restore_tests"
        if any(marker in lower for marker in ("patch", "approval", "action")):
            return "patch_core_tests"
        return "unknown_review"
    if area == "scripts":
        if "operator" in name:
            return "operator_runtime"
        if "repo_hygiene" in name:
            return "unknown_review"
        if any(marker in name for marker in ("patch", "restore", "recovery")):
            return "patch_tools_scripts"
        return "unknown_review"
    if area == "frontend":
        return "frontend"
    return "unknown_review"


def classify_commit_candidate(path: str, *, status: str, area: str, secret_path: bool) -> tuple[bool, str]:
    warnings: list[str] = []
    if secret_path:
        warnings.append("secret_path_review_required")
    if area == "ayex":
        warnings.append("ayex_runtime_data_review_required")
    if status == "deleted":
        warnings.append("deleted_file_review_required")
    if status == "untracked":
        warnings.append("untracked_review_required")

    if secret_path or area == "ayex" or status == "deleted":
        return False, ",".join(warnings)
    if status == "untracked" and not _allowed_untracked_candidate(path):
        return False, ",".join(warnings)
    if status == "other":
        warnings.append("status_review_required")
        return False, ",".join(warnings)
    return True, ",".join(warnings)


def is_secret_path(path: str) -> bool:
    lower = path.lower()
    return any(marker in lower for marker in SECRET_PATH_MARKERS)


def _allowed_untracked_candidate(path: str) -> bool:
    name = Path(path).name
    if path.startswith("docs/") and name.endswith(".md"):
        return True
    if path.startswith("scripts/") and name.endswith(".py"):
        return True
    if path.startswith("backend/tests/test_") and name.endswith(".py"):
        return True
    return False


def _git_status_lines(root: Path) -> tuple[list[str], str]:
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "status", "--porcelain=v1"],
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return [], "git_status_unavailable"
    if result.returncode != 0:
        return [], "git_status_unavailable"
    return [line for line in result.stdout.splitlines() if line.strip()], ""


def _git_diff_name_status_summary(root: Path) -> tuple[bool, int]:
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "diff", "--name-status"],
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return False, 0
    if result.returncode != 0:
        return False, 0
    return True, sum(1 for line in result.stdout.splitlines() if line.strip())


def _git_status_category(raw_status: str) -> str:
    if raw_status == "??":
        return "untracked"
    if "R" in raw_status:
        return "renamed"
    if "D" in raw_status:
        return "deleted"
    if "A" in raw_status:
        return "added"
    if "M" in raw_status:
        return "modified"
    return "other"


def _git_status_path(line: str) -> str:
    raw = line[3:] if len(line) > 3 else ""
    if " -> " in raw:
        raw = raw.split(" -> ", 1)[1]
    return raw.strip().strip('"')


def _empty_summary() -> dict:
    return {
        "by_status": {key: 0 for key in STATUSES},
        "by_area": {key: 0 for key in AREAS},
        "by_risk": {key: 0 for key in RISK_LEVELS},
        "by_suggested_group": {},
        "commit_candidate_count": 0,
        "review_required_count": 0,
    }


def _count_by(items: list[dict], key: str, known_values: tuple[str, ...]) -> dict:
    counts = {value: 0 for value in known_values}
    for item in items:
        value = str(item.get(key) or "")
        if value in counts:
            counts[value] += 1
    return counts


def _count_dynamic(items: list[dict], key: str) -> dict:
    counts: dict[str, int] = {}
    for item in items:
        value = str(item.get(key) or "unknown_review")
        counts[value] = counts.get(value, 0) + 1
    return dict(sorted(counts.items(), key=lambda pair: (-pair[1], pair[0])))


def _dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _clip(value: Any, limit: int) -> str:
    raw = str(value or "")
    if len(raw) <= limit:
        return raw
    return raw[: max(0, limit - 1)] + "…"


if __name__ == "__main__":
    raise SystemExit(main())
