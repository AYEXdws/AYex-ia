from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

from fastapi import APIRouter

from backend.src.actions.approval_store import count_pending_approvals
from backend.src.config.runtime_paths import RuntimePaths, resolve_runtime_paths
from backend.src.context_engine.review_queue import (
    MemoryReviewStatus,
    memory_review_queue_path,
    read_memory_review_queue_items,
    summarize_memory_review_queue_items,
)
from backend.src.schemas import OperatorStatusResponse

router = APIRouter()

PROJECT_ROOT = Path(__file__).resolve().parents[3]


@router.get("/operator/status", response_model=OperatorStatusResponse)
def operator_status() -> OperatorStatusResponse:
    """Read-only operator cockpit summary.

    This endpoint intentionally returns counts and safe metadata only. It never
    emits memory contents, credential values, raw .ayex payloads, diffs, or patch
    payloads.
    """
    runtime_paths = resolve_runtime_paths(default_data_dir=PROJECT_ROOT / ".ayex")
    base_status = _build_base_operator_status(runtime_paths.data_dir)
    git = _git_status_summary(PROJECT_ROOT)
    docs = dict(base_status.get("docs_summary") or {})
    runtime = _runtime_counts(runtime_paths)
    changed_entries = int(git.get("changed_count") or 0)
    memory_pending = int(runtime["memory_review_pending_count"])
    approvals = int(runtime["action_approval_count"])
    patch_proposals = int(runtime["patch_proposal_count"])
    system_health = _system_health_verdict(
        operator_project_status=str(base_status.get("project_status") or "unknown"),
        changed_entries=changed_entries,
        memory_pending=memory_pending,
        approvals=approvals,
    )
    meaning = _operator_meaning(
        system_health=system_health,
        changed_entries=changed_entries,
        memory_pending=memory_pending,
        approvals=approvals,
        patch_proposals=patch_proposals,
        audit_events=int(runtime["action_audit_count"]),
        apply_events=int(runtime["patch_apply_event_count"]),
        recovery_events=int(runtime["patch_recovery_event_count"]),
    )

    return OperatorStatusResponse(
        ok=True,
        read_only=True,
        branch=_git_branch(PROJECT_ROOT),
        changed_entries=changed_entries,
        backend_files=_count_files(PROJECT_ROOT / "backend" / "src", "*.py"),
        frontend_files=_count_files(PROJECT_ROOT / "frontend" / "src", "*"),
        docs_count=_count_files(PROJECT_ROOT / "docs", "*.md"),
        test_count=_count_files(PROJECT_ROOT / "backend" / "tests", "test_*.py"),
        ayex_metadata_count=_count_ayex_metadata_files(runtime_paths.data_dir),
        memory_review_queue_count=int(runtime["memory_review_queue_count"]),
        memory_review_pending_count=int(runtime["memory_review_pending_count"]),
        action_approval_count=int(runtime["action_approval_count"]),
        action_audit_count=int(runtime["action_audit_count"]),
        patch_proposal_count=int(runtime["patch_proposal_count"]),
        patch_apply_event_count=int(runtime["patch_apply_event_count"]),
        patch_recovery_event_count=int(runtime["patch_recovery_event_count"]),
        system_health_verdict=system_health,
        health_label=meaning["health_label"],
        health_reason=meaning["health_reason"],
        recommended_next_step=meaning["recommended_next_step"],
        risk_level=meaning["risk_level"],
        pending_summary=meaning["pending_summary"],
        git={
            "working_tree_state": git.get("working_tree_state", "unknown"),
            "status_counts": git.get("status_counts", {}),
            "top_areas": list(git.get("top_areas") or [])[:5],
        },
        docs={
            "checkpoint_count": int(docs.get("checkpoint_count") or 0),
            "latest_checkpoint": str(docs.get("latest_checkpoint") or ""),
            "operator_design_present": bool(docs.get("operator_design_present", False)),
        },
        operator={
            "project_status": str(base_status.get("project_status") or "unknown"),
            "current_phase": str(base_status.get("current_phase") or ""),
            "write_core_state": str(base_status.get("write_core_state") or "unknown"),
            "open_risk_count": len(list(base_status.get("open_risks") or [])),
            "confidence": str(base_status.get("confidence") or "unknown"),
        },
        runtime=runtime,
    )


