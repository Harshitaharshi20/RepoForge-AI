"""Negative & adversarial regression tests for Phase 3.1 Structural Evidence Hardening."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any
from unittest.mock import patch

import pytest

from repoforge.assess.engine import run_assessment
from repoforge.assess.errors import ProvenanceValidationError
from repoforge.assess.models import RequirementAnalysis
from repoforge.assess.models import SourceManifestRef
from repoforge.assess.novelty import assess_novelty
from repoforge.assess.novelty import extract_requirement_analysis
from repoforge.assess.provenance import VerifiedCandidateBundle
from repoforge.assess.provenance import load_and_merge_candidates
from repoforge.assess.provenance import load_and_verify_repo_index
from repoforge.demand.engine import discover_demand
from repoforge.demand.models import GitHubSnapshot
from repoforge.demand.models import RetrievalMetadata
from repoforge.demand.models import compute_snapshot_fingerprint
from repoforge.intel.engine import analyze_repository
from repoforge.intel.git_inspector import capture_git_snapshot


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


def _create_non_click_repo(tmp_path: Path) -> tuple[Path, str]:
    """Create a synthetic non-Click repository (acme/pyforge) with diverse AST patterns."""
    repo = tmp_path / "pyforge"
    (repo / "src" / "pyforge").mkdir(parents=True)
    (repo / "tests").mkdir(parents=True)

    (repo / "pyproject.toml").write_text(
        '[project]\nname = "pyforge"\nversion = "1.0.0"\nrequires-python = ">=3.11"\n'
        'dependencies = ["rich>=13.0"]\n',
        encoding="utf-8",
    )
    (repo / "src" / "pyforge" / "__init__.py").write_text(
        "from .runner import Pipeline, Stage, Worker\nfrom .io_types import ArtifactPath, BasePath\n",
        encoding="utf-8",
    )
    (repo / "src" / "pyforge" / "runner.py").write_text(
        '''class BaseStage:
    def __init__(self, name: str, retries: int = 1, tags: str = "") -> None:
        self.name = name
        self.retries = retries
        self.tags = tags


class Stage(BaseStage):
    def __init__(self, name: str, retries: int = 1, timeout: int = 30) -> None:
        super().__init__(name, retries=retries)
        self.timeout = timeout
        if self.retries == -1:
            raise ValueError("retries=-1 is not supported for stages.")


class Pipeline:
    def __init__(self, epilog: str = "", summary: str = "") -> None:
        self.epilog = epilog
        self.summary = summary

    def render_epilog(self, formatter) -> None:
        with formatter.indentation():
            formatter.write_text(self.epilog)

    def render_summary(self) -> str:
        return self.summary

    def to_summary_dict(self) -> dict:
        payload = {"name": "pyforge", "stages": []}
        return payload

    def get_version(self) -> str:
        return "1.0.0"

    def run(self) -> str:
        return "ok"


class Worker:
    def render_banner(self, fmt: str) -> str:
        return fmt % {"prog": "pyforge", "version": "1.0.0"}
''',
        encoding="utf-8",
    )
    (repo / "src" / "pyforge" / "io_types.py").write_text(
        '''class BasePath:
    def __init__(self, must_exist: bool = False, clamp: bool = False) -> None:
        self.must_exist = must_exist
        self.clamp = clamp


class ArtifactPath(BasePath):
    def __init__(self, mode: str = "r", **kwargs) -> None:
        super().__init__(**kwargs)
        self.mode = mode

    def validate(self, p: str) -> str:
        if self.must_exist:
            return p
        return p
''',
        encoding="utf-8",
    )
    (repo / "tests" / "test_runner.py").write_text(
        '''import pytest
from pyforge.runner import Stage

def test_invalid_retries() -> None:
    with pytest.raises(ValueError, match="retries=-1 is not supported"):
        Stage("build", retries=-1)
''',
        encoding="utf-8",
    )

    _git(repo, "init")
    _git(repo, "config", "user.email", "ci@acme.example")
    _git(repo, "config", "user.name", "Acme CI")
    _git(repo, "remote", "add", "origin", "https://github.com/acme/pyforge.git")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "initial pyforge baseline")
    return repo, _git(repo, "rev-parse", "HEAD")


def _raw_issue(
    num: int,
    title: str,
    body: str,
    labels: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "id": 90000 + num,
        "number": num,
        "html_url": f"https://github.com/acme/pyforge/issues/{num}",
        "title": title,
        "body": body,
        "state": "open",
        "labels": [{"name": lbl} for lbl in (labels or [])],
        "created_at": "2026-10-01T00:00:00Z",
        "updated_at": "2026-10-20T00:00:00Z",
        "comments": 2,
        "reactions": {"total_count": 3, "+1": 3},
    }


def _write_snapshot_and_discover(
    tmp_path: Path,
    repo: Path,
    head: str,
    issues: list[dict[str, Any]],
) -> tuple[Path, Path, Path]:
    fp = compute_snapshot_fingerprint("acme", "pyforge", issues)
    snap = GitHubSnapshot(
        owner="acme",
        repo="pyforge",
        remote_url="https://github.com/acme/pyforge.git",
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
    snap_path = tmp_path / "snapshot.json"
    snap_path.write_text(snap.model_dump_json(indent=2) + "\n", encoding="utf-8")
    res = discover_demand(
        repo,
        expected_head=head,
        from_snapshot=snap_path,
    )
    cand_path = tmp_path / "candidates.json"
    rev_path = tmp_path / "review_required.json"
    cand_path.write_text(res.candidate_manifest.model_dump_json(indent=2) + "\n", encoding="utf-8")
    rev_path.write_text(res.review_required_manifest.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return snap_path, cand_path, rev_path


def _bundle(num: int, title: str, desc: str, labels: list[str] | None = None) -> VerifiedCandidateBundle:
    return VerifiedCandidateBundle(
        candidate_id=f"cand-acme-pyforge-{num}",
        owner="acme",
        repo="pyforge",
        issue_number=num,
        url=f"https://github.com/acme/pyforge/issues/{num}",
        title=title,
        description=desc,
        labels=labels or ["enhancement"],
        module_hints=[],
        source_provenances=[
            SourceManifestRef(
                manifest_kind="candidates",
                snapshot_fingerprint="a" * 64,
                classifier_version="2.1.0",
                classifier_config_fingerprint="b" * 64,
                original_disposition="accepted",
                original_category="enhancement",
                original_confidence=0.85,
                issue_state_at_retrieval="open",
                updated_at="2026-10-20T00:00:00Z",
                demand_score=75.0,
            )
        ],
        has_conflicting_snapshots=False,
        conflict_notes=[],
    )


def test_incidental_prose_and_filenames_and_placeholders_and_stop_words(tmp_path: Path) -> None:
    """Cover tests 1-7: prose false positives, filenames, placeholders, qualified PascalCase, existing APIs."""
    repo, head = _create_non_click_repo(tmp_path)
    issues = [
        # 1. Incidental symbol ('Pipeline') + enthusiastic narrative prose -> must stay uncertain
        _raw_issue(
            1,
            "Feature: better experience in Pipeline output",
            (
                "Adding this would be great! Users run `app.py` and see plain text. "
                "Instead of manual wrappers, Pipeline could automatically format short help sections cleanly."
            ),
            ["enhancement"],
        ),
        # 2. Missing parameter mentioned only in contextual usage of unrelated class
        _raw_issue(
            2,
            "Add timeout display to Pipeline using `Stage(name='a', clamp=True, hide_stage=True)`",
            (
                "Please add `hide_stage=True` option on `Pipeline` (or `Stage`?). "
                "Example script:\n```python\ndef run_demo():\n    x = BasePath(must_exist=True, clamp=True)\n    return x\n```"
            ),
            ["enhancement"],
        ),
        # 3 & 4 & 5. Qualified PascalCase (pyforge.ArtifactPath) + common lowercase word + filenames
        _raw_issue(
            3,
            "Support `pyforge.ArtifactPath` extension in `demo.py` and `setup.toml`",
            "Using `path` in `demo.py` or `format` in `name` should check `pyforge.ArtifactPath` with `dry_run=True`.",
            ["enhancement"],
        ),
        # 6. Formatting placeholders %(prog)s / %(version)s
        _raw_issue(
            4,
            "Allow interpolating %(prog)s and %(version)s in `Pipeline.render_summary`",
            "Support `%(prog)s` and `%(version)s` placeholders inside `Pipeline.render_summary`.",
            ["enhancement"],
        ),
        # 7. Existing API without behavioral proof of absence ('Worker.render_banner' already formats %)
        _raw_issue(
            5,
            "Interpolate %(prog)s inside `Worker.render_banner`",
            "Support `%(prog)s` in `Worker.render_banner`.",
            ["enhancement"],
        ),
    ]
    snap_path, cand_path, rev_path = _write_snapshot_and_discover(tmp_path, repo, head, issues)
    res = run_assessment(
        repo,
        expected_head=head,
        snapshot_paths=[snap_path],
        candidate_manifest_paths=[cand_path],
        review_manifest_paths=[rev_path],
        include_review_required=True,
    )
    reqs = {r.issue_number: r for r in res.novelty_manifest.requirements}
    novs = {n.issue_number: n for n in res.novelty_manifest.assessments}
    decs = {
        d.issue_number: d
        for d in (*res.eligible_manifest.decisions, *res.review_manifest.decisions, *res.excluded_manifest.decisions)
    }

    # Test 1: Incidental symbol + narrative prose MUST NOT become novel
    assert novs[1].novelty_status == "uncertain"
    assert decs[1].outcome == "review_required"

    # Test 2: Example-script kwarg ('must_exist') went to example_parameters, not falsely probed on Pipeline
    assert "must_exist" in reqs[2].example_parameters
    assert "must_exist" not in reqs[2].requested_parameters

    # Test 3, 4, 5: Qualified PascalCase kept, filenames (.py/.toml) and lowercase prose stop words excluded
    assert "pyforge.ArtifactPath" in reqs[3].requested_apis
    assert "demo.py" not in reqs[3].requested_apis
    assert "app.py" not in reqs[1].requested_apis
    assert "setup.toml" not in reqs[3].requested_apis
    assert "path" not in reqs[3].requested_apis
    assert "format" not in reqs[3].requested_apis

    # Test 6: Formatting placeholders extracted cleanly and missing AST formatting proved on render_summary
    assert reqs[4].requested_placeholders == ["%(prog)s", "%(version)s"]
    assert "%" not in reqs[4].requested_apis
    assert novs[4].novelty_status == "novel"
    assert any("uses_percent_formatting=False" in e.observed_behavior for e in novs[4].evidence)

    # Test 7: Worker.render_banner already formats %(prog)s -> already_implemented -> excluded!
    assert novs[5].novelty_status == "already_implemented"
    assert decs[5].outcome == "excluded"


def test_ambiguity_equivalent_api_guards_bug_exclusion_and_incomplete_coverage(tmp_path: Path) -> None:
    """Cover tests 8-13: material ambiguity, equivalent alias, explicit guard, skipped files, bug-fix exclusion, mixed defect."""
    repo, head = _create_non_click_repo(tmp_path)
    issues = [
        # 8. Unresolved material ambiguity WITH a recognized API name (must still penalize clarity -> review_required)
        _raw_issue(
            10,
            "Support custom formatting on `pyforge.Pipeline`",
            (
                "Add `compact=True` on `pyforge.Pipeline` parameter or option (`compact` / `dense_layout`). "
                "Maybe I'm misreading the layout behavior, or something like that."
            ),
            ["enhancement"],
        ),
        # 9. Equivalent alias existing functionality (get_summary_dict -> to_summary_dict already has 'name')
        _raw_issue(
            11,
            "Include `'name'` in `get_summary_dict()`",
            "Please return `'name'` inside `get_summary_dict()` dictionary output.",
            ["enhancement"],
        ),
        # 10. Explicit rejection guard + pytest.raises invariant on Stage(retries=-1)
        _raw_issue(
            12,
            "Allow `retries=-1` for infinite retries on Stage",
            "Currently `Stage` prohibits `retries=-1`.",
            ["enhancement"],
        ),
        # 12. Bug fix label passed inside candidate stream -> must still exclude cleanly
        _raw_issue(
            13,
            "Support `ArtifactPath` symlink resolution correctly",
            "Fix bug in `ArtifactPath.validate` when called twice.",
            ["bug"],
        ),
        # 13. Mixed defect-versus-enhancement ambiguity
        _raw_issue(
            14,
            "Add `strict=True` handling on `pyforge.Stage`",
            "Currently `pyforge.Stage` fails with ValueError and will always go wrong; please add `strict=True`.",
            ["enhancement"],
        ),
    ]
    snap_path, cand_path, rev_path = _write_snapshot_and_discover(tmp_path, repo, head, issues)
    res = run_assessment(
        repo,
        expected_head=head,
        snapshot_paths=[snap_path],
        candidate_manifest_paths=[cand_path],
        review_manifest_paths=[rev_path],
        include_review_required=True,
    )
    reqs = {r.issue_number: r for r in res.novelty_manifest.requirements}
    novs = {n.issue_number: n for n in res.novelty_manifest.assessments}
    feass = {f.issue_number: f for f in res.feasibility_manifest.assessments}
    decs = {
        d.issue_number: d
        for d in (*res.eligible_manifest.decisions, *res.review_manifest.decisions, *res.excluded_manifest.decisions)
    }

    # Test 8: Recognized API did NOT cancel ambiguity penalty -> conditional / review_required
    assert reqs[10].requested_apis
    assert reqs[10].unresolved_design_choices
    assert feass[10].requirement_clarity <= 0.70
    assert decs[10].outcome == "review_required"

    # Test 9: Alias get_summary_dict -> to_summary_dict already includes 'name' -> already_implemented -> excluded
    assert novs[11].novelty_status == "already_implemented"
    assert decs[11].outcome == "excluded"

    # Test 10: Explicit guard + invariant detected on non-Click Stage(retries=-1)
    assert novs[12].novelty_status == "novel"
    assert any(e.evidence_type == "ast_explicit_rejection" for e in novs[12].evidence)
    assert any(r.risk_category == "existing_test_invariant" for r in feass[12].compatibility_risks)
    assert decs[12].outcome == "review_required"

    # Test 12: Bug fix excluded even inside full assessment pipeline
    # Re-run directly via candidate decision check forcing bug bundle through assess pipeline:
    from repoforge.assess.diversity import build_diversity_profile
    from repoforge.assess.feasibility import assess_feasibility
    from repoforge.assess.feasibility import assess_impact
    from repoforge.assess.feasibility import decide_eligibility
    from repoforge.assess.baseline_reader import collect_baseline_facts

    idx = analyze_repository(repo, expected_head=head)
    _, tm = capture_git_snapshot(repo)
    facts = collect_baseline_facts(repo_root=repo, tracked_modes=tm, repo_index=idx)
    bug_bundle = _bundle(13, "Add dry_run to Stage", "Fix crash in Stage(dry_run=True).", labels=["bug"])
    bug_req = extract_requirement_analysis(bug_bundle, repo_packages=idx.packages)
    bug_nov = assess_novelty(bug_req, idx, facts, baseline_head_sha=head)
    bug_imp = assess_impact(bug_req, bug_bundle, idx, bug_nov)
    bug_feas = assess_feasibility(bug_req, bug_bundle, idx, facts, bug_nov, bug_imp, baseline_head_sha=head)
    bug_prof = build_diversity_profile(bug_req, bug_imp, bug_feas)
    bug_dec = decide_eligibility(bug_req, bug_nov, bug_feas, bug_imp, bug_prof)
    assert bug_feas.feature_scope == "bug_fix"
    assert bug_dec.outcome == "excluded"

    # Test 13: Mixed defect-versus-enhancement routes to review_required
    assert feass[14].feature_scope == "uncertain"
    assert decs[14].outcome == "review_required"

    # Test 11: Incomplete baseline inspection (simulated size-cap skipped file) propagates warnings
    with patch("repoforge.assess.baseline_reader.MAX_INSPECT_FILE_BYTES", 20):
        res_skip = run_assessment(
            repo,
            expected_head=head,
            snapshot_paths=[snap_path],
            candidate_manifest_paths=[cand_path],
            review_manifest_paths=[rev_path],
            include_review_required=True,
        )
    assert res_skip.eligible_manifest.metadata.incomplete_inspection_warnings
    assert any(
        "Incomplete baseline inspection" in u
        for a in res_skip.novelty_manifest.assessments
        for u in a.uncertainties
    )


def test_provenance_tampering_duplicate_in_manifest_and_stale_index(tmp_path: Path) -> None:
    """Cover tests 14-18: intra-manifest duplicates, tampered desc/labels/fp, stale hashes, invalid integrity flag."""
    repo, head = _create_non_click_repo(tmp_path)
    issues = [_raw_issue(20, "Add timeout option on Pipeline", "Support `timeout=10` in Pipeline.", ["enhancement"])]
    snap_path, cand_path, _ = _write_snapshot_and_discover(tmp_path, repo, head, issues)

    # Test 14: Duplicate candidates inside a single manifest must raise ProvenanceValidationError
    cand_data = json.loads(cand_path.read_text(encoding="utf-8"))
    dup_cand = tmp_path / "dup_candidates.json"
    cand_data["candidates"].append(dict(cand_data["candidates"][0]))
    dup_cand.write_text(json.dumps(cand_data, indent=2), encoding="utf-8")
    with pytest.raises(ProvenanceValidationError, match="Duplicate candidate identity"):
        load_and_merge_candidates(
            expected_head_sha=head,
            repo_name="pyforge",
            snapshot_paths=[snap_path],
            candidate_manifest_paths=[dup_cand],
            review_manifest_paths=[],
            include_review_required=False,
        )

    # Test 15a: Tampered issue description in candidate manifest
    tampered_desc_data = json.loads(cand_path.read_text(encoding="utf-8"))
    tampered_desc_data["candidates"][0]["provenance"]["original_description"] = "TAMPERED"
    tampered_desc_path = tmp_path / "tampered_desc.json"
    tampered_desc_path.write_text(json.dumps(tampered_desc_data, indent=2), encoding="utf-8")
    with pytest.raises(ProvenanceValidationError, match="(?i)description mismatch"):
        load_and_merge_candidates(
            expected_head_sha=head,
            repo_name="pyforge",
            snapshot_paths=[snap_path],
            candidate_manifest_paths=[tampered_desc_path],
            review_manifest_paths=[],
            include_review_required=False,
        )

    # Test 15b: Tampered labels in candidate manifest
    tampered_lbl_data = json.loads(cand_path.read_text(encoding="utf-8"))
    tampered_lbl_data["candidates"][0]["provenance"]["labels"] = ["tampered-label"]
    tampered_lbl_path = tmp_path / "tampered_lbl.json"
    tampered_lbl_path.write_text(json.dumps(tampered_lbl_data, indent=2), encoding="utf-8")
    with pytest.raises(ProvenanceValidationError, match="(?i)labels mismatch"):
        load_and_merge_candidates(
            expected_head_sha=head,
            repo_name="pyforge",
            snapshot_paths=[snap_path],
            candidate_manifest_paths=[tampered_lbl_path],
            review_manifest_paths=[],
            include_review_required=False,
        )

    # Test 16: Tampered snapshot fingerprint
    snap_data = json.loads(snap_path.read_text(encoding="utf-8"))
    snap_data["snapshot_fingerprint"] = "f" * 64
    tampered_snap_path = tmp_path / "tampered_snap.json"
    tampered_snap_path.write_text(json.dumps(snap_data, indent=2), encoding="utf-8")
    with pytest.raises(ProvenanceValidationError, match="fingerprint mismatch"):
        load_and_merge_candidates(
            expected_head_sha=head,
            repo_name="pyforge",
            snapshot_paths=[tampered_snap_path],
            candidate_manifest_paths=[cand_path],
            review_manifest_paths=[],
            include_review_required=False,
        )

    # Test 17 & 18: Stale RepoIndex file hashes & invalid integrity flag
    idx = analyze_repository(repo, expected_head=head)
    live_snap, _ = capture_git_snapshot(repo)
    idx_path = tmp_path / "repo_index.json"
    idx_data = json.loads(idx.model_dump_json(indent=2))

    # Stale file hash
    stale_data = json.loads(json.dumps(idx_data))
    first_file = next(iter(stale_data["integrity"]["after"]["file_hashes"]))
    stale_data["integrity"]["after"]["file_hashes"][first_file] = "0" * 64
    idx_path.write_text(json.dumps(stale_data, indent=2), encoding="utf-8")
    with pytest.raises(ProvenanceValidationError, match="file_hashes do not match"):
        load_and_verify_repo_index(idx_path, expected_head_sha=head, live_snapshot=live_snap)

    # Invalid integrity flag
    bad_flag = json.loads(json.dumps(idx_data))
    bad_flag["integrity"]["verified"] = False
    idx_path.write_text(json.dumps(bad_flag, indent=2), encoding="utf-8")
    with pytest.raises(ProvenanceValidationError, match="does not have verified target integrity"):
        load_and_verify_repo_index(idx_path, expected_head_sha=head, live_snapshot=live_snap)


def test_cli_identical_outputs_and_archived_evidence_protection(tmp_path: Path) -> None:
    """Cover tests 19-20: identical output destinations and archived Phase 3 v1.0.0 evidence overwrite refusal."""
    repo, head = _create_non_click_repo(tmp_path)
    issues = [_raw_issue(30, "Add retries option", "Support `dry_run=True` on `Pipeline`.", ["enhancement"])]
    snap_path, cand_path, _ = _write_snapshot_and_discover(tmp_path, repo, head, issues)

    # Test 19: Identical --eligible-out and --review-out rejected
    out_dir = tmp_path / "artifacts" / "assessment_v1_1"
    dup_path = out_dir / "same.json"
    cli_env = {**os.environ, "PYTHONPATH": str(Path.cwd())}
    proc_dup = subprocess.run(
        [
            sys.executable,
            "-m",
            "repoforge",
            "assess",
            "--repo",
            str(repo),
            "--expected-head",
            head,
            "--snapshot",
            str(snap_path),
            "--candidates",
            str(cand_path),
            "--novelty-out",
            str(out_dir / "n.json"),
            "--feasibility-out",
            str(out_dir / "f.json"),
            "--impact-out",
            str(out_dir / "i.json"),
            "--eligible-out",
            str(dup_path),
            "--review-out",
            str(dup_path),
            "--excluded-out",
            str(out_dir / "x.json"),
            "--report",
            str(tmp_path / "reports" / "rep.md"),
        ],
        cwd=tmp_path,
        env=cli_env,
        capture_output=True,
        text=True,
    )
    assert proc_dup.returncode != 0
    low_err = proc_dup.stderr.lower()
    assert any(w in low_err for w in ("duplicate", "distinct", "identical", "same resolved path", "conflicts")), proc_dup.stderr

    # Test 20: Attempting to overwrite archived Phase 3 v1.0.0 assessment evidence is rejected
    old_dir = tmp_path / "artifacts" / "assessment"
    old_dir.mkdir(parents=True)
    old_file = old_dir / "eligible_candidates.json"
    old_file.write_text(
        json.dumps({"engine": "repoforge.assess.v1", "metadata": {"assessment_version": "1.0.0"}}),
        encoding="utf-8",
    )
    proc_arch = subprocess.run(
        [
            sys.executable,
            "-m",
            "repoforge",
            "assess",
            "--repo",
            str(repo),
            "--expected-head",
            head,
            "--snapshot",
            str(snap_path),
            "--candidates",
            str(cand_path),
            "--novelty-out",
            str(out_dir / "n.json"),
            "--feasibility-out",
            str(out_dir / "f.json"),
            "--impact-out",
            str(out_dir / "i.json"),
            "--eligible-out",
            str(old_file),
            "--review-out",
            str(out_dir / "r.json"),
            "--excluded-out",
            str(out_dir / "x.json"),
            "--report",
            str(tmp_path / "reports" / "rep.md"),
        ],
        cwd=tmp_path,
        env=cli_env,
        capture_output=True,
        text=True,
    )
    assert proc_arch.returncode != 0
    assert "cannot overwrite input file" in proc_arch.stderr.lower(), proc_arch.stderr
