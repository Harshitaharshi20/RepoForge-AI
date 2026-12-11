"""Comprehensive Phase 2.1 regression tests for adaptive classification, 3-way routing, and Search API."""

from __future__ import annotations

from email.message import Message
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any
from typing import Callable
import urllib.error
import urllib.request

import pytest

from repoforge.demand.classifier import CLASSIFICATION_STRATEGY
from repoforge.demand.classifier import CLASSIFIER_VERSION
from repoforge.demand.classifier import analyze_issue_labels
from repoforge.demand.classifier import classify_issue
from repoforge.demand.classifier import determine_disposition
from repoforge.demand.engine import discover_demand
from repoforge.demand.errors import GitHubAPIError
from repoforge.demand.errors import RateLimitError
from repoforge.demand.github_client import MAX_SEARCH_RESULTS
from repoforge.demand.github_client import fetch_github_issues_snapshot
from repoforge.demand.github_client import validate_github_api_url
from repoforge.demand.github_client import validate_search_query
from repoforge.demand.models import GitHubSnapshot
from repoforge.demand.models import NormalizedIssue
from repoforge.demand.models import RetrievalMetadata
from repoforge.demand.models import compute_snapshot_fingerprint


class _SearchFakeResponse:
    def __init__(
        self,
        payload: Any,
        *,
        headers: dict[str, str] | None = None,
    ) -> None:
        self._body = json.dumps(payload).encode("utf-8")
        self.status = 200
        msg = Message()
        for k, v in (headers or {}).items():
            msg[k] = v
        self.headers = msg

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> _SearchFakeResponse:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        return None


def _issue(
    number: int,
    title: str,
    body: str = "",
    *,
    labels: list[str] | None = None,
    state: str = "open",
) -> NormalizedIssue:
    return NormalizedIssue(
        issue_number=number,
        url=f"https://github.com/acme/demo/issues/{number}",
        state="closed" if state == "closed" else "open",
        title=title,
        body=body,
        labels=labels or [],
        created_at="2026-10-01T00:00:00Z",
        updated_at="2026-10-02T00:00:00Z",
    )


def test_feature_oriented_titles_and_incidental_docs_mentions() -> None:
    # Support / native support / API extension without intent labels
    native_feat = _issue(
        1,
        "Native colorized help text",
        "It is time to reconsider adding native support with possibility to override palette.",
        labels=["help output"],
    )
    cls_native = classify_issue(native_feat, repo_vocab={"help", "output"})
    assert cls_native.category in {"feature_request", "enhancement"}
    assert cls_native.confidence >= 0.60
    assert cls_native.label_analysis.component_labels == ["help output"]
    assert determine_disposition(native_feat, cls_native)[0] == "accepted"

    # Title starting with "Support ..." + incidental word "documentation" in body
    support_feat = _issue(
        2,
        "Support redirecting `--help` to a man page",
        "### Context\nWe have complex `--help` documentation. A first-party integration would be more appreciated.\n### Design suggestion\nSupport redirecting to man.",
    )
    cls_sup = classify_issue(support_feat)
    assert cls_sup.category in {"feature_request", "enhancement"}
    assert cls_sup.confidence >= 0.60
    assert determine_disposition(support_feat, cls_sup)[0] == "accepted"

    # Bug report mentioning README.md must stay bug_fix, not tie with documentation
    bug_with_readme = _issue(
        3,
        "Flag parser mis-detects raw mode from README.md",
        "Steps to reproduce:\n1. Pass README.md\nIt fails with wrong output instead of False.",
    )
    cls_bug = classify_issue(bug_with_readme)
    assert cls_bug.category == "bug_fix"
    assert determine_disposition(bug_with_readme, cls_bug)[0] == "rejected"


