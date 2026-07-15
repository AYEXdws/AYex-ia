#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


OPERATOR_MODE_VERSION = "v0"
PATCH_CORE_CLOSED_CHECKPOINT = "patch-apply-v0-phase-3c3e-live-restore-aware-integrity-checkpoint.md"
OPERATOR_DESIGN_CHECKPOINT = "operator-mode-v0-design.md"


def build_operator_status(
    *,
    project_root: str | Path = ".",
    ayex_dir: str | Path | None = None,
    since: str = "7d",
    phase: str = "",
    include_integrity: bool = False,
) -> dict:
    root = Path(project_root)
    docs_dir = root / "docs"
    runtime_dir = Path(ayex_dir) if ayex_dir is not None else root / ".ayex"
    data_sources: list[dict] = []
    recent_activity: list[dict] = []
    completed_milestones: list[str] = []
    open_risks: list[str] = []
    blocked_items = [
        "write_capable_operator_mode",
        "automatic_restore",
        "hidden_patch_apply",
    ]
    next_actions = [
        "Integrate patch/apply/recovery/integrity state.",
        "Add git/docs checkpoint summarization.",
        "Add read-only operator panel after CLI stabilizes.",
    ]

    docs_summary = _docs_summary(docs_dir)
    checkpoint_names = _doc_names(docs_dir)
    if checkpoint_names:
        data_sources.append({"name": "docs_checkpoints", "available": True, "count": docs_summary["checkpoint_count"]})
        recent_activity.extend({"type": "checkpoint", "summary": item["summary"]} for item in docs_summary["recent_checkpoints"][:5])
    else:
        data_sources.append({"name": "docs_checkpoints", "available": False, "count": 0})
        open_risks.append("docs_checkpoints_missing")

    write_core_state = "unknown"
    if PATCH_CORE_CLOSED_CHECKPOINT in checkpoint_names:
        write_core_state = "closed_core"
        completed_milestones.append("patch_apply_backup_restore_integrity_closed_core")
    elif any(name.startswith("patch-apply-v0") for name in checkpoint_names):
        write_core_state = "partial"

    if OPERATOR_DESIGN_CHECKPOINT in checkpoint_names:
        completed_milestones.append("operator_mode_v0_design")

    ayex_sources = _ayex_source_counts(runtime_dir)
    data_sources.extend(ayex_sources)
    for source in ayex_sources:
        if source["available"] and source["count"]:
            recent_activity.append({"type": "ayex_log", "summary": f"{source['name']} has {source['count']} record(s)."})

    git_summary = _git_status_summary(root)
    data_sources.append({"name": "git_status", "available": git_summary["available"], "count": git_summary["changed_count"]})
    if not git_summary["available"]:
        open_risks.append("git_status_unavailable")
    elif git_summary["changed_count"] > 0:
        top_area = git_summary["top_areas"][0] if git_summary["top_areas"] else {"area": "other", "count": 0}
        recent_activity.append({"type": "git", "summary": f"Git working tree dirty: {git_summary['changed_count']} changed file(s); top area {top_area['area']}={top_area['count']}."})
    if git_summary["changed_count"] > 100:
        open_risks.append("large_working_tree_change_set")

    integrity = {"checked": False, "status": "not_checked"}
    if include_integrity:
        integrity = _run_integrity(root)
        if integrity["status"] == "critical":
            open_risks.append("integrity_critical")
        elif integrity["status"] == "warning":
            issue_count = int(integrity.get("issue_count") or 0)
            open_risks.append(f"integrity_warning:{issue_count}_issue(s)")
        elif integrity["status"] == "failed":
            open_risks.append(f"integrity_{integrity['status']}")
        if integrity.get("checked"):
            restored = int(integrity.get("intentionally_restored_count") or 0)
            issues = int(integrity.get("issue_count") or 0)
            recent_activity.append({"type": "integrity", "summary": f"Integrity checked: {integrity['status']}; restored targets={restored}; issues={issues}."})
            if integrity.get("status") == "ok" and integrity.get("restore_aware") is True:
                completed_milestones.append("restore_aware_integrity_verified")

    current_phase = phase or _infer_current_phase(checkpoint_names)
    confidence = _confidence(data_sources=data_sources, write_core_state=write_core_state, integrity=integrity)
    project_status = _project_status(open_risks=open_risks, integrity=integrity, write_core_state=write_core_state)

    return {
        "ok": True,
        "read_only": True,
        "operator_mode_version": OPERATOR_MODE_VERSION,
        "generated_at": _utc_now(),
        "project_status": project_status,
        "current_phase": current_phase,
        "phase_filter": phase,
        "since": since,
        "safety_state": "read_only",
        "write_core_state": write_core_state,
        "recent_activity": recent_activity[:20],
        "completed_milestones": completed_milestones,
        "open_risks": open_risks,
        "blocked_items": blocked_items,
        "next_recommended_actions": next_actions,
        "confidence": confidence,
        "data_sources": data_sources,
        "docs_summary": docs_summary,
        "git_summary": git_summary,
        "integrity": integrity,
    }


