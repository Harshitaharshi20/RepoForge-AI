"""Read-only integration tests against the pinned target/click repository."""

from __future__ import annotations

from pathlib import Path

from repoforge.intel.engine import analyze_repository

CLICK_BASELINE_HEAD = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"


def test_click_integration_read_only() -> None:
    repo_root = Path("target/click")
    assert repo_root.is_dir()

    index = analyze_repository(repo_root, expected_head=CLICK_BASELINE_HEAD)

    # Integrity verification
    assert index.integrity.verified is True
    assert index.integrity.expected_head_matched is True
    assert index.integrity.before.head_sha == CLICK_BASELINE_HEAD
    assert index.integrity.after.head_sha == CLICK_BASELINE_HEAD
    assert index.integrity.diff.head_changed is False
    assert index.integrity.diff.status_changed is False
    assert index.integrity.diff.modified_files == []
    assert index.integrity.diff.added_tracked == []
    assert index.integrity.diff.removed_tracked == []

    # Configuration and source discovery
    assert index.config.config_found is True
    assert index.config.name == "click"
    assert index.config.version == "8.5.1"
    assert index.config.layout == "src"
    assert index.config.source_roots == ["src"]
    assert index.config.test_paths == ["tests"]
    assert index.config.typing_paths == ["tests/typing"]
    assert index.packages == ["click"]
    assert index.summary.total_source_files == 17
    assert index.summary.parse_error_count == 0

    # Test categorization and non-coverage disclaimer enforcement
    assert index.summary.total_typing_files == 12
    assert index.summary.total_pytest_files >= 40
    assert index.summary.total_mappings > 0
    for mapping in index.test_mappings:
        assert mapping.is_runtime_coverage is False
        assert mapping.supporting_evidence
        assert 0.0 <= mapping.confidence <= 1.0