def test_component_typing_unknown_labels_and_release_maintenance() -> None:
    vocab = {"parser", "path", "option"}
    la = analyze_issue_labels(
        ["typing", "parser", "custom-unknown-tag", "stale", "rejected AI"],
        repo_vocab=vocab,
    )
    assert "typing" in la.component_labels
    assert "parser" in la.component_labels
    assert la.unknown_labels == ["custom-unknown-tag"]
    assert la.triage_labels == ["stale"]
    assert la.rejection_labels == ["rejected AI"]

    # Typing label alone does not force maintenance on an API enhancement
    typing_enh = _issue(
        10,
        "Path should be generic on path_type",
        "Extend Path support to preserve generic parameter types.",
        labels=["typing", "unknown-area"],
    )
    cls_typ = classify_issue(typing_enh, repo_vocab=vocab)
    assert cls_typ.category == "enhancement"
    assert cls_typ.label_analysis.unknown_labels == ["unknown-area"]

    # Release checklist tagged 'docs' classifies as maintenance, not documentation
    rel = _issue(
        11,
        "Release 8.4.0",
        "[Pallets release steps]\n- [x] Decide to make a release.",
        labels=["docs"],
    )
    cls_rel = classify_issue(rel)
    assert cls_rel.category == "maintenance"
    assert determine_disposition(rel, cls_rel) == (
        "rejected",
        "excluded_category:maintenance",
        cls_rel.evidence,
    )


def test_rejection_vs_triage_closed_unlabeled_duplicate_and_zero_signal() -> None:
    # Closed, unlabeled valid feature is NOT auto-rejected
    closed_feat = _issue(
        20,
        "support @arg(hidden=True)",
        "Should work the same way as option(hidden=True). Perhaps add to Parameter.",
        labels=[],
        state="closed",
    )
    cls_cf = classify_issue(closed_feat)
    assert cls_cf.category in {"feature_request", "enhancement"}
    assert determine_disposition(closed_feat, cls_cf)[0] == "accepted"

    # Feature with definitive rejection label preserves intent but disposition=rejected
    rej_feat = _issue(
        21,
        "Add support for JSON output",
        "Feature request: add `--json` flag.",
        labels=["rejected AI"],
    )
    cls_rf = classify_issue(rej_feat)
    assert cls_rf.category in {"feature_request", "enhancement"}
    disp_rf, reason_rf, _ = determine_disposition(rej_feat, cls_rf)
    assert disp_rf == "rejected"
    assert reason_rf.startswith("definitive_rejection_label:")

    # Feature with uncertain triage label (stale / duplicate) goes to review_required, NOT rejected
    stale_feat = _issue(
        22,
        "Add support for async callbacks",
        "Propose adding async callback support for options.",
        labels=["stale", "duplicate"],
    )
    cls_sf = classify_issue(stale_feat)
    disp_sf, reason_sf, _ = determine_disposition(stale_feat, cls_sf)
    assert disp_sf == "review_required"
    assert reason_sf.startswith("uncertain_triage_label:")

    # Bug-vs-feature conflict -> ambiguous + review_required
    conflict = _issue(
        23,
        "Option callback crashes when empty; also add new flag",
        "Steps to reproduce crash. Also propose adding `--fallback` option.",
        labels=["bug", "enhancement"],
    )
    cls_con = classify_issue(conflict)
    assert cls_con.category == "ambiguous"
    assert cls_con.has_feature_signal is True
    assert determine_disposition(conflict, cls_con)[0] == "review_required"

    # Zero-signal unlabeled issue -> rejected without labeling as spam
    zero = _issue(24, "Hello", "Note on item.", labels=[])
    cls_zero = classify_issue(zero)
    assert cls_zero.category == "ambiguous"
    disp_z, reason_z, _ = determine_disposition(zero, cls_zero)
    assert disp_z == "rejected"
    assert reason_z == "ambiguous_insufficient_signals"
    assert "spam" not in reason_z


