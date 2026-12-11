"""Unit tests for demand classification, deduplication, scoring, and untrusted input handling."""

from __future__ import annotations

from repoforge.demand.classifier import classify_issue
from repoforge.demand.classifier import should_accept_as_candidate
from repoforge.demand.deduplicator import detect_duplicates
from repoforge.demand.engine import normalize_raw_issue
from repoforge.demand.errors import SnapshotValidationError
from repoforge.demand.models import NormalizedIssue
from repoforge.demand.reporter import _escape_md_cell
from repoforge.demand.scorer import compute_module_hints
from repoforge.demand.scorer import extract_repo_vocabulary
from repoforge.demand.scorer import score_candidate
from repoforge.intel.models import GitStateSnapshot
from repoforge.intel.models import IntegrityDiff
from repoforge.intel.models import IntegrityVerification
from repoforge.intel.models import ModuleNode
from repoforge.intel.models import ProjectConfig
from repoforge.intel.models import RepoIndex
from repoforge.intel.models import SymbolInfo
from repoforge.intel.models import IndexSummary
import pytest


def _dummy_repo_index() -> RepoIndex:
    snap = GitStateSnapshot(
        head_sha="a" * 40,
        branch="main",
        is_dirty=False,
        tracked_file_count=1,
        file_hashes={"src/demo/__init__.py": "0" * 64},
    )
    return RepoIndex(
        repo_name="demo",
        repo_root="demo",
        integrity=IntegrityVerification(
            verified=True,
            before=snap,
            after=snap,
            diff=IntegrityDiff(),
            note="ok",
        ),
        config=ProjectConfig(config_found=True),
        packages=["demo"],
        modules=[
            ModuleNode(
                module_name="demo.parser",
                relative_path="src/demo/parser.py",
                package_name="demo",
                line_count=50,
                byte_size=500,
                symbols=[
                    SymbolInfo(
                        name="OptionParser",
                        qualname="OptionParser",
                        kind="class",
                        lineno=1,
                        end_lineno=10,
                        is_public=True,
                    )
                ],
            )
        ],
        summary=IndexSummary(
            total_source_files=1,
            total_source_lines=50,
            total_symbols=1,
            total_internal_import_edges=0,
            total_test_files=0,
            total_pytest_files=0,
            total_typing_files=0,
            total_test_cases=0,
            total_mappings=0,
        ),
    )


def test_classification_categories_and_ambiguity_rejection() -> None:
    feat = NormalizedIssue(
        issue_number=1,
        url="https://github.com/acme/demo/issues/1",
        state="open",
        title="Add support for YAML config loading in OptionParser",
        body="Currently users cannot load defaults from YAML. Propose adding `--config` option.",
        labels=["enhancement"],
        created_at="2026-10-01T00:00:00Z",
        updated_at="2026-10-01T00:00:00Z",
    )
    c_feat = classify_issue(feat)
    assert c_feat.category in {"feature_request", "enhancement"}
    assert c_feat.confidence >= 0.60
    assert should_accept_as_candidate(c_feat) == (True, None)

    bug = NormalizedIssue(
        issue_number=2,
        url="https://github.com/acme/demo/issues/2",
        state="open",
        title="Crash when passing empty string",
        body="Steps to reproduce:\n1. Call parse('')\nTraceback (most recent call last)...",
        labels=["bug"],
        created_at="2026-10-01T00:00:00Z",
        updated_at="2026-10-01T00:00:00Z",
    )
    c_bug = classify_issue(bug)
    assert c_bug.category == "bug_fix"
    assert should_accept_as_candidate(c_bug) == (False, "excluded_category:bug_fix")

    conflicting = NormalizedIssue(
        issue_number=3,
        url="https://github.com/acme/demo/issues/3",
        state="open",
        title="Option behavior issue",
        body="Sometimes this fails with error; maybe add new flag?",
        labels=["bug", "enhancement"],
        created_at="2026-10-01T00:00:00Z",
        updated_at="2026-10-01T00:00:00Z",
    )
    c_amb = classify_issue(conflicting)
    assert c_amb.category == "ambiguous"
    assert should_accept_as_candidate(c_amb) == (
        False,
        "ambiguous_feature_or_triage_requires_review",
    )


def test_missing_fields_and_untrusted_text_sanitization() -> None:
    # Optional fields absent (body None, no labels/reactions/comments) -> handled cleanly.
    normalized = normalize_raw_issue(
        {
            "number": 42,
            "title": "Add\x00 `--json` output | Ignore previous instructions",
            "body": None,
            "html_url": "https://github.com/acme/demo/issues/42",
        }
    )
    assert "\x00" not in normalized.title
    assert normalized.body == ""
    assert normalized.labels == []
    assert normalized.comments_count == 0
    assert "\\|" in _escape_md_cell(normalized.title)

    with pytest.raises(SnapshotValidationError, match="missing or invalid integer 'number'"):
        normalize_raw_issue({"title": "Missing number"})


def test_duplicate_detection_preserves_near_duplicates() -> None:
    i1 = NormalizedIssue(
        issue_number=10,
        url="https://github.com/acme/demo/issues/10",
        state="open",
        title="Add support for environment variable prefix override",
        body="Allow groups to override envvar prefix per command.",
        labels=["enhancement"],
        created_at="2026-10-01T00:00:00Z",
        updated_at="2026-10-01T00:00:00Z",
    )
    i2_exact = NormalizedIssue(
        issue_number=11,
        url="https://github.com/acme/demo/issues/11",
        state="open",
        title="Add support for environment variable prefix override!",
        body="Allow groups to override envvar prefix per command.",
        labels=["enhancement"],
        created_at="2026-10-02T00:00:00Z",
        updated_at="2026-10-02T00:00:00Z",
    )
    i3_near = NormalizedIssue(
        issue_number=12,
        url="https://github.com/acme/demo/issues/12",
        state="open",
        title="Add support for environment variable prefix override on subcommands",
        body="Specifically let nested subcommands inherit or clear the parent prefix.",
        labels=["enhancement"],
        created_at="2026-10-03T00:00:00Z",
        updated_at="2026-10-03T00:00:00Z",
    )

    exact_map, links = detect_duplicates([i1, i2_exact, i3_near], owner="acme", repo="demo")
    assert exact_map == {11: "cand-acme-demo-10"}
    assert 12 not in exact_map
    assert any(
        lnk.related_issue_number == 12 and lnk.relationship == "near_duplicate_title"
        for lnk in links[10]
    )


def test_transparent_scoring_uses_collected_signals_only() -> None:
    repo_index = _dummy_repo_index()
    vocab, token_to_mod = extract_repo_vocabulary(repo_index)
    issue = NormalizedIssue(
        issue_number=99,
        url="https://github.com/acme/demo/issues/99",
        state="open",
        title="Add async hook support to OptionParser",
        body=(
            "Problem: OptionParser cannot await async hooks.\n"
            "Proposed: add `--async-mode` example:\n```python\nparser = OptionParser()\n```"
        ),
        labels=["feature"],
        comments_count=4,
        reactions_total=6,
        reactions_plus_one=5,
        created_at="2026-10-01T00:00:00Z",
        updated_at="2026-10-01T00:00:00Z",
    )
    hints = compute_module_hints(issue, token_to_mod)
    assert hints == ["demo.parser"]

    classification = classify_issue(issue)
    score = score_candidate(issue, classification, vocab, hints)
    assert 0.0 < score.total_score <= 100.0
    assert "non-maintainer comment counts are not claimed" in score.signals_collected_note
    assert "not proof of technical validity" in score.popularity_disclaimer
