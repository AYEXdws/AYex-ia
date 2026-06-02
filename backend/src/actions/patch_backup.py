from __future__ import annotations

import hashlib
import json
import re
import secrets
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


BACKUP_MANIFEST_VERSION = "v0"
DEFAULT_PATCH_BACKUP_ROOT = Path(".ayex/patch_backups")
APPLY_ID_PATTERN = re.compile(r"^apply_\d{8}T\d{6}Z_[a-f0-9]{8,16}$")
_SHA256_PATTERN = re.compile(r"^[a-f0-9]{64}$")


class PatchBackupError(ValueError):
    pass


def generate_apply_id(*, now: datetime | None = None, suffix: str | None = None) -> str:
    ts = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    rand = str(suffix or secrets.token_hex(4)).lower()
    if not re.fullmatch(r"[a-f0-9]{8,16}", rand):
        raise PatchBackupError("apply_id_suffix_invalid")
    return f"apply_{ts}_{rand}"


def backup_directory_path(
    *,
    patch_id: str,
    apply_id: str,
    backup_root: str | Path = DEFAULT_PATCH_BACKUP_ROOT,
) -> Path:
    _require_id("patch_id", patch_id, prefix="patch_")
    _require_apply_id(apply_id)
    return Path(backup_root) / patch_id / apply_id


def backup_file_path(
    *,
    patch_id: str,
    apply_id: str,
    backup_root: str | Path = DEFAULT_PATCH_BACKUP_ROOT,
) -> Path:
    return backup_directory_path(patch_id=patch_id, apply_id=apply_id, backup_root=backup_root) / "target.backup"


def backup_manifest_path(
    *,
    patch_id: str,
    apply_id: str,
    backup_root: str | Path = DEFAULT_PATCH_BACKUP_ROOT,
) -> Path:
    return backup_directory_path(patch_id=patch_id, apply_id=apply_id, backup_root=backup_root) / "backup_manifest.json"


def build_backup_manifest(
    *,
    apply_id: str,
    patch_id: str,
    approval_id: str,
    target_path: str,
    absolute_target_path: str | Path,
    base_sha256: str,
    current_sha256: str,
    after_sha256_expected: str,
    target_size_bytes: int,
    target_mode: str,
    backup_path: str | Path,
    backup_sha256: str,
    backup_size_bytes: int,
    created_at: datetime | None = None,
    safety: dict | None = None,
) -> dict:
    _require_apply_id(apply_id)
    _require_id("patch_id", patch_id, prefix="patch_")
    _require_id("approval_id", approval_id, prefix="appr_")
    _require_relative_target(target_path)
    for name, value in (
        ("base_sha256", base_sha256),
        ("current_sha256", current_sha256),
        ("after_sha256_expected", after_sha256_expected),
        ("backup_sha256", backup_sha256),
    ):
        _require_sha(name, value)
    if int(target_size_bytes) < 0 or int(backup_size_bytes) < 0:
        raise PatchBackupError("size_invalid")

    safety_data = {
        "project_root_confined": True,
        "secret_path": False,
        "symlink_safe": True,
        "single_file": True,
    }
    safety_data.update(dict(safety or {}))
    created = created_at or datetime.now(timezone.utc)
    return {
        "backup_manifest_version": BACKUP_MANIFEST_VERSION,
        "apply_id": apply_id,
        "created_at": _iso(created),
        "patch_id": patch_id,
        "approval_id": approval_id,
        "target": {
            "path": str(target_path),
            "absolute_path_sha256": _sha256_text(str(Path(absolute_target_path).resolve())),
            "base_sha256": str(base_sha256),
            "current_sha256": str(current_sha256),
            "after_sha256_expected": str(after_sha256_expected),
            "size_bytes": int(target_size_bytes),
            "mode": str(target_mode or ""),
        },
        "backup": {
            "path": str(backup_path),
            "sha256": str(backup_sha256),
            "size_bytes": int(backup_size_bytes),
        },
        "safety": safety_data,
    }


def summarize_backup_manifest(manifest: dict) -> dict:
    target = manifest.get("target") if isinstance(manifest.get("target"), dict) else {}
    backup = manifest.get("backup") if isinstance(manifest.get("backup"), dict) else {}
    safety = manifest.get("safety") if isinstance(manifest.get("safety"), dict) else {}
    return {
        "backup_manifest_version": str(manifest.get("backup_manifest_version") or ""),
        "apply_id": str(manifest.get("apply_id") or ""),
        "patch_id": str(manifest.get("patch_id") or ""),
        "approval_id": str(manifest.get("approval_id") or ""),
        "target_path": str(target.get("path") or ""),
        "base_sha256": str(target.get("base_sha256") or ""),
        "current_sha256": str(target.get("current_sha256") or ""),
        "after_sha256_expected": str(target.get("after_sha256_expected") or ""),
        "backup_path": str(backup.get("path") or ""),
        "backup_sha256": str(backup.get("sha256") or ""),
        "project_root_confined": bool(safety.get("project_root_confined", False)),
        "symlink_safe": bool(safety.get("symlink_safe", False)),
        "single_file": bool(safety.get("single_file", False)),
    }


