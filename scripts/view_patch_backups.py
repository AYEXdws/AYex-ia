#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


DEFAULT_BACKUP_ROOT = Path(".ayex/patch_backups")


def read_backup_manifests(backup_root: str | Path = DEFAULT_BACKUP_ROOT) -> tuple[list[tuple[dict, Path]], int, bool]:
    root = Path(backup_root)
    if not root.exists():
        return [], 0, False
    rows: list[tuple[dict, Path]] = []
    malformed = 0
    for path in sorted(root.glob("**/backup_manifest.json")):
        try:
            manifest = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            malformed += 1
            continue
        if isinstance(manifest, dict):
            rows.append((manifest, path))
        else:
            malformed += 1
    return rows, malformed, True


def summarize_backup_manifest(manifest: dict, path: str | Path, *, show_manifest: bool = False) -> dict:
    target = _dict(manifest.get("target"))
    backup = _dict(manifest.get("backup"))
    safety = _dict(manifest.get("safety"))
    summary = {
        "backup_manifest_version": str(manifest.get("backup_manifest_version") or ""),
        "apply_id": str(manifest.get("apply_id") or ""),
        "created_at": str(manifest.get("created_at") or ""),
        "patch_id": str(manifest.get("patch_id") or ""),
        "approval_id": str(manifest.get("approval_id") or ""),
        "target_path": str(target.get("path") or ""),
        "absolute_path_sha256": str(target.get("absolute_path_sha256") or ""),
        "base_sha256": str(target.get("base_sha256") or ""),
        "current_sha256": str(target.get("current_sha256") or ""),
        "after_sha256_expected": str(target.get("after_sha256_expected") or ""),
        "target_size_bytes": int(target.get("size_bytes") or 0),
        "target_mode": str(target.get("mode") or ""),
        "backup_path": str(backup.get("path") or ""),
        "backup_sha256": str(backup.get("sha256") or ""),
        "backup_size_bytes": int(backup.get("size_bytes") or 0),
        "safety": {
            "project_root_confined": bool(safety.get("project_root_confined", False)),
            "secret_path": bool(safety.get("secret_path", False)),
            "symlink_safe": bool(safety.get("symlink_safe", False)),
            "single_file": bool(safety.get("single_file", False)),
        },
        "manifest_path": str(path),
    }
    if show_manifest:
        summary["manifest"] = _redacted_manifest(manifest)
    return summary


def filter_backups(
    backups: list[dict],
    *,
    patch_id: str = "",
    approval_id: str = "",
    apply_id: str = "",
    target: str = "",
) -> list[dict]:
    out = []
    for item in backups:
        if patch_id and item.get("patch_id") != patch_id:
            continue
        if approval_id and item.get("approval_id") != approval_id:
            continue
        if apply_id and item.get("apply_id") != apply_id:
            continue
        if target and item.get("target_path") != target:
            continue
        out.append(item)
    return out


def build_view_data(
    *,
    backup_root: str | Path = DEFAULT_BACKUP_ROOT,
    patch_id: str = "",
    approval_id: str = "",
    apply_id: str = "",
    target: str = "",
    show_manifest: bool = False,
) -> dict:
    rows, malformed, exists = read_backup_manifests(backup_root)
    backups = [summarize_backup_manifest(manifest, path, show_manifest=show_manifest) for manifest, path in rows]
    backups = filter_backups(backups, patch_id=patch_id, approval_id=approval_id, apply_id=apply_id, target=target)
    backups = sorted(backups, key=lambda item: _sort_key(item.get("created_at")), reverse=True)
    summary = {
        "backup_count": len(backups),
        "malformed_manifest_count": malformed,
    }
    return {
        "ok": True,
        "read_only": True,
        "backup_root_exists": exists,
        "summary": summary,
        "backups": backups,
    }


def render_table(data: dict) -> str:
    summary = _dict(data.get("summary"))
    lines = [
        "Patch backups viewer is read-only; backup file content is never displayed.",
        f"Summary: backups={summary.get('backup_count', 0)} malformed={summary.get('malformed_manifest_count', 0)}",
    ]
    if data.get("backups"):
        lines.extend(
            [
                "",
                f"{'CREATED':19} {'APPLY':18} {'PATCH':14} {'APPROVAL':14} {'TARGET':28} {'BASE':8} {'CURRENT':8} {'AFTER':8} {'BACKUP':8} {'SAFE':4} MANIFEST",
            ]
        )
        for item in data["backups"]:
            safe = _safety_ok(_dict(item.get("safety")))
            lines.append(
                f"{_short_ts(item.get('created_at')):19} "
                f"{_clip(item.get('apply_id'), 18):18} "
                f"{_clip(item.get('patch_id'), 14):14} "
                f"{_clip(item.get('approval_id'), 14):14} "
                f"{_clip(item.get('target_path'), 28):28} "
                f"{_short_hash(item.get('base_sha256')):8} "
                f"{_short_hash(item.get('current_sha256')):8} "
                f"{_short_hash(item.get('after_sha256_expected')):8} "
                f"{_short_hash(item.get('backup_sha256')):8} "
                f"{'yes' if safe else 'no':4} "
                f"{_clip(item.get('manifest_path'), 80)}"
            )
    return "\n".join(lines)


def render_json(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Read-only viewer for AYEX-IA patch backups.")
    parser.add_argument("--backup-root", default=str(DEFAULT_BACKUP_ROOT))
    parser.add_argument("--patch-id", default="")
    parser.add_argument("--approval-id", default="")
    parser.add_argument("--apply-id", default="")
    parser.add_argument("--target", default="")
    parser.add_argument("--show-manifest", action="store_true")
    parser.add_argument("--json", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    data = build_view_data(
        backup_root=args.backup_root,
        patch_id=args.patch_id,
        approval_id=args.approval_id,
        apply_id=args.apply_id,
        target=args.target,
        show_manifest=args.show_manifest,
    )
    print(render_json(data) if args.json else render_table(data))
    return 0


def _redacted_manifest(manifest: dict) -> dict:
    # Backup manifests should not contain content, but keep this projection explicit.
    allowed = {
        "backup_manifest_version",
        "apply_id",
        "created_at",
        "patch_id",
        "approval_id",
        "target",
        "backup",
        "safety",
    }
    return {key: manifest.get(key) for key in allowed if key in manifest}


def _safety_ok(safety: dict) -> bool:
    return (
        safety.get("project_root_confined") is True
        and safety.get("secret_path") is False
        and safety.get("symlink_safe") is True
        and safety.get("single_file") is True
    )


def _dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _sort_key(value: Any) -> str:
    return str(value or "")


def _short_ts(value: Any) -> str:
    return str(value or "").replace("T", " ").replace("Z", "")[:19]


def _short_hash(value: Any) -> str:
    return str(value or "")[:8]


def _clip(value: Any, limit: int) -> str:
    raw = str(value or "")
    if len(raw) <= limit:
        return raw
    return raw[: max(0, limit - 1)] + "…"


if __name__ == "__main__":
    raise SystemExit(main())
