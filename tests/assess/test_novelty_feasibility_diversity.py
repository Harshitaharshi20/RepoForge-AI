"""Unit tests for Phase 3 novelty, feasibility, scope, diversity, and deterministic replay."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
from typing import Any

from repoforge.assess.engine import run_assessment
from repoforge.assess.reporter import render_assessment_markdown_report
from repoforge.demand.engine import discover_demand
from repoforge.demand.models import GitHubSnapshot
from repoforge.demand.models import RetrievalMetadata
from repoforge.demand.models import compute_snapshot_fingerprint


def _git(repo: Path, *args: str) -> str:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    res = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=True,
        env=env,
    )
    return res.stdout.strip()


def _create_rich_repo(tmp_path: Path) -> tuple[Path, str]:
    repo = tmp_path / "mycli"
    (repo / "src" / "mycli").mkdir(parents=True)
    (repo / "tests" / "typing").mkdir(parents=True)
    (repo / "docs").mkdir()

    (repo / "pyproject.toml").write_text(
        '[project]\nname = "mycli"\nversion = "2.0.0"\nrequires-python = ">=3.10"\n',
        encoding="utf-8",
    )
    (repo / "src" / "mycli" / "__init__.py").write_text(
        "from .core import Option, Argument\nfrom .types import PathType\nfrom .colors import resolve_color\n",
        encoding="utf-8",
    )
    (repo / "src" / "mycli" / "core.py").write_text(
        '''class Parameter:
    def __init__(self, name: str, nargs: int = 1) -> None:
        self.name = name
        self.nargs = nargs

class Option(Parameter):
    def __init__(self, name: str, nargs: int = 1, hidden: bool = False) -> None:
        super().__init__(name, nargs=nargs)
        self.hidden = hidden
        if self.nargs == -1:
            raise TypeError("nargs=-1 is not supported for options.")

class Argument(Parameter):
    def __init__(self, name: str, nargs: int = 1) -> None:
        super().__init__(name, nargs=nargs)

    def get_help_record(self) -> tuple[str, str]:
        """An argument cannot be hidden in help output."""
        return self.name, ""
''',
        encoding="utf-8",
    )
    (repo / "src" / "mycli" / "types.py").write_text(
        '''import typing as t
_T = t.TypeVar("_T")

class PathType(t.Generic[_T]):
    def __init__(self, path_type: type[_T] | None = None, exists: bool = False) -> None:
        self.path_type = path_type
        self.exists = exists

    def convert(self, value: str) -> str:
        return value
''',
        encoding="utf-8",
    )
    (repo / "src" / "mycli" / "colors.py").write_text(
        '''import os

def resolve_color(color: bool | None = None) -> bool:
    if color is not None:
        return color
    return os.environ.get("MYCLI_LEGACY_COLOR") == "1"
''',
        encoding="utf-8",
    )
    (repo / "tests" / "test_options.py").write_text(
        '''import pytest
from mycli.core import Option

def test_invalid_nargs():
    with pytest.raises(TypeError, match="nargs=-1 is not supported for options."):
        Option("--foo", nargs=-1)
''',
        encoding="utf-8",
    )
    (repo / "tests" / "typing" / "typing_path.py").write_text(
        '''import pathlib
from typing_extensions import assert_type
from mycli.types import PathType

assert_type(PathType(path_type=pathlib.Path), PathType[pathlib.Path])
''',
        encoding="utf-8",
    )
    (repo / "CHANGES.md").write_text(
        '''## Version 2.0.0

- `path_type` narrows generic type for `PathType`. {issue}`101`
- Release cleanup notes referencing {issue}`105` docs.
''',
        encoding="utf-8",
    )
    (repo / "docs" / "colors.md").write_text(
        "Supports `MYCLI_LEGACY_COLOR` environment variable.\n",
        encoding="utf-8",
    )

    _git(repo, "init")
    _git(repo, "config", "user.name", "Test")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "remote", "add", "origin", "https://github.com/acme/mycli.git")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "baseline")
    head = _git(repo, "rev-parse", "HEAD")
    return repo, head


def _snap_from_issues(issues: list[dict[str, Any]]) -> GitHubSnapshot:
    fp = compute_snapshot_fingerprint("acme", "mycli", issues)
    return GitHubSnapshot(
        owner="acme",
        repo="mycli",
        remote_url="https://github.com/acme/mycli.git",
        snapshot_fingerprint=fp,
        retrieval=RetrievalMetadata(
            retrieved_at="2026-12-01T00:00:00Z",
            api_base_url="https://api.github.com",
            collection_mode="search",
            state_filter="all",
            max_issues=100,
            max_pages=2,
            pages_fetched=1,
            raw_items_received=len(issues),
            pull_requests_excluded=0,
            authenticated=False,
        ),
        raw_issues=issues,
    )


def test_novelty_feasibility_eligibility_and_diversity_matrix(tmp_path: Path) -> None:
    repo, head = _create_rich_repo(tmp_path)
    issues = [
        # 101: Already implemented (generic PathType + CHANGES.md + typing assert_type)
        {
            "number": 101,
            "title": "`PathType` should be generic on `path_type`",
            "body": "Request: make `PathType` generic on `path_type` for `convert`.",
            "html_url": "https://github.com/acme/mycli/issues/101",
            "state": "open",  # Even when open, issue state does NOT determine novelty!
            "labels": [{"name": "enhancement"}],
            "comments": 1,
            "reactions": {"total_count": 2, "+1": 2},
            "created_at": "2026-10-01T00:00:00Z",
            "updated_at": "2026-10-02T00:00:00Z",
        },
        # 102: Genuine novel + feasible envvar feature
        {
            "number": 102,
            "title": "Support `NO_COLOR` and `FORCE_COLOR` environment variables",
            "body": "Support envvar `NO_COLOR` and `FORCE_COLOR` in `resolve_color`. Default should remain TTY auto-detect.",
            "html_url": "https://github.com/acme/mycli/issues/102",
            "state": "open",
            "labels": [{"name": "enhancement"}],
            "comments": 4,
            "reactions": {"total_count": 8, "+1": 8},
            "created_at": "2026-10-03T00:00:00Z",
            "updated_at": "2026-10-04T00:00:00Z",
        },
        # 103: Missing behavior blocked by explicit AST guard & existing test invariant -> novel + conditional
        {
            "number": 103,
            "title": "Allow `nargs=-1` in `Option` with a `separator` parameter",
            "body": "Currently `Option` rejects `nargs=-1`. Support `separator` on `Option`.",
            "html_url": "https://github.com/acme/mycli/issues/103",
            "state": "open",
            "labels": [{"name": "enhancement"}],
            "comments": 2,
            "reactions": {"total_count": 3, "+1": 3},
            "created_at": "2026-10-05T00:00:00Z",
            "updated_at": "2026-10-06T00:00:00Z",
        },
        # 104: Insufficient evidence (no symbols, no envvars) -> uncertain -> review_required
        {
            "number": 104,
            "title": "Add support for better magic widgets",
            "body": "Would be nice to add support for this in future releases, maybe etc.",
            "html_url": "https://github.com/acme/mycli/issues/104",
            "state": "open",
            "labels": [],
            "comments": 0,
            "reactions": {"total_count": 0, "+1": 0},
            "created_at": "2026-10-07T00:00:00Z",
            "updated_at": "2026-10-08T00:00:00Z",
        },
        # 105: Changelog-only mention without corroborated code/test -> uncertain -> review_required
        {
            "number": 105,
            "title": "Support `MYCLI_NEW_PAGER` and custom layout hook",
            "body": "Support envvar `MYCLI_NEW_PAGER` in `resolve_color`.",
            "html_url": "https://github.com/acme/mycli/issues/105",
            "state": "closed",
            "labels": [{"name": "enhancement"}],
            "comments": 1,
            "reactions": {"total_count": 1, "+1": 1},
            "created_at": "2026-10-09T00:00:00Z",
            "updated_at": "2026-10-10T00:00:00Z",
        },
        # 106: Genuine feasible option kwarg (Option(hidden=True) exists, Argument(hidden=True) absent + docstring contract) -> conditional
        {
            "number": 106,
            "title": "Support `Argument(hidden=True)`",
            "body": "Allow `hidden=True` on `Argument`. Perhaps add to `Parameter`?",
            "html_url": "https://github.com/acme/mycli/issues/106",
            "state": "closed",
            "labels": [{"name": "enhancement"}],
            "comments": 2,
            "reactions": {"total_count": 4, "+1": 4},
            "created_at": "2026-10-11T00:00:00Z",
            "updated_at": "2026-10-12T00:00:00Z",
        },
        # 107: Clear, novel, feasible standalone parameter extension on PathType (exists=False -> allow_nonexistent)
        {
            "number": 107,
            "title": "Add `must_not_exist=True` option on `PathType`",
            "body": "Allow configuring `must_not_exist=True` on `PathType` inside `PathType.convert`.",
            "html_url": "https://github.com/acme/mycli/issues/107",
            "state": "open",
            "labels": [{"name": "enhancement"}],
            "comments": 2,
            "reactions": {"total_count": 5, "+1": 5},
            "created_at": "2026-10-13T00:00:00Z",
            "updated_at": "2026-10-14T00:00:00Z",
        },
        # 108: External binary constraint -> conditional
        {
            "number": 108,
            "title": "Add `--help` redirect to `man ...` external binary",
            "body": "Add first-party support to call `man ...` when `--help` is triggered.",
            "html_url": "https://github.com/acme/mycli/issues/108",
            "state": "open",
            "labels": [{"name": "feature"}],
            "comments": 1,
            "reactions": {"total_count": 2, "+1": 2},
            "created_at": "2026-10-15T00:00:00Z",
            "updated_at": "2026-10-16T00:00:00Z",
        },
        # 109: Partial implementation (`Option(hidden=True)` already exists + asks for `separator=','` on `Option`)
        {
            "number": 109,
            "title": "Support `Option(..., hidden=True, custom_fmt=True)` in formatting",
            "body": "Allow passing `hidden=True` and `custom_fmt=True` to `Option`.",
            "html_url": "https://github.com/acme/mycli/issues/109",
            "state": "open",
            "labels": [{"name": "enhancement"}],
            "comments": 1,
            "reactions": {"total_count": 1, "+1": 1},
            "created_at": "2026-10-17T00:00:00Z",
            "updated_at": "2026-10-18T00:00:00Z",
        },
        # 110: Equivalent envvar already present (`MYCLI_LEGACY_COLOR` in source + docs)
        {
            "number": 110,
            "title": "Support `MYCLI_LEGACY_COLOR` environment variable",
            "body": "Read envvar `MYCLI_LEGACY_COLOR` in `resolve_color`.",
            "html_url": "https://github.com/acme/mycli/issues/110",
            "state": "open",
            "labels": [{"name": "enhancement"}],
            "comments": 1,
            "reactions": {"total_count": 1, "+1": 1},
            "created_at": "2026-10-19T00:00:00Z",
            "updated_at": "2026-10-20T00:00:00Z",
        },
        # 111: Feasible bug fix reviewed -> excluded for hackathon feature scope
        {
            "number": 111,
            "title": "Fix `Widget` crash with `ACME_DEBUG_FIX`",
            "body": "Bug: `Option` with `hidden=False` crashes; check `ACME_DEBUG_FIX`.",
            "html_url": "https://github.com/acme/mycli/issues/111",
            "state": "open",
            "labels": [{"name": "bug"}],
            "comments": 1,
            "reactions": {"total_count": 1, "+1": 1},
            "created_at": "2026-10-21T00:00:00Z",
            "updated_at": "2026-10-22T00:00:00Z",
        },
    ]

    snap = _snap_from_issues(issues)
    snap_path = tmp_path / "snap.json"
    snap_path.write_text(snap.model_dump_json(indent=2), encoding="utf-8")

    d_res = discover_demand(repo, expected_head=head, from_snapshot=snap_path)
    cand_path = tmp_path / "cand.json"
    rev_path = tmp_path / "rev.json"
    cand_manifest = d_res.candidate_manifest
    # Also ensure bug-labelled #111 is testable through review_manifest boundary
    cand_path.write_text(cand_manifest.model_dump_json(indent=2), encoding="utf-8")
    rev_path.write_text(d_res.review_required_manifest.model_dump_json(indent=2), encoding="utf-8")

    res1 = run_assessment(
        repo,
        expected_head=head,
        snapshot_paths=[snap_path],
        candidate_manifest_paths=[cand_path],
        review_manifest_paths=[rev_path],
        include_review_required=True,
    )
    res2 = run_assessment(
        repo,
        expected_head=head,
        snapshot_paths=[snap_path],
        candidate_manifest_paths=[cand_path],
        review_manifest_paths=[rev_path],
        include_review_required=True,
    )

    # Deterministic replay across all 6 manifests + Markdown report
    assert res1.eligible_manifest.model_dump_json(indent=2) == res2.eligible_manifest.model_dump_json(indent=2)
    assert res1.novelty_manifest.model_dump_json(indent=2) == res2.novelty_manifest.model_dump_json(indent=2)
    assert render_assessment_markdown_report(res1) == render_assessment_markdown_report(res2)

    by_num_nov = {a.issue_number: a for a in res1.novelty_manifest.assessments}
    by_num_feas = {a.issue_number: a for a in res1.feasibility_manifest.assessments}
    by_num_req = {r.issue_number: r for r in res1.novelty_manifest.requirements}

    # Check individual assessments without any hardcoded Click IDs in engine
    assert by_num_nov[101].novelty_status == "already_implemented"
    assert by_num_nov[102].novelty_status == "novel"
    assert by_num_feas[102].feasibility_status == "feasible"
    assert by_num_feas[102].runtime_verified is False

    assert by_num_nov[103].novelty_status == "novel"
    assert any(e.evidence_type == "ast_explicit_rejection" for e in by_num_nov[103].evidence)
    assert any(r.risk_category == "existing_test_invariant" for r in by_num_feas[103].compatibility_risks)

    assert by_num_nov[104].novelty_status == "uncertain"
    assert by_num_nov[105].novelty_status == "uncertain"  # Changelog ref contradicted by missing code support
    assert by_num_nov[106].novelty_status == "novel"
    assert any(r.risk_category == "public_api_contract" for r in by_num_feas[106].compatibility_risks)
    # 106 also distinguished directly_stated from inferred_suggestion ("Perhaps add to Parameter?")
    assert any(b.source_kind == "directly_stated" for b in by_num_req[106].behaviors)
    assert any(b.source_kind == "inferred_suggestion" for b in by_num_req[106].behaviors)

    assert by_num_nov[107].novelty_status == "novel"
    assert by_num_feas[107].feasibility_status == "feasible"
    assert by_num_feas[108].testability.requires_external_binary is True

    assert by_num_nov[109].novelty_status == "partially_implemented"
    assert by_num_nov[110].novelty_status == "already_implemented"

    # Outcomes: 102 and 107 eligible & distinct domains; 101 & 110 excluded; 109 in review_required
    elig_nums = {d.issue_number for d in res1.eligible_manifest.decisions}
    excl_nums = {d.issue_number for d in res1.excluded_manifest.decisions}
    rev_nums = {d.issue_number for d in res1.review_manifest.decisions}
    assert elig_nums == {102, 107}
    assert {101, 110} <= excl_nums
    assert {103, 104, 105, 106, 108, 109} <= rev_nums
    dec_109 = next(d for d in res1.review_manifest.decisions if d.issue_number == 109)
    assert dec_109.proposed_scope_refinement is not None

    # Diversity ranking assigned strictly to eligible decisions
    ranked = sorted(
        res1.eligible_manifest.decisions, key=lambda d: d.diversity_rank or 999
    )
    assert [d.diversity_rank for d in ranked] == [1, 2]

    # Direct bug-fix scope exclusion even if passed into assess manifest
    from repoforge.assess.feasibility import determine_feature_scope
    from repoforge.assess.models import RequirementAnalysis
    from repoforge.assess.models import SourceManifestRef
    from repoforge.assess.provenance import VerifiedCandidateBundle

    bug_bundle = VerifiedCandidateBundle(
        candidate_id="cand-acme-mycli-111",
        owner="acme",
        repo="mycli",
        issue_number=111,
        url="https://github.com/acme/mycli/issues/111",
        title="Fix bug in Widget",
        description="Crashes on valid input.",
        labels=["bug"],
        module_hints=[],
        source_provenances=[
            SourceManifestRef(
                manifest_kind="candidates",
                snapshot_fingerprint="a" * 64,
                classifier_version="2.1.0",
                classifier_config_fingerprint="b" * 64,
                original_disposition="accepted",
                original_category="enhancement",
                original_confidence=0.8,
                issue_state_at_retrieval="open",
                updated_at="2026-10-22T00:00:00Z",
                demand_score=70.0,
            )
        ],
        has_conflicting_snapshots=False,
        conflict_notes=[],
    )
    bug_req = RequirementAnalysis(
        candidate_id=bug_bundle.candidate_id,
        owner=bug_bundle.owner,
        repo=bug_bundle.repo,
        issue_number=111,
        url=bug_bundle.url,
        original_title=bug_bundle.title,
        original_description=bug_bundle.description,
        labels=["bug"],
    )
    scope, _ = determine_feature_scope(bug_req, bug_bundle)
    assert scope == "bug_fix"
