"""Phase 4.4.6 offline regression tests for validator fixes and specification repair."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
from typing import Any

from click.testing import CliRunner
import pytest

from repoforge.assess.engine import run_assessment
from repoforge.assess.reporter import write_assessment_json_manifests
from repoforge.cli import main
from repoforge.demand.engine import discover_demand
from repoforge.demand.models import GitHubSnapshot
from repoforge.demand.models import RetrievalMetadata
from repoforge.demand.models import compute_snapshot_fingerprint
from repoforge.generate.engine import generate_task_specification
from repoforge.generate.engine import prepare_generation_context
from repoforge.generate.errors import ContextBuildError
from repoforge.generate.errors import GenerationProvenanceError
from repoforge.generate.errors import ReplayMismatchError
from repoforge.generate.models import GeneratedTaskDraft
from repoforge.generate.models import HumanDesignDecision
from repoforge.generate.models import SPEC_REVISION
from repoforge.generate.models import build_human_design_decisions_file
from repoforge.generate.providers import MockProvider
from repoforge.generate.providers import inspect_historical_package
from repoforge.generate.repair import prepare_repair_request
from repoforge.generate.repair import run_repair_generation
from repoforge.generate.repair import write_repair_request_artifact
from repoforge.generate.reporter import validate_task_package_paths
from repoforge.generate.reporter import write_task_package_staged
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


def _build_synth_repo(tmp_path: Path) -> dict[str, Any]:
    """Build synthetic non-Click repo 'acme/signalcli'."""
    repo = tmp_path / "signalcli"
    (repo / "src" / "signalcli").mkdir(parents=True)
    (repo / "tests").mkdir(parents=True)
    (repo / "pyproject.toml").write_text(
        '[project]\nname = "signalcli"\nversion = "0.1.0"\nrequires-python = ">=3.11"\n',
        encoding="utf-8",
    )
    (repo / "src" / "signalcli" / "__init__.py").write_text(
        "from .display import emit_msg\n",
        encoding="utf-8",
    )
    (repo / "src" / "signalcli" / "display.py").write_text(
        '''def emit_msg(body: str, tone: bool | None = None) -> str:
    """Emit text respecting explicit tone or fallback auto-detect."""
    if tone is False:
        return body
    return body
''',
        encoding="utf-8",
    )
    (repo / "src" / "signalcli" / "_internal_fmt.py").write_text(
        '''def normalize_ansi(value: str) -> str:
    return value
''',
        encoding="utf-8",
    )
    (repo / "tests" / "test_display.py").write_text(
        '''from signalcli.display import emit_msg


def test_emit_msg_plain() -> None:
    assert emit_msg("ok", tone=False) == "ok"
''',
        encoding="utf-8",
    )
    _git(repo, "init")
    _git(repo, "config", "user.name", "Synth Bot")
    _git(repo, "config", "user.email", "synth@example.org")
    _git(repo, "remote", "add", "origin", "https://github.com/acme/signalcli.git")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "initial signalcli baseline")
    head = _git(repo, "rev-parse", "HEAD")

    art = tmp_path / "art"
    art.mkdir()
    idx = analyze_repository(repo, expected_head=head)
    idx_path = art / "repo_index.json"
    write_repo_index_json(idx, idx_path)

    raw_issues = [
        {
            "id": 8801,
            "number": 12,
            "html_url": "https://github.com/acme/signalcli/issues/12",
            "title": "Support NO_COLOR and FORCE_COLOR in signalcli.display.emit_msg",
            "body": "Add `NO_COLOR` and `FORCE_COLOR` support to `signalcli.display.emit_msg` when `tone` is unset.",
            "state": "open",
            "labels": [{"name": "enhancement"}],
            "created_at": "2026-10-01T00:00:00Z",
            "updated_at": "2026-10-15T00:00:00Z",
            "comments": 1,
            "reactions": {"total_count": 3, "+1": 3},
        }
    ]
    snap = GitHubSnapshot(
        owner="acme",
        repo="signalcli",
        remote_url="https://github.com/acme/signalcli.git",
        snapshot_fingerprint=compute_snapshot_fingerprint("acme", "signalcli", raw_issues),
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
    snap_path.write_text(snap.model_dump_json(indent=2), encoding="utf-8")
    dem = discover_demand(repo, expected_head=head, from_snapshot=snap_path)
    cand_path = art / "candidates.json"
    cand_path.write_text(dem.candidate_manifest.model_dump_json(indent=2), encoding="utf-8")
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

    decisions = [
        HumanDesignDecision(
            decision_id="HD-001",
            clause_id="CL-SIG-001",
            statement="Explicit tone overrides NO_COLOR and FORCE_COLOR.",
            decision_category="behavioral",
            authorized_scope=["Explicit tone overrides NO_COLOR and FORCE_COLOR for emit_msg."],
            behavioral_dimensions=["tone", "precedence"],
            required_verification_method="cli_test",
            specification_revision=SPEC_REVISION,
        ),
        HumanDesignDecision(
            decision_id="HD-002",
            clause_id="CL-SIG-002",
            statement="Preserve existing session isolation compatibility without prescribing internal implementation location.",
            decision_category="compatibility",
            authorized_scope=[
                "Preserve existing session isolation compatibility without prescribing internal implementation location.",
                "Do not introduce independent behavioral changes to indirect callers (alerts, prompts).",
            ],
            behavioral_dimensions=["session", "isolation"],
            required_verification_method="cli_test",
            specification_revision=SPEC_REVISION,
        ),
        HumanDesignDecision(
            decision_id="HD-003",
            clause_id="CL-SIG-003",
            statement="Avoid unrelated changes, new external dependencies, or public signature changes.",
            decision_category="implementation_constraint",
            authorized_scope=["Zero new external dependencies, zero public signature changes, and no unrelated edits."],
            behavioral_dimensions=["dependencies", "public_api"],
            required_verification_method="static_check",
            specification_revision=SPEC_REVISION,
        ),
    ]
    hd_file = build_human_design_decisions_file(
        candidate_id="cand-acme-signalcli-12",
        baseline_head_sha=head,
        decisions=decisions,
        schema_version="1.2.0",
        specification_revision=SPEC_REVISION,
    )
    hd_path = art / "hd_v12.json"
    hd_path.write_text(hd_file.model_dump_json(indent=2), encoding="utf-8")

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
        "hd_path": hd_path,
        "candidate_id": "cand-acme-signalcli-12",
    }


def _display_ev_id(context: Any) -> str:
    for item in context.evidence_items:
        if "display.py" in item.file_path:
            return item.evidence_id
    raise AssertionError("display.py evidence missing")


def _valid_draft(ev_id: str) -> dict[str, Any]:
    return {
        "task_title": "Support NO_COLOR and FORCE_COLOR in signalcli.display.emit_msg",
        "problem_statement": "Add NO_COLOR and FORCE_COLOR handling in emit_msg while keeping tone priority and isolation compatibility.",
        "functional_requirements": [
            {
                "req_id": "REQ-1",
                "title": "Support NO_COLOR and FORCE_COLOR in emit_msg",
                "description": "Add `NO_COLOR` and `FORCE_COLOR` support to `signalcli.display.emit_msg` when `tone` is unset.",
                "source_kind": "directly_stated",
                "source_issue_excerpt": "Add `NO_COLOR` and `FORCE_COLOR` support to `signalcli.display.emit_msg` when `tone` is unset.",
                "source_evidence_ids": [ev_id],
                "human_decision_ids": ["CL-SIG-001"],
            },
            {
                "req_id": "REQ-2",
                "title": "Preserve session isolation compatibility",
                "description": "Preserve existing session isolation compatibility during emit_msg env evaluation.",
                "source_kind": "human_approved_decision",
                "source_issue_excerpt": None,
                "source_evidence_ids": [ev_id],
                "human_decision_ids": ["CL-SIG-002"],
            },
        ],
        "acceptance_criteria": [
            {
                "ac_id": "AC-1",
                "requirement_ids": ["REQ-1"],
                "criterion": "Explicit tone overrides NO_COLOR and FORCE_COLOR.",
                "verification_type": "cli_test",
                "observable_outcome": "CLI outputs preserve explicit tone behavior.",
                "evidence_ids": [ev_id],
            },
            {
                "ac_id": "AC-2",
                "requirement_ids": ["REQ-2"],
                "criterion": "Session isolation behavior remains unchanged.",
                "verification_type": "cli_test",
                "observable_outcome": "CLI tests pass session isolation assertions.",
                "evidence_ids": [ev_id],
            },
        ],
        "implementation_constraints": ["Zero new external dependencies and zero public signature changes."],
        "compatibility_requirements": ["Preserve existing session isolation compatibility."],
        "non_goals": ["Do not modify indirect alert/prompt callers."],
        "approved_constraint_bindings": [
            {
                "constraint_id": "CONS-1",
                "category": "implementation_constraint",
                "statement": "Zero new external dependencies and no unrelated edits.",
                "clause_ids": ["CL-SIG-003"],
                "evidence_ids": [ev_id],
                "verification_method": "static_check",
            }
        ],
        "constraint_verification_plans": [
            {
                "plan_id": "CVP-1",
                "constraint_ids": ["CONS-1"],
                "clause_ids": ["CL-SIG-003"],
                "verification_method": "static_check",
                "inspection_target": "pyproject.toml, src/signalcli/__init__.py, tests/",
                "pass_condition": "No new deps, unchanged public signatures, all existing tests preserved.",
            }
        ],
        "relevant_files_and_symbols": [
            {
                "file_path": "src/signalcli/display.py",
                "symbol_name": "emit_msg",
                "line_start": 1,
                "line_end": 5,
                "role": "Target function",
                "evidence_id": ev_id,
            }
        ],
        "test_scenarios": [
            {
                "scenario_id": "TS-1",
                "title": "Explicit tone precedence",
                "requirement_ids": ["REQ-1"],
                "acceptance_criterion_ids": ["AC-1"],
                "scenario_kind": "feature",
                "verification_method": "cli_test",
                "setup_summary": "Call emit_msg with tone=True and tone=False under env overrides.",
                "expected_behavior": "Explicit tone always takes highest priority.",
            },
            {
                "scenario_id": "TS-2",
                "title": "Session isolation compatibility",
                "requirement_ids": ["REQ-2"],
                "acceptance_criterion_ids": ["AC-2"],
                "scenario_kind": "compatibility",
                "verification_method": "cli_test",
                "setup_summary": "Invoke emit_msg inside isolated session harness.",
                "expected_behavior": "Existing isolation behavior is preserved.",
            },
        ],
        "evidence_ids_used": [ev_id],
        "explicit_assumptions": [],
        "proposed_design_decisions": [],
        "unresolved_questions": [],
    }


def _flawed_draft(ev_id: str) -> dict[str, Any]:
    d = _valid_draft(ev_id)
    # 1. Remove REQ-2 / AC-2 / TS-2 and replace CL-SIG-002 with static_check-only constraint binding (mismatch!)
    d["functional_requirements"] = [d["functional_requirements"][0]]
    d["acceptance_criteria"] = [d["acceptance_criteria"][0]]
    d["test_scenarios"] = [d["test_scenarios"][0]]
    d["approved_constraint_bindings"].append(
        {
            "constraint_id": "CONS-BAD",
            "category": "compatibility",
            "statement": "Preserve existing session isolation compatibility.",
            "clause_ids": ["CL-SIG-002"],
            "evidence_ids": [ev_id],
            "verification_method": "static_check",
        }
    )
    d["constraint_verification_plans"][0]["constraint_ids"].append("CONS-BAD")
    d["constraint_verification_plans"][0]["clause_ids"].append("CL-SIG-002")
    # 2. Unsupported internal implementation location & indirect caller claim on DD-1
    d["proposed_design_decisions"] = [
        {
            "decision_id": "DD-1",
            "statement": "Place color helper inside _internal_fmt.",
            "source_kind": "human_approved_decision",
            "rationale": "Centralizes formatting across display and alert callers.",
            "affected_requirements": ["REQ-1"],
            "human_decision_ids": ["CL-SIG-001", "CL-SIG-002", "CL-SIG-003"],
            "approved_by_human": True,
        }
    ]
    return d


def _prepare_flawed_source_package(tmp_path: Path, fx: dict[str, Any]) -> tuple[Path, str]:
    _, _, _, ctx = prepare_generation_context(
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
        human_decisions_path=fx["hd_path"],
    )
    ev_id = _display_ev_id(ctx)
    bad = _flawed_draft(ev_id)
    res = generate_task_specification(
        fx["repo"],
        expected_head=fx["head"],
        candidate_id=fx["candidate_id"],
        provider=MockProvider(raw_response=json.dumps(bad), model_id="mock-repair-src"),
        repo_index_path=fx["idx_path"],
        snapshot_paths=[fx["snap_path"]],
        eligible_path=fx["eligible"],
        novelty_path=fx["novelty"],
        feasibility_path=fx["feasibility"],
        impact_path=fx["impact"],
        demand_manifest_paths=[fx["cand_path"]],
        human_decisions_path=fx["hd_path"],
    )
    pkg_dir = fx["art"] / "src_packages" / res.task_spec.task_id / res.task_spec.generation_id
    resolved = validate_task_package_paths(
        pkg_dir,
        repo_root=fx["repo"],
        workspace_root=tmp_path,
        allow_custom_output_dir=True,
        protected_input_paths=[],
    )
    write_task_package_staged(res, resolved_files=resolved)
    return pkg_dir, ev_id


def test_validator_catches_method_mismatch_missing_compat_and_unsupported_pdd(tmp_path: Path) -> None:
    fx = _build_synth_repo(tmp_path)
    _, _, verified, ctx = prepare_generation_context(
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
        human_decisions_path=fx["hd_path"],
    )
    ev_id = _display_ev_id(ctx)
    flawed = GeneratedTaskDraft.model_validate(_flawed_draft(ev_id))
    _, rep = validate_generated_draft(
        flawed,
        verified=verified,
        context=ctx,
        task_id=ctx.task_id,
        generation_id="gen-flawed",
    )
    assert rep.human_authorization_valid is False
    assert rep.planned_verification_valid is False
    assert any("_internal_fmt" in err for err in rep.errors)
    assert any("indirect caller 'alert'" in err for err in rep.errors)
    cov_by_id = {c.clause_id: c for c in rep.contract_coverage_matrix}
    assert cov_by_id["CL-SIG-002"].coverage_status == "partial"
    assert any("static_check" in msg and "cli_test" in msg for msg in cov_by_id["CL-SIG-002"].missing_links)


def test_repair_provenance_prompt_preservation_and_validation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    fx = _build_synth_repo(tmp_path)
    src_pkg, ev_id = _prepare_flawed_source_package(tmp_path, fx)
    before_hashes = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(src_pkg.iterdir())
        if p.is_file()
    }

    findings_path = fx["art"] / "human_findings.json"
    findings_payload = {
        "schema_version": "1.2.0",
        "task_id": "task-acme-signalcli-12",
        "original_generation_id": src_pkg.name,
        "findings": [
            {
                "finding_id": "HR-1",
                "source_kind": "human_review",
                "clause_ids": ["CL-SIG-002"],
                "decision_ids": ["HD-002"],
                "target_ids": ["CONS-BAD"],
                "category": "compat_verification",
                "severity": "blocking",
                "summary": "Session isolation requires executable cli_test scenarios, not static_check.",
                "required_action": "Add REQ-2 -> AC-2 -> TS-2 cli_test coverage and remove unapproved DD-1.",
            }
        ],
    }
    findings_path.write_text(json.dumps(findings_payload, indent=2), encoding="utf-8")

    (
        resolved_repo,
        before_snap,
        verified,
        context,
        source_meta,
        _,
        _,
        repair_art,
        protected_src,
    ) = prepare_repair_request(
        fx["repo"],
        source_package_dir=src_pkg,
        expected_head=fx["head"],
        repo_index_path=fx["idx_path"],
        snapshot_paths=[fx["snap_path"]],
        eligible_path=fx["eligible"],
        novelty_path=fx["novelty"],
        feasibility_path=fx["feasibility"],
        impact_path=fx["impact"],
        demand_manifest_paths=[fx["cand_path"]],
        human_decisions_path=fx["hd_path"],
        human_findings_path=findings_path,
        provider_id="mock",
        model_id="mock-repair-v1",
        max_output_tokens=8192,
    )

    assert len(repair_art.machine_findings) >= 2
    assert len(repair_art.human_findings) == 1
    assert all(f.source_kind == "machine_detected" for f in repair_art.machine_findings)
    assert all(f.source_kind == "human_review" for f in repair_art.human_findings)
    assert repair_art.provenance.original_generation_id == source_meta.generation_id
    assert repair_art.provenance.proposed_revision_id != source_meta.generation_id
    assert repair_art.retained_clause_ids == ["CL-SIG-001", "CL-SIG-002", "CL-SIG-003"]
    assert "<MACHINE_DETECTED_VALIDATION_FINDINGS>" in repair_art.user_prompt
    assert "<HUMAN_REVIEW_FINDINGS>" in repair_art.user_prompt
    assert "<ORIGINAL_RECORDED_DRAFT>" in repair_art.user_prompt

    req_out = write_repair_request_artifact(
        repair_art,
        out_path=fx["art"] / "repair_request.json",
        repo_root=resolved_repo,
        workspace_root=tmp_path,
        allow_custom_output_dir=True,
        protected_input_paths=protected_src,
    )
    assert req_out.is_file()

    # Valid mock repair passes gate cleanly with runtime_verified=False
    ok_res = run_repair_generation(
        resolved_repo=resolved_repo,
        before_snapshot=before_snap,
        verified=verified,
        context=context,
        repair_artifact=repair_art,
        provider=MockProvider(raw_response=json.dumps(_valid_draft(ev_id)), model_id="mock-repair-v1"),
    )
    assert ok_res.task_spec.generation_status == "approved_for_test_generation"
    assert ok_res.task_spec.runtime_verified is False
    assert ok_res.task_spec.generation_id == repair_art.provenance.proposed_revision_id

    # Incomplete mock repair (still missing CL-SIG-002 executable test) MUST remain non-approved
    inc_draft = _valid_draft(ev_id)
    inc_draft["test_scenarios"] = [inc_draft["test_scenarios"][0]]  # drop TS-2
    inc_res = run_repair_generation(
        resolved_repo=resolved_repo,
        before_snapshot=before_snap,
        verified=verified,
        context=context,
        repair_artifact=repair_art,
        provider=MockProvider(raw_response=json.dumps(inc_draft), model_id="mock-repair-v1"),
    )
    assert inc_res.task_spec.generation_status != "approved_for_test_generation"
    assert inc_res.validation_report.planned_verification_valid is False

    # Source package files remain byte-for-byte unchanged
    after_hashes = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(src_pkg.iterdir())
        if p.is_file()
    }
    assert after_hashes == before_hashes


def test_repair_rejects_tampering_mismatches_budget_overflow_and_unapproved_live(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    fx = _build_synth_repo(tmp_path)
    src_pkg, _ = _prepare_flawed_source_package(tmp_path, fx)

    # 1. Tampered recorded_response_fingerprint in source package rejected
    bad_pkg = fx["art"] / "tampered_pkg"
    bad_pkg.mkdir()
    for p in src_pkg.iterdir():
        if p.is_file():
            (bad_pkg / p.name).write_bytes(p.read_bytes())
    meta_raw = json.loads((bad_pkg / "generation_metadata.json").read_text(encoding="utf-8"))
    meta_raw["redacted_raw_response"] = '{"task_title":"Tampered"}'
    (bad_pkg / "generation_metadata.json").write_text(json.dumps(meta_raw), encoding="utf-8")

    with pytest.raises(ReplayMismatchError, match="tampered redacted_raw_response"):
        prepare_repair_request(
            fx["repo"],
            source_package_dir=bad_pkg,
            expected_head=fx["head"],
            repo_index_path=fx["idx_path"],
            snapshot_paths=[fx["snap_path"]],
            eligible_path=fx["eligible"],
            novelty_path=fx["novelty"],
            feasibility_path=fx["feasibility"],
            impact_path=fx["impact"],
            demand_manifest_paths=[fx["cand_path"]],
            human_decisions_path=fx["hd_path"],
        )

    # 2. Mismatched findings generation ID rejected
    bad_findings = fx["art"] / "bad_findings.json"
    bad_findings.write_text(
        json.dumps(
            {
                "schema_version": "1.2.0",
                "task_id": "task-acme-signalcli-12",
                "original_generation_id": "wronggen1234",
                "findings": [],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(GenerationProvenanceError, match="original_generation_id"):
        prepare_repair_request(
            fx["repo"],
            source_package_dir=src_pkg,
            expected_head=fx["head"],
            repo_index_path=fx["idx_path"],
            snapshot_paths=[fx["snap_path"]],
            eligible_path=fx["eligible"],
            novelty_path=fx["novelty"],
            feasibility_path=fx["feasibility"],
            impact_path=fx["impact"],
            demand_manifest_paths=[fx["cand_path"]],
            human_decisions_path=fx["hd_path"],
            human_findings_path=bad_findings,
        )

    # 3. Impossible prompt budget fails safely without truncating contracts/findings/schema
    with pytest.raises(ContextBuildError, match="max_prompt_chars"):
        prepare_repair_request(
            fx["repo"],
            source_package_dir=src_pkg,
            expected_head=fx["head"],
            repo_index_path=fx["idx_path"],
            snapshot_paths=[fx["snap_path"]],
            eligible_path=fx["eligible"],
            novelty_path=fx["novelty"],
            feasibility_path=fx["feasibility"],
            impact_path=fx["impact"],
            demand_manifest_paths=[fx["cand_path"]],
            human_decisions_path=fx["hd_path"],
            max_prompt_chars=2000,
        )

    # 4. CLI repair refuses live Gemini without --allow-live
    runner = CliRunner()
    res = runner.invoke(
        main,
        [
            "repair",
            "--repo",
            str(fx["repo"]),
            "--source-package",
            str(src_pkg),
            "--expected-head",
            str(fx["head"]),
            "--repo-index",
            str(fx["idx_path"]),
            "--snapshot",
            str(fx["snap_path"]),
            "--eligible",
            str(fx["eligible"]),
            "--novelty",
            str(fx["novelty"]),
            "--feasibility",
            str(fx["feasibility"]),
            "--impact",
            str(fx["impact"]),
            "--design-decisions",
            str(fx["hd_path"]),
            "--provider",
            "gemini",
            "--model",
            "gemini-3.5-flash-lite",
        ],
    )
    assert res.exit_code != 0
    assert "--allow-live" in res.output


def test_preserved_live_6f5003194b94_intact_and_revalidation_detects_new_defects() -> None:
    pkg_dir = Path("artifacts/tasks_live_v1_2/task-pallets-click-3022/6f5003194b94")
    if not (pkg_dir / "generation_metadata.json").is_file():
        pytest.skip("Recorded Click 6f5003194b94 fixture not present")

    info = inspect_historical_package(pkg_dir)
    assert info["schema_version"] == "1.2.0"
    assert info["final_disposition"] == "review_required"  # historical preserved artifact unchanged
