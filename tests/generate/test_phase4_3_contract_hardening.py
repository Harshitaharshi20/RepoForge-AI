"""Phase 4.3 generic regression tests for Stable Behavioral Contracts, Coverage, and Hardening."""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import subprocess
from typing import Any

from pydantic import ValidationError
import pytest

from repoforge.assess.engine import run_assessment
from repoforge.assess.reporter import write_assessment_json_manifests
from repoforge.demand.engine import discover_demand
from repoforge.demand.models import GitHubSnapshot
from repoforge.demand.models import RetrievalMetadata
from repoforge.demand.models import compute_snapshot_fingerprint
from repoforge.generate.coverage import evaluate_contract_coverage
from repoforge.generate.engine import generate_task_specification
from repoforge.generate.engine import prepare_generation_context
from repoforge.generate.errors import ContextBuildError
from repoforge.generate.errors import GenerationProvenanceError
from repoforge.generate.errors import ReplayMismatchError
from repoforge.generate.models import GeneratedTaskDraft
from repoforge.generate.models import HumanDesignDecision
from repoforge.generate.models import HumanDesignDecisionsFile
from repoforge.generate.models import SCHEMA_VERSION
from repoforge.generate.models import SPEC_REVISION
from repoforge.generate.models import StableContractClause
from repoforge.generate.models import build_human_design_decisions_file
from repoforge.generate.models import compute_clause_provenance_fingerprint
from repoforge.generate.models import compute_human_decision_fingerprint
from repoforge.generate.prompt_builder import build_generation_prompts
from repoforge.generate.providers import MockProvider
from repoforge.generate.providers import ReplayProvider
from repoforge.generate.providers import inspect_historical_package
from repoforge.generate.validator import validate_generated_draft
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


