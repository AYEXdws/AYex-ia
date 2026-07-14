from __future__ import annotations

import ast
import os
import re
import stat
import subprocess
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator


EXCLUDED_DIRS = {
    ".git",
    ".venv",
    "node_modules",
    "dist",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
}
SECRET_FILE_NAMES = {".env"}
RUNTIME_DIRS = {".ayex"}
MAX_FILES = 1200
MAX_READER_SUMMARIES = 12
MAX_READER_CHARS = 6000
MAX_TOTAL_BYTES_READ = 8 * 1024 * 1024
MAX_FILE_BYTES_READ = 256 * 1024
MAX_SCAN_DURATION_SECONDS = 3.0
SENSITIVE_LOOKING_RE = re.compile(
    r"(?i)(api[_-]?key|token|secret|password|passwd|jwt|credential|private[_-]?url)\s*[:=]\s*['\"]?[^'\"\s]{8,}"
)


@dataclass(frozen=True)
class ObservedFile:
    path: str
    area: str
    kind: str
    size_bytes: int
    importance: str
    reason: str
    safe_summary_allowed: bool

    def as_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "area": self.area,
            "kind": self.kind,
            "size_bytes": self.size_bytes,
            "importance": self.importance,
            "reason": self.reason,
            "safe_summary_allowed": self.safe_summary_allowed,
        }


@dataclass
class ScanBudget:
    root: Path
    max_files: int = MAX_FILES
    max_total_bytes: int = MAX_TOTAL_BYTES_READ
    max_file_bytes: int = MAX_FILE_BYTES_READ
    max_duration_seconds: float = MAX_SCAN_DURATION_SECONDS
    started_at: float = field(default_factory=time.monotonic)
    files_seen: int = 0
    files_indexed: int = 0
    bytes_read: int = 0
    skipped: Counter[str] = field(default_factory=Counter)
    partial_reasons: set[str] = field(default_factory=set)

    def expired(self) -> bool:
        if time.monotonic() - self.started_at < self.max_duration_seconds:
            return False
        self.partial_reasons.add("duration_limit")
        return True

    def mark_partial(self, reason: str) -> None:
        self.partial_reasons.add(str(reason))

    def metadata(self) -> dict[str, Any]:
        return {
            "partial": bool(self.partial_reasons),
            "partial_reasons": sorted(self.partial_reasons),
            "budget": {
                "max_files": self.max_files,
                "max_total_bytes": self.max_total_bytes,
                "max_file_bytes": self.max_file_bytes,
                "max_duration_ms": int(self.max_duration_seconds * 1000),
            },
            "usage": {
                "files_seen": self.files_seen,
                "files_indexed": self.files_indexed,
                "bytes_read": self.bytes_read,
            },
            "skipped": dict(sorted(self.skipped.items())),
        }


def build_repo_map(
    project_root: str | Path,
    *,
    max_files: int = MAX_FILES,
    max_duration_seconds: float = MAX_SCAN_DURATION_SECONDS,
) -> dict[str, Any]:
    root = Path(project_root).resolve()
    budget = _new_scan_budget(root, max_files=max_files, max_duration_seconds=max_duration_seconds)
    files = _scan_observed_files(root, budget=budget)
    scan = budget.metadata()
    area_counts = Counter(item.area for item in files)
    kind_counts = Counter(item.kind for item in files)
    important = [item for item in files if item.importance in {"central", "high"}]
    git = git_summary(root)
    risk_flags = repo_risk_flags(root, git=git)
    return {
        "ok": True,
        "read_only": True,
        "partial": scan["partial"],
        "scan": scan,
        "total_files_indexed": len(files),
        "area_counts": dict(sorted(area_counts.items())),
        "kind_counts": dict(sorted(kind_counts.items())),
        "central_files": [item.as_dict() for item in important[:25]],
        "risk_flags": risk_flags,
        "git": git,
        "summary": repo_summary(area_counts=area_counts, git=git, central_count=len(important)),
    }


def build_file_catalog(
    project_root: str | Path,
    *,
    max_files: int = MAX_FILES,
    max_duration_seconds: float = MAX_SCAN_DURATION_SECONDS,
) -> dict[str, Any]:
    root = Path(project_root).resolve()
    budget = _new_scan_budget(root, max_files=max_files, max_duration_seconds=max_duration_seconds)
    files = _scan_observed_files(root, budget=budget)
    scan = budget.metadata()
    return {
        "ok": True,
        "read_only": True,
        "partial": scan["partial"],
        "scan": scan,
        "total_files_indexed": len(files),
        "items": [item.as_dict() for item in files[:MAX_FILES]],
        "excluded": sorted(EXCLUDED_DIRS | RUNTIME_DIRS | SECRET_FILE_NAMES),
    }