def render_table(data: dict) -> str:
    lines = [
        "AYEX-IA Operator Status",
        f"Project status: {data.get('project_status', 'unknown')}",
        f"Current phase: {data.get('current_phase', 'unknown')}",
        f"Safety state: {data.get('safety_state', 'read_only')}",
        f"Write core: {data.get('write_core_state', 'unknown')}",
    ]
    integrity = _dict(data.get("integrity"))
    if integrity.get("checked"):
        lines.extend(
            [
                f"Integrity: {integrity.get('status', 'unknown')}",
                f"Restored targets: {integrity.get('intentionally_restored_count', 0)}",
                f"Integrity issues: {integrity.get('issue_count', 0)}",
            ]
        )
    git_summary = _dict(data.get("git_summary"))
    docs_summary = _dict(data.get("docs_summary"))
    lines.extend(
        [
            f"Git state: {git_summary.get('working_tree_state', 'unknown')}",
            f"Changed files: {git_summary.get('changed_count', 0)}",
            f"Top areas: {_format_top_areas(git_summary.get('top_areas'))}",
            f"Latest checkpoint: {docs_summary.get('latest_checkpoint') or '-'}",
        ]
    )
    lines.extend(
        [
            f"Recent activity: {len(data.get('recent_activity') or [])} item(s)",
            f"Open risks: {len(data.get('open_risks') or [])} item(s)",
            "Next actions:",
        ]
    )
    for index, action in enumerate(data.get("next_recommended_actions") or [], start=1):
        lines.append(f"{index}. {action}")
    return "\n".join(lines)


def render_json(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Read-only AYEX-IA operator status.")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--since", default="7d")
    parser.add_argument("--include-integrity", action="store_true")
    parser.add_argument("--phase", default="")
    parser.add_argument("--project-root", default=".")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    data = build_operator_status(
        project_root=args.project_root,
        since=args.since,
        phase=args.phase,
        include_integrity=args.include_integrity,
    )
    print(render_json(data) if args.json else render_table(data))
    return 0


def _docs_summary(docs_dir: Path) -> dict:
    if not docs_dir.exists():
        return {
            "checkpoint_count": 0,
            "recent_checkpoints": [],
            "latest_checkpoint": "",
            "operator_design_present": False,
        }
    rows = []
    for path in docs_dir.glob("*.md"):
        if not path.is_file():
            continue
        rel = f"docs/{path.name}"
        kind = _doc_kind(path.name)
        rows.append(
            {
                "path": rel,
                "kind": kind,
                "phase_hint": _phase_hint(path.name),
                "summary": _doc_summary_text(path.name, kind),
                "_mtime": _mtime(path),
            }
        )
    visible = [{key: value for key, value in row.items() if key != "_mtime"} for row in sorted(rows, key=lambda item: (item["_mtime"], item["path"]), reverse=True)[:10]]
    latest = visible[0]["path"] if visible else ""
    return {
        "checkpoint_count": len(rows),
        "recent_checkpoints": visible,
        "latest_checkpoint": latest,
        "operator_design_present": any(Path(row["path"]).name == OPERATOR_DESIGN_CHECKPOINT for row in rows),
    }


def _doc_names(docs_dir: Path) -> list[str]:
    if not docs_dir.exists():
        return []
    return sorted(path.name for path in docs_dir.glob("*.md") if path.is_file())


def _ayex_source_counts(ayex_dir: Path) -> list[dict]:
    sources = [
        ("action_audit", ayex_dir / "action_audit.jsonl"),
        ("action_approvals", ayex_dir / "action_approvals.jsonl"),
        ("patch_apply_events", ayex_dir / "patch_apply_events.jsonl"),
        ("patch_recovery_events", ayex_dir / "patch_recovery_events.jsonl"),
    ]
    return [{"name": name, "available": path.exists(), "count": _jsonl_count(path)} for name, path in sources]


def _jsonl_count(path: Path) -> int:
    if not path.exists():
        return 0
    try:
        return sum(1 for line in path.read_text(encoding="utf-8").splitlines() if line.strip())
    except OSError:
        return 0