def _build_generic_pipeline(tmp_path: Path) -> dict[str, Any]:
    """Create a generic repository 'palettedsp' independent of any real-world target."""
    repo = tmp_path / "palettedsp"
    (repo / "src" / "palettedsp").mkdir(parents=True)
    (repo / "tests").mkdir(parents=True)
    (repo / "pyproject.toml").write_text(
        '[project]\nname = "palettedsp"\nversion = "0.2.0"\nrequires-python = ">=3.11"\n',
        encoding="utf-8",
    )
    (repo / "src" / "palettedsp" / "__init__.py").write_text(
        "from .render import render_banner\n",
        encoding="utf-8",
    )
    (repo / "src" / "palettedsp" / "render.py").write_text(
        '''def detect_device_mode() -> bool:
    return False


def render_banner(message: str, explicit_tone: bool | None = None) -> str:
    """Render banner respecting explicit tone or device auto-detection."""
    if explicit_tone is False:
        return message
    if isinstance(message, bytes):
        return message.decode("utf-8", errors="replace")
    return message
''',
        encoding="utf-8",
    )
    (repo / "tests" / "test_render.py").write_text(
        '''from palettedsp.render import render_banner


def test_render_banner_plain() -> None:
    assert render_banner("ok", explicit_tone=False) == "ok"
''',
        encoding="utf-8",
    )
    _git(repo, "init")
    _git(repo, "config", "user.name", "Palette Bot")
    _git(repo, "config", "user.email", "bot@palette.example")
    _git(repo, "remote", "add", "origin", "https://github.com/acme/palettedsp.git")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "initial palettedsp baseline")
    head = _git(repo, "rev-parse", "HEAD")

    art = tmp_path / "artifacts_palette"
    art.mkdir()
    idx = analyze_repository(repo, expected_head=head)
    idx_path = art / "repo_index.json"
    write_repo_index_json(idx, idx_path)

    raw_issues = [
        {
            "id": 9101,
            "number": 77,
            "html_url": "https://github.com/acme/palettedsp/issues/77",
            "title": "Support NO_COLOR and FORCE_COLOR in palettedsp.render.render_banner",
            "body": (
                "Please add `FORCE_COLOR` and `NO_COLOR` support to `palettedsp.render.render_banner` "
                "when `explicit_tone` is not provided."
            ),
            "state": "open",
            "labels": [{"name": "enhancement"}],
            "created_at": "2026-10-05T00:00:00Z",
            "updated_at": "2026-10-20T00:00:00Z",
            "comments": 1,
            "reactions": {"total_count": 3, "+1": 3},
        }
    ]
    fp = compute_snapshot_fingerprint("acme", "palettedsp", raw_issues)
    snap = GitHubSnapshot(
        owner="acme",
        repo="palettedsp",
        remote_url="https://github.com/acme/palettedsp.git",
        snapshot_fingerprint=fp,
        retrieval=RetrievalMetadata(
            retrieved_at="2026-11-02T00:00:00Z",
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
        "candidate_id": "cand-acme-palettedsp-77",
    }


def _v12_decisions(head: str) -> list[HumanDesignDecision]:
    return [
        HumanDesignDecision(
            decision_id="HD-001",
            clause_id="CL-HD-001",
            statement="Explicit tone argument overrides NO_COLOR and FORCE_COLOR.",
            decision_category="behavioral",
            authorized_scope=["Explicit tone argument has highest priority over NO_COLOR and FORCE_COLOR."],
            behavioral_dimensions=["explicit_argument", "precedence"],
            required_verification_method="unit_test",
            specification_revision=SPEC_REVISION,
            applies_to_assumption_topics=["precedence", "explicit"],
        ),
        HumanDesignDecision(
            decision_id="HD-002",
            clause_id="CL-HD-002",
            statement="NO_COLOR overrides FORCE_COLOR when both environment variables are non-empty.",
            decision_category="behavioral",
            authorized_scope=["When NO_COLOR and FORCE_COLOR are both non-empty, NO_COLOR disables styling."],
            behavioral_dimensions=["env_precedence", "no_color", "force_color"],
            required_verification_method="unit_test",
            specification_revision=SPEC_REVISION,
            applies_to_assumption_topics=["non-empty", "precedence"],
        ),
        HumanDesignDecision(
            decision_id="HD-003",
            clause_id="CL-HD-003",
            statement="Preserve existing binary byte handling unchanged.",
            decision_category="compatibility",
            authorized_scope=["Binary inputs keep baseline behavior untouched."],
            behavioral_dimensions=["binary_output"],
            required_verification_method="unit_test",
            specification_revision=SPEC_REVISION,
        ),
        HumanDesignDecision(
            decision_id="HD-004",
            clause_id="CL-HD-004",
            statement="Do not introduce new external third-party runtime dependencies or unrelated public API changes.",
            decision_category="implementation_constraint",
            authorized_scope=["Zero new external dependencies and no unrelated public API modifications."],
            behavioral_dimensions=["dependency_guard", "public_api_guard"],
            required_verification_method="static_check",
            specification_revision=SPEC_REVISION,
        ),
        HumanDesignDecision(
            decision_id="HD-005",
            clause_id="CL-HD-005",
            statement="Limit changes cleanly to render_banner preference resolution without unrelated module edits.",
            decision_category="scope_guard",
            authorized_scope=["Scope confined cleanly to render_banner preference resolution."],
            behavioral_dimensions=["diff_scope"],
            required_verification_method="diff_inspection",
            specification_revision=SPEC_REVISION,
        ),
    ]


def _base_v12_draft(render_ev_id: str) -> dict[str, Any]:
    return {
        "task_title": "Support NO_COLOR and FORCE_COLOR in palettedsp.render.render_banner",
        "problem_statement": "Add FORCE_COLOR and NO_COLOR handling inside render_banner while keeping explicit tone precedence.",
        "functional_requirements": [
            {
                "req_id": "REQ-1",
                "title": "Add FORCE_COLOR and NO_COLOR fallback",
                "description": "Support `FORCE_COLOR` and `NO_COLOR` in `palettedsp.render.render_banner` when `explicit_tone` is not provided.",
                "source_kind": "directly_stated",
                "source_issue_excerpt": "Please add `FORCE_COLOR` and `NO_COLOR` support to `palettedsp.render.render_banner` when `explicit_tone` is not provided.",
                "source_evidence_ids": [render_ev_id],
                "human_decision_ids": ["CL-HD-001", "CL-HD-002"],
                "is_blocking": False,
            },
            {
                "req_id": "REQ-2",
                "title": "Enforce explicit tone > NO_COLOR > FORCE_COLOR precedence",
                "description": "Explicit tone argument overrides NO_COLOR and FORCE_COLOR, and NO_COLOR overrides FORCE_COLOR when both are non-empty.",
                "source_kind": "human_approved_decision",
                "source_issue_excerpt": None,
                "source_evidence_ids": [render_ev_id],
                "human_decision_ids": ["CL-HD-001", "CL-HD-002"],
                "is_blocking": False,
            },
            {
                "req_id": "REQ-3",
                "title": "Preserve binary payload handling",
                "description": "Preserve baseline byte handling when render_banner receives binary input.",
                "source_kind": "human_approved_decision",
                "source_issue_excerpt": None,
                "source_evidence_ids": [render_ev_id],
                "human_decision_ids": ["CL-HD-003"],
                "is_blocking": False,
            },
        ],
        "acceptance_criteria": [
            {
                "ac_id": "AC-1",
                "requirement_ids": ["REQ-1", "REQ-2"],
                "criterion": "Explicit explicit_tone overrides NO_COLOR and FORCE_COLOR, and NO_COLOR overrides FORCE_COLOR when both are non-empty.",
                "verification_type": "unit_test",
                "observable_outcome": "Unit tests verify precedence order across combinations.",
                "evidence_ids": [render_ev_id],
            },
            {
                "ac_id": "AC-2",
                "requirement_ids": ["REQ-3"],
                "criterion": "Binary payload behavior remains identical to baseline.",
                "verification_type": "unit_test",
                "observable_outcome": "Unit test asserts baseline bytes return unchanged.",
                "evidence_ids": [render_ev_id],
            },
        ],
        "implementation_constraints": [
            "Zero new external dependencies and no unrelated public API modifications.",
        ],
        "compatibility_requirements": [
            "Preserve baseline byte handling in render_banner.",
        ],
        "non_goals": [
            "Do not edit unrelated modules outside render_banner preference resolution.",
        ],
        "approved_constraint_bindings": [
            {
                "constraint_id": "CB-1",
                "category": "implementation_constraint",
                "statement": "Do not introduce new external dependencies or unrelated public API changes.",
                "clause_ids": ["CL-HD-004"],
                "evidence_ids": [render_ev_id],
                "verification_method": "static_check",
            },
            {
                "constraint_id": "CB-2",
                "category": "scope_guard",
                "statement": "Confine changes cleanly to render_banner preference resolution.",
                "clause_ids": ["CL-HD-005"],
                "evidence_ids": [render_ev_id],
                "verification_method": "diff_inspection",
            },
        ],
        "constraint_verification_plans": [
            {
                "plan_id": "CVP-1",
                "constraint_ids": ["CB-1"],
                "clause_ids": ["CL-HD-004"],
                "verification_method": "static_check",
                "inspection_target": "pyproject.toml and palettedsp public __init__.py exports",
                "pass_condition": "No new external runtime dependency or unrelated public API symbol.",
            },
            {
                "plan_id": "CVP-2",
                "constraint_ids": ["CB-2"],
                "clause_ids": ["CL-HD-005"],
                "verification_method": "diff_inspection",
                "inspection_target": "git diff across src/palettedsp/",
                "pass_condition": "Only render_banner color preference handling is modified.",
            },
        ],
        "relevant_files_and_symbols": [
            {
                "file_path": "src/palettedsp/render.py",
                "symbol_name": "palettedsp.render.render_banner",
                "line_start": 5,
                "line_end": 11,
                "role": "Target function receiving color environment preference lookup",
                "evidence_id": render_ev_id,
            }
        ],
        "test_scenarios": [
            {
                "scenario_id": "TS-1",
                "title": "Precedence across explicit_tone, NO_COLOR, and FORCE_COLOR",
                "requirement_ids": ["REQ-1", "REQ-2"],
                "acceptance_criterion_ids": ["AC-1"],
                "scenario_kind": "feature",
                "verification_method": "unit_test",
                "setup_summary": "Invoke render_banner under explicit_tone, NO_COLOR, FORCE_COLOR combinations.",
                "expected_behavior": "Explicit tone wins over NO_COLOR, and NO_COLOR wins over FORCE_COLOR.",
            },
            {
                "scenario_id": "TS-2",
                "title": "Binary input baseline regression check",
                "requirement_ids": ["REQ-3"],
                "acceptance_criterion_ids": ["AC-2"],
                "scenario_kind": "regression",
                "verification_method": "unit_test",
                "setup_summary": "Pass bytes payload to render_banner.",
                "expected_behavior": "Output matches baseline behavior untouched.",
            },
        ],
        "evidence_ids_used": [render_ev_id],
        "explicit_assumptions": [],
        "proposed_design_decisions": [
            {
                "decision_id": "PDD-1",
                "statement": "Enforce explicit tone > NO_COLOR > FORCE_COLOR ordering cleanly.",
                "source_kind": "human_approved_decision",
                "rationale": "Combines explicit precedence and env conflict rules bound to stable clauses.",
                "affected_requirements": ["REQ-1", "REQ-2"],
                "human_decision_ids": ["CL-HD-001", "CL-HD-002"],
                "approved_by_human": True,
            }
        ],
        "unresolved_questions": [],
    }


def _find_render_ev(context: Any) -> str:
    for item in context.evidence_items:
        if "render.py" in item.file_path:
            return item.evidence_id
    raise AssertionError("render.py evidence not retrieved in context")


def test_01_stable_contract_clause_creation_and_immutability() -> None:
    fp = compute_clause_provenance_fingerprint(
        candidate_id="cand-acme-palettedsp-77",
        baseline_head_sha="a" * 40,
        clause_id="CL-HD-001",
        decision_id="HD-001",
        statement="Explicit tone wins.",
        decision_category="behavioral",
        authorized_scope=["Explicit tone overrides env vars."],
        behavioral_dimensions=["precedence"],
        required_verification_method="unit_test",
        specification_revision=SPEC_REVISION,
        decision_set_fingerprint="f" * 64,
    )
    clause = StableContractClause(
        clause_id="CL-HD-001",
        decision_id="HD-001",
        statement="Explicit tone wins.",
        decision_category="behavioral",
        authorized_scope=["Explicit tone overrides env vars."],
        behavioral_dimensions=["precedence"],
        required_verification_method="unit_test",
        specification_revision=SPEC_REVISION,
        provenance_fingerprint=fp,
    )
    with pytest.raises(ValidationError):
        clause.statement = "Tampered scope"  # type: ignore[misc]


def test_02_reject_tampered_contract_clause_and_mismatched_spec_revision(tmp_path: Path) -> None:
    fx = _build_generic_pipeline(tmp_path)
    hd_file = build_human_design_decisions_file(
        candidate_id=fx["candidate_id"],
        baseline_head_sha=fx["head"],
        decisions=_v12_decisions(fx["head"]),
        schema_version="1.2.0",
        specification_revision=SPEC_REVISION,
    )
    tampered_path = fx["art"] / "hd_tampered.json"
    raw = hd_file.model_dump(mode="json")
    raw["decisions"][0]["authorized_scope"] = ["Silently expanded unrelated scope!"]
    tampered_path.write_text(json.dumps(raw, indent=2), encoding="utf-8")

    with pytest.raises(GenerationProvenanceError, match="fingerprint mismatch"):
        prepare_generation_context(
            fx["repo"],
            expected_head=fx["head"],
            candidate_id=fx["candidate_id"],
            repo_index_path=fx["idx_path"],
            snapshot_paths=[fx["snap_path"]],
            eligible_path=fx["eligible"],
            novelty_path=fx["novelty"],
            feasibility_path=fx["feasibility"],
            impact_path=fx["impact"],
            demand_manifest_paths=[fx["cand_path"]],
            human_decisions_path=tampered_path,
        )

    wrong_rev_file = build_human_design_decisions_file(
        candidate_id=fx["candidate_id"],
        baseline_head_sha=fx["head"],
        decisions=_v12_decisions(fx["head"]),
        schema_version="1.2.0",
        specification_revision="rev-old-mismatch",
    )
    wrong_rev_path = fx["art"] / "hd_wrong_rev.json"
    wrong_rev_path.write_text(wrong_rev_file.model_dump_json(indent=2), encoding="utf-8")

    with pytest.raises(GenerationProvenanceError, match="specification_revision"):
        prepare_generation_context(
            fx["repo"],
            expected_head=fx["head"],
            candidate_id=fx["candidate_id"],
            repo_index_path=fx["idx_path"],
            snapshot_paths=[fx["snap_path"]],
            eligible_path=fx["eligible"],
            novelty_path=fx["novelty"],
            feasibility_path=fx["feasibility"],
            impact_path=fx["impact"],
            demand_manifest_paths=[fx["cand_path"]],
            human_decisions_path=wrong_rev_path,
        )


def test_03_and_20_multi_decision_references_and_end_to_end_complete_coverage(tmp_path: Path) -> None:
    fx = _build_generic_pipeline(tmp_path)
    hd_file = build_human_design_decisions_file(
        candidate_id=fx["candidate_id"],
        baseline_head_sha=fx["head"],
        decisions=_v12_decisions(fx["head"]),
        schema_version="1.2.0",
        specification_revision=SPEC_REVISION,
    )
    hd_path = fx["art"] / "hd_v12.json"
    hd_path.write_text(hd_file.model_dump_json(indent=2), encoding="utf-8")

    _, _, verified, context = prepare_generation_context(
        fx["repo"],
        expected_head=fx["head"],
        candidate_id=fx["candidate_id"],
        repo_index_path=fx["idx_path"],
        snapshot_paths=[fx["snap_path"]],
        eligible_path=fx["eligible"],
        novelty_path=fx["novelty"],
        feasibility_path=fx["feasibility"],
        impact_path=fx["impact"],
        demand_manifest_paths=[fx["cand_path"]],
        human_decisions_path=hd_path,
    )
    ev_id = _find_render_ev(context)
    draft_dict = _base_v12_draft(ev_id)

    result = generate_task_specification(
        fx["repo"],
        expected_head=fx["head"],
        candidate_id=fx["candidate_id"],
        provider=MockProvider(raw_response=json.dumps(draft_dict), model_id="mock-v12"),
        repo_index_path=fx["idx_path"],
        snapshot_paths=[fx["snap_path"]],
        eligible_path=fx["eligible"],
        novelty_path=fx["novelty"],
        feasibility_path=fx["feasibility"],
        impact_path=fx["impact"],
        demand_manifest_paths=[fx["cand_path"]],
        human_decisions_path=hd_path,
    )
    assert result.task_spec.schema_version == "1.2.0"
    assert result.task_spec.generation_status == "approved_for_test_generation"
    assert result.validation_report.human_authorization_valid is True
    assert result.validation_report.structural_traceability_valid is True
    assert result.validation_report.planned_verification_valid is True
    assert len(result.task_spec.contract_coverage_matrix) == 5
    assert all(c.coverage_status == "covered" for c in result.task_spec.contract_coverage_matrix)


def test_04_reject_missing_or_unauthorized_referenced_decision(tmp_path: Path) -> None:
    fx = _build_generic_pipeline(tmp_path)
    hd_file = build_human_design_decisions_file(
        candidate_id=fx["candidate_id"],
        baseline_head_sha=fx["head"],
        decisions=_v12_decisions(fx["head"]),
        schema_version="1.2.0",
        specification_revision=SPEC_REVISION,
    )
    hd_path = fx["art"] / "hd_v12.json"
    hd_path.write_text(hd_file.model_dump_json(indent=2), encoding="utf-8")
    _, _, verified, context = prepare_generation_context(
        fx["repo"],
        expected_head=fx["head"],
        candidate_id=fx["candidate_id"],
        repo_index_path=fx["idx_path"],
        snapshot_paths=[fx["snap_path"]],
        eligible_path=fx["eligible"],
        novelty_path=fx["novelty"],
        feasibility_path=fx["feasibility"],
        impact_path=fx["impact"],
        demand_manifest_paths=[fx["cand_path"]],
        human_decisions_path=hd_path,
    )
    ev_id = _find_render_ev(context)
    draft_dict = _base_v12_draft(ev_id)
    draft_dict["proposed_design_decisions"][0]["human_decision_ids"] = ["CL-HD-001", "CL-HD-999"]
    draft = GeneratedTaskDraft.model_validate_json(json.dumps(draft_dict))
    _, report = validate_generated_draft(
        draft,
        task_id=context.task_id,
        generation_id="gen-test-04",
        verified=verified,
        context=context,
    )
    assert report.human_authorization_valid is False
    assert any("CL-HD-999" in msg for msg in report.errors)


def test_05_legacy_positional_binding_preserved_strictly_under_v11(tmp_path: Path) -> None:
    fx = _build_generic_pipeline(tmp_path)
    legacy_hd = build_human_design_decisions_file(
        candidate_id=fx["candidate_id"],
        baseline_head_sha=fx["head"],
        schema_version="1.1.0",
        decisions=[
            HumanDesignDecision(
                decision_id="HD-LEGACY-1",
                statement="NO_COLOR overrides FORCE_COLOR when both are non-empty.",
                applies_to_requirement_ids=["REQ-2"],
                applies_to_question_ids=[],
                rationale="Legacy positional approval only for REQ-2.",
            )
        ],
    )
    hd_path = fx["art"] / "hd_v11.json"
    hd_path.write_text(legacy_hd.model_dump_json(indent=2), encoding="utf-8")

    _, _, verified, context = prepare_generation_context(
        fx["repo"],
        expected_head=fx["head"],
        candidate_id=fx["candidate_id"],
        repo_index_path=fx["idx_path"],
        snapshot_paths=[fx["snap_path"]],
        eligible_path=fx["eligible"],
        novelty_path=fx["novelty"],
        feasibility_path=fx["feasibility"],
        impact_path=fx["impact"],
        demand_manifest_paths=[fx["cand_path"]],
        human_decisions_path=hd_path,
    )
    assert all(c.is_legacy_positional for c in context.stable_contract_clauses)

    ev_id = _find_render_ev(context)
    draft_dict = {
        "task_title": "Legacy narrow positional rejection check",
        "problem_statement": "Legacy positional check.",
        "functional_requirements": [
            {
                "req_id": "REQ-1",
                "title": "Base",
                "description": "Support `FORCE_COLOR` and `NO_COLOR` in `palettedsp.render.render_banner` when `explicit_tone` is not provided.",
                "source_kind": "directly_stated",
                "source_issue_excerpt": "Please add `FORCE_COLOR` and `NO_COLOR` support to `palettedsp.render.render_banner` when `explicit_tone` is not provided.",
                "source_evidence_ids": [ev_id],
            },
            {
                "req_id": "REQ-2",
                "title": "Env precedence",
                "description": "NO_COLOR overrides FORCE_COLOR when both are set.",
                "source_kind": "human_approved_decision",
                "source_issue_excerpt": None,
                "source_evidence_ids": [ev_id],
                "human_decision_id": "HD-LEGACY-1",
            },
        ],
        "acceptance_criteria": [
            {
                "ac_id": "AC-1",
                "requirement_ids": ["REQ-1", "REQ-2"],
                "criterion": "Precedence check.",
                "verification_type": "unit_test",
                "observable_outcome": "Unit test passes.",
                "evidence_ids": [ev_id],
            }
        ],
        "implementation_constraints": [],
        "compatibility_requirements": [],
        "non_goals": ["No unrelated API changes."],
        "approved_constraint_bindings": [],
        "constraint_verification_plans": [],
        "relevant_files_and_symbols": [
            {
                "file_path": "src/palettedsp/render.py",
                "symbol_name": "palettedsp.render.render_banner",
                "line_start": 5,
                "line_end": 11,
                "role": "Target function",
                "evidence_id": ev_id,
            }
        ],
        "test_scenarios": [
            {
                "scenario_id": "TS-1",
                "title": "Verify env order",
                "requirement_ids": ["REQ-1", "REQ-2"],
                "acceptance_criterion_ids": ["AC-1"],
                "scenario_kind": "feature",
                "setup_summary": "Set env vars.",
                "expected_behavior": "NO_COLOR wins.",
            }
        ],
        "evidence_ids_used": [ev_id],
        "explicit_assumptions": [],
        "proposed_design_decisions": [
            {
                "decision_id": "PDD-1",
                "statement": "Claim HD-LEGACY-1 on REQ-1 outside applies_to_requirement_ids.",
                "source_kind": "human_approved_decision",
                "rationale": "Should be rejected.",
                "affected_requirements": ["REQ-1", "REQ-2"],
                "human_decision_id": "HD-LEGACY-1",
                "approved_by_human": True,
            }
        ],
        "unresolved_questions": [],
    }
    draft = GeneratedTaskDraft.model_validate_json(json.dumps(draft_dict))
    _, report = validate_generated_draft(
        draft,
        task_id=context.task_id,
        generation_id="gen-test-05",
        verified=verified,
        context=context,
    )
    assert report.human_authorization_valid is False
    assert any("outside applies_to_requirement_ids" in m for m in report.errors)


def test_06_reject_positional_only_binding_under_v12(tmp_path: Path) -> None:
    fx = _build_generic_pipeline(tmp_path)
    with pytest.raises(ValueError, match="authorized_scope"):
        build_human_design_decisions_file(
            candidate_id=fx["candidate_id"],
            baseline_head_sha=fx["head"],
            schema_version="1.2.0",
            specification_revision=SPEC_REVISION,
            decisions=[
                HumanDesignDecision(
                    decision_id="HD-POS-ONLY",
                    clause_id="CL-HD-POS-ONLY",
                    statement="Explicit tone wins.",
                    decision_category="behavioral",
                    authorized_scope=[],
                    applies_to_requirement_ids=["REQ-1"],
                )
            ],
        )

    raw_dec = [
        HumanDesignDecision(
            decision_id="HD-POS-ONLY",
            clause_id="CL-HD-POS-ONLY",
            statement="Explicit tone wins.",
            decision_category="behavioral",
            authorized_scope=[],
            specification_revision=SPEC_REVISION,
            applies_to_requirement_ids=["REQ-1"],
        ).model_dump(mode="json")
    ]
    fp = compute_human_decision_fingerprint(
        fx["candidate_id"],
        fx["head"],
        raw_dec,
        schema_version="1.2.0",
        specification_revision=SPEC_REVISION,
    )
    hd_path = fx["art"] / "hd_v12_pos_only.json"
    hd_path.write_text(
        json.dumps(
            {
                "schema_version": "1.2.0",
                "candidate_id": fx["candidate_id"],
                "baseline_head_sha": fx["head"],
                "specification_revision": SPEC_REVISION,
                "decisions": raw_dec,
                "decision_set_fingerprint": fp,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    with pytest.raises(GenerationProvenanceError, match="authorized_scope"):
        prepare_generation_context(
            fx["repo"],
            expected_head=fx["head"],
            candidate_id=fx["candidate_id"],
            repo_index_path=fx["idx_path"],
            snapshot_paths=[fx["snap_path"]],
            eligible_path=fx["eligible"],
            novelty_path=fx["novelty"],
            feasibility_path=fx["feasibility"],
            impact_path=fx["impact"],
            demand_manifest_paths=[fx["cand_path"]],
            human_decisions_path=hd_path,
        )


def test_07_08_09_coverage_matrix_missing_partial_and_conflicting(tmp_path: Path) -> None:
    fx = _build_generic_pipeline(tmp_path)
    hd_file = build_human_design_decisions_file(
        candidate_id=fx["candidate_id"],
        baseline_head_sha=fx["head"],
        decisions=_v12_decisions(fx["head"]),
        schema_version="1.2.0",
        specification_revision=SPEC_REVISION,
    )
    hd_path = fx["art"] / "hd_v12.json"
    hd_path.write_text(hd_file.model_dump_json(indent=2), encoding="utf-8")
    _, _, verified, context = prepare_generation_context(
        fx["repo"],
        expected_head=fx["head"],
        candidate_id=fx["candidate_id"],
        repo_index_path=fx["idx_path"],
        snapshot_paths=[fx["snap_path"]],
        eligible_path=fx["eligible"],
        novelty_path=fx["novelty"],
        feasibility_path=fx["feasibility"],
        impact_path=fx["impact"],
        demand_manifest_paths=[fx["cand_path"]],
        human_decisions_path=hd_path,
    )
    ev_id = _find_render_ev(context)

    # Test 07: Missing coverage for CL-HD-003 (remove REQ-3 and AC-2/TS-2 references)
    missing_dict = _base_v12_draft(ev_id)
    missing_dict["functional_requirements"] = [r for r in missing_dict["functional_requirements"] if r["req_id"] != "REQ-3"]
    missing_dict["acceptance_criteria"] = [ac for ac in missing_dict["acceptance_criteria"] if ac["ac_id"] != "AC-2"]
    missing_dict["test_scenarios"] = [ts for ts in missing_dict["test_scenarios"] if ts["scenario_id"] != "TS-2"]
    _, rep_missing = validate_generated_draft(
        GeneratedTaskDraft.model_validate_json(json.dumps(missing_dict)),
        task_id=context.task_id,
        generation_id="gen-test-missing",
        verified=verified,
        context=context,
    )
    by_clause_missing = {c.clause_id: c for c in rep_missing.contract_coverage_matrix}
    assert by_clause_missing["CL-HD-003"].coverage_status == "missing"

    # Test 08: Partial coverage for CL-HD-003 (REQ-3 + AC-2 exist, but drop TS-2 scenario)
    partial_dict = _base_v12_draft(ev_id)
    partial_dict["test_scenarios"] = [ts for ts in partial_dict["test_scenarios"] if ts["scenario_id"] != "TS-2"]
    _, rep_partial = validate_generated_draft(
        GeneratedTaskDraft.model_validate_json(json.dumps(partial_dict)),
        task_id=context.task_id,
        generation_id="gen-test-partial",
        verified=verified,
        context=context,
    )
    by_clause_partial = {c.clause_id: c for c in rep_partial.contract_coverage_matrix}
    assert by_clause_partial["CL-HD-003"].coverage_status == "partial"

    # Test 09: Conflicting coverage when requirement inverts NO_COLOR > FORCE_COLOR
    conflict_dict = _base_v12_draft(ev_id)
    conflict_dict["functional_requirements"][1]["description"] = "FORCE_COLOR overrides NO_COLOR when both env vars are non-empty."
    conflict_dict["proposed_design_decisions"][0]["statement"] = "FORCE_COLOR overrides NO_COLOR when both are set."
    _, rep_conflict = validate_generated_draft(
        GeneratedTaskDraft.model_validate_json(json.dumps(conflict_dict)),
        task_id=context.task_id,
        generation_id="gen-test-conflict",
        verified=verified,
        context=context,
    )
    by_clause_conflict = {c.clause_id: c for c in rep_conflict.contract_coverage_matrix}
    assert by_clause_conflict["CL-HD-002"].coverage_status == "conflicting"


def test_10_ac_and_test_scenario_consistency_checks(tmp_path: Path) -> None:
    fx = _build_generic_pipeline(tmp_path)
    hd_file = build_human_design_decisions_file(
        candidate_id=fx["candidate_id"],
        baseline_head_sha=fx["head"],
        decisions=_v12_decisions(fx["head"]),
        schema_version="1.2.0",
        specification_revision=SPEC_REVISION,
    )
    hd_path = fx["art"] / "hd_v12.json"
    hd_path.write_text(hd_file.model_dump_json(indent=2), encoding="utf-8")
    _, _, verified, context = prepare_generation_context(
        fx["repo"],
        expected_head=fx["head"],
        candidate_id=fx["candidate_id"],
        repo_index_path=fx["idx_path"],
        snapshot_paths=[fx["snap_path"]],
        eligible_path=fx["eligible"],
        novelty_path=fx["novelty"],
        feasibility_path=fx["feasibility"],
        impact_path=fx["impact"],
        demand_manifest_paths=[fx["cand_path"]],
        human_decisions_path=hd_path,
    )
    ev_id = _find_render_ev(context)
    bad_ts = _base_v12_draft(ev_id)
    # TS-2 links to AC-2 (which requires REQ-3), but claims REQ-1 instead
    bad_ts["test_scenarios"][1]["requirement_ids"] = ["REQ-1"]
    _, report = validate_generated_draft(
        GeneratedTaskDraft.model_validate_json(json.dumps(bad_ts)),
        task_id=context.task_id,
        generation_id="gen-test-ts",
        verified=verified,
        context=context,
    )
    assert report.structural_traceability_valid is False
    assert any("are inconsistent with linked" in err for err in report.errors)


def test_11_non_test_verification_plans_without_fake_unit_tests(tmp_path: Path) -> None:
    fx = _build_generic_pipeline(tmp_path)
    hd_file = build_human_design_decisions_file(
        candidate_id=fx["candidate_id"],
        baseline_head_sha=fx["head"],
        decisions=_v12_decisions(fx["head"]),
        schema_version="1.2.0",
        specification_revision=SPEC_REVISION,
    )
    hd_path = fx["art"] / "hd_v12.json"
    hd_path.write_text(hd_file.model_dump_json(indent=2), encoding="utf-8")
    _, _, verified, context = prepare_generation_context(
        fx["repo"],
        expected_head=fx["head"],
        candidate_id=fx["candidate_id"],
        repo_index_path=fx["idx_path"],
        snapshot_paths=[fx["snap_path"]],
        eligible_path=fx["eligible"],
        novelty_path=fx["novelty"],
        feasibility_path=fx["feasibility"],
        impact_path=fx["impact"],
        demand_manifest_paths=[fx["cand_path"]],
        human_decisions_path=hd_path,
    )
    ev_id = _find_render_ev(context)
    bad_plan = _base_v12_draft(ev_id)
    # Drop CVP-1 static_check plan for implementation_constraint CL-HD-004
    bad_plan["constraint_verification_plans"] = [bad_plan["constraint_verification_plans"][1]]
    _, report = validate_generated_draft(
        GeneratedTaskDraft.model_validate_json(json.dumps(bad_plan)),
        task_id=context.task_id,
        generation_id="gen-test-plan",
        verified=verified,
        context=context,
    )
    assert report.planned_verification_valid is False
    by_clause = {c.clause_id: c for c in report.contract_coverage_matrix}
    assert by_clause["CL-HD-004"].coverage_status == "partial"


def test_12_assumption_and_blocking_question_contradiction_or_overlap_rejected(tmp_path: Path) -> None:
    fx = _build_generic_pipeline(tmp_path)
    hd_file = build_human_design_decisions_file(
        candidate_id=fx["candidate_id"],
        baseline_head_sha=fx["head"],
        decisions=_v12_decisions(fx["head"]),
        schema_version="1.2.0",
        specification_revision=SPEC_REVISION,
    )
    hd_path = fx["art"] / "hd_v12.json"
    hd_path.write_text(hd_file.model_dump_json(indent=2), encoding="utf-8")
    _, _, verified, context = prepare_generation_context(
        fx["repo"],
        expected_head=fx["head"],
        candidate_id=fx["candidate_id"],
        repo_index_path=fx["idx_path"],
        snapshot_paths=[fx["snap_path"]],
        eligible_path=fx["eligible"],
        novelty_path=fx["novelty"],
        feasibility_path=fx["feasibility"],
        impact_path=fx["impact"],
        demand_manifest_paths=[fx["cand_path"]],
        human_decisions_path=hd_path,
    )
    ev_id = _find_render_ev(context)
    redundant = _base_v12_draft(ev_id)
    redundant["explicit_assumptions"] = [
        {
            "assumption_id": "ASM-1",
            "statement": "Need confirmation whether NO_COLOR overrides FORCE_COLOR when both non-empty.",
            "impact_if_wrong": "Reverses precedence.",
            "requires_human_confirmation": True,
        }
    ]
    _, report = validate_generated_draft(
        GeneratedTaskDraft.model_validate_json(json.dumps(redundant)),
        task_id=context.task_id,
        generation_id="gen-test-asm",
        verified=verified,
        context=context,
    )
    assert any("ASM-1" in w and "CL-HD-002" in w for w in report.semantic_support_warnings)
    by_clause = {c.clause_id: c for c in report.contract_coverage_matrix}
    assert by_clause["CL-HD-002"].coverage_status in {"review_required", "conflicting"}
    res_redundant = generate_task_specification(
        fx["repo"],
        expected_head=fx["head"],
        candidate_id=fx["candidate_id"],
        provider=MockProvider(raw_response=json.dumps(redundant), model_id="mock-v12"),
        repo_index_path=fx["idx_path"],
        snapshot_paths=[fx["snap_path"]],
        eligible_path=fx["eligible"],
        novelty_path=fx["novelty"],
        feasibility_path=fx["feasibility"],
        impact_path=fx["impact"],
        demand_manifest_paths=[fx["cand_path"]],
        human_decisions_path=hd_path,
    )
    assert res_redundant.task_spec.generation_status != "approved_for_test_generation"


def test_13_unconnected_evidence_ids_used_detected(tmp_path: Path) -> None:
    fx = _build_generic_pipeline(tmp_path)
    hd_file = build_human_design_decisions_file(
        candidate_id=fx["candidate_id"],
        baseline_head_sha=fx["head"],
        decisions=_v12_decisions(fx["head"]),
        schema_version="1.2.0",
        specification_revision=SPEC_REVISION,
    )
    hd_path = fx["art"] / "hd_v12.json"
    hd_path.write_text(hd_file.model_dump_json(indent=2), encoding="utf-8")
    _, _, verified, context = prepare_generation_context(
        fx["repo"],
        expected_head=fx["head"],
        candidate_id=fx["candidate_id"],
        repo_index_path=fx["idx_path"],
        snapshot_paths=[fx["snap_path"]],
        eligible_path=fx["eligible"],
        novelty_path=fx["novelty"],
        feasibility_path=fx["feasibility"],
        impact_path=fx["impact"],
        demand_manifest_paths=[fx["cand_path"]],
        human_decisions_path=hd_path,
    )
    ev_ids = [item.evidence_id for item in context.evidence_items]
    assert len(ev_ids) >= 2
    render_ev = _find_render_ev(context)
    extra_ev = next(eid for eid in ev_ids if eid != render_ev)

    draft_dict = _base_v12_draft(render_ev)
    draft_dict["evidence_ids_used"] = [render_ev, extra_ev]
    _, report = validate_generated_draft(
        GeneratedTaskDraft.model_validate_json(json.dumps(draft_dict)),
        task_id=context.task_id,
        generation_id="gen-test-ev",
        verified=verified,
        context=context,
    )
    assert extra_ev in report.unconnected_evidence_ids
    assert any("unconnected declarations" in w for w in report.semantic_support_warnings)


def test_14_and_15_excerpt_fingerprint_omitted_and_compact_prompt_budget_enforced(tmp_path: Path) -> None:
    fx = _build_generic_pipeline(tmp_path)
    _, _, _, context = prepare_generation_context(
        fx["repo"],
        expected_head=fx["head"],
        candidate_id=fx["candidate_id"],
        repo_index_path=fx["idx_path"],
        snapshot_paths=[fx["snap_path"]],
        eligible_path=fx["eligible"],
        novelty_path=fx["novelty"],
        feasibility_path=fx["feasibility"],
        impact_path=fx["impact"],
        demand_manifest_paths=[fx["cand_path"]],
    )
    sys_p, usr_p = build_generation_prompts(context)
    assert "excerpt_fingerprint" not in usr_p
    assert len(context.evidence_items) >= 1 and context.evidence_items[0].excerpt_fingerprint

    # Exceed max_prompt_chars safely fails with ContextBuildError without mutating clauses
    with pytest.raises(ContextBuildError, match="max_prompt_chars"):
        prepare_generation_context(
            fx["repo"],
            expected_head=fx["head"],
            candidate_id=fx["candidate_id"],
            repo_index_path=fx["idx_path"],
            snapshot_paths=[fx["snap_path"]],
            eligible_path=fx["eligible"],
            novelty_path=fx["novelty"],
            feasibility_path=fx["feasibility"],
            impact_path=fx["impact"],
            demand_manifest_paths=[fx["cand_path"]],
            max_prompt_chars=500,
        )

    with pytest.raises(ContextBuildError, match="max_request_bytes"):
        prepare_generation_context(
            fx["repo"],
            expected_head=fx["head"],
            candidate_id=fx["candidate_id"],
            repo_index_path=fx["idx_path"],
            snapshot_paths=[fx["snap_path"]],
            eligible_path=fx["eligible"],
            novelty_path=fx["novelty"],
            feasibility_path=fx["feasibility"],
            impact_path=fx["impact"],
            demand_manifest_paths=[fx["cand_path"]],
            max_request_bytes=1000,
        )
    assert sys_p


def test_16_assessment_constraints_forwarded_when_present(tmp_path: Path) -> None:
    fx = _build_generic_pipeline(tmp_path)
    _, _, _, context = prepare_generation_context(
        fx["repo"],
        expected_head=fx["head"],
        candidate_id=fx["candidate_id"],
        repo_index_path=fx["idx_path"],
        snapshot_paths=[fx["snap_path"]],
        eligible_path=fx["eligible"],
        novelty_path=fx["novelty"],
        feasibility_path=fx["feasibility"],
        impact_path=fx["impact"],
        demand_manifest_paths=[fx["cand_path"]],
    )
    assert len(context.assessment_constraints) > 0
    _, usr_p = build_generation_prompts(context)
    assert "assessment_constraints" in usr_p


def test_17_deterministic_coverage_matrix_generation(tmp_path: Path) -> None:
    fx = _build_generic_pipeline(tmp_path)
    hd_file = build_human_design_decisions_file(
        candidate_id=fx["candidate_id"],
        baseline_head_sha=fx["head"],
        decisions=_v12_decisions(fx["head"]),
        schema_version="1.2.0",
        specification_revision=SPEC_REVISION,
    )
    hd_path = fx["art"] / "hd_v12.json"
    hd_path.write_text(hd_file.model_dump_json(indent=2), encoding="utf-8")
    _, _, verified, context = prepare_generation_context(
        fx["repo"],
        expected_head=fx["head"],
        candidate_id=fx["candidate_id"],
        repo_index_path=fx["idx_path"],
        snapshot_paths=[fx["snap_path"]],
        eligible_path=fx["eligible"],
        novelty_path=fx["novelty"],
        feasibility_path=fx["feasibility"],
        impact_path=fx["impact"],
        demand_manifest_paths=[fx["cand_path"]],
        human_decisions_path=hd_path,
    )
    ev_id = _find_render_ev(context)
    draft = GeneratedTaskDraft.model_validate_json(json.dumps(_base_v12_draft(ev_id)))
    m1, _, _ = evaluate_contract_coverage(draft, clauses=context.stable_contract_clauses)
    m2, _, _ = evaluate_contract_coverage(draft, clauses=list(reversed(context.stable_contract_clauses)))
    assert [e.model_dump() for e in m1] == [e.model_dump() for e in m2]
    assert [e.clause_id for e in m1] == sorted(e.clause_id for e in m1)


def test_18_and_19_cross_version_replay_fails_safely_and_82aa1a63f95d_preserved_rejected() -> None:
    pkg_dir = Path("artifacts/tasks_live/task-pallets-click-3022/82aa1a63f95d")
    meta_path = pkg_dir / "generation_metadata.json"
    val_path = pkg_dir / "validation.json"
    spec_path = pkg_dir / "task_spec.json"
    if not meta_path.is_file():
        pytest.skip("Recorded Click 82aa1a63f95d fixture not present")

    # 19: Recorded 82aa1a63f95d stays rejected under original 1.1.0 contract & inspect_historical_package works
    hist = inspect_historical_package(pkg_dir)
    assert hist["schema_version"] == "1.1.0"
    assert hist["final_disposition"] == "rejected"
    assert hist["requires_historical_checkout_for_replay"] is True
    val_data = json.loads(val_path.read_text(encoding="utf-8"))
    assert val_data["final_disposition"] == "rejected"
    assert val_data["reference_valid"] is False
    assert any("HD-003" in v and "outside applies_to_requirement_ids" in v for v in val_data["errors"])

    # Verify original v1.1.0 recorded draft re-evaluated strictly under Click 1.1.0 context still rejects HD-003
    click_repo = Path("target/click")
    if click_repo.is_dir():
        spec_data = json.loads(spec_path.read_text(encoding="utf-8"))
        draft_payload = {
            "task_title": spec_data["task_title"],
            "problem_statement": spec_data["problem_statement"],
            "functional_requirements": spec_data["functional_requirements"],
            "acceptance_criteria": spec_data["acceptance_criteria"],
            "implementation_constraints": spec_data["implementation_constraints"],
            "compatibility_requirements": spec_data["compatibility_requirements"],
            "non_goals": spec_data["non_goals"],
            "approved_constraint_bindings": [],
            "constraint_verification_plans": [],
            "relevant_files_and_symbols": spec_data["relevant_files_and_symbols"],
            "test_scenarios": spec_data["test_scenarios"],
            "evidence_ids_used": sorted({eid for r in spec_data["relevant_files_and_symbols"] for eid in [r["evidence_id"]]}),
            "explicit_assumptions": spec_data["explicit_assumptions"],
            "proposed_design_decisions": spec_data["proposed_design_decisions"],
            "unresolved_questions": spec_data["unresolved_questions"],
        }
        _, _, verified, context = prepare_generation_context(
            click_repo,
            expected_head="cf19179e8e2fd54c601378cec9e0d21bb12b6fb1",
            candidate_id="cand-pallets-click-3022",
            repo_index_path=Path("artifacts/repo_index.json"),
            snapshot_paths=[
                Path("artifacts/demand/github_snapshot.json"),
                Path("artifacts/demand_search_open/github_snapshot.json"),
            ],
            eligible_path=Path("artifacts/assessment_v1_1/eligible_candidates.json"),
            novelty_path=Path("artifacts/assessment_v1_1/novelty_assessments.json"),
            feasibility_path=Path("artifacts/assessment_v1_1/feasibility_assessments.json"),
            impact_path=Path("artifacts/assessment_v1_1/impact_analysis.json"),
            demand_manifest_paths=[
                Path("artifacts/demand_v2_1/candidates.json"),
                Path("artifacts/demand_search_open/candidates.json"),
            ],
            human_decisions_path=Path("artifacts/design_decisions/click_3022_v1.json"),
        )
        parsed = GeneratedTaskDraft.model_validate_json(json.dumps(draft_payload))
        _, rep = validate_generated_draft(
            parsed,
            task_id=context.task_id,
            generation_id="gen-check-82aa1a",
            verified=verified,
            context=context,
        )
        assert rep.human_authorization_valid is False
        assert any("outside applies_to_requirement_ids" in m for m in rep.errors)

        # 18: Cross-version ReplayProvider attempting to replay 1.1.0 against 1.2.0 must fail cleanly
        replay = ReplayProvider(meta_path)
        with pytest.raises(ReplayMismatchError, match="Cross-version replay rejected"):
            generate_task_specification(
                click_repo,
                expected_head="cf19179e8e2fd54c601378cec9e0d21bb12b6fb1",
                candidate_id="cand-pallets-click-3022",
                provider=replay,
                repo_index_path=Path("artifacts/repo_index.json"),
                snapshot_paths=[
                    Path("artifacts/demand/github_snapshot.json"),
                    Path("artifacts/demand_search_open/github_snapshot.json"),
                ],
                eligible_path=Path("artifacts/assessment_v1_1/eligible_candidates.json"),
                novelty_path=Path("artifacts/assessment_v1_1/novelty_assessments.json"),
                feasibility_path=Path("artifacts/assessment_v1_1/feasibility_assessments.json"),
                impact_path=Path("artifacts/assessment_v1_1/impact_analysis.json"),
                demand_manifest_paths=[
                    Path("artifacts/demand_v2_1/candidates.json"),
                    Path("artifacts/demand_search_open/candidates.json"),
                ],
                human_decisions_path=Path("artifacts/design_decisions/click_3022_v1.json"),
            )
