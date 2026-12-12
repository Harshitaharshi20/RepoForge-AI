"""Read-only integration tests running Phase 3 against pinned Click 8.5.1 artifacts."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

import pytest

from repoforge.assess.engine import run_assessment
from repoforge.intel.git_inspector import capture_git_snapshot

CLICK_REPO = Path("target/click")
CLICK_HEAD = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"


@pytest.mark.skipif(not CLICK_REPO.exists(), reason="target/click checkout not present")
def test_click_readonly_assessment_and_3822_already_implemented(tmp_path: Path) -> None:
    snap_v2 = Path("artifacts/demand/github_snapshot.json")
    snap_search = Path("artifacts/demand_search_open/github_snapshot.json")
    cand_v2 = Path("artifacts/demand_v2_1/candidates.json")
    rev_v2 = Path("artifacts/demand_v2_1/review_required.json")
    cand_search = Path("artifacts/demand_search_open/candidates.json")
    rev_search = Path("artifacts/demand_search_open/review_required.json")
    repo_index = Path("artifacts/repo_index.json")

    before_snap, _ = capture_git_snapshot(CLICK_REPO.resolve())

    result = run_assessment(
        CLICK_REPO,
        expected_head=CLICK_HEAD,
        repo_index_path=repo_index,
        snapshot_paths=[snap_v2, snap_search],
        candidate_manifest_paths=[cand_v2, cand_search],
        review_manifest_paths=[rev_v2, rev_search],
        include_review_required=True,
    )

    nov_by_num = {a.issue_number: a for a in result.novelty_manifest.assessments}
    dec_by_num = {
        d.issue_number: d
        for d in (
            *result.eligible_manifest.decisions,
            *result.review_manifest.decisions,
            *result.excluded_manifest.decisions,
        )
    }

    # #3822 shipped in Click 8.5.1 (CHANGES.md + Generic Path + typing_path.py)
    assert nov_by_num[3822].novelty_status == "already_implemented"
    assert dec_by_num[3822].outcome == "excluded"

    # #3022 (NO_COLOR/FORCE_COLOR) confirmed novel & eligible via exhaustive AST scan
    assert nov_by_num[3022].novelty_status == "novel"
    assert dec_by_num[3022].outcome == "eligible"

    # #742 inspects parser/core AST structurally without fake Command promotion
    assert nov_by_num[742].novelty_status == "novel"
    assert any(
        e.file_path == "src/click/parser.py" and e.symbol_name == "_OptionParser._match_short_opt"
        for e in nov_by_num[742].evidence
    )

    # #2771 inspects explicit Option._validate guard + test_options.py invariant -> review_required
    assert nov_by_num[2771].novelty_status == "novel"
    assert any(e.evidence_type == "ast_explicit_rejection" for e in nov_by_num[2771].evidence)
    assert dec_by_num[2771].outcome == "review_required"

    # #2679 routes to review_required cleanly due to unresolved Option vs IntRange placement ambiguity
    assert nov_by_num[2679].novelty_status == "novel"
    assert dec_by_num[2679].outcome == "review_required"

    # #2683 verifies formatters lack percent formatting placeholders
    assert nov_by_num[2683].novelty_status == "novel"
    assert any("uses_percent_formatting=False" in e.observed_behavior for e in nov_by_num[2683].evidence)

    # CLI end-to-end writing cleanly to custom tmp_path
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "repoforge",
            "assess",
            "--repo",
            str(CLICK_REPO),
            "--expected-head",
            CLICK_HEAD,
            "--repo-index",
            str(repo_index),
            "--snapshot",
            str(snap_search),
            "--candidates",
            str(cand_search),
            "--novelty-out",
            str(tmp_path / "novelty.json"),
            "--feasibility-out",
            str(tmp_path / "feasibility.json"),
            "--impact-out",
            str(tmp_path / "impact.json"),
            "--eligible-out",
            str(tmp_path / "eligible.json"),
            "--review-out",
            str(tmp_path / "review.json"),
            "--excluded-out",
            str(tmp_path / "excluded.json"),
            "--report",
            str(tmp_path / "report.md"),
            "--allow-custom-output-dir",
        ],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    elig_json = json.loads((tmp_path / "eligible.json").read_text(encoding="utf-8"))
    assert elig_json["summary"]["total_unique_candidates"] == 3
    assert elig_json["metadata"]["schema_version"] == "1.1.0"
    assert elig_json["metadata"]["assessment_version"] == "1.1.0"

    after_snap, _ = capture_git_snapshot(CLICK_REPO.resolve())
    assert before_snap.head_sha == after_snap.head_sha == CLICK_HEAD
    assert before_snap.file_hashes == after_snap.file_hashes
    assert after_snap.is_dirty is False
