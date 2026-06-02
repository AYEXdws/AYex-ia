from __future__ import annotations

import ast
import subprocess
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any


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


def build_repo_map(project_root: str | Path) -> dict[str, Any]:
    root = Path(project_root).resolve()
    files = scan_files(root)
    area_counts = Counter(item.area for item in files)
    kind_counts = Counter(item.kind for item in files)
    important = [item for item in files if item.importance in {"central", "high"}]
    git = git_summary(root)
    risk_flags = repo_risk_flags(root, git=git)
    return {
        "ok": True,
        "read_only": True,
        "total_files_indexed": len(files),
        "area_counts": dict(sorted(area_counts.items())),
        "kind_counts": dict(sorted(kind_counts.items())),
        "central_files": [item.as_dict() for item in important[:25]],
        "risk_flags": risk_flags,
        "git": git,
        "summary": repo_summary(area_counts=area_counts, git=git, central_count=len(important)),
    }


def build_file_catalog(project_root: str | Path) -> dict[str, Any]:
    root = Path(project_root).resolve()
    files = scan_files(root)
    return {
        "ok": True,
        "read_only": True,
        "total_files_indexed": len(files),
        "items": [item.as_dict() for item in files[:MAX_FILES]],
        "excluded": sorted(EXCLUDED_DIRS | RUNTIME_DIRS | SECRET_FILE_NAMES),
    }


def build_code_map(project_root: str | Path) -> dict[str, Any]:
    root = Path(project_root).resolve()
    route_map: list[dict[str, Any]] = []
    module_map: list[dict[str, Any]] = []
    for path in sorted((root / "backend" / "src").rglob("*.py")):
        if _is_excluded(path):
            continue
        rel = _rel(path, root)
        parsed = _parse_python(path)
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
    for path in sorted((root / "frontend" / "src").rglob("*")):
        if path.is_file() and not _is_excluded(path):
            frontend.append(
                {
                    "path": _rel(path, root),
                    "kind": _kind(path),
                    "component_like": path.suffix in {".jsx", ".tsx"} and path.name[:1].isupper(),
                }
            )
    return {
        "ok": True,
        "read_only": True,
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
        "chat route",
        "action approval and patch safety foundation",
        "memory review queue and decision gate",
        "operator daily loop",
    ]
    missing = [
        "full repo reader agent with model summarization",
        "architect agent orchestration",
        "verified self-edit loop",
        "task/routine/goal write-capable state",
        "learning back into reviewed memory/project state",
    ]
    top_risk = "uncommitted local work" if int(repo["git"].get("changed_count") or 0) else "self-improvement loop not yet implemented"
    return {
        "ok": True,
        "read_only": True,
        "current_identity": "AYEX-IA is a private personal cognitive OS and operator cockpit prototype.",
        "implemented_capabilities": implemented,
        "designed_not_implemented": missing,
        "repo_shape": areas,
        "code_summary": code["summary"],
        "biggest_risk": top_risk,
        "next_best_step": "Implement safe reader-agent summaries after deterministic repo scanning is stable.",
        "confidence": "medium",
    }


def build_improvement_plan(project_root: str | Path) -> dict[str, Any]:
    repo = build_repo_map(project_root)
    changed = int(repo["git"].get("changed_count") or 0)
    priorities = [
        {
            "priority": 1,
            "title": "Commit or push current self-improvement baseline",
            "why_now": f"Branch has {changed} changed entries/ahead state signal; stabilize history before deeper agent work.",
            "risk_level": "warning" if changed else "low",
            "affected_files": [],
            "verification_plan": ["git status --short --branch", "targeted backend tests", "frontend build"],
            "requires_user_approval": True,
        },
        {
            "priority": 2,
            "title": "Add reader-agent file summary executor",
            "why_now": "Deterministic scanner can choose safe files; next step is model-backed summaries with strict contract.",
            "risk_level": "medium",
            "affected_files": ["backend/src/self_observation", "backend/src/routes"],
            "verification_plan": ["redaction tests", "no .env/.ayex raw read tests"],
            "requires_user_approval": True,
        },
        {
            "priority": 3,
            "title": "Connect self-understanding to chat",
            "why_now": "Chat should answer repo/system questions from self-observation metadata.",
            "risk_level": "medium",
            "affected_files": ["backend/src/routes/chat.py"],
            "verification_plan": ["chat route tests", "cockpit status tests"],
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
        "summary": "AYEX-IA self-improvement should move from deterministic observation to reader summaries, architect planning, proposal-only patching, then verified learning.",
        "priorities": priorities,
    }


def scan_files(project_root: str | Path) -> list[ObservedFile]:
    root = Path(project_root).resolve()
    out: list[ObservedFile] = []
    for path in sorted(root.rglob("*")):
        if len(out) >= MAX_FILES:
            break
        if path.is_dir() or _is_excluded(path):
            continue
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
    return (
        f"AYEX-IA repo indexed with {sum(area_counts.values())} files across {len(area_counts)} areas; "
        f"{central_count} central/high files identified; git state is {git.get('working_tree_state', 'unknown')}."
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


def _parse_python(path: Path) -> ast.AST | None:
    try:
        return ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError, UnicodeDecodeError):
        return None


def _git(project_root: Path, args: list[str]) -> str:
    try:
        result = subprocess.run(["git", "-C", str(project_root), *args], check=False, capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return ""
    return result.stdout if result.returncode == 0 else ""


def _is_excluded(path: Path) -> bool:
    parts = set(path.parts)
    if parts & EXCLUDED_DIRS:
        return True
    if path.name in SECRET_FILE_NAMES:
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
