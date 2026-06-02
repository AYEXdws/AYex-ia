#!/usr/bin/env python3
from __future__ import annotations

import json
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / ".ayex"
MEMORY_CONVERSATIONS = DATA_DIR / "memory_conversations_ahmet.jsonl"
SESSIONS_INDEX = DATA_DIR / "chats" / "sessions.json"
SESSIONS_DIR = DATA_DIR / "chats" / "sessions"
STATE_DB = DATA_DIR / "state.db"
QUARANTINE_DIR = DATA_DIR / "quarantine_bad_memory"

STALE_MARKERS = (
    "coingecko",
    "bbc",
    "the hacker news",
    "hacker news",
    "bitcoin rises",
    "intel brief",
    "intelligence brief",
    "guncel veri var",
    "güncel veri var",
    "kripto piyasa analizi",
)


def main() -> None:
    backup_dir = DATA_DIR / "cleanup_backups" / datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_dir.mkdir(parents=True, exist_ok=False)
    QUARANTINE_DIR.mkdir(parents=True, exist_ok=True)

    session_files = sorted(path for path in SESSIONS_DIR.glob("*.jsonl") if _contains_stale(path.read_text(encoding="utf-8", errors="ignore")))
    memory_event_files = sorted(
        path for path in DATA_DIR.glob("memory_events_*.jsonl") if _contains_stale(path.read_text(encoding="utf-8", errors="ignore"))
    )
    _backup_file(STATE_DB, backup_dir)
    _backup_file(MEMORY_CONVERSATIONS, backup_dir)
    _backup_file(SESSIONS_INDEX, backup_dir)
    for path in session_files:
        _backup_file(path, backup_dir)
    for path in memory_event_files:
        _backup_file(path, backup_dir)

    print(f"Backup directory: {backup_dir}")
    print(f"Session files to quarantine: {len(session_files)}")
    for path in session_files:
        print(f"  - {path.relative_to(ROOT)}")

    removed_memory_lines = _clean_memory_conversations()
    removed_event_lines = _clean_jsonl_files(memory_event_files)
    updated_session_previews = _clean_sessions_index()
    quarantined = _quarantine_session_files(session_files)
    sqlite_deleted = _clean_sqlite_session_memory()

    print("Cleanup summary:")
    print(f"  JSONL lines removed from {MEMORY_CONVERSATIONS.relative_to(ROOT)}: {removed_memory_lines}")
    print(f"  JSONL lines removed from memory_events_*.jsonl: {removed_event_lines}")
    print(f"  sessions.json title/preview fields replaced: {updated_session_previews}")
    print(f"  session files quarantined: {quarantined}")
    print(f"  SQLite session_memory rows deleted: {sqlite_deleted}")


def _clean_memory_conversations() -> int:
    if not MEMORY_CONVERSATIONS.exists():
        return 0
    lines = MEMORY_CONVERSATIONS.read_text(encoding="utf-8").splitlines()
    kept: list[str] = []
    removed = 0
    for line in lines:
        if _contains_stale(line):
            removed += 1
            continue
        kept.append(line)
    MEMORY_CONVERSATIONS.write_text(("\n".join(kept) + ("\n" if kept else "")), encoding="utf-8")
    return removed


def _clean_jsonl_files(paths: list[Path]) -> int:
    removed = 0
    for path in paths:
        lines = path.read_text(encoding="utf-8").splitlines()
        kept: list[str] = []
        for line in lines:
            if _contains_stale(line):
                removed += 1
                continue
            kept.append(line)
        path.write_text(("\n".join(kept) + ("\n" if kept else "")), encoding="utf-8")
    return removed


def _clean_sessions_index() -> int:
    if not SESSIONS_INDEX.exists():
        return 0
    data = json.loads(SESSIONS_INDEX.read_text(encoding="utf-8") or "{}")
    changed = 0
    if isinstance(data, dict):
        rows = [item for item in data.values() if isinstance(item, dict)]
    elif isinstance(data, list):
        rows = [item for item in data if isinstance(item, dict)]
    else:
        return 0
    for item in rows:
        title = str(item.get("title") or "")
        preview = str(item.get("last_preview") or "")
        if title and _contains_stale(title):
            item["title"] = "[quarantined stale intel/memory title]"
            changed += 1
        if preview and _contains_stale(preview):
            item["last_preview"] = "[quarantined stale intel/memory preview]"
            changed += 1
    SESSIONS_INDEX.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return changed


def _quarantine_session_files(session_files: list[Path]) -> int:
    moved = 0
    for path in session_files:
        target = QUARANTINE_DIR / path.name
        if target.exists():
            target = QUARANTINE_DIR / f"{path.stem}.{datetime.now().strftime('%Y%m%d%H%M%S')}{path.suffix}"
        shutil.move(str(path), str(target))
        moved += 1
    return moved


def _clean_sqlite_session_memory() -> int:
    if not STATE_DB.exists():
        return 0
    conn = sqlite3.connect(str(STATE_DB))
    try:
        rows = conn.execute("SELECT id, content FROM session_memory").fetchall()
        stale_ids = [row[0] for row in rows if _contains_stale(str(row[1] or ""))]
        if not stale_ids:
            return 0
        conn.executemany("DELETE FROM session_memory WHERE id = ?", [(row_id,) for row_id in stale_ids])
        conn.commit()
        return len(stale_ids)
    finally:
        conn.close()


def _backup_file(path: Path, backup_dir: Path) -> None:
    if not path.exists():
        return
    target = backup_dir / path.relative_to(DATA_DIR)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, target)


def _contains_stale(text: str) -> bool:
    normalized = _normalize(text)
    return any(marker in normalized for marker in STALE_MARKERS)


def _normalize(text: str) -> str:
    out = str(text or "").lower()
    repl = {
        "ı": "i",
        "ğ": "g",
        "ü": "u",
        "ş": "s",
        "ö": "o",
        "ç": "c",
    }
    for src, dst in repl.items():
        out = out.replace(src, dst)
    out = out.replace("\u0307", "")
    return out


if __name__ == "__main__":
    main()
