"""Tests for Phase 3 provenance validation, deduplication, safety guards, and target integrity."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any

import pytest

from repoforge.assess.engine import run_assessment
from repoforge.assess.errors import ProvenanceValidationError
from repoforge.intel.errors import IntegrityViolationError
from repoforge.demand.engine import discover_demand
from repoforge.demand.models import CandidateManifest
from repoforge.demand.models import GitHubSnapshot
from repoforge.demand.models import RetrievalMetadata
from repoforge.demand.models import compute_snapshot_fingerprint


def _git(repo: Path, *args: str) -> str:
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith("GIT_")
    }
    res = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=True,
        env=env,
    )
    return res.stdout.strip()


def _create_fixture_repo(tmp_path: Path, name: str = "sample_pkg") -> tuple[Path, str]:
    repo = tmp_path / name
    (repo / "src" / name).mkdir(parents=True)
    (repo / "tests").mkdir()

    (repo / "pyproject.toml").write_text(
        f'[project]\nname = "{name}"\nversion = "1.0.0"\nrequires-python = ">=3.11"\n',
        encoding="utf-8",
    )
    (repo / "src" / name / "__init__.py").write_text(
        'from .core import Widget\n__all__ = ["Widget"]\n',
        encoding="utf-8",
    )
    (repo / "src" / name / "core.py").write_text(
        '''import os
raise RuntimeError("MUST NEVER BE EXECUTED OR IMPORTED BY PHASE 3")

class Widget:
    def __init__(self, name: str, *, mode: str = "fast") -> None:
        self.name = name
        self.mode = mode
''',
        encoding="utf-8",
    )
    (repo / "tests" / "test_core.py").write_text(
        f"from {name}.core import Widget\ndef test_widget():\n    assert Widget('x').mode == 'fast'\n",
        encoding="utf-8",
    )
    (repo / "CHANGES.md").write_text(
        "## Version 1.0.0\n\n- Initial release.\n",
        encoding="utf-8",
    )

    _git(repo, "init")
    _git(repo, "config", "user.name", "Test")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "remote", "add", "origin", f"https://github.com/acme/{name}.git")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "init")
    head = _git(repo, "rev-parse", "HEAD")
    return repo, head


def _make_snapshot(
    owner: str,
    repo: str,
    issues: list[dict[str, Any]],
) -> GitHubSnapshot:
    fp = compute_snapshot_fingerprint(owner, repo, issues)
    return GitHubSnapshot(
        owner=owner,
        repo=repo,
        remote_url=f"https://github.com/{owner}/{repo}.git",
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


def test_raw_snapshot_verification_and_tampering_rejected(tmp_path: Path) -> None:
    repo, head = _create_fixture_repo(tmp_path)
    snap = _make_snapshot(
        "acme",
        "sample_pkg",
        [
            {
                "number": 10,
                "title": "Add support for envvar `ACME_COLOR` in Widget",
                "body": "Please add support for reading environment variable `ACME_COLOR`.",
                "html_url": "https://github.com/acme/sample_pkg/issues/10",
                "state": "open",
                "labels": [{"name": "enhancement"}],
                "comments": 2,
                "reactions": {"total_count": 3, "+1": 3},
                "created_at": "2026-11-01T00:00:00Z",
                "updated_at": "2026-11-02T00:00:00Z",
            }
        ],
    )
    snap_path = tmp_path / "snap.json"
    snap_path.write_text(snap.model_dump_json(indent=2), encoding="utf-8")

    demand_res = discover_demand(repo, expected_head=head, from_snapshot=snap_path)
    cand_path = tmp_path / "candidates.json"
    cand_path.write_text(demand_res.candidate_manifest.model_dump_json(indent=2), encoding="utf-8")

    # 1. Missing snapshot rejected (self-reported fingerprint alone is insufficient)
    with pytest.raises(ProvenanceValidationError, match="At least one --snapshot"):
        run_assessment(
            repo,
            expected_head=head,
            snapshot_paths=[],
            candidate_manifest_paths=[cand_path],
        )

    # 2. Tampered candidate title vs raw snapshot rejected
    tampered = CandidateManifest.model_validate_json(cand_path.read_text(encoding="utf-8"))
    tampered.candidates[0].provenance.original_title = "Fabricated feature request"
    tampered_path = tmp_path / "tampered.json"
    tampered_path.write_text(tampered.model_dump_json(indent=2), encoding="utf-8")

    with pytest.raises(ProvenanceValidationError, match="Title mismatch"):
        run_assessment(
            repo,
            expected_head=head,
            snapshot_paths=[snap_path],
            candidate_manifest_paths=[tampered_path],
        )

    # 3. Baseline HEAD mismatch vs repository rejected
    with pytest.raises(IntegrityViolationError):
        run_assessment(
            repo,
            expected_head="0" * 40,
            snapshot_paths=[snap_path],
            candidate_manifest_paths=[cand_path],
        )

    # 4. Candidate manifest baseline SHA mismatch vs actual repo rejected
    bad_head_manifest = CandidateManifest.model_validate_json(cand_path.read_text(encoding="utf-8"))
    bad_head_manifest.baseline_head_sha = "0" * 40
    bad_head_path = tmp_path / "bad_head.json"
    bad_head_path.write_text(bad_head_manifest.model_dump_json(indent=2), encoding="utf-8")
    with pytest.raises(ProvenanceValidationError, match="baseline_head_sha"):
        run_assessment(
            repo,
            expected_head=head,
            snapshot_paths=[snap_path],
            candidate_manifest_paths=[bad_head_path],
        )


def test_cross_snapshot_dedup_conflicting_records_and_no_code_execution(
    tmp_path: Path,
) -> None:
    repo, head = _create_fixture_repo(tmp_path)

    issue_v1 = {
        "number": 11,
        "title": "Add `ACME_TRACE` environment variable to `Widget`",
        "body": "Support envvar `ACME_TRACE` in `Widget` initialization.",
        "html_url": "https://github.com/acme/sample_pkg/issues/11",
        "state": "open",
        "labels": [{"name": "enhancement"}],
        "comments": 1,
        "reactions": {"total_count": 2, "+1": 2},
        "created_at": "2026-11-01T00:00:00Z",
        "updated_at": "2026-11-02T00:00:00Z",
    }
    issue_v2_conflict = {
        **issue_v1,
        "body": "Changed requirement: support `ACME_TRACE` AND deprecate `Widget.mode`.",
        "updated_at": "2026-11-05T00:00:00Z",
    }

    snap1 = _make_snapshot("acme", "sample_pkg", [issue_v1])
    snap2 = _make_snapshot("acme", "sample_pkg", [issue_v2_conflict])
    s1_path = tmp_path / "snap1.json"
    s2_path = tmp_path / "snap2.json"
    s1_path.write_text(snap1.model_dump_json(indent=2), encoding="utf-8")
    s2_path.write_text(snap2.model_dump_json(indent=2), encoding="utf-8")

    d1 = discover_demand(repo, expected_head=head, from_snapshot=s1_path)
    d2 = discover_demand(repo, expected_head=head, from_snapshot=s2_path)
    c1_path = tmp_path / "cand1.json"
    c2_path = tmp_path / "cand2.json"
    c1_path.write_text(d1.candidate_manifest.model_dump_json(indent=2), encoding="utf-8")
    c2_path.write_text(d2.candidate_manifest.model_dump_json(indent=2), encoding="utf-8")

    # Notice core.py has top-level `raise RuntimeError(...)`: run_assessment must succeed cleanly!
    res = run_assessment(
        repo,
        expected_head=head,
        snapshot_paths=[s1_path, s2_path],
        candidate_manifest_paths=[c1_path, c2_path],
    )
    assert res.eligible_manifest.summary.total_raw_records_loaded == 2
    assert res.eligible_manifest.summary.total_unique_candidates == 1
    assert res.eligible_manifest.summary.cross_snapshot_duplicates_merged == 1
    assert res.eligible_manifest.summary.conflicting_snapshot_candidates == 1
    assert res.review_manifest.summary.review_required_count == 1
    assert res.review_manifest.decisions[0].decision_reasons == [
        "review_required:conflicting_snapshot_records"
    ]
    assert len(res.review_manifest.decisions[0].source_provenances) == 2


def test_assess_cli_protects_existing_demand_evidence_and_repo(tmp_path: Path) -> None:
    repo, head = _create_fixture_repo(tmp_path)
    snap = _make_snapshot(
        "acme",
        "sample_pkg",
        [
            {
                "number": 12,
                "title": "Support `ACME_STRICT` environment variable in `Widget`",
                "body": "Add support for envvar `ACME_STRICT` when configuring `Widget`.",
                "html_url": "https://github.com/acme/sample_pkg/issues/12",
                "state": "open",
                "labels": [{"name": "enhancement"}],
                "comments": 1,
                "reactions": {"total_count": 1, "+1": 1},
                "created_at": "2026-11-01T00:00:00Z",
                "updated_at": "2026-11-02T00:00:00Z",
            }
        ],
    )
    snap_path = tmp_path / "snap.json"
    snap_path.write_text(snap.model_dump_json(indent=2), encoding="utf-8")
    d_res = discover_demand(repo, expected_head=head, from_snapshot=snap_path)
    cand_path = tmp_path / "cand.json"
    cand_path.write_text(d_res.candidate_manifest.model_dump_json(indent=2), encoding="utf-8")

    # Attempt overwriting existing canonical Phase 2 evidence even though it wasn't passed on CLI
    proc = subprocess.run(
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
            "--eligible-out",
            "artifacts/demand/candidates.json",
            "--novelty-out",
            str(tmp_path / "nov.json"),
            "--feasibility-out",
            str(tmp_path / "feas.json"),
            "--impact-out",
            str(tmp_path / "imp.json"),
            "--review-out",
            str(tmp_path / "rev.json"),
            "--excluded-out",
            str(tmp_path / "excl.json"),
            "--report",
            str(tmp_path / "rep.md"),
            "--allow-custom-output-dir",
        ],
        capture_output=True,
        text=True,
    )
    assert proc.returncode != 0
    assert "cannot overwrite input file" in proc.stderr.lower()


def test_unsafe_tracked_symlink_skipped_and_protected_dirs_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, head = _create_fixture_repo(tmp_path)
    snap = _make_snapshot(
        "acme",
        "sample_pkg",
        [
            {
                "number": 13,
                "title": "Add `ACME_SAFE` envvar in `Widget`",
                "body": "Support envvar `ACME_SAFE` on `Widget`.",
                "html_url": "https://github.com/acme/sample_pkg/issues/13",
                "state": "open",
                "labels": [{"name": "enhancement"}],
                "comments": 1,
                "reactions": {"total_count": 1, "+1": 1},
                "created_at": "2026-11-01T00:00:00Z",
                "updated_at": "2026-11-02T00:00:00Z",
            }
        ],
    )
    snap_path = tmp_path / "snap.json"
    snap_path.write_text(snap.model_dump_json(indent=2), encoding="utf-8")
    d_res = discover_demand(repo, expected_head=head, from_snapshot=snap_path)
    cand_path = tmp_path / "cand.json"
    cand_path.write_text(d_res.candidate_manifest.model_dump_json(indent=2), encoding="utf-8")

    # Protected directory enforcement (docs/)
    proc_doc = subprocess.run(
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
            "docs/unsafe.json",
            "--feasibility-out",
            str(tmp_path / "f.json"),
            "--impact-out",
            str(tmp_path / "i.json"),
            "--eligible-out",
            str(tmp_path / "e.json"),
            "--review-out",
            str(tmp_path / "r.json"),
            "--excluded-out",
            str(tmp_path / "x.json"),
            "--report",
            str(tmp_path / "rep.md"),
            "--allow-custom-output-dir",
        ],
        capture_output=True,
        text=True,
    )
    assert proc_doc.returncode != 0
    assert "protected workspace directory" in proc_doc.stderr.lower()

    # Tracked Git symlink / reparse point skipped cleanly without reading outside file
    from repoforge.assess.baseline_reader import _read_safe_tracked_text
    from repoforge.intel import output_guard

    outside = tmp_path / "outside_secret.py"
    outside.write_text("SECRET_ENVVAR = 'LEAKED'\n", encoding="utf-8")
    fake_link = repo / "src" / "sample_pkg" / "ext_link.py"
    fake_link.write_text("placeholder", encoding="utf-8")
    real_is_reparse = output_guard.is_reparse_or_symlink
    monkeypatch.setattr(
        "repoforge.assess.baseline_reader.is_reparse_or_symlink",
        lambda p: True if Path(p).name == "ext_link.py" else real_is_reparse(p),
    )
    skipped: list[str] = []
    content = _read_safe_tracked_text(repo, "src/sample_pkg/ext_link.py", skipped)
    assert content is None
    assert any("rejected symlink/junction" in s for s in skipped)
