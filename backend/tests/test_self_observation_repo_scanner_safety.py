from __future__ import annotations

from backend.src.self_observation.repo_scanner import (
    build_code_map,
    build_file_catalog,
    build_reader_summaries,
    build_repo_map,
)


def test_scanner_skips_symlink_files_and_directories_outside_root(tmp_path):
    outside = tmp_path.parent / f"{tmp_path.name}-outside"
    outside.mkdir()
    (outside / "private.py").write_text(
        "AYEX_JWT_SECRET='sensitive-looking-value'\ndef escaped():\n    return True\n",
        encoding="utf-8",
    )
    (tmp_path / "backend" / "src").mkdir(parents=True)
    (tmp_path / "README.md").write_text("# Safe repository\n", encoding="utf-8")
    (tmp_path / "backend" / "src" / "outside.py").symlink_to(outside / "private.py")
    (tmp_path / "linked-private").symlink_to(outside, target_is_directory=True)

    catalog = build_file_catalog(tmp_path)
    rendered = str(catalog)

    assert [item["path"] for item in catalog["items"]] == ["README.md"]
    assert catalog["scan"]["skipped"]["symlinks"] == 2
    assert "sensitive-looking-value" not in rendered
    assert str(outside) not in rendered


def test_scanner_stops_at_file_and_duration_budgets(tmp_path):
    for index in range(5):
        (tmp_path / f"file-{index}.md").write_text(f"# File {index}\n", encoding="utf-8")

    limited = build_file_catalog(tmp_path, max_files=2)
    expired = build_repo_map(tmp_path, max_duration_seconds=0)

    assert limited["total_files_indexed"] == 2
    assert limited["partial"] is True
    assert limited["scan"]["partial_reasons"] == ["file_count_limit"]
    assert expired["total_files_indexed"] == 0
    assert expired["scan"]["partial_reasons"] == ["duration_limit"]


def test_large_source_reads_are_bounded_and_report_partial_results(tmp_path):
    (tmp_path / "backend" / "src").mkdir(parents=True)
    (tmp_path / "frontend" / "src").mkdir(parents=True)
    large_source = "def visible():\n    return True\n" + ("# bounded filler\n" * 5000)
    (tmp_path / "backend" / "src" / "index.py").write_text(large_source, encoding="utf-8")
    (tmp_path / "README.md").write_text("# Reader\n" + ("safe text\n" * 5000), encoding="utf-8")

    code = build_code_map(tmp_path, max_total_bytes=192, max_file_bytes=128)
    readers = build_reader_summaries(tmp_path, limit=2, max_total_bytes=192, max_file_bytes=128)

    assert code["scan"]["usage"]["bytes_read"] <= 192
    assert readers["scan"]["usage"]["bytes_read"] <= 192
    assert code["partial"] is True
    assert readers["partial"] is True
    assert "per_file_byte_limit" in code["scan"]["partial_reasons"]
    assert all("summary_input_truncated" in item["risks"] for item in readers["items"])
    assert large_source not in str(code)
    assert large_source not in str(readers)


def test_excluded_directories_are_pruned_and_results_are_stable(tmp_path):
    for directory in (".git", ".ayex", "node_modules", "dist", "__pycache__"):
        nested = tmp_path / directory / "deep"
        nested.mkdir(parents=True)
        (nested / "private.txt").write_text("private payload must not be traversed", encoding="utf-8")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "main.py").write_text("def main():\n    return 1\n", encoding="utf-8")
    (tmp_path / ".env.local").write_text("AYEX_PASS=sensitive-looking-value\n", encoding="utf-8")

    first = build_file_catalog(tmp_path)
    second = build_file_catalog(tmp_path)

    assert first["items"] == second["items"]
    assert [item["path"] for item in first["items"]] == ["src/main.py"]
    assert first["scan"]["usage"] == second["scan"]["usage"]
    assert first["scan"]["skipped"] == second["scan"]["skipped"]
    assert first["scan"]["skipped"]["excluded_directories"] == 5
    assert first["scan"]["usage"]["files_seen"] == 2
    assert "private payload must not be traversed" not in str(first)
    assert "sensitive-looking-value" not in str(first)