def _build_base_operator_status(data_dir: Path) -> dict[str, Any]:
    try:
        from scripts.operator_status import build_operator_status

        return dict(
            build_operator_status(
                project_root=PROJECT_ROOT,
                ayex_dir=data_dir,
                include_integrity=False,
            )
        )
    except Exception:
        return {
            "project_status": "warning",
            "current_phase": "operator_status_api",
            "write_core_state": "unknown",
            "open_risks": ["operator_status_source_unavailable"],
            "confidence": "low",
            "git_summary": _git_status_summary(PROJECT_ROOT),
            "docs_summary": {
                "checkpoint_count": _count_files(PROJECT_ROOT / "docs", "*.md"),
                "latest_checkpoint": "",
                "operator_design_present": (PROJECT_ROOT / "docs" / "operator-mode-v0-design.md").exists(),
            },
        }


def _runtime_counts(runtime_paths: RuntimePaths | None = None) -> dict[str, int]:
    paths = runtime_paths or resolve_runtime_paths(default_data_dir=PROJECT_ROOT / ".ayex")
    queue_items, malformed_count, queue_exists = read_memory_review_queue_items(
        memory_review_queue_path(queue_path=paths.memory_review_queue_path)
    )
    queue_summary = summarize_memory_review_queue_items(
        queue_items,
        malformed_count=malformed_count,
        queue_exists=queue_exists,
    )
    return {
        "memory_review_queue_count": queue_summary.total_count,
        "memory_review_pending_count": queue_summary.pending_count,
        "memory_review_malformed_count": queue_summary.malformed_count,
        "memory_review_queue_exists": int(queue_summary.queue_exists),
        "memory_review_pending_status_count": sum(
            1 for item in queue_items if item.review_status == MemoryReviewStatus.PENDING_REVIEW
        ),
        "action_approval_count": count_pending_approvals(paths.action_approval_log_path),
        "action_audit_count": _jsonl_count(paths.action_audit_log_path),
        "patch_apply_event_count": _jsonl_count(paths.patch_apply_event_path),
        "patch_recovery_event_count": _jsonl_count(paths.patch_recovery_event_path),
        "patch_proposal_count": _count_files(paths.patch_proposal_dir, "*.json"),
    }


def _system_health_verdict(
    *,
    operator_project_status: str,
    changed_entries: int,
    memory_pending: int,
    approvals: int,
) -> str:
    if operator_project_status == "critical":
        return "critical"
    if changed_entries > 100:
        return "warning_dirty_worktree"
    if approvals or memory_pending:
        return "attention_needed"
    if operator_project_status in {"stable", "warning"}:
        return operator_project_status
    return "unknown"


