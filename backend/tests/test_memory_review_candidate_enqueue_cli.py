from __future__ import annotations

import hashlib
import json

import scripts.enqueue_memory_review_candidates as enqueue
from backend.src.context_engine.review_queue import read_memory_review_queue_items


def test_behavioral_pattern_dry_run_would_enqueue_without_mutation(tmp_path):
    path = tmp_path / "queue.jsonl"

    data = enqueue.build_enqueue_data(
        text="Uzun altyapı fazlarında somut sonuç görmeyince motivasyonum düşüyor.",
        queue_path=path,
    )

    assert data["ok"] is True
    assert data["read_only"] is True
    assert data["dry_run"] is True
    assert data["candidate_count"] == 1
    assert data["enqueueable_count"] == 1
    assert data["would_enqueue_count"] == 1
    assert data["enqueued_count"] == 0
    assert not path.exists()


def test_behavioral_pattern_apply_creates_pending_review_item_in_temp_queue(tmp_path):
    path = tmp_path / "queue.jsonl"

    data = enqueue.build_enqueue_data(
        text="Uzun altyapı fazlarında somut sonuç görmeyince motivasyonum düşüyor.",
        queue_path=path,
        apply=True,
    )

    rows, malformed, exists = read_memory_review_queue_items(path)
    assert data["ok"] is True
    assert data["read_only"] is False
    assert data["enqueued_count"] == 1
    assert exists is True
    assert malformed == 0
    assert len(rows) == 1
    assert rows[0].review_status == "pending_review"
    assert rows[0].candidate_type == "behavioral_pattern"


def test_toolyflow_project_knowledge_apply_preserves_detected_project(tmp_path):
    path = tmp_path / "queue.jsonl"

    data = enqueue.build_enqueue_data(text="Toolyflow’da SEO’ya geçtik.", queue_path=path, apply=True)

    rows, _malformed, _exists = read_memory_review_queue_items(path)
    assert data["enqueued_count"] == 1
    assert rows[0].candidate_type == "project_knowledge"
    assert rows[0].detected_project_id == "toolyflow"


def test_stable_identity_apply_appends_identity_item(tmp_path):
    path = tmp_path / "queue.jsonl"

    data = enqueue.build_enqueue_data(text="Bana Ayex diye hitap et.", queue_path=path, apply=True)

    rows, _malformed, _exists = read_memory_review_queue_items(path)
    assert data["enqueued_count"] == 1
    assert rows[0].candidate_type == "stable_identity"
    assert rows[0].requires_user_review is True


def test_generic_technical_command_has_no_enqueueable_candidate(tmp_path):
    path = tmp_path / "queue.jsonl"

    data = enqueue.build_enqueue_data(text="Git diff komutunu ver.", queue_path=path, apply=True)

    assert data["candidate_count"] == 0
    assert data["enqueueable_count"] == 0
    assert data["enqueued_count"] == 0
    assert not path.exists()


def test_duplicate_pending_item_is_suppressed_by_default(tmp_path):
    path = tmp_path / "queue.jsonl"
    text = "Bana Ayex diye hitap et."

    first = enqueue.build_enqueue_data(text=text, queue_path=path, apply=True)
    second = enqueue.build_enqueue_data(text=text, queue_path=path, apply=True)

    rows, _malformed, _exists = read_memory_review_queue_items(path)
    assert first["enqueued_count"] == 1
    assert second["enqueued_count"] == 0
    assert second["duplicate_suppressed_count"] == 1
    assert len(rows) == 1


def test_allow_duplicate_permits_second_append(tmp_path):
    path = tmp_path / "queue.jsonl"
    text = "Bana Ayex diye hitap et."

    enqueue.build_enqueue_data(text=text, queue_path=path, apply=True)
    data = enqueue.build_enqueue_data(text=text, queue_path=path, apply=True, allow_duplicate=True)

    rows, _malformed, _exists = read_memory_review_queue_items(path)
    assert data["enqueued_count"] == 1
    assert data["duplicate_suppressed_count"] == 0
    assert len(rows) == 2


def test_malformed_queue_line_does_not_block_valid_enqueue(tmp_path):
    path = tmp_path / "queue.jsonl"
    path.write_text("not-json\n", encoding="utf-8")

    data = enqueue.build_enqueue_data(text="Bana Ayex diye hitap et.", queue_path=path, apply=True)

    rows, malformed, _exists = read_memory_review_queue_items(path)
    assert data["ok"] is True
    assert data["malformed_queue_count"] == 1
    assert malformed == 1
    assert len(rows) == 1


def test_output_excludes_absolute_paths_and_raw_oversized_text(tmp_path):
    path = tmp_path / "queue.jsonl"
    text = "/Users/ayexdws/private token=abc123 " + ("raw " * 80) + " Bana Ayex diye hitap et."

    data = enqueue.build_enqueue_data(text=text, queue_path=path)
    combined = enqueue.render_json(data) + enqueue.render_table(data)

    assert "/Users/" not in combined
    assert str(tmp_path) not in combined
    assert "abc123" not in combined
    assert "raw raw raw raw raw raw raw raw raw raw raw raw raw raw raw raw raw raw raw raw" not in combined


def test_json_mode_is_parseable_and_safe(tmp_path):
    path = tmp_path / "queue.jsonl"
    data = enqueue.build_enqueue_data(text="Toolyflow’da SEO’ya geçtik.", queue_path=path)

    parsed = json.loads(enqueue.render_json(data))

    assert parsed["ok"] is True
    assert parsed["read_only"] is True
    assert parsed["candidate_type_counts"]["project_knowledge"] == 1
    assert str(tmp_path) not in json.dumps(parsed, ensure_ascii=False)


def test_default_cli_mode_does_not_mutate_queue(tmp_path, capsys):
    path = tmp_path / "queue.jsonl"

    code = enqueue.main(["--text", "Bana Ayex diye hitap et.", "--queue-path", str(path), "--json"])

    captured = capsys.readouterr()
    assert code == 0
    assert '"dry_run": true' in captured.out
    assert '"would_enqueue_count": 1' in captured.out
    assert not path.exists()


def test_view_helpers_do_not_mutate_existing_temp_queue(tmp_path):
    path = tmp_path / "queue.jsonl"
    enqueue.build_enqueue_data(text="Toolyflow’da SEO’ya geçtik.", queue_path=path, apply=True)
    before = hashlib.sha256(path.read_bytes()).hexdigest()

    enqueue.build_enqueue_data(text="Git diff komutunu ver.", queue_path=path)
    enqueue.render_table(enqueue.build_enqueue_data(text="Bana Ayex diye hitap et.", queue_path=path))

    after = hashlib.sha256(path.read_bytes()).hexdigest()
    assert after == before
