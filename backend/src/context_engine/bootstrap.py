from __future__ import annotations

from pathlib import Path
from typing import Any

from backend.src.context_engine.models import ContextBundle
from backend.src.context_engine.store import (
    ContextStoreError,
    load_context_bundle_from_json_path,
    summarize_context_bundle,
)


DEFAULT_SEED_CONTEXT_RELATIVE_PATH = Path("data/context/ayex_context_seed_v0.json")


def default_seed_context_path(project_root: Path | None = None) -> Path:
    root = project_root or Path(__file__).resolve().parents[3]
    return root / DEFAULT_SEED_CONTEXT_RELATIVE_PATH


def load_default_seed_context_bundle(project_root: Path | None = None) -> ContextBundle:
    root = project_root or Path(__file__).resolve().parents[3]
    path = default_seed_context_path(root)
    if not path.exists():
        raise ContextStoreError("default_seed_context_missing")
    return load_context_bundle_from_json_path(DEFAULT_SEED_CONTEXT_RELATIVE_PATH, project_root=root)


def summarize_default_seed_context(project_root: Path | None = None) -> dict[str, Any]:
    bundle = load_default_seed_context_bundle(project_root)
    summary = summarize_context_bundle(bundle)
    summary["seed_path"] = str(DEFAULT_SEED_CONTEXT_RELATIVE_PATH)
    summary["seed_version"] = "v0"
    return summary


def validate_default_seed_context_exists(project_root: Path | None = None) -> bool:
    return default_seed_context_path(project_root).exists()