def build_code_map(
    project_root: str | Path,
    *,
    max_files: int = MAX_FILES,
    max_total_bytes: int = MAX_TOTAL_BYTES_READ,
    max_file_bytes: int = MAX_FILE_BYTES_READ,
    max_duration_seconds: float = MAX_SCAN_DURATION_SECONDS,
) -> dict[str, Any]:
    root = Path(project_root).resolve()
    budget = _new_scan_budget(
        root,
        max_files=max_files,
        max_total_bytes=max_total_bytes,
        max_file_bytes=max_file_bytes,
        max_duration_seconds=max_duration_seconds,
    )
    route_map: list[dict[str, Any]] = []
    module_map: list[dict[str, Any]] = []
    for path in _walk_regular_files(root, budget=budget, start=root / "backend" / "src", suffixes={".py"}):
        rel = _rel(path, root)
        parsed = _parse_python(path, root=root, budget=budget)
        if parsed is None:
            continue
        functions = [node.name for node in ast.walk(parsed) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
        classes = [node.name for node in ast.walk(parsed) if isinstance(node, ast.ClassDef)]
        routes = _route_decorators(parsed)
        module_map.append(
            {
                "path": rel,
                "function_count": len(functions),
                "class_count": len(classes),
                "route_count": len(routes),
                "top_functions": functions[:8],
                "top_classes": classes[:8],
            }
        )
        for route in routes:
            route_map.append({"path": rel, **route})
    frontend = []
    for path in _walk_regular_files(root, budget=budget, start=root / "frontend" / "src"):
        frontend.append(
            {
                "path": _rel(path, root),
                "kind": _kind(path),
                "component_like": path.suffix in {".jsx", ".tsx"} and path.name[:1].isupper(),
            }
        )
    scan = budget.metadata()
    return {
        "ok": True,
        "read_only": True,
        "partial": scan["partial"],
        "scan": scan,
        "backend_modules": module_map[:200],
        "routes": route_map[:200],
        "frontend_files": frontend[:200],
        "summary": f"{len(module_map)} backend module, {len(route_map)} route binding, {len(frontend)} frontend source file indexed.",
    }


def build_reader_contract(project_root: str | Path) -> dict[str, Any]:
    repo = build_repo_map(project_root)
    central = repo["central_files"]
    return {
        "ok": True,
        "read_only": True,
        "model_role": "cheap_reader_agent",
        "objective": "Summarize selected safe project files for the architect agent without leaking secrets or raw runtime payloads.",
        "allowed_inputs": [item["path"] for item in central if item.get("safe_summary_allowed")][:20],
        "forbidden_inputs": [".env", ".ayex/*", ".git/*", "frontend/dist/*", "node_modules/*"],
        "max_chars_per_file": 6000,
        "required_output_fields": [
            "path",
            "purpose",
            "public_interfaces",
            "dependencies",
            "risks",
            "change_sensitivity",
            "recommended_reader_confidence",
        ],
        "handoff_target": "architect_agent",
        "safety_rules": [
            "Do not summarize secret values.",
            "Do not include raw .ayex payloads.",
            "Do not include diffs or full file contents.",
            "If sensitive-looking content is detected, return only sensitive-looking value detected.",
        ],
    }


def build_system_understanding(project_root: str | Path) -> dict[str, Any]:
    repo = build_repo_map(project_root)
    code = build_code_map(project_root)
    areas = repo["area_counts"]
    implemented = [
        "private FastAPI backend",
        "authenticated cockpit frontend",
        "canonical operator snapshot and daily loop",
        "canonical project state with freshness metadata and proposal-only updates",
        "fast local chat, model routing, context precedence, and NDJSON streaming",
        "reviewed memory lifecycle with apply, audit, and undo gates",
        "approval-bound low-risk action lifecycle with rollback metadata",
        "bounded repo observation with reader and architect agents",
    ]
    missing = [
        "fresh reviewed canonical project state for the current release",
        "repo observation freshness inside the canonical operator snapshot",
        "approval-gated self-change proposal to verified patch execution",
        "task/routine/goal write-capable state",
        "learning back into reviewed memory/project state",
    ]
    top_risk = (
        "henüz commitlenmemiş yerel değişiklikler"
        if int(repo["git"].get("changed_count") or 0)
        else "kayıtlı proje durumu, uygulanmış sürümün gerisinde kalabilir"
    )
    return {
        "ok": True,
        "read_only": True,
        "current_identity": "AYEX-IA, özel ve yerel öncelikli bir kişisel işletim sistemi ile operatör merkezidir.",
        "implemented_capabilities": implemented,
        "designed_not_implemented": missing,
        "repo_shape": areas,
        "code_summary": code["summary"],
        "biggest_risk": top_risk,
        "next_best_step": "Kayıtlı proje durumunu inceleme zinciriyle güncelle; ardından güncel repo gözlemini operatör özetine bağla.",
        "confidence": "high",
    }


def build_improvement_plan(project_root: str | Path) -> dict[str, Any]:
    repo = build_repo_map(project_root)
    changed = int(repo["git"].get("changed_count") or 0)
    priorities = [
        {
            "priority": 1,
            "title": "Refresh canonical Project State through review",
            "why_now": "The implemented release is ahead of the stored project phase, so operator answers need a reviewed current state.",
            "risk_level": "warning" if changed else "low",
            "affected_files": ["backend/src/projects", "backend/src/routes/projects.py"],
            "verification_plan": ["project state proposal tests", "operator snapshot freshness tests"],
            "requires_user_approval": True,
        },
        {
            "priority": 2,
            "title": "Connect fresh repo observation to the operator snapshot",
            "why_now": "Repo observation exists, but the daily operator truth packet does not yet expose its freshness and bounded summary.",
            "risk_level": "medium",
            "affected_files": ["backend/src/operator/snapshot.py", "backend/src/routes/operator_snapshot.py"],
            "verification_plan": ["snapshot schema tests", "redaction tests", "stale observation tests"],
            "requires_user_approval": True,
        },
        {
            "priority": 3,
            "title": "Lock operator and repo-aware chat quality",
            "why_now": "Status and repo questions must stay on deterministic safe summaries instead of drifting into a generic model answer.",
            "risk_level": "low",
            "affected_files": ["backend/src/routes/chat.py", "backend/src/services/intent_router.py"],
            "verification_plan": ["chat intent regression tests", "live browser status questions"],
            "requires_user_approval": True,
        },
        {
            "priority": 4,
            "title": "Create proposal-only self-edit mode",
            "why_now": "AYEX-IA should suggest changes before writing code.",
            "risk_level": "high",
            "affected_files": ["backend/src/actions", "scripts"],
            "verification_plan": ["patch proposal tests", "approval gate tests", "apply not executed"],
            "requires_user_approval": True,
        },
        {
            "priority": 5,
            "title": "Feed verified outcomes into memory review",
            "why_now": "Self-improvement needs reviewed learning, not automatic memory writes.",
            "risk_level": "medium",
            "affected_files": ["backend/src/context_engine/review_queue.py", "backend/src/routes/memory_review.py"],
            "verification_plan": ["memory review queue tests", "sensitive content rejection tests"],
            "requires_user_approval": True,
        },
    ]
    return {
        "ok": True,
        "read_only": True,
        "summary": "AYEX-IA should first restore current project truth, then connect fresh repo observation to the operator snapshot before approval-gated self-change execution.",
        "priorities": priorities,
    }


def build_reader_summaries(
    project_root: str | Path,
    limit: int = MAX_READER_SUMMARIES,
    *,
    max_total_bytes: int = MAX_TOTAL_BYTES_READ,
    max_file_bytes: int = MAX_FILE_BYTES_READ,
    max_duration_seconds: float = MAX_SCAN_DURATION_SECONDS,
) -> dict[str, Any]:
    root = Path(project_root).resolve()
    contract = build_reader_contract(root)
    safe_limit = max(1, min(MAX_READER_SUMMARIES, int(limit or MAX_READER_SUMMARIES)))
    budget = _new_scan_budget(
        root,
        max_files=safe_limit,
        max_total_bytes=max_total_bytes,
        max_file_bytes=max_file_bytes,
        max_duration_seconds=max_duration_seconds,
    )
    summaries = []
    for rel in list(contract.get("allowed_inputs") or [])[:safe_limit]:
        if budget.expired():
            break
        budget.files_seen += 1
        path = root / rel
        if not _is_safe_regular_file(path, root=root, budget=budget):
            continue
        area = _area(Path(rel))
        kind = _kind(path)
        if not _safe_summary_allowed(rel, area=area, kind=kind):
            budget.skipped["unsafe_summary"] += 1
            continue
        budget.files_indexed += 1
        summaries.append(
            _build_reader_summary_for_file(path, root=root, rel=rel, area=area, kind=kind, budget=budget)
        )
    scan = budget.metadata()
    return {
        "ok": True,
        "read_only": True,
        "partial": scan["partial"],
        "scan": scan,
        "model_role": "deterministic_reader_agent_v0",
        "summary_count": len(summaries),
        "items": summaries,
        "safety_rules_applied": [
            "No .env files read.",
            "No raw .ayex runtime payloads read.",
            "No full file contents returned.",
            "Sensitive-looking key/value lines are replaced with a detection note.",
        ],
    }


def build_architect_review(project_root: str | Path) -> dict[str, Any]:
    repo = build_repo_map(project_root)
    understanding = build_system_understanding(project_root)
    readers = build_reader_summaries(project_root)
    plan = build_improvement_plan(project_root)
    area_counts = dict(repo.get("area_counts") or {})
    central_paths = [str(item.get("path") or "") for item in list(repo.get("central_files") or [])[:8] if item.get("path")]
    changed_count = _safe_number((repo.get("git") or {}).get("changed_count"))
    weakest = "güncel proje durumu ve onaya bağlı kendi kodunu geliştirme zinciri"
    strongest = "operatör özeti, denetimli hafıza/aksiyon kapıları ve sınırlı repo gözlemi"
    if not area_counts.get("frontend"):
        weakest = "frontend operator surface"
    elif not readers.get("summary_count"):
        weakest = "safe file reading contract execution"
    risk = "warning" if changed_count else "medium"
    next_move = "Kayıtlı proje durumunu güncelle; ardından güncel repo gözlem metadatasını operatör özetine bağla."
    if changed_count:
        next_move = "Yazma yetkili bir geliştirme adımından önce çalışma alanındaki değişiklikleri doğrula ve mantıksal bir commit ile sabitle."
    return {
        "ok": True,
        "read_only": True,
        "architecture_label": "agentic_cockpit_foundation",
        "architecture_summary": (
            "AYEX-IA; özel FastAPI/React operatör merkezi, denetimli hafıza/aksiyon yaşam döngüleri ve sınırlı repo gözlemine sahip. "
            "Kod tabanını inceleyip güvenli planlama sinyalleri üretebilir; açık teklif ve onay zinciri olmadan kendi kodunu değiştiremez."
        ),
        "strongest_layer": strongest,
        "weakest_layer": weakest,
        "next_architecture_move": next_move,
        "risk_level": risk,
        "constraints": [
            "No raw secret, .env, .ayex payload, diff, or private runtime content may be exposed.",
            "This immediate summary is deterministic; persisted observation jobs may use bounded reader and architect model calls.",
            "Self-edit must remain proposal-only until user approval and verification gates exist.",
        ],
        "evidence_paths": central_paths,
        "reader_summary_count": int(readers.get("summary_count") or 0),
        "improvement_priority_count": len(list(plan.get("priorities") or [])),
        "biggest_risk": str(understanding.get("biggest_risk") or ""),
    }


def build_self_edit_proposals(project_root: str | Path) -> dict[str, Any]:
    plan = build_improvement_plan(project_root)
    proposals = []
    for item in list(plan.get("priorities") or [])[:5]:
        priority = _safe_number(item.get("priority"))
        title = str(item.get("title") or f"Priority {priority}").strip()
        proposals.append(
            {
                "id": f"self-edit-{priority or len(proposals) + 1}",
                "title": title,
                "intent": _proposal_intent_from_title(title),
                "affected_files": list(item.get("affected_files") or []),
                "risk_level": str(item.get("risk_level") or "medium"),
                "why_now": str(item.get("why_now") or ""),
                "proposed_change_summary": _proposal_summary_from_title(title),
                "verification_plan": list(item.get("verification_plan") or []),
                "requires_user_approval": True,
                "apply_allowed": False,
            }
        )
    return {
        "ok": True,
        "read_only": True,
        "proposal_only": True,
        "apply_enabled": False,
        "proposals": proposals,
        "safety_note": "These are self-edit intentions only; no patch file is written and no apply path is invoked.",
    }


def build_verified_apply_loop(project_root: str | Path) -> dict[str, Any]:
    repo = build_repo_map(project_root)
    changed_count = _safe_number((repo.get("git") or {}).get("changed_count"))
    return {
        "ok": True,
        "read_only": True,
        "apply_enabled": False,
        "current_gate": "proposal_only",
        "required_steps": [
            "Select one proposal.",
            "Create a patch proposal without applying it.",
            "Get explicit user approval.",
            "Apply the patch in a scoped change.",
            "Run Python AST validation.",
            "Run frontend parse/build validation when frontend files change.",
            "Run targeted tests.",
            "Report result, risks, and changed files.",
            "Create memory candidate for reviewed outcome only.",
        ],
        "blocked_until": [
            "User approves a specific proposal.",
            "Patch proposal exists and contains no raw secret/private payload.",
            "Verification plan is selected.",
            "Worktree hygiene is acceptable for the selected change." if changed_count else "No blocking dirty-worktree signal detected.",
        ],
        "verification_commands": [
            "python3 -m compileall -q backend/src",
            "npm --prefix frontend run build",
            "PYTHONPATH=. .venv/bin/python -m pytest <targeted-tests> -q",
            "git diff --check -- <changed-files>",
        ],
        "safety_note": "This endpoint describes the loop only; it does not approve, apply, restore, delete, or write memory.",
    }


def build_learning_candidates(project_root: str | Path) -> dict[str, Any]:
    architect = build_architect_review(project_root)
    proposals = build_self_edit_proposals(project_root)
    candidates = [
        {
            "id": "learning-self-observation",
            "candidate_type": "project_knowledge",
            "summary": "AYEX-IA has deterministic self-observation endpoints for repo, file, code, reader contract, understanding, and improvement plan.",
            "reason": "This is stable project-state knowledge after verification.",
            "requires_review": True,
        },
        {
            "id": "learning-reader-agent-v0",
            "candidate_type": "architecture_note",
            "summary": "Reader Agent v0 is deterministic and summarizes allowed files without external model calls.",
            "reason": "It defines the safe handoff shape for a future cheap reader model.",
            "requires_review": True,
        },
        {
            "id": "learning-self-edit-gate",
            "candidate_type": "safety_rule",
            "summary": "Self-edit remains proposal-only until user approval and verification gates are satisfied.",
            "reason": "This protects AYEX-IA from uncontrolled mutation while building agentic capability.",
            "requires_review": True,
        },
    ]
    return {
        "ok": True,
        "read_only": True,
        "auto_persist_enabled": False,
        "review_queue_write_enabled": False,
        "candidates": candidates[:5],
        "source_summary": {
            "architecture_label": architect.get("architecture_label", ""),
            "proposal_count": len(list(proposals.get("proposals") or [])),
        },
        "safety_note": "Candidates are preview-only and are not enqueued into memory review.",
    }


def build_stabilization_check(project_root: str | Path) -> dict[str, Any]:
    repo = build_repo_map(project_root)
    code = build_code_map(project_root)
    readers = build_reader_summaries(project_root)
    architect = build_architect_review(project_root)
    changed_count = _safe_number((repo.get("git") or {}).get("changed_count"))
    route_count = len(list(code.get("routes") or []))
    reader_count = _safe_number(readers.get("summary_count"))
    checks = [
        _phase_check("self_observation_routes", route_count > 0, f"{route_count} backend route binding indexed."),
        _phase_check("reader_summaries", reader_count > 0, f"{reader_count} deterministic reader summaries available."),
        _phase_check("architect_review", bool(architect.get("architecture_label")), architect.get("architecture_label", "")),
        _phase_check("apply_gate_closed", True, "Verified apply loop remains disabled by design."),
        _phase_check("worktree_hygiene", changed_count == 0, f"{changed_count} changed entries visible."),
    ]
    failing = [item for item in checks if not item["passed"]]
    verdict = "stable_enough_for_reader_v1_design" if len(failing) <= 1 else "needs_stabilization"
    return {
        "ok": True,
        "read_only": True,
        "phase": "phase_1_stabilize",
        "verdict": verdict,
        "summary": "Self-observation is available and safe enough to guide the next agentic design layer.",
        "checks": checks,
        "recommended_next_step": (
            "Review chat answers and cockpit panel readability, then move to Reader Agent v1 contract."
            if verdict == "stable_enough_for_reader_v1_design"
            else "Fix failing self-observation checks before adding new agent layers."
        ),
        "manual_chat_checks": [
            "AYEX-IA kendi dosyalarını oku",
            "Repo durumun ne?",
            "Kendini geliştirmek için sıradaki adım ne?",
        ],
    }


def build_branch_publication_plan(project_root: str | Path) -> dict[str, Any]:
    root = Path(project_root).resolve()
    repo = build_repo_map(root)
    upstream = _git(root, ["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}"]).strip()
    ahead = 0
    behind = 0
    if upstream:
        counts = _git(root, ["rev-list", "--left-right", "--count", f"{upstream}...HEAD"]).split()
        if len(counts) == 2:
            behind = _safe_number(counts[0])
            ahead = _safe_number(counts[1])
    changed_count = _safe_number((repo.get("git") or {}).get("changed_count"))
    untracked = _safe_number(((repo.get("git") or {}).get("status_counts") or {}).get("untracked"))
    risk_level = "warning" if changed_count or untracked else "medium" if ahead else "low"
    return {
        "ok": True,
        "read_only": True,
        "phase": "phase_2_commit_push_decision",
        "branch": (repo.get("git") or {}).get("branch", ""),
        "upstream": upstream,
        "ahead": ahead,
        "behind": behind,
        "changed_entries": changed_count,
        "untracked_entries": untracked,
        "push_ready": bool(upstream and ahead > 0 and changed_count == untracked),
        "risk_level": risk_level,
        "summary": "Publication remains a human decision; AYEX-IA only reports branch readiness and risks.",
        "recommended_next_step": (
            "Decide whether tmp/local artifacts should stay untracked, then push only after secret-history policy is accepted."
            if ahead
            else "No ahead commits detected; continue local stabilization."
        ),
        "manual_commands": [
            "git status --short --branch",
            "git log --oneline --decorate --max-count=12",
            "git push",
        ],
        "safety_rules": [
            "Do not push until secret-history risk is accepted or cleaned.",
            "Do not include local artifacts such as tmp_patch_test unless intentionally needed.",
            "Do not print credential values while reviewing publication readiness.",
        ],
    }


def build_reader_agent_v1_plan(project_root: str | Path) -> dict[str, Any]:
    contract = build_reader_contract(project_root)
    summaries = build_reader_summaries(project_root)
    return {
        "ok": True,
        "read_only": True,
        "phase": "phase_3_reader_agent_v1",
        "model_calls_enabled": False,
        "status": "contract_ready_model_not_connected",
        "summary": "Reader Agent v1 should turn safe selected files into compact summaries for Architect Agent without exposing raw private content.",
        "allowed_inputs": list(contract.get("allowed_inputs") or [])[:20],
        "forbidden_inputs": list(contract.get("forbidden_inputs") or []),
        "current_summary_count": _safe_number(summaries.get("summary_count")),
        "handoff_fields": list(contract.get("required_output_fields") or []),
        "orchestration_steps": [
            "Select safe files from reader contract.",
            "Send bounded content only after sensitive-looking scan passes.",
            "Require structured reader output with purpose, interfaces, dependencies, risks, and confidence.",
            "Drop or redact any file that triggers secret/private-content rules.",
            "Pass summaries to Architect Agent; never pass raw runtime payloads.",
        ],
        "recommended_next_step": "Add a model-backed reader executor behind this contract only after current deterministic summaries are trusted.",
    }


def build_architect_agent_v1_plan(project_root: str | Path) -> dict[str, Any]:
    architect = build_architect_review(project_root)
    proposals = build_self_edit_proposals(project_root)
    return {
        "ok": True,
        "read_only": True,
        "phase": "phase_4_architect_agent_v1",
        "model_calls_enabled": False,
        "status": "decision_contract_ready_model_not_connected",
        "summary": "Architect Agent v1 should decide what to build next from reader summaries, cockpit state, and safety gates.",
        "input_sources": [
            "/self/reader-summaries",
            "/self/architect-review",
            "/self/self-edit-proposals",
            "/operator/status",
            "/insights/overview",
        ],
        "output_contract": [
            "current_state_judgment",
            "primary_gap",
            "recommended_change",
            "affected_files",
            "risk_level",
            "verification_plan",
            "approval_required",
        ],
        "decision_rules": [
            "Prefer small scoped changes over broad refactors.",
            "Never recommend direct apply when worktree or secret state is unclear.",
            "Convert architecture decisions into proposal-only change plans.",
            "Keep user clarity above implementation novelty.",
        ],
        "current_architecture_label": architect.get("architecture_label", ""),
        "available_proposal_count": len(list(proposals.get("proposals") or [])),
        "recommended_next_step": "Use Architect Agent v1 to rank one next proposal, not to write code directly.",
    }


def build_proposal_only_patch_system_plan(project_root: str | Path) -> dict[str, Any]:
    repo = build_repo_map(project_root)
    existing_surfaces = [
        "backend/src/actions/patch_proposal.py",
        "backend/src/actions/patch_apply.py",
        "backend/src/actions/approval_store.py",
        "scripts/create_patch_proposal.py",
        "scripts/view_patch_proposals.py",
        "backend/src/routes/actions_review.py",
    ]
    present = [path for path in existing_surfaces if (Path(project_root) / path).exists()]
    return {
        "ok": True,
        "read_only": True,
        "phase": "phase_5_proposal_only_patch_system",
        "write_enabled": False,
        "apply_enabled": False,
        "status": "proposal_flow_designed_existing_patch_core_present",
        "summary": "The next safe self-improvement step is a proposal-only bridge from Architect decisions to existing patch proposal tooling.",
        "existing_surfaces": present,
        "missing_surfaces": [path for path in existing_surfaces if path not in present],
        "proposed_user_flow": [
            "AYEX-IA recommends one scoped change.",
            "User asks to create a patch proposal.",
            "System creates a reviewable proposal only after explicit approval.",
            "User reviews redacted summary, affected files, risk, and verification plan.",
            "Apply remains separate and approval-gated.",
        ],
        "hard_blocks": [
            "No automatic patch writes from chat.",
            "No apply/restore/delete without explicit user approval.",
            "No .env, .ayex raw payload, private payload, or diff exposure in chat.",
            "No push/commit automation unless user explicitly asks for that phase.",
        ],
        "repo_state": {
            "branch": (repo.get("git") or {}).get("branch", ""),
            "changed_entries": (repo.get("git") or {}).get("changed_count", 0),
            "working_tree_state": (repo.get("git") or {}).get("working_tree_state", "unknown"),
        },
        "recommended_next_step": "Use proposal preview to review one recommended change before enabling any proposal write command from the UI.",
    }


def build_proposal_preview(project_root: str | Path) -> dict[str, Any]:
    repo = build_repo_map(project_root)
    architect = build_architect_review(project_root)
    stabilization = build_stabilization_check(project_root)
    patch_plan = build_proposal_only_patch_system_plan(project_root)
    changed_count = _safe_number((repo.get("git") or {}).get("changed_count"))
    preview = {
        "proposal_id": "proposal-preview-bridge-v0",
        "title": "Proposal Preview Bridge v0",
        "intent": "make_next_self_improvement_visible_before_any_write",
        "why_now": (
            "AYEX-IA can already observe its repo and plan agentic phases. "
            "The missing bridge is a human-readable proposal preview that turns that understanding into one reviewable next change without writing a patch."
        ),
        "affected_files": [
            "backend/src/self_observation/repo_scanner.py",
            "backend/src/routes/self_observation.py",
            "backend/src/schemas.py",
            "frontend/src/pages/SystemPage.jsx",
            "frontend/src/components/StatusPanel.jsx",
            "backend/tests/test_self_observation_repo_scanner.py",
        ],
        "risk_level": "medium" if changed_count else "low",
        "proposed_change_summary": (
            "Add a read-only proposal preview layer that selects the next recommended self-improvement, explains its purpose, "
            "shows affected files and verification plan, and keeps patch writing/apply disabled."
        ),
        "verification_plan": [
            "python3 -m compileall -q backend/src",
            "PYTHONPATH=. .venv/bin/python -m pytest backend/tests/test_self_observation_repo_scanner.py backend/tests/test_chat_route.py -q",
            "npm --prefix frontend run build",
            "git diff --check -- backend/src/self_observation/repo_scanner.py backend/src/routes/self_observation.py backend/src/schemas.py frontend/src/pages/SystemPage.jsx frontend/src/components/StatusPanel.jsx backend/tests/test_self_observation_repo_scanner.py",
        ],
        "approval_required": True,
        "write_enabled": False,
        "apply_enabled": False,
        "patch_proposal_enabled": False,
    }
    blocked_by = [
        "Human review is required before converting this preview into a patch proposal.",
        "Patch proposal writing remains a separate future phase.",
        "Patch apply remains approval-gated and disabled from this preview.",
    ]
    if changed_count:
        blocked_by.append(f"Worktree has {changed_count} changed entries; keep the implementation scoped and commit cleanly.")
    return {
        "ok": True,
        "read_only": True,
        "phase": "phase_16_proposal_preview_bridge_v0",
        "status": "preview_only_ready",
        **preview,
        "readiness_label": "Ready for review, not ready for automatic write.",
        "readiness_reasons": [
            f"Architect layer: {architect.get('architecture_label', 'unknown')}",
            f"Stabilization verdict: {stabilization.get('verdict', 'unknown')}",
            f"Patch core status: {patch_plan.get('status', 'unknown')}",
            "The preview uses safe metadata and fixed affected-file boundaries.",
        ],
        "blocked_by": blocked_by,
        "safety_boundaries": [
            "No patch proposal file is written.",
            "No patch content or diff is returned.",
            "No .env or raw .ayex runtime payload is read or shown.",
            "No apply, restore, delete, commit, or push action is exposed.",
            "The next write-capable step must be a separate approval-gated phase.",
        ],
        "evidence": {
            "branch": (repo.get("git") or {}).get("branch", ""),
            "working_tree_state": (repo.get("git") or {}).get("working_tree_state", "unknown"),
            "changed_entries": changed_count,
            "architect_weakest_layer": architect.get("weakest_layer", ""),
            "existing_patch_surfaces": list(patch_plan.get("existing_surfaces") or []),
        },
        "next_step": "After this preview is reviewed, build a controlled patch proposal writer that only writes after explicit user approval.",
    }


def build_next_five_phase_plan(project_root: str | Path) -> dict[str, Any]:
    phases = [
        build_stabilization_check(project_root),
        build_branch_publication_plan(project_root),
        build_reader_agent_v1_plan(project_root),
        build_architect_agent_v1_plan(project_root),
        build_proposal_only_patch_system_plan(project_root),
    ]
    return {
        "ok": True,
        "read_only": True,
        "title": "AYEX-IA next five phases",
        "summary": "The path is stabilize, decide publication, design reader, design architect, then bridge to proposal-only patching.",
        "phases": phases,
        "final_guardrail": "AYEX-IA may observe, summarize, rank, and propose; it may not apply, push, persist memory, or expose private content without explicit approval.",
    }


def scan_files(
    project_root: str | Path,
    *,
    max_files: int = MAX_FILES,
    max_duration_seconds: float = MAX_SCAN_DURATION_SECONDS,
) -> list[ObservedFile]:
    root = Path(project_root).resolve()
    budget = _new_scan_budget(root, max_files=max_files, max_duration_seconds=max_duration_seconds)
    return _scan_observed_files(root, budget=budget)


def _scan_observed_files(root: Path, *, budget: ScanBudget) -> list[ObservedFile]:
    out: list[ObservedFile] = []
    for path in _walk_regular_files(root, budget=budget, start=root):
        rel = _rel(path, root)
        area = _area(Path(rel))
        kind = _kind(path)
        importance, reason = classify_importance(rel, area=area, kind=kind)
        out.append(
            ObservedFile(
                path=rel,
                area=area,
                kind=kind,
                size_bytes=_size(path),
                importance=importance,
                reason=reason,
                safe_summary_allowed=_safe_summary_allowed(rel, area=area, kind=kind),
            )
        )
    return out


def classify_importance(path: str, *, area: str, kind: str) -> tuple[str, str]:
    central = {
        "backend/src/index.py",
        "backend/src/schemas.py",
        "backend/src/routes/chat.py",
        "backend/src/routes/action.py",
        "backend/src/routes/operator.py",
        "backend/src/routes/insights.py",
        "frontend/src/pages/SystemPage.jsx",
        "frontend/src/components/StatusPanel.jsx",
        "frontend/src/components/ChatPanel.jsx",
        "README.md",
        "VISION.md",
        "PROJECT_STATE.md",
        "ARCHITECTURE.md",
    }
    if path in central:
        return "central", "canonical runtime or product identity file"
    if area in {"backend", "frontend"} and kind in {"python", "javascript", "jsx"}:
        return "high", "runtime source file"
    if area == "docs":
        return "medium", "project knowledge or checkpoint documentation"
    if area in {"tests", "scripts"}:
        return "medium", "verification or operator helper"
    if area in {"runtime", "generated", "local_artifact"}:
        return "low", "runtime/generated/local artifact"
    return "low", "supporting file"


def git_summary(project_root: Path) -> dict[str, Any]:
    branch = _git(project_root, ["rev-parse", "--abbrev-ref", "HEAD"])
    status = _git(project_root, ["status", "--porcelain=v1", "-uall"])
    lines = [line for line in status.splitlines() if line.strip()]
    counts = Counter()
    areas = Counter()
    for line in lines:
        code = line[:2]
        path = line[3:].strip()
        if code == "??":
            counts["untracked"] += 1
        elif "D" in code:
            counts["deleted"] += 1
        elif "M" in code:
            counts["modified"] += 1
        elif "A" in code:
            counts["added"] += 1
        else:
            counts["other"] += 1
        areas[_area(Path(path))] += 1
    return {
        "branch": branch.strip(),
        "changed_count": len(lines),
        "status_counts": dict(counts),
        "changed_areas": dict(areas),
        "working_tree_state": "dirty" if lines else "clean",
    }


def repo_risk_flags(project_root: Path, *, git: dict[str, Any]) -> list[str]:
    flags = []
    if (project_root / ".env").exists():
        flags.append(".env exists but is not read")
    if (project_root / ".ayex").exists():
        flags.append(".ayex exists; raw runtime content is not read")
    if int(git.get("changed_count") or 0):
        flags.append(f"working tree has {git.get('changed_count')} changed entries")
    if (project_root / "tmp_patch_test").exists():
        flags.append("tmp_patch_test local artifact present")
    return flags


def repo_summary(*, area_counts: Counter, git: dict[str, Any], central_count: int) -> str:
    git_state = {
        "clean": "temiz",
        "dirty": "değişiklik içeriyor",
        "unknown": "bilinmiyor",
    }.get(str(git.get("working_tree_state") or "unknown"), "bilinmiyor")
    return (
        f"AYEX-IA kod deposu: {sum(area_counts.values())} dosya, {len(area_counts)} alan; "
        f"{central_count} merkezi veya yüksek önemde dosya; Git çalışma alanı {git_state}."
    )


def _route_decorators(parsed: ast.AST) -> list[dict[str, Any]]:
    routes = []
    for node in ast.walk(parsed):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for dec in node.decorator_list:
            if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute):
                method = dec.func.attr.lower()
                if method not in {"get", "post", "put", "patch", "delete"}:
                    continue
                path = ""
                if dec.args and isinstance(dec.args[0], ast.Constant):
                    path = str(dec.args[0].value or "")
                routes.append({"method": method.upper(), "route": path, "handler": node.name})
    return routes