def validate_backup_manifest(manifest: dict) -> tuple[bool, str]:
    try:
        _validate_backup_manifest_or_raise(manifest)
    except Exception as exc:
        return False, str(exc) or exc.__class__.__name__
    return True, ""


def write_backup_artifacts_for_test(*, source_path: str | Path, manifest: dict, manifest_path: str | Path) -> dict:
    ok, reason = validate_backup_manifest(manifest)
    if not ok:
        raise PatchBackupError(reason)
    src = Path(source_path)
    backup_path = Path(manifest["backup"]["path"])
    target_manifest_path = Path(manifest_path)
    backup_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, backup_path)
    target_manifest_path.parent.mkdir(parents=True, exist_ok=True)
    target_manifest_path.write_text(json.dumps(_jsonable(manifest), ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return {
        "backup_written": True,
        "manifest_written": True,
        "backup_path": str(backup_path),
        "manifest_path": str(target_manifest_path),
        "backup_sha256": hash_file(backup_path),
    }


def hash_file(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _validate_backup_manifest_or_raise(manifest: dict) -> None:
    if not isinstance(manifest, dict):
        raise PatchBackupError("manifest_not_dict")
    if manifest.get("backup_manifest_version") != BACKUP_MANIFEST_VERSION:
        raise PatchBackupError("backup_manifest_version_invalid")
    _require_apply_id(str(manifest.get("apply_id") or ""))
    _require_id("patch_id", str(manifest.get("patch_id") or ""), prefix="patch_")
    _require_id("approval_id", str(manifest.get("approval_id") or ""), prefix="appr_")
    target = manifest.get("target") if isinstance(manifest.get("target"), dict) else {}
    backup = manifest.get("backup") if isinstance(manifest.get("backup"), dict) else {}
    safety = manifest.get("safety") if isinstance(manifest.get("safety"), dict) else {}
    _require_relative_target(str(target.get("path") or ""))
    for key in ("absolute_path_sha256", "base_sha256", "current_sha256", "after_sha256_expected"):
        _require_sha(f"target.{key}", str(target.get(key) or ""))
    _require_sha("backup.sha256", str(backup.get("sha256") or ""))
    if target.get("current_sha256") != target.get("base_sha256"):
        raise PatchBackupError("current_hash_not_base_hash")
    if backup.get("sha256") != target.get("current_sha256"):
        raise PatchBackupError("backup_hash_not_current_hash")
    if int(target.get("size_bytes", -1)) != int(backup.get("size_bytes", -2)):
        raise PatchBackupError("backup_size_not_target_size")
    if not str(backup.get("path") or ""):
        raise PatchBackupError("backup_path_missing")
    if safety.get("project_root_confined") is not True:
        raise PatchBackupError("project_root_confined_false")
    if safety.get("secret_path") is not False:
        raise PatchBackupError("secret_path_true")
    if safety.get("symlink_safe") is not True:
        raise PatchBackupError("symlink_safe_false")
    if safety.get("single_file") is not True:
        raise PatchBackupError("single_file_false")


def _require_apply_id(apply_id: str) -> None:
    if not APPLY_ID_PATTERN.fullmatch(str(apply_id or "")):
        raise PatchBackupError("apply_id_invalid")


def _require_id(name: str, value: str, *, prefix: str) -> None:
    if not str(value or "").startswith(prefix):
        raise PatchBackupError(f"{name}_invalid")


def _require_relative_target(path: str) -> None:
    value = str(path or "")
    if not value:
        raise PatchBackupError("target_path_missing")
    candidate = Path(value)
    if candidate.is_absolute() or any(part == ".." for part in candidate.parts):
        raise PatchBackupError("target_path_not_relative")


def _require_sha(name: str, value: str) -> None:
    if not _SHA256_PATTERN.fullmatch(str(value or "")):
        raise PatchBackupError(f"{name}_invalid")


def _sha256_text(text: str) -> str:
    return hashlib.sha256(str(text).encode("utf-8")).hexdigest()


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, Path):
        return str(value)
    return value
