"""Shared fixtures for creating temporary Git repositories in unit tests."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Callable

import pytest


def _git(repo: Path, *args: str) -> str:
    res = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=True,
    )
    return res.stdout.strip()


@pytest.fixture
def make_git_repo(tmp_path: Path) -> Callable[[str, dict[str, str]], Path]:
    """Create a temporary Git repository populated with files and an initial commit."""

    def _create(name: str, files: dict[str, str]) -> Path:
        repo = tmp_path / name
        repo.mkdir(parents=True, exist_ok=True)
        _git(repo, "init")
        _git(repo, "config", "user.email", "test@repoforge.local")
        _git(repo, "config", "user.name", "RepoForge Test")

        for rel_path, content in files.items():
            target = repo / rel_path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")

        _git(repo, "add", ".")
        _git(repo, "commit", "-m", "initial fixture commit")
        return repo

    return _create
