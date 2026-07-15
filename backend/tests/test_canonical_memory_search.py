from __future__ import annotations

import sqlite3

from backend.src.memory.sqlite_state import SQLiteStateStore


def _apply(
    store: SQLiteStateStore,
    *,
    review_item_id: str,
    content: str,
    project_id: str = "",
    memory_type: str = "decision",
) -> dict:
    record, reason = store.apply_memory_record(
        review_item_id=review_item_id,
        memory_type=memory_type,
        content=content,
        project_id=project_id,
        confidence=0.8,
    )
    assert reason == ""
    assert record is not None
    return record


def test_canonical_search_preserves_project_ranking_and_scope(tmp_path):
    store = SQLiteStateStore(tmp_path / "state.db")
    global_record = _apply(
        store,
        review_item_id="global-review",
        content="Shared architecture decision",
    )
    selected_record = _apply(
        store,
        review_item_id="selected-review",
        content="Shared architecture decision",
        project_id="project-a",
    )
    _apply(
        store,
        review_item_id="other-review",
        content="Shared architecture decision",
        project_id="project-b",
    )

    selected = store.search_canonical_memory_records(
        query="shared architecture",
        project_id="project-a",
        limit=10,
    )
    global_only = store.search_canonical_memory_records(query="shared architecture", limit=10)

    assert [row["id"] for row in selected] == [selected_record["id"], global_record["id"]]
    assert [row["id"] for row in global_only] == [global_record["id"]]
    assert all(set(row) == {"id", "category", "content", "project_id"} for row in selected)


def test_canonical_search_excludes_orphan_rollback_and_unapplied_hypothesis(tmp_path):
    store = SQLiteStateStore(tmp_path / "state.db")
    store.write_long_term_memory(
        category="legacy",
        content="ORPHANED_LEGACY_VALUE",
        memory_key="legacy-only",
    )
    eligible = _apply(
        store,
        review_item_id="eligible-review",
        content="Eligible canonical preference",
        memory_type="adaptive_preference",
    )
    rolled_back = _apply(
        store,
        review_item_id="rollback-review",
        content="ROLLED_BACK_VALUE",
    )
    unapplied = _apply(
        store,
        review_item_id="hypothesis-review",
        content="UNAPPLIED_HYPOTHESIS_VALUE",
        memory_type="behavioral_pattern",
    )
    store.undo_memory_record(rolled_back["id"])
    with sqlite3.connect(store.path) as conn:
        conn.execute(
            "UPDATE memory_records SET review_status='candidate' WHERE id=?",
            (unapplied["id"],),
        )

    canonical = store.search_canonical_memory_records(query="canonical value hypothesis", limit=20)
    compatibility = store.search_long_term_memory(query="canonical value hypothesis", limit=20)

    assert [row["id"] for row in canonical] == [eligible["id"]]
    assert compatibility == canonical
    rendered = repr(canonical)
    assert "ORPHANED_LEGACY_VALUE" not in rendered
    assert "ROLLED_BACK_VALUE" not in rendered
    assert "UNAPPLIED_HYPOTHESIS_VALUE" not in rendered


def test_canonical_search_caps_result_count(tmp_path):
    store = SQLiteStateStore(tmp_path / "state.db")
    for index in range(25):
        _apply(
            store,
            review_item_id=f"review-{index}",
            content=f"Bounded canonical memory {index}",
        )

    rows = store.search_canonical_memory_records(query="bounded canonical", limit=1_000)

    assert len(rows) == 20