def _build_reader_summary_for_file(
    path: Path,
    *,
    root: Path,
    rel: str,
    area: str,
    kind: str,
    budget: ScanBudget,
) -> dict[str, Any]:
    text, truncated, sensitive_detected = _safe_read_limited(path, root=root, budget=budget)
    if sensitive_detected:
        return {
            "path": rel,
            "purpose": _purpose_for_path(rel, area=area, kind=kind),
            "public_interfaces": ["sensitive-looking value detected; interfaces suppressed"],
            "dependencies": [],
            "risks": ["sensitive-looking value detected"],
            "change_sensitivity": "high",
            "recommended_reader_confidence": "low",
        }
    interfaces: list[str] = []
    dependencies: list[str] = []
    risks: list[str] = []
    if kind == "python":
        parsed = _parse_python_text(text, truncated=truncated)
        if parsed is not None:
            interfaces = _python_public_interfaces(parsed)
            dependencies = _python_dependencies(parsed)
            routes = _route_decorators(parsed)
            if routes:
                interfaces.extend([f"{route['method']} {route['route']} -> {route['handler']}" for route in routes[:6]])
        else:
            risks.append("python_parse_failed")
    elif kind in {"javascript", "jsx"}:
        interfaces = _js_public_interfaces(text)
        dependencies = _js_dependencies(text)
    elif kind == "markdown":
        interfaces = _markdown_headings(text)
    elif kind in {"json", "config", "text"}:
        interfaces = [f"{kind} configuration/text artifact"]
    if truncated:
        risks.append("summary_input_truncated")
    if rel.startswith("backend/src/routes/") or rel in {"backend/src/index.py", "backend/src/schemas.py"}:
        sensitivity = "high"
    elif rel.startswith("frontend/src/"):
        sensitivity = "medium"
    else:
        sensitivity = "medium" if area in {"docs", "scripts", "tests"} else "low"
    confidence = "medium" if risks else "high"
    return {
        "path": _rel(path, root),
        "purpose": _purpose_for_path(rel, area=area, kind=kind),
        "public_interfaces": interfaces[:10] or ["No public interface detected from safe metadata."],
        "dependencies": dependencies[:10],
        "risks": risks[:6],
        "change_sensitivity": sensitivity,
        "recommended_reader_confidence": confidence,
    }


