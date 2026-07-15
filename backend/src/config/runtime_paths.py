from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path


@dataclass(frozen=True)
class RuntimePaths:
    data_dir: Path
    state_db_path: Path
    profile_path: Path
    chat_dir: Path
    memory_review_queue_path: Path
    action_approval_log_path: Path
    action_audit_log_path: Path
    patch_proposal_dir: Path
    patch_backup_root: Path
    patch_apply_event_path: Path
    patch_recovery_event_path: Path


def data_dir_is_configured() -> bool:
    return "AYEX_DATA_DIR" in os.environ


def resolve_runtime_paths(*, default_data_dir: str | Path = ".ayex") -> RuntimePaths:
    data_dir = _resolve_env_path("AYEX_DATA_DIR", default=default_data_dir)
    return RuntimePaths(
        data_dir=data_dir,
        state_db_path=_resolve_env_path("AYEX_STATE_DB_PATH", default=data_dir / "state.db"),
        profile_path=_resolve_env_path("AYEX_PROFILE_PATH", default=data_dir / "profile.json"),
        chat_dir=_resolve_env_path("AYEX_CHAT_DIR", default=data_dir / "chats"),
        memory_review_queue_path=_resolve_env_path(
            "AYEX_MEMORY_REVIEW_QUEUE_PATH",
            default=data_dir / "memory_review_queue.jsonl",
        ),
        action_approval_log_path=data_dir / "action_approvals.jsonl",
        action_audit_log_path=data_dir / "action_audit.jsonl",
        patch_proposal_dir=data_dir / "patch_proposals",
        patch_backup_root=data_dir / "patch_backups",
        patch_apply_event_path=data_dir / "patch_apply_events.jsonl",
        patch_recovery_event_path=data_dir / "patch_recovery_events.jsonl",
    )


def _resolve_env_path(name: str, *, default: str | Path) -> Path:
    configured = os.environ.get(name)
    if configured is not None:
        if not configured.strip():
            raise ValueError(f"{name} must not be empty")
        value: str | Path = configured
    else:
        value = default
    return Path(value).expanduser().resolve()
