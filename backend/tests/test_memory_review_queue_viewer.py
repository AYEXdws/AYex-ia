from __future__ import annotations

import hashlib
import json

import scripts.view_memory_review_queue as viewer
from backend.src.context_engine.candidates import MemoryCandidateType, extract_memory_candidates_from_user_text
from backend.src.context_engine.review_queue import append_memory_review_queue_item, build_memory_review_queue_item_from_candidate


def _candidate(text: str, candidate_type: MemoryCandidateType):
    batch = extract_memory_candidates_from_user_text(text)
    return next(item for item in batch.candidates if item.candidate_type == candidate_type)


def _write_queue(path):
    identity = build_memory_review_queue_item_from_candidate(
        _candidate("Bana Ayex diye hitap et.", MemoryCandidateType.STABLE_IDENTITY),
        created_at="2026-05-20T00:00:00Z",
        review_item_id="memreview_identity",
    )
    tooly = build_memory_review_queue_item_from_candidate(
        _candidate("Toolyflow’da SEO’ya geçtik.", MemoryCandidateType.PROJECT_KNOWLEDGE),
        created_at="2026-05-20T00:00:01Z",
        review_item_id="memreview_tooly",
    )
    append_memory_review_queue_item(path, identity)
    append_memory_review_queue_item(path, tooly)
    return identity, tooly


def test_viewer_missing_queue_file_is_safe(tmp_path):
    data = viewer.build_view_data(queue_path=tmp_path / "missing.jsonl")

    assert data["ok"] is True
    assert data["read_only"] is True
    assert data["queue_exists"] is False
    assert data["summary"]["total_count"] == 0
    assert data["items"] == []


def test_viewer_json_lists_items_and_filters_by_status_type_project_sensitivity(tmp_path):
    path = tmp_path / "queue.jsonl"
    _write_queue(path)

    all_data = viewer.build_view_data(queue_path=path)
    type_data = viewer.build_view_data(queue_path=path, candidate_type="project_knowledge")
    project_data = viewer.build_view_data(queue_path=path, project_id="toolyflow")
    sensitivity_data = viewer.build_view_data(queue_path=path, sensitivity="low")
    status_data = viewer.build_view_data(queue_path=path, status="pending_review")

    assert all_data["summary"]["total_count"] == 2
    assert len(type_data["items"]) == 1
    assert type_data["items"][0]["candidate_type"] == "project_knowledge"
    assert len(project_data["items"]) == 1
    assert project_data["items"][0]["detected_project_id"] == "toolyflow"
    assert sensitivity_data["summary"]["total_count"] == 2
    assert status_data["summary"]["pending_count"] == 2


def test_viewer_limit_works(tmp_path):
    path = tmp_path / "queue.jsonl"
    _write_queue(path)

    data = viewer.build_view_data(queue_path=path, limit=1)

    assert data["summary"]["total_count"] == 1
    assert len(data["items"]) == 1


def test_viewer_handles_malformed_lines(tmp_path):
    path = tmp_path / "queue.jsonl"
    identity, _tooly = _write_queue(path)
    path.write_text(json.dumps(identity.model_dump(mode="json")) + "\nnot-json\n", encoding="utf-8")

    data = viewer.build_view_data(queue_path=path)

    assert data["summary"]["total_count"] == 1
    assert data["summary"]["malformed_count"] == 1


def test_viewer_json_and_table_output_exclude_absolute_paths_and_oversized_evidence(tmp_path):
    path = tmp_path / "queue.jsonl"
    candidate = _candidate("Bana Ayex diye hitap et.", MemoryCandidateType.STABLE_IDENTITY).model_copy(
        update={"evidence_excerpt": "/Users/ayexdws/private token=abc123 " + ("raw " * 80)}
    )
    item = build_memory_review_queue_item_from_candidate(candidate, created_at="2026-05-20T00:00:00Z")
    append_memory_review_queue_item(path, item)

    data = viewer.build_view_data(queue_path=path)
    json_output = viewer.render_json(data)
    table_output = viewer.render_table(data)
    combined = json_output + table_output

    assert "/Users/" not in combined
    assert "abc123" not in combined
    assert "raw raw raw raw raw raw raw raw raw raw raw raw raw raw raw raw raw raw raw raw" not in combined


def test_viewer_does_not_mutate_fixture_file(tmp_path):
    path = tmp_path / "queue.jsonl"
    _write_queue(path)
    before = hashlib.sha256(path.read_bytes()).hexdigest()

    viewer.build_view_data(queue_path=path)
    viewer.render_table(viewer.build_view_data(queue_path=path))
    viewer.render_json(viewer.build_view_data(queue_path=path))

    after = hashlib.sha256(path.read_bytes()).hexdigest()
    assert after == before


def test_cli_main_outputs_json_for_temp_queue(tmp_path, capsys):
    path = tmp_path / "queue.jsonl"
    _write_queue(path)

    code = viewer.main(["--queue-path", str(path), "--type", "stable_identity", "--json"])

    captured = capsys.readouterr()
    assert code == 0
    assert '"read_only": true' in captured.out
    assert "stable_identity" in captured.out