def _safe_read_limited(
    path: Path,
    max_chars: int = MAX_READER_CHARS,
    *,
    root: Path | None = None,
    budget: ScanBudget | None = None,
) -> tuple[str, bool, bool]:
    safe_root = (root or path.parent).resolve()
    active_budget = budget or _new_scan_budget(safe_root, max_files=1)
    text, byte_truncated = _bounded_read_text(
        path,
        root=safe_root,
        budget=active_budget,
        requested_bytes=max(1, int(max_chars)) * 4,
    )
    char_truncated = len(text) > max_chars
    sample = text[:max_chars]
    sensitive_detected = bool(SENSITIVE_LOOKING_RE.search(text))
    return sample, byte_truncated or char_truncated, sensitive_detected


def _python_public_interfaces(parsed: ast.AST) -> list[str]:
    out = []
    for node in getattr(parsed, "body", []):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_"):
            prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
            out.append(f"{prefix} {node.name}")
        elif isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
            out.append(f"class {node.name}")
    return out[:10]


def _python_dependencies(parsed: ast.AST) -> list[str]:
    deps = []
    for node in getattr(parsed, "body", []):
        if isinstance(node, ast.Import):
            deps.extend(alias.name.split(".", 1)[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = str(node.module or "").split(".", 1)[0]
            if module:
                deps.append(module)
    return sorted(set(deps))[:12]


def _js_public_interfaces(text: str) -> list[str]:
    patterns = [
        r"export\s+default\s+function\s+([A-Za-z0-9_]+)",
        r"export\s+function\s+([A-Za-z0-9_]+)",
        r"function\s+([A-Z][A-Za-z0-9_]+)",
        r"const\s+([A-Z][A-Za-z0-9_]+)\s*=",
    ]
    out = []
    for pattern in patterns:
        out.extend(re.findall(pattern, text))
    return [f"component/function {name}" for name in list(dict.fromkeys(out))[:10]]


def _js_dependencies(text: str) -> list[str]:
    deps = []
    for line in text.splitlines()[:120]:
        match = re.search(r"from\s+['\"]([^'\"]+)['\"]", line)
        if match:
            deps.append(match.group(1))
    return list(dict.fromkeys(deps))[:12]


def _markdown_headings(text: str) -> list[str]:
    headings = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            heading = stripped.lstrip("#").strip()
            if heading:
                headings.append(f"heading: {heading[:120]}")
        if len(headings) >= 10:
            break
    return headings


def _purpose_for_path(path: str, *, area: str, kind: str) -> str:
    if path == "backend/src/routes/chat.py":
        return "Chat orchestration route and model/context decision surface."
    if path.startswith("backend/src/routes/"):
        return "Backend API route module."
    if path == "backend/src/schemas.py":
        return "Shared API response/request schema definitions."
    if path == "backend/src/index.py":
        return "FastAPI app composition and route registration."
    if path.startswith("backend/src/self_observation/"):
        return "AYEX-IA self-observation and repo understanding layer."
    if path.startswith("frontend/src/components/"):
        return "Frontend operator UI component."
    if path.startswith("frontend/src/pages/"):
        return "Frontend page-level operator surface."
    if area == "docs" or kind == "markdown":
        return "Project documentation or checkpoint knowledge."
    return f"{area} {kind} artifact."


def _proposal_intent_from_title(title: str) -> str:
    normalized = title.lower()
    if "reader" in normalized:
        return "reader_agent"
    if "chat" in normalized:
        return "chat_self_observation"
    if "proposal" in normalized or "self-edit" in normalized:
        return "proposal_only_self_edit"
    if "memory" in normalized:
        return "reviewed_learning"
    return "repo_stabilization"


def _proposal_summary_from_title(title: str) -> str:
    normalized = title.lower()
    if "commit" in normalized or "push" in normalized:
        return "Cleanly stabilize the current baseline before expanding agentic behavior."
    if "reader" in normalized:
        return "Add safe deterministic reader output first, then later connect a cheap reader model behind the same contract."
    if "chat" in normalized:
        return "Let chat answer self/project-state questions from safe self-observation metadata."
    if "proposal" in normalized or "self-edit" in normalized:
        return "Produce proposed changes without applying them until approval and verification gates pass."
    if "memory" in normalized:
        return "Turn verified outcomes into reviewable memory candidates instead of automatic memory writes."
    return "Improve AYEX-IA through a scoped, approval-gated change."


def _new_scan_budget(
    root: Path,
    *,
    max_files: int = MAX_FILES,
    max_total_bytes: int = MAX_TOTAL_BYTES_READ,
    max_file_bytes: int = MAX_FILE_BYTES_READ,
    max_duration_seconds: float = MAX_SCAN_DURATION_SECONDS,
) -> ScanBudget:
    return ScanBudget(
        root=root.resolve(),
        max_files=min(MAX_FILES, max(0, int(max_files))),
        max_total_bytes=min(MAX_TOTAL_BYTES_READ, max(0, int(max_total_bytes))),
        max_file_bytes=min(MAX_FILE_BYTES_READ, max(0, int(max_file_bytes))),
        max_duration_seconds=min(MAX_SCAN_DURATION_SECONDS, max(0.0, float(max_duration_seconds))),
    )


def _walk_regular_files(
    root: Path,
    *,
    budget: ScanBudget,
    start: Path,
    suffixes: set[str] | None = None,
) -> Iterator[Path]:
    if budget.expired():
        return
    if not root.is_dir() or not _path_inside_root(start, root) or not start.is_dir():
        budget.mark_partial("scan_root_unavailable")
        return

    for directory, dir_names, file_names in os.walk(start, topdown=True, followlinks=False):
        if budget.expired():
            return
        current = Path(directory)
        if current.is_symlink() or not _path_inside_root(current, root):
            budget.skipped["outside_root_or_symlink_directory"] += 1
            dir_names[:] = []
            continue

        allowed_dirs: list[str] = []
        for name in sorted(dir_names):
            candidate = current / name
            if name in EXCLUDED_DIRS or name in RUNTIME_DIRS:
                budget.skipped["excluded_directories"] += 1
            elif candidate.is_symlink():
                budget.skipped["symlinks"] += 1
            elif not _path_inside_root(candidate, root):
                budget.skipped["outside_root"] += 1
            else:
                allowed_dirs.append(name)
        dir_names[:] = allowed_dirs

        for name in sorted(file_names):
            if budget.expired():
                return
            budget.files_seen += 1
            path = current / name
            if _is_excluded_file_name(name):
                budget.skipped["excluded_files"] += 1
                continue
            if suffixes is not None and path.suffix.lower() not in suffixes:
                budget.skipped["suffix_filter"] += 1
                continue
            if not _is_safe_regular_file(path, root=root, budget=budget):
                continue
            if budget.files_indexed >= budget.max_files:
                budget.mark_partial("file_count_limit")
                return
            budget.files_indexed += 1
            yield path


def _is_safe_regular_file(path: Path, *, root: Path, budget: ScanBudget) -> bool:
    if _is_excluded(path) or _is_excluded_file_name(path.name):
        budget.skipped["excluded_files"] += 1
        return False
    try:
        info = path.lstat()
    except OSError:
        budget.skipped["unreadable"] += 1
        return False
    if stat.S_ISLNK(info.st_mode):
        budget.skipped["symlinks"] += 1
        return False
    if not stat.S_ISREG(info.st_mode):
        budget.skipped["non_regular"] += 1
        return False
    if not _path_inside_root(path, root):
        budget.skipped["outside_root"] += 1
        return False
    return True


def _bounded_read_text(
    path: Path,
    *,
    root: Path,
    budget: ScanBudget,
    requested_bytes: int,
) -> tuple[str, bool]:
    if budget.expired() or not _is_safe_regular_file(path, root=root, budget=budget):
        return "", True
    remaining = max(0, budget.max_total_bytes - budget.bytes_read)
    read_limit = min(max(0, int(requested_bytes)), budget.max_file_bytes, remaining)
    if read_limit <= 0:
        budget.mark_partial("total_byte_limit")
        return "", True

    descriptor = -1
    chunks: list[bytes] = []
    bytes_read = 0
    file_size = 0
    try:
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        descriptor = os.open(path, flags)
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode):
            budget.skipped["non_regular"] += 1
            return "", True
        file_size = max(0, int(info.st_size))
        while bytes_read < read_limit:
            if budget.expired():
                break
            chunk = os.read(descriptor, min(65536, read_limit - bytes_read))
            if not chunk:
                break
            chunks.append(chunk)
            bytes_read += len(chunk)
    except OSError:
        budget.skipped["read_error"] += 1
        return "", True
    finally:
        if descriptor >= 0:
            os.close(descriptor)

    budget.bytes_read += bytes_read
    truncated = file_size > bytes_read
    if truncated:
        if remaining < min(max(0, int(requested_bytes)), budget.max_file_bytes):
            budget.mark_partial("total_byte_limit")
        elif file_size > budget.max_file_bytes and read_limit >= budget.max_file_bytes:
            budget.mark_partial("per_file_byte_limit")
        else:
            budget.mark_partial("bounded_content_limit")
    return b"".join(chunks).decode("utf-8", errors="replace"), truncated


def _is_excluded_file_name(name: str) -> bool:
    return name in SECRET_FILE_NAMES or name.startswith(".env")


def _safe_number(value: Any) -> int:
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def _path_inside_root(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except (OSError, RuntimeError, ValueError):
        return False


def _phase_check(check_id: str, passed: bool, detail: Any) -> dict[str, Any]:
    return {
        "id": check_id,
        "passed": bool(passed),
        "detail": str(detail or ""),
    }


def _parse_python(
    path: Path,
    *,
    root: Path | None = None,
    budget: ScanBudget | None = None,
) -> ast.AST | None:
    safe_root = (root or path.parent).resolve()
    active_budget = budget or _new_scan_budget(safe_root, max_files=1)
    text, truncated = _bounded_read_text(
        path,
        root=safe_root,
        budget=active_budget,
        requested_bytes=active_budget.max_file_bytes,
    )
    return _parse_python_text(text, truncated=truncated)


def _parse_python_text(text: str, *, truncated: bool) -> ast.AST | None:
    if truncated or not text or SENSITIVE_LOOKING_RE.search(text):
        return None
    try:
        return ast.parse(text)
    except (SyntaxError, ValueError):
        return None


def _git(project_root: Path, args: list[str]) -> str:
    try:
        result = subprocess.run(["git", "-C", str(project_root), *args], check=False, capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return ""
    return result.stdout if result.returncode == 0 else ""


def _is_excluded(path: Path) -> bool:
    parts = set(path.parts)
    if parts & (EXCLUDED_DIRS | RUNTIME_DIRS):
        return True
    if _is_excluded_file_name(path.name):
        return True
    return False


def _safe_summary_allowed(path: str, *, area: str, kind: str) -> bool:
    if path == ".env" or path.startswith(".ayex/") or path.startswith(".git/"):
        return False
    if area in {"runtime", "generated", "local_artifact"}:
        return False
    return kind in {"python", "javascript", "jsx", "markdown", "json", "config", "text"}


def _area(path: Path) -> str:
    first = path.parts[0] if path.parts else ""
    if first == ".ayex":
        return "runtime"
    if first in {".git", ".venv", "__pycache__"} or "__pycache__" in path.parts:
        return "generated"
    if first == "backend" and len(path.parts) > 1 and path.parts[1] == "tests":
        return "tests"
    if first in {"backend", "frontend", "docs", "scripts", "data"}:
        return first
    if first in {"esp32-client", "arduino", "tools"}:
        return "device"
    if first == "src":
        return "legacy"
    if first.startswith("tmp"):
        return "local_artifact"
    return "root"


def _kind(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".py":
        return "python"
    if suffix in {".js", ".mjs"}:
        return "javascript"
    if suffix in {".jsx", ".tsx"}:
        return "jsx"
    if suffix == ".md":
        return "markdown"
    if suffix == ".json":
        return "json"
    if suffix in {".yml", ".yaml", ".toml", ".ini", ".cfg"}:
        return "config"
    if suffix in {".txt", ".log"}:
        return "text"
    if suffix in {".db", ".sqlite"}:
        return "database"
    return suffix.lstrip(".") or "unknown"


def _rel(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def _size(path: Path) -> int:
    try:
        return int(path.stat().st_size)
    except OSError:
        return 0
