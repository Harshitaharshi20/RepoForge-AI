"""Generic synthetic regression tests for Phase 4.1.4 context and provenance hardening."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
from typing import Any

import pytest

from repoforge.assess.engine import run_assessment
from repoforge.assess.reporter import write_assessment_json_manifests
from repoforge.demand.engine import discover_demand
from repoforge.demand.models import GitHubSnapshot
from repoforge.demand.models import RetrievalMetadata
from repoforge.demand.models import compute_snapshot_fingerprint
from repoforge.generate.engine import generate_task_specification
from repoforge.generate.engine import prepare_generation_context
from repoforge.generate.errors import GenerationProvenanceError
from repoforge.generate.models import HumanDesignDecision
from repoforge.generate.models import build_human_design_decisions_file
from repoforge.generate.providers import MockProvider
from repoforge.intel.engine import analyze_repository
from repoforge.intel.reporter import write_repo_index_json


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


def _build_generic_repo_fixture(tmp_path: Path) -> dict[str, Any]:
    """Synthetic repo 'widgetpkg' with zero Click symbols to verify generic Phase 4.1.4 rules."""
    repo = tmp_path / "widgetpkg"
    (repo / "src" / "widgetpkg").mkdir(parents=True)
    (repo / "tests").mkdir(parents=True)
    (repo / "pyproject.toml").write_text(
        '[project]\nname = "widgetpkg"\nversion = "0.1.0"\nrequires-python = ">=3.11"\n',
        encoding="utf-8",
    )
    (repo / "src" / "widgetpkg" / "__init__.py").write_text(
        "from .emitter import emit_banner, resolve_tint\n",
        encoding="utf-8",
    )
    (repo / "src" / "widgetpkg" / "state.py").write_text(
        '''class RenderProfile:
    def __init__(self, tint: bool | None = None) -> None:
        self.tint = tint
''',
        encoding="utf-8",
    )
    (repo / "src" / "widgetpkg" / "emitter.py").write_text(
        '''from .state import RenderProfile

_ACTIVE_PROFILE: RenderProfile | None = None


def resolve_tint(tint: bool | None = None) -> bool | None:
    if tint is not None:
        return tint
    if _ACTIVE_PROFILE is not None:
        return _ACTIVE_PROFILE.tint
    return None


def emit_banner(text: str, out_stream: object, tint: bool | None = None) -> str:
    effective = resolve_tint(tint)
    if effective is False:
        out_stream.write(text)  # type: ignore[attr-defined]
        out_stream.flush()  # type: ignore[attr-defined]
        return text
    out_stream.write(text)  # type: ignore[attr-defined]
    return text
''',
        encoding="utf-8",
    )
    (repo / "src" / "widgetpkg" / "unrelated_queue.py").write_text(
        '''class UnrelatedAuditSpooler:
    def write(self, payload: bytes) -> int:
        return len(payload)

    def flush(self) -> None:
        return None
''',
        encoding="utf-8",
    )
    (repo / "src" / "widgetpkg" / "banner_wrapper.py").write_text(
        '''from .emitter import emit_banner, resolve_tint


def render_notice_box(title: str, stream: object) -> str:
    # Incoming caller of resolve_tint
    pref = resolve_tint()
    return emit_banner(title, stream, tint=pref)
''',
        encoding="utf-8",
    )
    (repo / "src" / "widgetpkg" / "harness.py").write_text(
        '''from . import emitter


def isolated_emitter_patch(forced_tint: bool):
    def fake_resolve_tint(tint=None):
        if tint is None:
            return forced_tint
        return tint

    emitter.resolve_tint = fake_resolve_tint
    return fake_resolve_tint
''',
        encoding="utf-8",
    )
    # Tests: one irrelevant test whose filename has "and" ("command") & "variables",
    # and one relevant test file whose matching function sits below an 85-line header!
    (repo / "tests" / "test_command_runner.py").write_text(
        '''def test_command_variables_unrelated() -> None:
    assert "variables and command" != ""
''',
        encoding="utf-8",
    )
    (repo / "tests" / "test_expand_args.py").write_text(
        '''def test_expand_glob() -> None:
    assert ["a", "b"] == ["a", "b"]
''',
        encoding="utf-8",
    )
    header_helpers = "\n".join(
        [
            "def _helper_noop_{idx}() -> int:\n    return {idx}\n".format(idx=i)
            for i in range(45)
        ]
    )
    (repo / "tests" / "test_emitter.py").write_text(
        header_helpers
        + '''
from widgetpkg.emitter import emit_banner


class _DummyStream:
    def write(self, data: str) -> None:
        self.last = data

    def flush(self) -> None:
        pass


def test_emit_banner_tint_override() -> None:
    s = _DummyStream()
    assert emit_banner("ok", s, tint=False) == "ok"
''',
        encoding="utf-8",
    )

    _git(repo, "init")
    _git(repo, "config", "user.name", "Widget CI")
    _git(repo, "config", "user.email", "ci@widget.example")
    _git(repo, "remote", "add", "origin", "https://github.com/acme/widgetpkg.git")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "initial widgetpkg baseline")
    head = _git(repo, "rev-parse", "HEAD")

    art = tmp_path / "artifacts_widget"
    art.mkdir()
    idx = analyze_repository(repo, expected_head=head)
    idx_path = art / "repo_index.json"
    write_repo_index_json(idx, idx_path)

    raw_issues = [
        {
            "id": 9001,
            "number": 7,
            "html_url": "https://github.com/acme/widgetpkg/issues/7",
            "title": "Support WIDGET_TINT and NO_COLOR environment variables",
            "body": (
                "Add `WIDGET_TINT` and `NO_COLOR` support during calls to `emit_banner` "
                "when an explicit tint preference is not set."
            ),
            "state": "open",
            "labels": [{"name": "enhancement"}],
            "created_at": "2026-10-01T00:00:00Z",
            "updated_at": "2026-10-15T00:00:00Z",
            "comments": 1,
            "reactions": {"total_count": 3, "+1": 3},
        }
    ]
    fp = compute_snapshot_fingerprint("acme", "widgetpkg", raw_issues)
    snap = GitHubSnapshot(
        owner="acme",
        repo="widgetpkg",
        remote_url="https://github.com/acme/widgetpkg.git",
        snapshot_fingerprint=fp,
        retrieval=RetrievalMetadata(
            retrieved_at="2026-11-01T00:00:00Z",
            api_base_url="https://api.github.com",
            collection_mode="search",
            state_filter="open",
            max_issues=50,
            max_pages=1,
            pages_fetched=1,
            raw_items_received=1,
            pull_requests_excluded=0,
            authenticated=False,
        ),
        raw_issues=raw_issues,
    )
    snap_path = art / "snapshot.json"
    snap_path.write_text(snap.model_dump_json(indent=2) + "\n", encoding="utf-8")

    dem = discover_demand(repo, expected_head=head, from_snapshot=snap_path)
    cand_path = art / "candidates.json"
    cand_path.write_text(dem.candidate_manifest.model_dump_json(indent=2) + "\n", encoding="utf-8")

    assess_res = run_assessment(
        repo,
        expected_head=head,
        repo_index_path=idx_path,
        snapshot_paths=[snap_path],
        candidate_manifest_paths=[cand_path],
        review_manifest_paths=[],
        include_review_required=False,
    )
    write_assessment_json_manifests(
        assess_res,
        novelty_out=art / "novelty.json",
        feasibility_out=art / "feasibility.json",
        impact_out=art / "impact.json",
        eligible_out=art / "eligible.json",
        review_out=art / "assess_review.json",
        excluded_out=art / "excluded.json",
    )
    return {
        "repo": repo,
        "head": head,
        "art": art,
        "idx_path": idx_path,
        "snap_path": snap_path,
        "cand_path": cand_path,
        "eligible": art / "eligible.json",
        "novelty": art / "novelty.json",
        "feasibility": art / "feasibility.json",
        "impact": art / "impact.json",
    }


def _widget_draft_base() -> dict[str, Any]:
    return {
        "task_title": "Support WIDGET_TINT and NO_COLOR in emit_banner",
        "problem_statement": "Extend `emit_banner` to consult `WIDGET_TINT` and `NO_COLOR` when `tint=None`.",
        "functional_requirements": [
            {
                "req_id": "REQ-1",
                "title": "Respect WIDGET_TINT and NO_COLOR in emit_banner",
                "description": "Use `WIDGET_TINT` and `NO_COLOR` during calls to `emit_banner` when an explicit tint preference is not set.",
                "source_kind": "directly_stated",
                "source_issue_excerpt": "Add `WIDGET_TINT` and `NO_COLOR` support during calls to `emit_banner`",
                "source_evidence_ids": ["EV-1"],
                "is_blocking": False,
            }
        ],
        "acceptance_criteria": [
            {
                "ac_id": "AC-1",
                "requirement_ids": ["REQ-1"],
                "criterion": "WIDGET_TINT=1 enables tint when tint=None.",
                "verification_type": "unit_test",
                "observable_outcome": "emit_banner keeps tint active",
                "evidence_ids": ["EV-1"],
            }
        ],
        "implementation_constraints": ["Preserve out_stream write behavior."],
        "compatibility_requirements": ["Preserve RenderProfile.tint precedence."],
        "non_goals": ["Do not modify queue spooling."],
        "relevant_files_and_symbols": [
            {
                "file_path": "src/widgetpkg/emitter.py",
                "symbol_name": "emit_banner",
                "line_start": 13,
                "line_end": 20,
                "role": "Primary banner emitter.",
                "evidence_id": "EV-1",
            }
        ],
        "test_scenarios": [
            {
                "scenario_id": "TS-1",
                "title": "WIDGET_TINT and NO_COLOR",
                "requirement_ids": ["REQ-1"],
                "acceptance_criterion_ids": ["AC-1"],
                "scenario_kind": "feature",
                "setup_summary": "Invoke emit_banner with _DummyStream.",
                "expected_behavior": "Follows envvar rules.",
            }
        ],
        "evidence_ids_used": ["EV-1"],
        "explicit_assumptions": [],
        "proposed_design_decisions": [],
        "unresolved_questions": [],
    }


def test_generic_context_retrieval_receiver_callers_monkeypatch_and_test_ranking(tmp_path: Path) -> None:
    env = _build_generic_repo_fixture(tmp_path)

    _, _, _, ctx1 = prepare_generation_context(
        env["repo"],
        expected_head=env["head"],
        candidate_id="cand-acme-widgetpkg-7",
        repo_index_path=env["idx_path"],
        snapshot_paths=[env["snap_path"]],
        eligible_path=env["eligible"],
        novelty_path=env["novelty"],
        feasibility_path=env["feasibility"],
        impact_path=env["impact"],
        max_test_files=2,
    )
    _, _, _, ctx2 = prepare_generation_context(
        env["repo"],
        expected_head=env["head"],
        candidate_id="cand-acme-widgetpkg-7",
        repo_index_path=env["idx_path"],
        snapshot_paths=[env["snap_path"]],
        eligible_path=env["eligible"],
        novelty_path=env["novelty"],
        feasibility_path=env["feasibility"],
        impact_path=env["impact"],
        max_test_files=2,
    )

    # Deterministic context assembly
    assert ctx1.context_fingerprint == ctx2.context_fingerprint
    assert ctx1.total_context_chars <= ctx1.max_chars

    files_retrieved = [e.file_path for e in ctx1.evidence_items]
    ev_types = {e.evidence_type for e in ctx1.evidence_items}

    # 1. Local receiver calls (out_stream.write/flush) MUST NOT pull UnrelatedAuditSpooler
    assert "src/widgetpkg/unrelated_queue.py" not in files_retrieved
    assert any("out_stream.write" in uc for uc in ctx1.unresolved_calls)

    # 2. Incoming caller and monkeypatch site and attribute owner ARE discovered generically
    assert "src/widgetpkg/banner_wrapper.py" in files_retrieved
    assert "src/widgetpkg/harness.py" in files_retrieved
    assert "src/widgetpkg/state.py" in files_retrieved
    assert {"incoming_caller", "monkeypatch_reference", "attribute_owner_reference"} <= ev_types

    # 3. Stopwords ("and", "variables") and substrings ("comm[and]", "exp[and]") do not rank unrelated tests above test_emitter
    assert "tests/test_expand_args.py" not in files_retrieved
    assert "tests/test_command_runner.py" not in files_retrieved
    test_items = [e for e in ctx1.evidence_items if e.evidence_type == "test_assertion"]
    assert test_items and test_items[0].file_path == "tests/test_emitter.py"
    # 4. Function-level test selection picks test_emit_banner_tint_override instead of top-of-file _helper_noop_0..44
    assert any(e.symbol_name == "test_emit_banner_tint_override" for e in test_items)


def test_provenance_hardening_and_human_decision_scope_binding(tmp_path: Path) -> None:
    env = _build_generic_repo_fixture(tmp_path)

    def run_draft(payload: dict[str, Any], decisions_path: Path | None = None):
        return generate_task_specification(
            env["repo"],
            expected_head=env["head"],
            candidate_id="cand-acme-widgetpkg-7",
            provider=MockProvider(raw_response=json.dumps(payload)),
            repo_index_path=env["idx_path"],
            snapshot_paths=[env["snap_path"]],
            eligible_path=env["eligible"],
            novelty_path=env["novelty"],
            feasibility_path=env["feasibility"],
            impact_path=env["impact"],
            human_decisions_path=decisions_path,
        )

    # 1. Smuggling unmentioned repo class RenderProfile.tint inside directly_stated -> flagged & routed to review_required
    p_smuggle = _widget_draft_base()
    p_smuggle["functional_requirements"].append(
        {
            "req_id": "REQ-2",
            "title": "Preserve RenderProfile.tint precedence",
            "description": "Preserve explicit `RenderProfile.tint` override when set.",
            "source_kind": "directly_stated",
            "source_issue_excerpt": "when an explicit tint preference is not set",
            "source_evidence_ids": ["EV-1"],
            "is_blocking": False,
        }
    )
    p_smuggle["acceptance_criteria"][0]["requirement_ids"] = ["REQ-1", "REQ-2"]
    r_smuggle = run_draft(p_smuggle)
    assert r_smuggle.task_spec.generation_status == "review_required"
    assert any("RenderProfile.tint" in w for w in r_smuggle.validation_report.semantic_support_warnings)

    # 2. Properly labeling it repository_derived WITHOUT evidence IDs -> rejected
    p_no_ev = _widget_draft_base()
    p_no_ev["functional_requirements"].append(
        {
            "req_id": "REQ-2",
            "title": "Preserve RenderProfile.tint precedence",
            "description": "Preserve explicit `RenderProfile.tint` override via `resolve_tint`.",
            "source_kind": "repository_derived",
            "source_issue_excerpt": None,
            "source_evidence_ids": [],
            "is_blocking": False,
        }
    )
    p_no_ev["acceptance_criteria"][0]["requirement_ids"] = ["REQ-1", "REQ-2"]
    r_no_ev = run_draft(p_no_ev)
    assert r_no_ev.task_spec.generation_status == "rejected"

    # 3. Properly labeling repository_derived WITH verified EV-1 -> approved_for_test_generation
    p_repo_ok = _widget_draft_base()
    p_repo_ok["functional_requirements"].append(
        {
            "req_id": "REQ-2",
            "title": "Preserve RenderProfile.tint precedence",
            "description": "Preserve explicit `RenderProfile.tint` override via `resolve_tint`.",
            "source_kind": "repository_derived",
            "source_issue_excerpt": None,
            "source_evidence_ids": ["EV-1"],
            "is_blocking": False,
        }
    )
    p_repo_ok["acceptance_criteria"][0]["requirement_ids"] = ["REQ-1", "REQ-2"]
    r_repo_ok = run_draft(p_repo_ok)
    assert r_repo_ok.task_spec.generation_status == "approved_for_test_generation"

    # 4. Safe decision builder rejects invalid/empty bindings, builds canonical fingerprint when valid
    with pytest.raises(ValueError, match="applies_to_requirement_ids"):
        build_human_design_decisions_file(
            candidate_id="cand-acme-widgetpkg-7",
            baseline_head_sha=env["head"],
            decisions=[
                HumanDesignDecision(
                    decision_id="DEC-1",
                    statement="Resolve tint precedence.",
                    applies_to_requirement_ids=[],
                )
            ],
        )

    dec_file = build_human_design_decisions_file(
        candidate_id="cand-acme-widgetpkg-7",
        baseline_head_sha=env["head"],
        decisions=[
            HumanDesignDecision(
                decision_id="DEC-1",
                statement="NO_COLOR overrides WIDGET_TINT for REQ-1 only.",
                applies_to_requirement_ids=["REQ-1"],
            )
        ],
    )
    dec_path = env["art"] / "decisions.json"
    dec_path.write_text(dec_file.model_dump_json(indent=2), encoding="utf-8")

    # Wrong candidate ID rejected cleanly
    bad_cand_file = build_human_design_decisions_file(
        candidate_id="cand-other-repo-99",
        baseline_head_sha=env["head"],
        decisions=dec_file.decisions,
    )
    bad_cand_path = env["art"] / "bad_cand_dec.json"
    bad_cand_path.write_text(bad_cand_file.model_dump_json(indent=2), encoding="utf-8")
    with pytest.raises(GenerationProvenanceError, match="candidate_id"):
        run_draft(_widget_draft_base(), decisions_path=bad_cand_path)

    # 5. Unrelated DEC-1 (applies to REQ-1) cannot approve inferred REQ-2 or resolve unrelated Q-2
    p_wrong_scope = _widget_draft_base()
    p_wrong_scope["functional_requirements"].append(
        {
            "req_id": "REQ-2",
            "title": "Arbitrary extra choice",
            "description": "Use custom override flag.",
            "source_kind": "human_approved_decision",
            "source_issue_excerpt": None,
            "source_evidence_ids": ["EV-1"],
            "human_decision_id": "DEC-1",
            "is_blocking": False,
        }
    )
    p_wrong_scope["acceptance_criteria"][0]["requirement_ids"] = ["REQ-1", "REQ-2"]
    r_wrong_scope = run_draft(p_wrong_scope, decisions_path=dec_path)
    assert r_wrong_scope.task_spec.generation_status == "rejected"

    p_unrelated_q = _widget_draft_base()
    p_unrelated_q["proposed_design_decisions"] = [
        {
            "decision_id": "DEC-1",
            "statement": "NO_COLOR > WIDGET_TINT.",
            "source_kind": "human_approved_decision",
            "rationale": "Per DEC-1.",
            "affected_requirements": ["REQ-1"],
            "human_decision_id": "DEC-1",
            "approved_by_human": True,
        }
    ]
    p_unrelated_q["unresolved_questions"] = [
        {
            "question_id": "Q-2",
            "question": "Unrelated open harness question?",
            "why_it_matters": "Remains unresolved despite DEC-1.",
            "is_blocking": True,
            "related_requirement_ids": ["REQ-2"],
        }
    ]
    r_unrelated_q = run_draft(p_unrelated_q, decisions_path=dec_path)
    assert r_unrelated_q.task_spec.generation_status == "review_required"

    # AI cannot self-approve a design decision
    p_self_dd = _widget_draft_base()
    p_self_dd["proposed_design_decisions"] = [
        {
            "decision_id": "PDD-1",
            "statement": "AI claims approved.",
            "source_kind": "human_approved_decision",
            "rationale": "Self-approved.",
            "affected_requirements": ["REQ-1"],
            "human_decision_id": None,
            "approved_by_human": True,
        }
    ]
    r_self_dd = run_draft(p_self_dd)
    assert r_self_dd.task_spec.generation_status == "rejected"
