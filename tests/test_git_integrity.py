"""Unit tests for repository integrity verification and Git error handling."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Callable

import pytest

from repoforge.intel.errors import GitCommandError
from repoforge.intel.errors import IntegrityViolationError
from repoforge.intel.errors import InvalidRepoPathError
from repoforge.intel.git_inspector import capture_git_snapshot
from repoforge.intel.git_inspector import compare_git_snapshots
from repoforge.intel.git_inspector import enforce_clean_baseline
from repoforge.intel.git_inspector import enforce_integrity


def test_invalid_repo_paths(tmp_path: Path) -> None:
    missing = tmp_path / "does_not_exist"
    with pytest.raises(InvalidRepoPathError, match="does not exist"):
        capture_git_snapshot(missing)

    regular_file = tmp_path / "file.txt"
    regular_file.write_text("hello", encoding="utf-8")
    with pytest.raises(InvalidRepoPathError, match="not a directory"):
        capture_git_snapshot(regular_file)


def test_non_git_directory_subdirectory_and_empty_git_repo(
    tmp_path: Path,
    make_git_repo: Callable[[str, dict[str, str]], Path],
) -> None:
    plain_dir = tmp_path / "plain"
    plain_dir.mkdir()
    with pytest.raises(GitCommandError, match="Git command failed"):
        capture_git_snapshot(plain_dir)

    unborn = tmp_path / "unborn"
    unborn.mkdir()
    subprocess.run(["git", "-C", str(unborn), "init"], check=True, capture_output=True)
    with pytest.raises(GitCommandError, match="rev-parse HEAD"):
        capture_git_snapshot(unborn)

    nested_repo = make_git_repo("nested", {"src/pkg/__init__.py": ""})
    with pytest.raises(GitCommandError, match="subdirectory of Git worktree"):
        capture_git_snapshot(nested_repo / "src")


def test_sha256_snapshot_and_modification_detection(
    make_git_repo: Callable[[str, dict[str, str]], Path],
) -> None:
    repo = make_git_repo(
        "sample_repo",
        {
            "src/alpha/__init__.py": "VALUE = 1\n",
            "src/alpha/core.py": "def greet() -> str:\n    return 'hi'\n",
        },
    )

    before, _ = capture_git_snapshot(repo)
    assert before.tracked_file_count == 2
    assert before.is_dirty is False
    assert "src/alpha/core.py" in before.file_hashes

    # Unchanged state verifies cleanly.
    after_clean, _ = capture_git_snapshot(repo)
    clean_verification = compare_git_snapshots(
        before, after_clean, expected_head=before.head_sha
    )
    assert clean_verification.verified is True
    assert clean_verification.expected_head_matched is True
    enforce_integrity(clean_verification)

    # Mutate tracked file and add an untracked file.
    (repo / "src/alpha/core.py").write_text(
        "def greet() -> str:\n    return 'tampered'\n", encoding="utf-8"
    )
    (repo / "untracked.txt").write_text("oops\n", encoding="utf-8")

    after_dirty, _ = capture_git_snapshot(repo)
    dirty_verification = compare_git_snapshots(before, after_dirty)
    assert dirty_verification.verified is False
    assert dirty_verification.diff.status_changed is True
    assert dirty_verification.diff.modified_files == ["src/alpha/core.py"]

    with pytest.raises(IntegrityViolationError, match="src/alpha/core.py"):
        enforce_integrity(dirty_verification)


def test_expected_head_mismatch_and_clean_baseline_policy(
    make_git_repo: Callable[[str, dict[str, str]], Path],
) -> None:
    repo = make_git_repo("head_check", {"alpha/__init__.py": ""})
    snap, _ = capture_git_snapshot(repo)

    assert enforce_clean_baseline(snap, expected_head=snap.head_sha.upper()) == snap.head_sha

    with pytest.raises(IntegrityViolationError, match="40-character hexadecimal"):
        enforce_clean_baseline(snap, expected_head="deadbeef")

    verification = compare_git_snapshots(snap, snap, expected_head="0" * 40)
    assert verification.verified is False
    assert verification.expected_head_matched is False
    with pytest.raises(IntegrityViolationError, match="did not match expected"):
        enforce_integrity(verification)