def _git_status_summary(project_root: Path) -> dict:
    try:
        result = subprocess.run(
            ["git", "-C", str(project_root), "status", "--porcelain"],
            check=False,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return _empty_git_summary(available=False, warning="git_status_unavailable")
    if result.returncode != 0:
        return _empty_git_summary(available=False, warning="git_status_unavailable")
    lines = [line for line in result.stdout.splitlines() if line.strip()]
    status_counts = {"modified": 0, "added": 0, "deleted": 0, "renamed": 0, "untracked": 0, "other": 0}
    area_counts: dict[str, int] = {}
    for line in lines:
        category = _git_status_category(line)
        status_counts[category] += 1
        area = _path_area(_git_status_path(line))
        area_counts[area] = area_counts.get(area, 0) + 1
    top_areas = [{"area": area, "count": count} for area, count in sorted(area_counts.items(), key=lambda item: (-item[1], item[0]))]
    return {
        "available": True,
        "changed_count": len(lines),
        "status_counts": status_counts,
        "top_areas": top_areas,
        "working_tree_state": "dirty" if lines else "clean",
        "warning": "",
    }


def _run_integrity(project_root: Path) -> dict:
    try:
        from scripts.check_patch_apply_integrity import build_integrity_data
    except Exception:
        return _empty_integrity(status="failed", checked=False)
    try:
        data = build_integrity_data(project_root=project_root, include_current_target_checks=True)
    except Exception:
        return _empty_integrity(status="failed", checked=False)
    summary = data.get("summary") if isinstance(data.get("summary"), dict) else {}
    issue_count = int(summary.get("issue_count") or 0)
    critical_count = int(summary.get("critical_count") or 0)
    warning_count = int(summary.get("warning_count") or 0)
    status = "ok"
    if critical_count:
        status = "critical"
    elif warning_count or issue_count:
        status = "warning"
    target_states = data.get("target_states") if isinstance(data.get("target_states"), list) else []
    return {
        "checked": True,
        "status": status,
        "restore_aware": bool(data.get("restore_aware", False)),
        "issue_count": issue_count,
        "critical_count": critical_count,
        "warning_count": warning_count,
        "target_hash_drift_count": int(summary.get("target_hash_drift_count") or 0),
        "intentionally_restored_count": int(summary.get("intentionally_restored_count") or 0),
        "target_state_counts": _target_state_counts(target_states),
    }


def _empty_integrity(*, status: str, checked: bool) -> dict:
    return {
        "checked": checked,
        "status": status,
        "restore_aware": False,
        "issue_count": 0,
        "critical_count": 0,
        "warning_count": 0,
        "target_hash_drift_count": 0,
        "intentionally_restored_count": 0,
        "target_state_counts": {"applied": 0, "restored": 0, "drift": 0, "unknown": 0},
    }


def _target_state_counts(target_states: list[dict]) -> dict:
    counts = {"applied": 0, "restored": 0, "drift": 0, "unknown": 0}
    for item in target_states:
        state = str(item.get("state") or "unknown")
        counts[state if state in counts else "unknown"] += 1
    return counts


def _infer_current_phase(checkpoint_names: list[str]) -> str:
    if OPERATOR_DESIGN_CHECKPOINT in checkpoint_names:
        return "operator_mode_v0"
    if PATCH_CORE_CLOSED_CHECKPOINT in checkpoint_names:
        return "patch_core_closed"
    return "unknown"


def _doc_kind(name: str) -> str:
    if "checkpoint" in name:
        return "checkpoint"
    if "design" in name:
        return "design"
    return "other"


def _phase_hint(name: str) -> str:
    stem = name.removesuffix(".md")
    for suffix in ("-checkpoint", "-design"):
        stem = stem.replace(suffix, "")
    return stem


def _doc_summary_text(name: str, kind: str) -> str:
    return f"{kind}: {name}"


def _mtime(path: Path) -> float:
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0


def _empty_git_summary(*, available: bool, warning: str) -> dict:
    return {
        "available": available,
        "changed_count": 0,
        "status_counts": {"modified": 0, "added": 0, "deleted": 0, "renamed": 0, "untracked": 0, "other": 0},
        "top_areas": [],
        "working_tree_state": "unknown",
        "warning": warning,
    }


def _git_status_category(line: str) -> str:
    code = line[:2]
    if code == "??":
        return "untracked"
    if "R" in code:
        return "renamed"
    if "D" in code:
        return "deleted"
    if "A" in code:
        return "added"
    if "M" in code:
        return "modified"
    return "other"


def _git_status_path(line: str) -> str:
    raw = line[3:] if len(line) > 3 else ""
    if " -> " in raw:
        raw = raw.split(" -> ", 1)[1]
    return raw.strip().strip('"')


def _path_area(path: str) -> str:
    if path.startswith("docs/"):
        return "docs"
    if path.startswith("scripts/"):
        return "scripts"
    if path.startswith("backend/tests/"):
        return "backend/tests"
    if path.startswith("backend/src/"):
        return "backend/src"
    if path.startswith("frontend/"):
        return "frontend"
    if path.startswith(".ayex/"):
        return ".ayex"
    return "other"


def _format_top_areas(value: Any) -> str:
    areas = value if isinstance(value, list) else []
    if not areas:
        return "-"
    return ", ".join(f"{item.get('area')}={item.get('count')}" for item in areas[:3])


def _confidence(*, data_sources: list[dict], write_core_state: str, integrity: dict) -> str:
    available = sum(1 for source in data_sources if source.get("available"))
    if write_core_state == "closed_core" and available >= 2 and integrity.get("status") not in {"critical", "failed"}:
        return "high"
    if available:
        return "medium"
    return "low"


def _project_status(*, open_risks: list[str], integrity: dict, write_core_state: str) -> str:
    if integrity.get("status") == "critical":
        return "critical"
    if integrity.get("status") in {"warning", "failed"}:
        return "warning"
    if write_core_state == "unknown":
        return "unknown"
    if open_risks:
        return "warning"
    return "stable"


def _dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


if __name__ == "__main__":
    raise SystemExit(main())