def test_three_way_routing_versioning_replay_and_input_protection(
    make_git_repo: Callable[[str, dict[str, str]], Path],
    tmp_path: Path,
) -> None:
    repo = make_git_repo(
        "tri_pkg",
        {
            "pyproject.toml": "[project]\nname = 'tripkg'\nversion = '0.1.0'\n",
            "src/tripkg/__init__.py": "from .core import Option as Option\n",
            "src/tripkg/core.py": "class Option:\n    pass\n",
            "tests/test_core.py": "from tripkg.core import Option\ndef test_o(): assert Option()\n",
        },
    )
    subprocess.run(
        ["git", "-C", str(repo), "remote", "add", "origin", "https://github.com/acme/tripkg.git"],
        check=True,
        capture_output=True,
    )

    raw_issues: list[dict[str, Any]] = [
        {
            "number": 101,
            "title": "Add support for config file loading in Option",
            "body": "Propose adding `--config` option with YAML defaults.",
            "html_url": "https://github.com/acme/tripkg/issues/101",
            "state": "open",
            "labels": [{"name": "enhancement"}],
            "created_at": "2026-11-01T00:00:00Z",
            "updated_at": "2026-11-02T00:00:00Z",
        },
        {
            # Near duplicate of #101 -> preserved with link!
            "number": 102,
            "title": "Add support for config file loading in Option commands",
            "body": "Allow nested commands to load defaults from `--config` file.",
            "html_url": "https://github.com/acme/tripkg/issues/102",
            "state": "open",
            "labels": [{"name": "enhancement"}],
            "created_at": "2026-11-01T01:00:00Z",
            "updated_at": "2026-11-02T01:00:00Z",
        },
        {
            # Feature with stale triage -> review_required
            "number": 103,
            "title": "Add async Option callback support",
            "body": "Propose adding async support for Option callbacks.",
            "html_url": "https://github.com/acme/tripkg/issues/103",
            "state": "open",
            "labels": [{"name": "stale"}],
            "created_at": "2026-11-01T02:00:00Z",
            "updated_at": "2026-11-02T02:00:00Z",
        },
        {
            # Bug -> rejected
            "number": 104,
            "title": "Crash when Option is empty",
            "body": "Steps to reproduce:\nTraceback (most recent call last):",
            "html_url": "https://github.com/acme/tripkg/issues/104",
            "state": "open",
            "labels": [{"name": "bug"}],
            "created_at": "2026-11-01T03:00:00Z",
            "updated_at": "2026-11-02T03:00:00Z",
        },
    ]
    fp = compute_snapshot_fingerprint("acme", "tripkg", raw_issues)
    snap = GitHubSnapshot(
        owner="acme",
        repo="tripkg",
        remote_url="https://github.com/acme/tripkg.git",
        snapshot_fingerprint=fp,
        retrieval=RetrievalMetadata(
            retrieved_at="2026-12-01T00:00:00Z",
            api_base_url="https://api.github.com",
            state_filter="all",
            max_issues=100,
            max_pages=5,
            pages_fetched=1,
            raw_items_received=4,
            pull_requests_excluded=0,
            authenticated=False,
        ),
        raw_issues=raw_issues,
    )

    ws = tmp_path / "ws"
    (ws / "artifacts" / "demand").mkdir(parents=True)
    (ws / "reports").mkdir(parents=True)
    snap_file = ws / "artifacts" / "demand" / "github_snapshot.json"
    snap_file.write_text(snap.model_dump_json(indent=2), encoding="utf-8")

    # Input snapshot overwrite protection via CLI
    env = dict(os.environ)
    env["PYTHONPATH"] = str(Path.cwd())
    bad_overwrite = subprocess.run(
        [
            sys.executable,
            "-m",
            "repoforge",
            "discover",
            "--repo",
            str(repo),
            "--from-snapshot",
            str(snap_file),
            "--candidates-out",
            str(snap_file),
        ],
        cwd=str(ws),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert bad_overwrite.returncode != 0
    assert "cannot overwrite input" in bad_overwrite.stderr

    # Run deterministic replay twice and verify nonempty 3-way manifests + byte identity
    def _run_replay() -> tuple[str, str, str, str]:
        proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "repoforge",
                "discover",
                "--repo",
                str(repo),
                "--from-snapshot",
                str(snap_file),
            ],
            cwd=str(ws),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, proc.stderr
        return (
            (ws / "artifacts" / "demand" / "candidates.json").read_text(encoding="utf-8"),
            (ws / "artifacts" / "demand" / "review_required.json").read_text(encoding="utf-8"),
            (ws / "artifacts" / "demand" / "rejected.json").read_text(encoding="utf-8"),
            (ws / "reports" / "demand_report.md").read_text(encoding="utf-8"),
        )

    c1, rv1, rj1, md1 = _run_replay()
    c2, rv2, rj2, md2 = _run_replay()
    assert (c1, rv1, rj1, md1) == (c2, rv2, rj2, md2)

    cand_json = json.loads(c1)
    rev_json = json.loads(rv1)
    rej_json = json.loads(rj1)

    assert cand_json["classifier_metadata"]["classifier_version"] == CLASSIFIER_VERSION
    assert cand_json["classifier_metadata"]["classification_strategy"] == CLASSIFICATION_STRATEGY
    assert len(cand_json["candidates"]) == 2
    assert len(rev_json["review_required"]) == 1
    assert len(rej_json["rejected"]) == 1
    assert cand_json["summary"]["disposition_counts"] == {
        "accepted": 2,
        "review_required": 1,
        "rejected": 1,
    }
    assert sum(cand_json["summary"]["category_counts"].values()) == 4
    # Near duplicate link preserved between #101 and #102
    assert any(
        lnk["related_issue_number"] == 102
        for cand in cand_json["candidates"]
        for lnk in cand["duplicate_links"]
    )