def _operator_meaning(
    *,
    system_health: str,
    changed_entries: int,
    memory_pending: int,
    approvals: int,
    patch_proposals: int,
    audit_events: int,
    apply_events: int,
    recovery_events: int,
) -> dict[str, str]:
    pending_summary = (
        f"{memory_pending} hafıza adayı, {approvals} onay ve {patch_proposals} yama teklifi bekliyor. "
        f"Denetim={audit_events}, uygulama={apply_events}, geri yükleme={recovery_events}."
    )
    if system_health == "critical":
        return {
            "health_label": "Kritik",
            "health_reason": "Operatör kaynakları kritik durum bildiriyor; yazma veya uygulama akışına geçilmemeli.",
            "recommended_next_step": "Önce kritik operatör riskini izole et; ardından yalnızca salt okunur doğrulama yap.",
            "risk_level": "critical",
            "pending_summary": pending_summary,
        }
    if system_health == "warning_dirty_worktree":
        return {
            "health_label": "Dikkat gerekiyor",
            "health_reason": (
                f"Çalışma ağacı çok kirli ({changed_entries} değişiklik) ve bekleyen operatör kayıtları var."
            ),
            "recommended_next_step": (
                "Önce depo düzeni planını uygula; ardından hafıza adaylarını ve aksiyon kayıtlarını risk sırasıyla incele."
            ),
            "risk_level": "warning",
            "pending_summary": pending_summary,
        }
    if system_health == "attention_needed":
        return {
            "health_label": "İşlem bekliyor",
            "health_reason": "Hafıza incelemesi veya aksiyon onayı tarafında bekleyen kayıtlar var.",
            "recommended_next_step": (
                "Hafıza adaylarını redakte özet üzerinden değerlendir; düşük riskli belge aksiyonlarını yalnızca açık "
                "onayla çalıştır ve yama tekliflerini salt okunur incele."
            ),
            "risk_level": "attention",
            "pending_summary": pending_summary,
        }
    if system_health == "stable":
        return {
            "health_label": "Stabil",
            "health_reason": "Büyük bir güvenlik riski görünmüyor; operatör görünürlüğü temel olarak temiz.",
            "recommended_next_step": "Aktif projenin en yakın aksiyonunu tamamla ve kokpit kayıtlarını güncel tut.",
            "risk_level": "stable",
            "pending_summary": pending_summary,
        }
    if system_health == "warning":
        return {
            "health_label": "Uyarı",
            "health_reason": "Operatör kaynakları uyarı durumunda; ayrıntı için Git ve çalışma zamanı sayaçları incelenmeli.",
            "recommended_next_step": "Mevcut onay zincirini genişletmeden önce uyarı kaynağını sınıflandır.",
            "risk_level": "warning",
            "pending_summary": pending_summary,
        }
    return {
        "health_label": "Bilinmiyor",
        "health_reason": "Operatör durumu yeterli güvenle sınıflandırılamadı.",
        "recommended_next_step": "Önce salt okunur durum kaynaklarının erişilebilir olduğunu doğrula.",
        "risk_level": "unknown",
        "pending_summary": pending_summary,
    }


def _git_branch(project_root: Path) -> str:
    try:
        result = subprocess.run(
            ["git", "-C", str(project_root), "rev-parse", "--abbrev-ref", "HEAD"],
            check=False,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    if result.returncode != 0:
        return ""
    return result.stdout.strip()


def _git_status_summary(project_root: Path) -> dict[str, Any]:
    try:
        result = subprocess.run(
            ["git", "-C", str(project_root), "status", "--porcelain=v1", "-uall"],
            check=False,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return {"available": False, "changed_count": 0, "working_tree_state": "unknown"}
    lines = [line for line in result.stdout.splitlines() if line.strip()]
    status_counts = {"modified": 0, "added": 0, "deleted": 0, "renamed": 0, "untracked": 0, "other": 0}
    area_counts: dict[str, int] = {}
    for line in lines:
        category = _git_status_category(line)
        status_counts[category] += 1
        area = _path_area(_git_status_path(line))
        area_counts[area] = area_counts.get(area, 0) + 1
    return {
        "available": result.returncode == 0,
        "changed_count": len(lines),
        "working_tree_state": "dirty" if lines else "clean",
        "status_counts": status_counts,
        "top_areas": [
            {"area": area, "count": count}
            for area, count in sorted(area_counts.items(), key=lambda item: (-item[1], item[0]))
        ],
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
    if path.startswith("data/"):
        return "data"
    if path.startswith(".ayex/"):
        return ".ayex"
    return "other"


def _jsonl_count(path: Path) -> int:
    if not path.exists() or not path.is_file():
        return 0
    try:
        return sum(1 for line in path.read_text(encoding="utf-8").splitlines() if line.strip())
    except OSError:
        return 0


def _count_files(root: Path, pattern: str) -> int:
    if not root.exists():
        return 0
    try:
        return sum(1 for path in root.rglob(pattern) if path.is_file())
    except OSError:
        return 0


def _count_ayex_metadata_files(ayex_dir: Path) -> int:
    if not ayex_dir.exists():
        return 0
    allowed_suffixes = {".json", ".jsonl", ".db"}
    try:
        return sum(1 for path in ayex_dir.rglob("*") if path.is_file() and path.suffix in allowed_suffixes)
    except OSError:
        return 0
