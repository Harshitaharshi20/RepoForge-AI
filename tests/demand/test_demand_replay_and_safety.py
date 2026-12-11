"""Tests for offline replay determinism, provenance preservation, and output safety."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any
from typing import Callable

import pytest

from repoforge.demand.engine import discover_demand
from repoforge.demand.errors import SnapshotValidationError
from repoforge.demand.models import GitHubSnapshot
from repoforge.demand.models import RetrievalMetadata
from repoforge.demand.models import compute_snapshot_fingerprint
from repoforge.demand.reporter import DEMAND_MANIFEST_ENGINE
from repoforge.demand.reporter import DEMAND_REPORT_PREFIX
from repoforge.demand.reporter import DEMAND_SNAPSHOT_ENGINE
from repoforge.intel.errors import UnsafeOutputPathError
from repoforge.intel.output_guard import OutputDestinationSpec
from repoforge.intel.output_guard import validate_output_path_set

CLICK_BASELINE_HEAD = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"


def _synthetic_snapshot(
    owner: str,
    repo: str,
    *,
    retrieved_at: str = "2026-12-01T00:00:00Z",
) -> GitHubSnapshot:
    raw_issues: list[dict[str, Any]] = [
        {
            "number": 201,
            "title": "Add support for default value callback in Option",
            "body": "Problem: Option defaults cannot depend on sibling params.\nDescribe the solution: allow lazy default callback.",
            "html_url": f"https://github.com/{owner}/{repo}/issues/201",
            "state": "open",
            "labels": [{"name": "enhancement"}],
            "comments": 3,
            "reactions": {"total_count": 5, "+1": 5},
            "created_at": "2026-11-01T00:00:00Z",
            "updated_at": "2026-11-10T00:00:00Z",
        },
        {
            "number": 202,
            "title": "Bug: crash on invalid UTF-8 input",
            "body": "Steps to reproduce:\nTraceback (most recent call last):",
            "html_url": f"https://github.com/{owner}/{repo}/issues/202",
            "state": "open",
            "labels": [{"name": "bug"}],
            "comments": 1,
            "reactions": {"total_count": 0, "+1": 0},
            "created_at": "2026-11-02T00:00:00Z",
            "updated_at": "2026-11-02T00:00:00Z",
        },
        {
            "number": 203,
            "title": "Question about option formatting?",
            "body": "How do I align custom help columns?",
            "html_url": f"https://github.com/{owner}/{repo}/issues/203",
            "state": "closed",
            "labels": [{"name": "question"}],
            "comments": 2,
            "reactions": {"total_count": 1, "+1": 1},
            "created_at": "2026-11-03T00:00:00Z",
            "updated_at": "2026-11-04T00:00:00Z",
        },
    ]
    fp = compute_snapshot_fingerprint(owner, repo, raw_issues)
    return GitHubSnapshot(
        owner=owner,
        repo=repo,
        remote_url=f"https://github.com/{owner}/{repo}.git",
        snapshot_fingerprint=fp,
        retrieval=RetrievalMetadata(
            retrieved_at=retrieved_at,
            api_base_url="https://api.github.com",
            state_filter="all",
            max_issues=100,
            max_pages=5,
            pages_fetched=1,
            raw_items_received=3,
            pull_requests_excluded=0,
            authenticated=False,
        ),
        raw_issues=raw_issues,
    )


def _init_repo_with_remote(
    make_git_repo: Callable[[str, dict[str, str]], Path],
    name: str,
    remote_url: str,
) -> Path:
    repo = make_git_repo(
        name,
        {
            "pyproject.toml": f"[project]\nname = '{name}'\nversion = '0.1.0'\n",
            f"src/{name}/__init__.py": "from .core import Option as Option\n",
            f"src/{name}/core.py": "class Option:\n    pass\n",
            "tests/test_core.py": f"from {name}.core import Option\ndef test_opt():\n    assert Option()\n",
        },
    )
    subprocess.run(
        ["git", "-C", str(repo), "remote", "add", "origin", remote_url],
        check=True,
        capture_output=True,
    )
    return repo


def test_offline_snapshot_rejects_unrelated_repository_and_tampering(
    make_git_repo: Callable[[str, dict[str, str]], Path],
    tmp_path: Path,
) -> None:
    repo = _init_repo_with_remote(
        make_git_repo, "mypkg", "https://github.com/acme/mypkg.git"
    )
    other_snap = _synthetic_snapshot("other_org", "other_repo")
    snap_path = tmp_path / "other_snapshot.json"
    snap_path.write_text(other_snap.model_dump_json(indent=2), encoding="utf-8")

    with pytest.raises(SnapshotValidationError, match="does not match target repository"):
        discover_demand(repo, from_snapshot=snap_path)

    # Corrupt fingerprint check
    matching_snap = _synthetic_snapshot("acme", "mypkg")
    corrupt_data = json.loads(matching_snap.model_dump_json())
    corrupt_data["snapshot_fingerprint"] = "0" * 64
    bad_fp_path = tmp_path / "corrupt_snapshot.json"
    bad_fp_path.write_text(json.dumps(corrupt_data), encoding="utf-8")

    with pytest.raises(SnapshotValidationError, match="fingerprint mismatch"):
        discover_demand(repo, from_snapshot=bad_fp_path)


def test_deterministic_offline_replay_ignores_retrieval_timestamp(
    make_git_repo: Callable[[str, dict[str, str]], Path],
    tmp_path: Path,
) -> None:
    repo = _init_repo_with_remote(
        make_git_repo, "reppkg", "https://github.com/acme/reppkg.git"
    )
    snap_a = _synthetic_snapshot("acme", "reppkg", retrieved_at="2026-12-01T01:00:00Z")
    snap_b = _synthetic_snapshot("acme", "reppkg", retrieved_at="2026-12-11T23:59:59Z")
    assert snap_a.snapshot_fingerprint == snap_b.snapshot_fingerprint

    snap_a_path = tmp_path / "snap_a.json"
    snap_b_path = tmp_path / "snap_b.json"
    snap_a_path.write_text(snap_a.model_dump_json(indent=2), encoding="utf-8")
    snap_b_path.write_text(snap_b.model_dump_json(indent=2), encoding="utf-8")

    ws = tmp_path / "ws"
    (ws / "artifacts" / "demand").mkdir(parents=True)
    (ws / "reports").mkdir(parents=True)
    env = dict(os.environ)
    env["PYTHONPATH"] = str(Path.cwd())

    proc1 = subprocess.run(
        [
            sys.executable,
            "-m",
            "repoforge",
            "discover",
            "--repo",
            str(repo),
            "--from-snapshot",
            str(snap_a_path),
        ],
        cwd=str(ws),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc1.returncode == 0, proc1.stderr
    cand_1 = (ws / "artifacts" / "demand" / "candidates.json").read_text(encoding="utf-8")
    rej_1 = (ws / "artifacts" / "demand" / "rejected.json").read_text(encoding="utf-8")
    rep_1 = (ws / "reports" / "demand_report.md").read_text(encoding="utf-8")

    proc2 = subprocess.run(
        [
            sys.executable,
            "-m",
            "repoforge",
            "discover",
            "--repo",
            str(repo),
            "--from-snapshot",
            str(snap_b_path),
        ],
        cwd=str(ws),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc2.returncode == 0, proc2.stderr
    cand_2 = (ws / "artifacts" / "demand" / "candidates.json").read_text(encoding="utf-8")
    rej_2 = (ws / "artifacts" / "demand" / "rejected.json").read_text(encoding="utf-8")
    rep_2 = (ws / "reports" / "demand_report.md").read_text(encoding="utf-8")

    assert cand_1 == cand_2
    assert rej_1 == rej_2
    assert rep_1 == rep_2

    cand_obj = json.loads(cand_1)
    assert len(cand_obj["candidates"]) == 1
    cand = cand_obj["candidates"][0]
    assert cand["candidate_id"] == "cand-acme-reppkg-201"
    assert cand["novelty_status"] == "pending"
    assert cand["feasibility_status"] == "pending"
    assert cand["provenance"]["issue_number"] == 201


def test_demand_output_guards_protect_docs_and_changelog(
    make_git_repo: Callable[[str, dict[str, str]], Path],
    tmp_path: Path,
) -> None:
    repo = _init_repo_with_remote(
        make_git_repo, "guardpkg", "https://github.com/acme/guardpkg.git"
    )
    ws = tmp_path / "ws"
    (ws / "docs" / "engines").mkdir(parents=True)
    (ws / "artifacts" / "demand").mkdir(parents=True)
    (ws / "reports").mkdir(parents=True)
    (ws / "CHANGELOG.md").write_text("# Changelog\n", encoding="utf-8")

    for bad_path in (ws / "docs" / "SPEC.md", ws / "CHANGELOG.md"):
        with pytest.raises(UnsafeOutputPathError, match="protected"):
            validate_output_path_set(
                [
                    OutputDestinationSpec(
                        path=ws / "artifacts" / "demand" / "github_snapshot.json",
                        label="snapshot",
                        kind="json",
                        expected_engines=(DEMAND_SNAPSHOT_ENGINE,),
                    ),
                    OutputDestinationSpec(
                        path=bad_path,
                        label="demand report",
                        kind="markdown",
                        expected_md_prefixes=(DEMAND_REPORT_PREFIX,),
                    ),
                ],
                repo_root=repo,
                workspace_root=ws,
            )

    # Identical destinations across 4 outputs rejected.
    same = ws / "artifacts" / "demand" / "candidates.json"
    with pytest.raises(UnsafeOutputPathError, match="identical"):
        validate_output_path_set(
            [
                OutputDestinationSpec(
                    path=same,
                    label="candidates",
                    kind="json",
                    expected_engines=(DEMAND_MANIFEST_ENGINE,),
                ),
                OutputDestinationSpec(
                    path=same,
                    label="rejected",
                    kind="json",
                    expected_engines=(DEMAND_MANIFEST_ENGINE,),
                ),
            ],
            repo_root=repo,
            workspace_root=ws,
        )


def test_click_offline_replay_integration_read_only(tmp_path: Path) -> None:
    click_repo = Path("target/click")
    assert click_repo.is_dir()

    snap = _synthetic_snapshot("pallets", "click")
    snap_path = tmp_path / "click_synthetic_snapshot.json"
    snap_path.write_text(snap.model_dump_json(indent=2), encoding="utf-8")

    result = discover_demand(
        click_repo,
        expected_head=CLICK_BASELINE_HEAD,
        from_snapshot=snap_path,
    )
    assert result.candidate_manifest.owner == "pallets"
    assert result.candidate_manifest.repo == "click"
    assert result.candidate_manifest.baseline_head_sha == CLICK_BASELINE_HEAD
    assert result.candidate_manifest.summary.candidates_accepted == 1
    assert result.candidate_manifest.summary.requirements_rejected == 2
    cand = result.candidate_manifest.candidates[0]
    assert cand.novelty_status == "pending"
    assert cand.feasibility_status == "pending"
    assert "click.core" in cand.repo_provenance.module_hints
