from __future__ import annotations

import difflib
import base64
import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PATCH_PROPOSAL_VERSION = "v0"
APPLY_PAYLOAD_VERSION = "v0"
APPLY_PAYLOAD_TYPE = "full_file_after_content_b64"
DEFAULT_PROPOSAL_DIR = Path(".ayex/patch_proposals")
MAX_TARGET_SIZE_BYTES = 250 * 1024
MAX_PATCH_SIZE_BYTES = 25 * 1024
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


class PatchProposalError(ValueError):
    pass


def build_patch_proposal(
    *,
    target: str,
    replacement_text: str | None = None,
    find: str | None = None,
    replace: str | None = None,
    reason: str = "",
    project_root: str | Path = ".",
    patch_id: str | None = None,
    now: datetime | None = None,
) -> dict:
    root = Path(project_root).resolve()
    target_path, relative = safe_resolve_target(target, root)
    base_bytes = target_path.read_bytes()
    _reject_binary(base_bytes)
    if len(base_bytes) > MAX_TARGET_SIZE_BYTES:
        raise PatchProposalError("target_size_over_limit")
    base_text = base_bytes.decode("utf-8")

    operation = "replace_file"
    if replacement_text is None:
        operation = "find_replace"
        if find is None or replace is None:
            raise PatchProposalError("replacement_text_or_find_replace_required")
        count = base_text.count(find)
        if count != 1:
            raise PatchProposalError("find_replace_requires_exact_single_match")
        after_text = base_text.replace(find, replace, 1)
    else:
        after_text = str(replacement_text)

    diff = _unified_diff(relative, base_text, after_text)
    patch_size = len(diff.encode("utf-8"))
    if patch_size > MAX_PATCH_SIZE_BYTES:
        raise PatchProposalError("patch_size_over_limit")

    base_sha = sha256_bytes(base_bytes)
    after_sha = sha256_text(after_text)
    apply_payload = build_apply_payload(
        target_path=relative,
        base_sha256=base_sha,
        after_sha256_expected=after_sha,
        after_text=after_text,
    )
    created_at = _iso(now or datetime.now(timezone.utc))
    pid = patch_id or f"patch_{uuid.uuid4().hex}"
    proposal_payload = {
        "patch_id": pid,
        "target": relative,
        "operation": operation,
        "base_sha256": base_sha,
        "after_sha256_expected": after_sha,
        "diff": diff,
    }
    patch_sha = sha256_text(json.dumps(proposal_payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
    return {
        "patch_proposal_version": PATCH_PROPOSAL_VERSION,
        "patch_id": pid,
        "created_at": created_at,
        "created_by": "create_patch_proposal_cli",
        "status": "proposed",
        "reason": str(reason or ""),
        "targets": [
            {
                "path": relative,
                "operation": operation,
                "base_sha256": base_sha,
                "base_size": len(base_bytes),
                "after_sha256_expected": after_sha,
                "after_size": len(after_text.encode("utf-8")),
            }
        ],
        "patch": {
            "format": f"{operation}_diff",
            "patch_sha256": patch_sha,
            "patch_size": patch_size,
            "diff": diff,
            "diff_truncated": False,
        },
        "apply_payload": apply_payload,
        "safety": {
            "project_root_confined": True,
            "secret_path": False,
            "binary_file": False,
            "file_count": 1,
            "patch_size_ok": True,
            "target_size_ok": True,
            "symlink_safe": True,
        },
        "verification_plan": {
            "checks": [
                "base_hash_matches_before_apply",
                "patch_hash_matches_before_apply",
                "after_hash_matches_after_apply",
            ]
        },
    }


def build_apply_payload(*, target_path: str, base_sha256: str, after_sha256_expected: str, after_text: str) -> dict:
    raw = str(after_text).encode("utf-8")
    payload = {
        "apply_payload_version": APPLY_PAYLOAD_VERSION,
        "type": APPLY_PAYLOAD_TYPE,
        "encoding": "utf-8",
        "target_path": str(target_path or ""),
        "base_sha256": str(base_sha256 or ""),
        "after_sha256_expected": str(after_sha256_expected or ""),
        "after_content_b64": base64.b64encode(raw).decode("ascii"),
        "after_size_bytes": len(raw),
    }
    payload["apply_payload_sha256"] = apply_payload_sha256(payload)
    return payload


def apply_payload_sha256(payload: dict) -> str:
    return sha256_text(json.dumps(_apply_payload_signature_payload(payload), ensure_ascii=False, sort_keys=True, separators=(",", ":")))


def write_patch_proposal(proposal: dict, proposal_dir: str | Path = DEFAULT_PROPOSAL_DIR) -> Path:
    target = Path(proposal_dir) / f"{proposal['patch_id']}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(_jsonable(proposal), ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return target


def proposal_output_summary(proposal: dict, proposal_path: str | Path, *, dry_run: bool, proposal_written: bool) -> dict:
    target = proposal["targets"][0]
    patch = proposal["patch"]
    return {
        "ok": True,
        "dry_run": dry_run,
        "would_write_proposal": not bool(proposal_written),
        "proposal_written": bool(proposal_written),
        "patch_id": proposal["patch_id"],
        "target": target["path"],
        "base_sha256": target["base_sha256"],
        "after_sha256_expected": target["after_sha256_expected"],
        "patch_sha256": patch["patch_sha256"],
        "apply_payload_sha256": str((proposal.get("apply_payload") if isinstance(proposal.get("apply_payload"), dict) else {}).get("apply_payload_sha256") or ""),
        "diff_preview": str(patch["diff"])[:1000],
        "proposal_path": str(proposal_path),
    }


def safe_resolve_target(target: str, project_root: str | Path) -> tuple[Path, str]:
    raw = str(target or "")
    if not raw:
        raise PatchProposalError("target_required")
    candidate = Path(raw)
    if candidate.is_absolute():
        raise PatchProposalError("absolute_path_rejected")
    if any(part == ".." for part in candidate.parts):
        raise PatchProposalError("path_traversal_rejected")
    if _is_secret_path(raw):
        raise PatchProposalError("secret_path_rejected")
    root = Path(project_root).resolve()
    unresolved = root / candidate
    if unresolved.is_symlink() or _has_symlink_parent_unresolved(root, unresolved):
        raise PatchProposalError("symlink_target_rejected")
    resolved = unresolved.resolve()
    try:
        relative = str(resolved.relative_to(root))
    except ValueError as exc:
        raise PatchProposalError("outside_project_root_rejected") from exc
    if not resolved.exists() or not resolved.is_file():
        raise PatchProposalError("target_file_not_found")
    if resolved.is_symlink() or _has_symlink_parent(root, resolved):
        raise PatchProposalError("symlink_target_rejected")
    return resolved, relative


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(str(text).encode("utf-8")).hexdigest()


def _unified_diff(path: str, before: str, after: str) -> str:
    return "".join(
        difflib.unified_diff(
            before.splitlines(keepends=True),
            after.splitlines(keepends=True),
            fromfile=f"a/{path}",
            tofile=f"b/{path}",
            lineterm="",
        )
    )


def _reject_binary(raw: bytes) -> None:
    if b"\x00" in raw:
        raise PatchProposalError("binary_file_rejected")
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise PatchProposalError("binary_file_rejected") from exc


def _is_secret_path(path: str) -> bool:
    low = str(path or "").lower()
    return any(marker in low for marker in SECRET_PATH_MARKERS)


def _has_symlink_parent(root: Path, target: Path) -> bool:
    current = target
    while current != root:
        if current.is_symlink():
            return True
        current = current.parent
    return False


def _has_symlink_parent_unresolved(root: Path, target: Path) -> bool:
    current = target
    while current != root:
        if current.is_symlink():
            return True
        current = current.parent
    return False


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return value


def _apply_payload_signature_payload(payload: dict) -> dict:
    data = payload if isinstance(payload, dict) else {}
    return {
        "apply_payload_version": str(data.get("apply_payload_version") or ""),
        "type": str(data.get("type") or ""),
        "encoding": str(data.get("encoding") or ""),
        "target_path": str(data.get("target_path") or ""),
        "base_sha256": str(data.get("base_sha256") or ""),
        "after_sha256_expected": str(data.get("after_sha256_expected") or ""),
        "after_content_b64": str(data.get("after_content_b64") or ""),
        "after_size_bytes": int(data.get("after_size_bytes", 0) or 0),
    }
