"""Focused orchestration tests for the unified RepoForge automated task factory."""

from __future__ import annotations

from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
from typing import Any

from click.testing import CliRunner
import pytest

from repoforge.cli import main
from repoforge.demand.models import GitHubSnapshot
from repoforge.demand.models import RetrievalMetadata
from repoforge.demand.models import compute_snapshot_fingerprint
from repoforge.factory.models import CandidateTaskState
from repoforge.factory.models import FactoryState
from repoforge.factory.orchestrator import FactoryConfig
from repoforge.factory.orchestrator import run_factory
from repoforge.factory.providers import check_provider_readiness
from repoforge.factory.state import compute_run_id
from repoforge.factory.state import is_compatible_harbor_package
from repoforge.factory.state import is_compatible_spec_package
from repoforge.factory.state import is_compatible_test_bundle
from repoforge.factory.state import verify_resume_compatibility
from repoforge.generate.engine import prepare_generation_context
from repoforge.generate.models import HumanDesignDecision
from repoforge.generate.models import build_human_design_decisions_file
from repoforge.intel.errors import RepoForgeError
from repoforge.intel.git_inspector import capture_git_snapshot
from repoforge.intel.reporter import write_repo_index_json
from repoforge.intel.engine import analyze_repository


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


def _setup_factory_synth_workspace(tmp_path: Path) -> dict[str, Any]:
    """Create an isolated synthetic repository with feature, bug/maintenance, and regression fixtures."""
    ws = tmp_path / "ws"
    (ws / "artifacts").mkdir(parents=True)
    repo = ws / "target_pkg"
    (repo / "src" / "greeter").mkdir(parents=True)
    (repo / "tests").mkdir(parents=True)

    (repo / "pyproject.toml").write_text(
        '[project]\nname = "greeter"\nversion = "0.1.0"\nrequires-python = ">=3.11"\n',
        encoding="utf-8",
    )
    (repo / "src" / "greeter" / "__init__.py").write_text(
        "from .core import render_banner\n",
        encoding="utf-8",
    )
    (repo / "src" / "greeter" / "core.py").write_text(
        'def render_banner(name: str, *, shout: bool = False) -> str:\n'
        '    """Render greeting banner."""\n'
        '    text = f"Hello, {name}!"\n'
        '    if shout:\n'
        '        return text.upper()\n'
        '    return text\n',
        encoding="utf-8",
    )
    (repo / "tests" / "test_core.py").write_text(
        'from greeter.core import render_banner\n\n\n'
        'def test_default_banner() -> None:\n'
        '    assert render_banner("Ada") == "Hello, Ada!"\n',
        encoding="utf-8",
    )

    _git(repo, "init")
    _git(repo, "config", "user.name", "Test")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "remote", "add", "origin", "https://github.com/acme/greeter.git")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "initial")
    head = _git(repo, "rev-parse", "HEAD")

    snap_issues = [
        {
            "id": 101,
            "number": 101,
            "html_url": "https://github.com/acme/greeter/issues/101",
            "url": "https://api.github.com/repos/acme/greeter/issues/101",
            "title": "Support suffix parameter in render_banner",
            "body": (
                "Please add an opt-in keyword-only `suffix: bool = False` option to "
                "`render_banner` so callers can switch trailing punctuation when enabled, "
                "while preserving default output `Hello, Ada!`."
            ),
            "labels": [{"name": "enhancement"}],
            "state": "open",
            "created_at": "2026-01-01T00:00:00Z",
            "updated_at": "2026-01-02T00:00:00Z",
        },
        {
            "id": 102,
            "number": 102,
            "html_url": "https://github.com/acme/greeter/issues/102",
            "url": "https://api.github.com/repos/acme/greeter/issues/102",
            "title": "Add glossary documentation page",
            "body": "Documentation request to add a glossary of terms to docs.",
            "labels": [{"name": "documentation"}],
            "state": "open",
            "created_at": "2026-01-03T00:00:00Z",
            "updated_at": "2026-01-04T00:00:00Z",
        },
    ]
    fp = compute_snapshot_fingerprint("acme", "greeter", snap_issues)
    snapshot = GitHubSnapshot(
        owner="acme",
        repo="greeter",
        remote_url="https://github.com/acme/greeter.git",
        snapshot_fingerprint=fp,
        retrieval=RetrievalMetadata(
            retrieved_at="2026-01-05T00:00:00Z",
            api_base_url="https://api.github.com",
            collection_mode="issues",
            state_filter="open",
            max_issues=100,
            max_pages=5,
            pages_fetched=1,
            raw_items_received=2,
            pull_requests_excluded=0,
            authenticated=False,
        ),
        raw_issues=snap_issues,
    )
    snap_path = ws / "artifacts" / "snapshot.json"
    snap_path.write_text(snapshot.model_dump_json(indent=2), encoding="utf-8")

    # Build contract + valid offline fixtures for issue #101
    fix_101 = ws / "fixtures" / "101"
    fix_101.mkdir(parents=True)
    contract = build_human_design_decisions_file(
        schema_version="1.2.0",
        candidate_id="cand-acme-greeter-101",
        baseline_head_sha=head,
        specification_revision="1",
        decisions=[
            HumanDesignDecision(
                decision_id="HD-001",
                clause_id="CL-GREETER-101-001",
                statement="Support opt-in excited mode in render_banner.",
                decision_category="behavioral",
                authorized_scope=["Support opt-in excited mode in render_banner."],
                behavioral_dimensions=["punctuation"],
                required_verification_method="unit_test",
                specification_revision="1",
                applies_to_requirement_ids=[],
                applies_to_question_ids=[],
                applies_to_assumption_topics=[],
                rationale="Approved test contract",
                approved_by="Project Owner",
            ),
            HumanDesignDecision(
                decision_id="HD-002",
                clause_id="CL-GREETER-101-002",
                statement="Keep changes scoped to render_banner and preserve defaults.",
                decision_category="scope_guard",
                authorized_scope=["Keep changes scoped to render_banner and preserve defaults."],
                behavioral_dimensions=["scope"],
                required_verification_method="static_check",
                specification_revision="1",
                applies_to_requirement_ids=[],
                applies_to_question_ids=[],
                applies_to_assumption_topics=[],
                rationale="Approved scope guard",
                approved_by="Project Owner",
            ),
        ],
    )
    contract_path = fix_101 / "contract.json"
    contract_path.write_text(contract.model_dump_json(indent=2), encoding="utf-8")

    # Write spec fixture after running intel/demand/assess via factory helper or precomputed index
    repo_index = analyze_repository(repo, expected_head=head)
    idx_path = ws / "artifacts" / "repo_index.json"
    write_repo_index_json(repo_index, idx_path)

    from repoforge.assess.engine import run_assessment
    from repoforge.assess.reporter import write_assessment_json_manifests
    from repoforge.demand.engine import discover_demand
    from repoforge.demand.reporter import write_candidates_json
    from repoforge.demand.reporter import write_review_required_json

    demand = discover_demand(repo, expected_head=head, from_snapshot=snap_path, repo_index=repo_index)
    cand_p = ws / "artifacts" / "candidates.json"
    rev_p = ws / "artifacts" / "review.json"
    write_candidates_json(demand.candidate_manifest, cand_p)
    write_review_required_json(demand.review_required_manifest, rev_p)
    assess = run_assessment(
        repo,
        expected_head=head,
        repo_index_path=idx_path,
        snapshot_paths=[snap_path],
        candidate_manifest_paths=[cand_p],
        review_manifest_paths=[rev_p],
        include_review_required=True,
    )
    assess_dir = ws / "artifacts" / "assess"
    write_assessment_json_manifests(
        assess,
        novelty_out=assess_dir / "novelty_assessments.json",
        feasibility_out=assess_dir / "feasibility_assessments.json",
        impact_out=assess_dir / "impact_analysis.json",
        eligible_out=assess_dir / "eligible_candidates.json",
        review_out=assess_dir / "review_required.json",
        excluded_out=assess_dir / "excluded_candidates.json",
    )
    prepared = prepare_generation_context(
        repo,
        expected_head=head,
        candidate_id="cand-acme-greeter-101",
        repo_index_path=idx_path,
        snapshot_paths=[snap_path],
        eligible_path=assess_dir / "eligible_candidates.json",
        novelty_path=assess_dir / "novelty_assessments.json",
        feasibility_path=assess_dir / "feasibility_assessments.json",
        impact_path=assess_dir / "impact_analysis.json",
        review_required_path=assess_dir / "review_required.json",
        include_review_required=True,
        demand_manifest_paths=[cand_p],
        human_decisions_path=contract_path,
    )
    ev_core = next(
        e for e in prepared[3].evidence_items if e.file_path == "src/greeter/core.py" and e.symbol_name == "render_banner"
    )
    spec_draft = {
        "task_title": "Support triple exclamation in render_banner",
        "problem_statement": "Allow render_banner to switch punctuation when requested via an internal helper branch.",
        "functional_requirements": [
            {
                "req_id": "REQ-001",
                "title": "Shout mode punctuation enhancement",
                "description": "Support opt-in excited mode in render_banner.",
                "source_kind": "human_approved_decision",
                "human_decision_ids": ["HD-001"],
                "source_evidence_ids": [ev_core.evidence_id],
            }
        ],
        "acceptance_criteria": [
            {
                "ac_id": "AC-001",
                "requirement_ids": ["REQ-001"],
                "criterion": "Shout output ends with double exclamation while default output remains unchanged.",
                "verification_type": "unit_test",
                "observable_outcome": "render_banner returns HELLO, ADA!! when shout=True and Hello, Ada! by default.",
                "evidence_ids": [ev_core.evidence_id],
            }
        ],
        "relevant_files_and_symbols": [
            {
                "file_path": "src/greeter/core.py",
                "symbol_name": "render_banner",
                "line_start": ev_core.line_start,
                "line_end": ev_core.line_end,
                "role": "Target function render_banner",
                "evidence_id": ev_core.evidence_id,
            }
        ],
        "test_scenarios": [
            {
                "scenario_id": "TS-001",
                "title": "Verify shout punctuation and default preservation",
                "requirement_ids": ["REQ-001"],
                "acceptance_criterion_ids": ["AC-001"],
                "scenario_kind": "feature",
                "setup_summary": "Invoke render_banner with shout=True and shout=False.",
                "expected_behavior": "Shout returns HELLO, ADA!! and default stays Hello, Ada!.",
                "verification_method": "unit_test",
            }
        ],
        "non_goals": ["No external dependencies."],
        "approved_constraint_bindings": [
            {
                "constraint_id": "CONS-001",
                "category": "scope_guard",
                "statement": "Keep changes scoped to render_banner and preserve defaults.",
                "clause_ids": ["CL-GREETER-101-002"],
                "verification_method": "static_check",
            }
        ],
        "constraint_verification_plans": [
            {
                "plan_id": "CVP-001",
                "constraint_ids": ["CONS-001"],
                "clause_ids": ["CL-GREETER-101-002"],
                "verification_method": "static_check",
                "inspection_target": "Reference diff and tracked hashes.",
                "pass_condition": "Keep changes scoped to render_banner and preserve defaults.",
            }
        ],
        "evidence_ids_used": [ev_core.evidence_id],
    }
    (fix_101 / "spec_response.json").write_text(json.dumps(spec_draft, indent=2), encoding="utf-8")

    test_src = (
        "from greeter.core import render_banner\n\n\n"
        "def test_shout_double_bang() -> None:\n"
        '    assert render_banner("Ada", shout=True) == "HELLO, ADA!!"\n'
        '    assert render_banner("Ada") == "Hello, Ada!"\n'
    )
    (fix_101 / "tests.json").write_text(
        json.dumps(
            {
                "authored_by": "Mock test author",
                "files": [
                    {
                        "path": "tests/test_feature_101.py",
                        "source": test_src,
                        "scenarios_by_test": {"test_shout_double_bang": ["TS-001"]},
                    }
                ],
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    ref_valid = {
        "authored_by": "Mock ref author",
        "method": "offline_authored_replacement",
        "independent_agent_separation": False,
        "edits": [
            {
                "path": "src/greeter/core.py",
                "function": "render_banner",
                "before": "    if shout:\n        return text.upper()\n",
                "after": '    if shout:\n        return (text + "!").upper()\n',
            }
        ],
    }
    (fix_101 / "reference.json").write_text(json.dumps(ref_valid, indent=2), encoding="utf-8")

    from repoforge.reference import ReferenceEdit, apply_reference
    from repoforge.workspace import provision_workspace

    snap, modes = capture_git_snapshot(repo)
    with provision_workspace(repo, snap, modes, workspace_root=ws, additions={}, test_roots=set()) as co:
        patch = apply_reference(
            co,
            [ReferenceEdit.model_validate(ref_valid["edits"][0])],
            {("src/greeter/core.py", "render_banner")},
        )
    ref_sha = hashlib.sha256(patch.encode()).hexdigest()

    plan = {
        "reviewed_reference_sha256": ref_sha,
        "reviewed_by": "Reviewer",
        "review": "CVP-001 clean diff.",
        "mutations": [
            {
                "id": "no_double_bang",
                "expected_test": "test_shout_double_bang",
                "edit": {
                    "path": "src/greeter/core.py",
                    "function": "render_banner",
                    "before": '    if shout:\n        return (text + "!").upper()\n',
                    "after": "    if shout:\n        return text.upper()\n",
                },
            }
        ],
    }
    (fix_101 / "verification_plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")

    return {
        "ws": ws,
        "repo": repo,
        "head": head,
        "snap_path": snap_path,
        "fix_dir": ws / "fixtures",
        "fix_101": fix_101,
        "contract_101": contract_path,
    }


def test_factory_end_to_end_success_and_rejected_candidate(tmp_path: Path):
    env = _setup_factory_synth_workspace(tmp_path)
    out = env["ws"] / "artifacts" / "factory_ok"
    cfg = FactoryConfig(
        repo_path=env["repo"],
        expected_head=env["head"],
        issue_numbers=[101, 102],
        provider_id="mock",
        model_id="mock-factory-v1",
        execution_mode="offline_fixture",
        output_dir=out,
        snapshot_paths=[env["snap_path"]],
        include_review_required=True,
        fixtures_dir=env["fix_dir"],
    )
    res = run_factory(cfg, workspace_root=env["ws"])
    assert res.state.integrity_verified is True
    by_issue = {t.issue_number: t for t in res.state.tasks}
    assert by_issue[101].state == "packaged"
    assert by_issue[101].verification_metrics is not None
    assert by_issue[101].verification_metrics.runtime_verified is True
    assert by_issue[101].harbor_package_sha256 is not None
    # Excluded candidate #102 must never be forced eligible
    assert by_issue[102].state == "failed"
    assert by_issue[102].approval_status == "rejected"
    assert any("non_feature_scope:documentation" in r for r in by_issue[102].rejection_reasons)

    assert (out / "factory_run.json").is_file()
    assert (out / "factory_summary.json").is_file()
    assert (out / "factory_report.md").is_file()
    summary = json.loads((out / "factory_summary.json").read_text(encoding="utf-8"))
    assert summary["state_counts"]["packaged"] == 1
    assert summary["state_counts"]["failed"] == 1


def test_factory_approval_hold_and_resume_recovery_and_tamper_rejection(tmp_path: Path):
    env = _setup_factory_synth_workspace(tmp_path)
    out = env["ws"] / "artifacts" / "factory_resume"
    # Hide contract initially to trigger awaiting_approval hold
    hidden_contract = env["fix_101"] / "contract.json.bak"
    env["contract_101"].rename(hidden_contract)

    cfg = FactoryConfig(
        repo_path=env["repo"],
        expected_head=env["head"],
        issue_numbers=[101],
        provider_id="mock",
        model_id="mock-factory-v1",
        execution_mode="offline_fixture",
        output_dir=out,
        snapshot_paths=[env["snap_path"]],
        include_review_required=True,
        fixtures_dir=env["fix_dir"],
    )
    held = run_factory(cfg, workspace_root=env["ws"])
    assert held.state.tasks[0].state == "awaiting_approval"
    assert held.state.tasks[0].approval_status == "awaiting_approval"

    # Supply contract and resume -> should advance cleanly to packaged
    hidden_contract.rename(env["contract_101"])
    resumed = run_factory(cfg.model_copy(update={"resume": True}), workspace_root=env["ws"])
    assert resumed.state.resumed_from_existing is True
    assert resumed.state.tasks[0].state == "packaged"

    # Re-running with --resume reuses compatible packaged Harbor bundle
    pkg_dir = env["ws"] / resumed.state.tasks[0].harbor_package_dir
    resumed_again = run_factory(cfg.model_copy(update={"resume": True}), workspace_root=env["ws"])
    assert resumed_again.state.tasks[0].harbor_package_dir == resumed.state.tasks[0].harbor_package_dir

    # Tampering artifact SHA prevents silent reuse; incompatible resume state raises cleanly
    ver_dir = env["ws"] / resumed.state.tasks[0].verification_dir
    spec_dir = env["ws"] / resumed.state.tasks[0].specification_dir
    test_dir = env["ws"] / resumed.state.tasks[0].test_bundle_dir
    assert is_compatible_spec_package(spec_dir, candidate_id="cand-acme-greeter-101", baseline_head_sha=env["head"])
    assert is_compatible_test_bundle(test_dir, spec_dir=spec_dir, baseline_head_sha=env["head"])
    ok_pkg, _ = is_compatible_harbor_package(pkg_dir, ver_dir=ver_dir, baseline_head_sha=env["head"])
    assert ok_pkg is True
    manifest = json.loads((pkg_dir / "manifest.json").read_text(encoding="utf-8"))
    manifest["baseline_head_sha"] = "0" * 40
    (pkg_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    ok_after_tamper, _ = is_compatible_harbor_package(pkg_dir, ver_dir=ver_dir, baseline_head_sha=env["head"])
    assert ok_after_tamper is False

    with pytest.raises(RepoForgeError, match="Incompatible baseline commit"):
        verify_resume_compatibility(
            resumed.state,
            owner="acme",
            repo="greeter",
            baseline_head_sha="0" * 40,
            execution_mode="offline_fixture",
            provider_id="mock",
        )


def test_factory_failed_regression_and_provider_failure_and_readiness(tmp_path: Path):
    env = _setup_factory_synth_workspace(tmp_path)
    out = env["ws"] / "artifacts" / "factory_fail"
    # Break default banner in reference while keeping plan consistent -> triggers regression failure
    bad_ref = {
        "authored_by": "Mock bad ref",
        "method": "offline_authored_replacement",
        "independent_agent_separation": False,
        "edits": [
            {
                "path": "src/greeter/core.py",
                "function": "render_banner",
                "before": '    text = f"Hello, {name}!"\n',
                "after": '    text = f"Hi, {name}!"\n',
            }
        ],
    }
    (env["fix_101"] / "reference.json").write_text(json.dumps(bad_ref, indent=2), encoding="utf-8")
    from repoforge.reference import ReferenceEdit, apply_reference
    from repoforge.workspace import provision_workspace

    snap, modes = capture_git_snapshot(env["repo"])
    with provision_workspace(env["repo"], snap, modes, workspace_root=env["ws"], additions={}, test_roots=set()) as co:
        patch = apply_reference(
            co,
            [ReferenceEdit.model_validate(bad_ref["edits"][0])],
            {("src/greeter/core.py", "render_banner")},
        )
    bad_plan = json.loads((env["fix_101"] / "verification_plan.json").read_text(encoding="utf-8"))
    bad_plan["reviewed_reference_sha256"] = hashlib.sha256(patch.encode()).hexdigest()
    (env["fix_101"] / "verification_plan.json").write_text(json.dumps(bad_plan, indent=2), encoding="utf-8")

    cfg = FactoryConfig(
        repo_path=env["repo"],
        expected_head=env["head"],
        issue_numbers=[101],
        provider_id="mock",
        model_id="mock-factory-v1",
        execution_mode="offline_fixture",
        output_dir=out,
        snapshot_paths=[env["snap_path"]],
        include_review_required=True,
        fixtures_dir=env["fix_dir"],
    )
    reg_fail = run_factory(cfg, workspace_root=env["ws"])
    task = reg_fail.state.tasks[0]
    assert task.state == "failed"
    assert task.harbor_package_dir is None
    assert task.verification_metrics is not None
    assert task.verification_metrics.gates["regression"] is False

    # Missing provider fixture fails specification stage cleanly
    (env["fix_101"] / "spec_response.json").unlink()
    out_prov_fail = env["ws"] / "artifacts" / "factory_prov_fail"
    prov_fail = run_factory(cfg.model_copy(update={"output_dir": out_prov_fail}), workspace_root=env["ws"])
    assert prov_fail.state.tasks[0].state == "failed"
    assert prov_fail.state.tasks[0].stages["specification_generation"].status == "failed"

    # Live readiness checks refuse unapproved or keyless Gemini without exposing secrets
    r_no_auth = check_provider_readiness(
        provider_id="gemini",
        model_id="gemini-3.5-flash-lite",
        execution_mode="live",
        allow_live=False,
        env={"GEMINI_API_KEY": "secret-value-never-leaked"},
    )
    assert r_no_auth.ready is False
    assert r_no_auth.credential_present is True
    assert "secret-value-never-leaked" not in (r_no_auth.blocking_reason or "")
    r_no_key = check_provider_readiness(
        provider_id="gemini",
        model_id="gemini-3.5-flash-lite",
        execution_mode="live",
        allow_live=True,
        env={},
    )
    assert r_no_key.ready is False
    assert r_no_key.credential_present is False


def test_factory_cli_command_rejects_live_without_allow_and_runs_offline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    env = _setup_factory_synth_workspace(tmp_path)
    monkeypatch.chdir(env["ws"])
    runner = CliRunner()
    live_res = runner.invoke(
        main,
        [
            "factory",
            "--repo",
            "target_pkg",
            "--expected-head",
            env["head"],
            "--issue-number",
            "101",
            "--provider",
            "gemini",
            "--model",
            "gemini-3.5-flash-lite",
            "--snapshot",
            "artifacts/snapshot.json",
            "--include-review-required",
            "--fixtures-dir",
            "fixtures",
            "--output",
            "artifacts/cli_live_blocked",
        ],
    )
    # Without --allow-live, candidate enters blocked state cleanly without live network calls
    assert live_res.exit_code == 0, live_res.output
    summary = json.loads((env["ws"] / "artifacts" / "cli_live_blocked" / "factory_summary.json").read_text(encoding="utf-8"))
    assert summary["state_counts"]["blocked"] == 1
    assert summary["blocked_tasks"][0]["blockers"]

    ok_res = runner.invoke(
        main,
        [
            "factory",
            "--repo",
            "target_pkg",
            "--expected-head",
            env["head"],
            "--issue-number",
            "101",
            "--provider",
            "mock",
            "--snapshot",
            "artifacts/snapshot.json",
            "--include-review-required",
            "--fixtures-dir",
            "fixtures",
            "--output",
            "artifacts/cli_offline_ok",
        ],
    )
    assert ok_res.exit_code == 0, ok_res.output
    ok_summary = json.loads((env["ws"] / "artifacts" / "cli_offline_ok" / "factory_summary.json").read_text(encoding="utf-8"))
    assert ok_summary["state_counts"]["packaged"] == 1
    assert ok_summary["integrity_verified"] is True


def test_factory_live_gemini_transport_and_verification_plan_checkpoint(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    from repoforge.factory.providers import _extract_targeted_source_excerpts
    from repoforge.generate.providers import GeminiHTTPProvider

    # Targeted AST extractor locates deep class/method definitions past 16KB prefix cutoff
    deep_file = tmp_path / "deep_mod.py"
    padding = "\n".join(f"CONST_{i} = {i}" for i in range(1600))
    deep_src = padding + "\n\nclass Option:\n    def __init__(self, show_range: bool = True):\n        self.show_range = show_range\n"
    deep_file.write_text(deep_src, encoding="utf-8")
    excerpt = _extract_targeted_source_excerpts(deep_file, target_symbols=["Option.__init__"])
    assert "def __init__(self, show_range" in excerpt

    env = _setup_factory_synth_workspace(tmp_path)
    out = env["ws"] / "artifacts" / "factory_live_sim"
    spec_text = (env["fix_101"] / "spec_response.json").read_text(encoding="utf-8")
    tests_text = (env["fix_101"] / "tests.json").read_text(encoding="utf-8")
    ref_text = (env["fix_101"] / "reference.json").read_text(encoding="utf-8")

    monkeypatch.setenv("GEMINI_API_KEY", "test-fake-gemini-key-123456")
    recorded_calls: list[dict[str, Any]] = []

    def _fake_transport(
        _self: GeminiHTTPProvider,
        url: str,
        headers: dict[str, str],
        body: bytes,
        timeout: float,
        max_bytes: int,
    ) -> tuple[int, bytes]:
        assert url.endswith("/models/gemini-2.5-flash:generateContent")
        assert headers["x-goog-api-key"] == "test-fake-gemini-key-123456"
        payload = json.loads(body.decode("utf-8"))
        sys_txt = payload["system_instruction"]["parts"][0]["text"]
        user_txt = payload["contents"][0]["parts"][0]["text"]
        recorded_calls.append(
            {
                "url": url,
                "maxOutputTokens": payload["generationConfig"]["maxOutputTokens"],
                "sys_txt": sys_txt,
                "user_txt": user_txt,
            }
        )
        if "RepoForge Task Specification Generator" in sys_txt:
            raw_json, tok = spec_text, (400, 120, 520)
        elif "Generate independent pytest additions" in sys_txt:
            assert '"evidence_references"' not in user_txt
            assert "AuthoredTestSuite" in sys_txt
            raw_json, tok = tests_text, (220, 90, 310)
        else:
            assert "ReferenceInput" in sys_txt
            raw_json, tok = ref_text, (260, 110, 370)
        envelope = {
            "candidates": [
                {
                    "finishReason": "STOP",
                    "content": {"parts": [{"text": raw_json}]},
                }
            ],
            "usageMetadata": {
                "promptTokenCount": tok[0],
                "candidatesTokenCount": tok[1],
                "totalTokenCount": tok[2],
            },
        }
        return 200, json.dumps(envelope).encode("utf-8")

    monkeypatch.setattr(GeminiHTTPProvider, "_default_transport", _fake_transport)

    # First pass without verification_plan.json stops cleanly after AI Stage 7 reference generation
    cfg1 = FactoryConfig(
        repo_path=env["repo"],
        expected_head=env["head"],
        issue_numbers=[101],
        provider_id="gemini",
        model_id="gemini-2.5-flash",
        execution_mode="live",
        allow_live=True,
        output_dir=out,
        snapshot_paths=[env["snap_path"]],
        include_review_required=True,
        design_decisions_by_issue={101: env["contract_101"]},
        max_output_tokens=8192,
    )
    res1 = run_factory(cfg1, workspace_root=env["ws"])
    assert len(recorded_calls) == 3
    assert all(c["maxOutputTokens"] == 8192 for c in recorded_calls)
    t1 = res1.state.tasks[0]
    assert t1.state == "awaiting_approval"
    assert t1.approval_status == "awaiting_verification_plan"
    assert t1.reference_path is not None
    assert t1.stages["specification_generation"].metrics["token_usage"]["totalTokenCount"] == 520
    assert t1.stages["independent_test_generation"].metrics["token_usage"]["totalTokenCount"] == 310
    assert t1.stages["reference_generation"].metrics["token_usage"]["totalTokenCount"] == 370

    # Resume once human-reviewed verification_plan.json is supplied (zero additional AI calls)
    cfg2 = cfg1.model_copy(
        update={
            "resume": True,
            "verification_plans_by_issue": {101: env["fix_101"] / "verification_plan.json"},
        }
    )
    res2 = run_factory(cfg2, workspace_root=env["ws"])
    assert len(recorded_calls) == 3
    t2 = res2.state.tasks[0]
    assert t2.state == "packaged"
    assert t2.blockers == []
    assert t2.stages["reference_generation"].metrics["token_usage"]["totalTokenCount"] == 370
    assert res2.state.integrity_verified is True
    report_md = (out / "factory_report.md").read_text(encoding="utf-8")
    assert "AI Stage Provenance & Token Usage" in report_md
    assert "gemini-2.5-flash" in report_md
    assert "test-fake-gemini-key-123456" not in json.dumps(res2.run_report.model_dump(mode="json"))


def test_factory_resume_with_verified_repaired_spec_and_rejects_unverified_override(tmp_path: Path):
    import shutil
    from repoforge.generate.engine import generate_task_specification
    from repoforge.generate.providers import MockProvider
    from repoforge.generate.reporter import validate_task_package_paths, write_task_package_staged

    env = _setup_factory_synth_workspace(tmp_path)
    out = env["ws"] / "artifacts" / "factory_repair_resume"

    # First run stalls cleanly at Stage 5 review_required because draft adds an unrequested assumption
    spec_bad = json.loads((env["fix_101"] / "spec_response.json").read_text(encoding="utf-8"))
    spec_bad["explicit_assumptions"] = [
        {
            "assumption_id": "ASM-001",
            "statement": "Assume trailing punctuation can remain unformatted.",
            "impact_if_wrong": "Formatted greeting output may differ from expectation.",
            "requires_human_confirmation": True,
        }
    ]
    bad_spec_path = env["ws"] / "fixtures" / "101_bad" / "spec_response.json"
    bad_spec_path.parent.mkdir(parents=True, exist_ok=True)
    bad_spec_path.write_text(json.dumps(spec_bad, indent=2), encoding="utf-8")
    shutil.copy2(env["contract_101"], bad_spec_path.parent / "contract.json")

    cfg1 = FactoryConfig(
        repo_path=env["repo"],
        expected_head=env["head"],
        issue_numbers=[101],
        provider_id="mock",
        model_id="mock-factory-v1",
        execution_mode="offline_fixture",
        output_dir=out,
        snapshot_paths=[env["snap_path"]],
        include_review_required=True,
        fixtures_dir=env["ws"] / "fixtures" / "never_here",
        design_decisions_by_issue={101: bad_spec_path.parent / "contract.json"},
    )
    # Build review_required spec directory directly via spec engine using bad draft, supply it to pause cleanly
    res_init = run_factory(cfg1.model_copy(update={"fixtures_dir": env["fix_dir"]}), workspace_root=env["ws"])
    # Create standalone review_required package & approved repaired package cleanly
    gen_bad = generate_task_specification(
        env["repo"],
        expected_head=env["head"],
        candidate_id="cand-acme-greeter-101",
        provider=MockProvider(raw_response=bad_spec_path.read_text(encoding="utf-8"), model_id="mock-v1"),
        repo_index_path=out / "intel" / "repo_index.json",
        snapshot_paths=[env["snap_path"]],
        eligible_path=out / "assessment" / "eligible_candidates.json",
        novelty_path=out / "assessment" / "novelty_assessments.json",
        feasibility_path=out / "assessment" / "feasibility_assessments.json",
        impact_path=out / "assessment" / "impact_analysis.json",
        review_required_path=out / "assessment" / "review_required.json",
        include_review_required=True,
        human_decisions_path=env["contract_101"],
    )
    bad_pkg_dir = out / "specifications" / "task-acme-greeter-101" / f"revbad-{gen_bad.task_spec.generation_id}"
    write_task_package_staged(
        gen_bad,
        resolved_files=validate_task_package_paths(
            bad_pkg_dir,
            repo_root=env["repo"],
            workspace_root=env["ws"],
            allow_custom_output_dir=False,
            protected_input_paths=[],
        ),
    )

    out2 = env["ws"] / "artifacts" / "factory_repair_resume_2"
    cfg_pause = FactoryConfig(
        repo_path=env["repo"],
        expected_head=env["head"],
        issue_numbers=[101],
        provider_id="mock",
        model_id="mock-factory-v1",
        execution_mode="offline_fixture",
        output_dir=out2,
        snapshot_paths=[env["snap_path"]],
        include_review_required=True,
        design_decisions_by_issue={101: env["contract_101"]},
        spec_packages_by_issue={101: bad_pkg_dir},
    )
    paused = run_factory(cfg_pause, workspace_root=env["ws"])
    assert paused.state.tasks[0].state == "awaiting_approval"
    assert paused.state.tasks[0].approval_status == "review_required"

    # Tampered override package fails Stage 5 cleanly without silently reusing old spec
    tampered_pkg = out / "specifications" / "task-acme-greeter-101" / "tampered_pkg"
    shutil.copytree(bad_pkg_dir, tampered_pkg)
    meta_tamper = json.loads((tampered_pkg / "generation_metadata.json").read_text(encoding="utf-8"))
    meta_tamper["redacted_raw_response"] = '{"tampered": true}'
    (tampered_pkg / "generation_metadata.json").write_text(json.dumps(meta_tamper), encoding="utf-8")
    tamper_res = run_factory(
        cfg_pause.model_copy(update={"resume": True, "spec_packages_by_issue": {101: tampered_pkg}}),
        workspace_root=env["ws"],
    )
    assert tamper_res.state.tasks[0].state == "failed"

    # Supplying verified approved repaired package on resume + retry_failed completes Stages 6..9 cleanly
    good_pkg = Path(res_init.ws if hasattr(res_init, "ws") else env["ws"]) / res_init.state.tasks[0].specification_dir
    resumed = run_factory(
        cfg_pause.model_copy(
            update={
                "resume": True,
                "retry_failed": True,
                "fixtures_dir": env["fix_dir"],
                "spec_packages_by_issue": {101: good_pkg},
            }
        ),
        workspace_root=env["ws"],
    )
    assert resumed.state.tasks[0].state == "packaged"
    assert resumed.state.tasks[0].blockers == []
    assert bad_pkg_dir.joinpath("COMPLETE.json").is_file()