def test_search_query_validation_and_conflicting_qualifiers() -> None:
    validate_search_query(
        "repo:acme/demo is:issue is:open",
        owner="acme",
        repo="demo",
        expected_state="open",
    )

    for bad_q in (
        "repo:other/repo is:issue",
        "repo:acme/demo repo:other/repo is:issue",
        "org:acme repo:acme/demo is:issue",
        "repo:acme/demo is:pr",
        "repo:acme/demo is:issue is:open is:closed",
        "repo:acme/demo is:issue OR is:pr",
        'repo:acme/demo "is:issue"',
    ):
        with pytest.raises(GitHubAPIError):
            validate_search_query(bad_q, owner="acme", repo="demo")

    # Substring spoofing in URL query rejected
    with pytest.raises(GitHubAPIError):
        validate_github_api_url(
            "https://api.github.com/search/issues?q=repo:evil/repo+repo:acme/demo+is:issue",
            owner="acme",
            repo="demo",
            collection_mode="search",
        )


def test_mocked_search_api_pagination_dedup_caps_and_rate_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret_token = "ghp_search_secret_token_999"
    page1_payload = {
        "total_count": 1500,
        "incomplete_results": True,
        "items": [
            {
                "number": 501,
                "title": "Add support for foo",
                "html_url": "https://github.com/acme/demo/issues/501",
                "state": "open",
                "labels": [],
                "created_at": "2026-11-01T00:00:00Z",
                "updated_at": "2026-11-01T00:00:00Z",
            },
            {
                "number": 502,
                "title": "PR leaked into search",
                "html_url": "https://github.com/acme/demo/pull/502",
                "state": "open",
                "pull_request": {"url": "https://api.github.com/repos/acme/demo/pulls/502"},
                "created_at": "2026-11-01T00:00:00Z",
                "updated_at": "2026-11-01T00:00:00Z",
            },
        ],
    }
    page2_payload = {
        "total_count": 1500,
        "incomplete_results": True,
        "items": [
            # Duplicate #501 across pages should be deduplicated
            page1_payload["items"][0],
            {
                "number": 503,
                "title": "Add support for bar",
                "html_url": "https://github.com/acme/demo/issues/503",
                "state": "open",
                "labels": [],
                "created_at": "2026-11-02T00:00:00Z",
                "updated_at": "2026-11-02T00:00:00Z",
            },
        ],
    }

    class _SearchOpener:
        def open(self, req: urllib.request.Request, timeout: float = 20.0) -> _SearchFakeResponse:
            assert req.get_header("Authorization") == f"Bearer {secret_token}"
            if "&page=2" in req.full_url or "?page=2" in req.full_url:
                return _SearchFakeResponse(page2_payload)
            return _SearchFakeResponse(
                page1_payload,
                headers={
                    "Link": '<https://api.github.com/search/issues?q=repo%3Aacme%2Fdemo+is%3Aissue+is%3Aopen&per_page=2&page=2>; rel="next"'
                },
            )

    monkeypatch.setattr(urllib.request, "build_opener", lambda *a, **kw: _SearchOpener())

    snap = fetch_github_issues_snapshot(
        owner="acme",
        repo="demo",
        remote_url="https://github.com/acme/demo.git",
        collection_mode="search",
        state="open",
        max_issues=2,
        max_pages=5,
        token=secret_token,
    )
    assert snap.retrieval.collection_mode == "search"
    assert snap.retrieval.search_total_count == 1500
    assert snap.retrieval.search_incomplete_results is True
    assert snap.retrieval.pull_requests_excluded == 1
    assert [i["number"] for i in snap.raw_issues] == [501, 503]
    assert secret_token not in snap.model_dump_json()

    # Verify Search API 1,000-result cap stops cleanly
    cap_calls = 0

    class _CapOpener:
        def open(self, req: urllib.request.Request, timeout: float = 20.0) -> _SearchFakeResponse:
            nonlocal cap_calls
            cap_calls += 1
            items = [
                {
                    "number": cap_calls * 100 + idx,
                    "title": f"Feature {cap_calls}-{idx}",
                    "html_url": f"https://github.com/acme/demo/issues/{cap_calls * 100 + idx}",
                    "state": "open",
                    "created_at": "2026-11-01T00:00:00Z",
                    "updated_at": "2026-11-01T00:00:00Z",
                }
                for idx in range(100)
            ]
            nxt = f"https://api.github.com/search/issues?q=repo%3Aacme%2Fdemo+is%3Aissue&per_page=100&page={cap_calls + 1}"
            return _SearchFakeResponse(
                {"total_count": 5000, "incomplete_results": False, "items": items},
                headers={"Link": f'<{nxt}>; rel="next"'},
            )

    monkeypatch.setattr(urllib.request, "build_opener", lambda *a, **kw: _CapOpener())
    capped_snap = fetch_github_issues_snapshot(
        owner="acme",
        repo="demo",
        remote_url="https://github.com/acme/demo.git",
        collection_mode="search",
        state="all",
        max_issues=1500,
        max_pages=20,
    )
    assert cap_calls == MAX_SEARCH_RESULTS // 100
    assert len(capped_snap.raw_issues) == MAX_SEARCH_RESULTS

    # Search rate limit 403 -> RateLimitError with scrubbed token
    class _RateOpener:
        def open(self, req: urllib.request.Request, timeout: float = 20.0) -> Any:
            hdrs = Message()
            hdrs["X-RateLimit-Remaining"] = "0"
            hdrs["Retry-After"] = "60"
            raise urllib.error.HTTPError(
                req.full_url,
                403,
                "Forbidden",
                hdrs,
                io.BytesIO(f'{{"message": "API rate limit exceeded {secret_token}"}}'.encode("utf-8")),
            )

    monkeypatch.setattr(urllib.request, "build_opener", lambda *a, **kw: _RateOpener())
    with pytest.raises(RateLimitError, match="retry_after=60s") as err_info:
        fetch_github_issues_snapshot(
            owner="acme",
            repo="demo",
            remote_url="https://github.com/acme/demo.git",
            collection_mode="search",
            token=secret_token,
        )
    assert secret_token not in str(err_info.value)
