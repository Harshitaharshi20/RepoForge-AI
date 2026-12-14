"""Unified end-to-end automated task factory orchestrator connecting Engines 01-09."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any
from typing import Literal
from typing import Sequence

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field

from repoforge.assess.engine import run_assessment
from repoforge.assess.models import EligibleCandidatesManifest
from repoforge.assess.models import ExcludedCandidatesManifest
from repoforge.assess.models import FeasibilityAssessmentsManifest
from repoforge.assess.models import NoveltyAssessmentsManifest
from repoforge.assess.models import ReviewRequiredAssessmentManifest
from repoforge.assess.provenance import _read_json_model
from repoforge.assess.provenance import load_and_verify_repo_index
from repoforge.assess.reporter import ASSESS_MANIFEST_ENGINE
from repoforge.assess.reporter import write_assessment_json_manifests
from repoforge.demand.engine import discover_demand
from repoforge.demand.remote import resolve_github_target
from repoforge.demand.models import CollectionMode
from repoforge.demand.reporter import DEMAND_MANIFEST_ENGINE
from repoforge.demand.reporter import DEMAND_SNAPSHOT_ENGINE
from repoforge.demand.reporter import write_candidates_json
from repoforge.demand.reporter import write_rejected_json
from repoforge.demand.reporter import write_review_required_json
from repoforge.demand.reporter import write_snapshot_json
from repoforge.factory.models import CandidateProvenanceSummary
from repoforge.factory.models import CandidateTaskState
from repoforge.factory.models import ExecutionMode
from repoforge.factory.models import FactoryRunReport
from repoforge.factory.models import FactoryState
from repoforge.factory.models import FactorySummaryReport
from repoforge.factory.models import ProviderReadinessReport
from repoforge.factory.models import StageResult
from repoforge.factory.models import VerificationMetricsSummary
from repoforge.factory.providers import build_stage_provider
from repoforge.factory.providers import check_provider_readiness
from repoforge.factory.providers import discover_fixture_bundle
from repoforge.factory.providers import generate_scoped_reference_input
from repoforge.factory.reporter import build_factory_reports
from repoforge.factory.reporter import write_factory_reports
from repoforge.factory.state import compute_run_id
from repoforge.factory.state import is_compatible_harbor_package
from repoforge.factory.state import is_compatible_spec_package
from repoforge.factory.state import is_compatible_test_bundle
from repoforge.factory.state import is_compatible_verification
from repoforge.factory.state import load_factory_state
from repoforge.factory.state import save_factory_state
from repoforge.factory.state import verify_resume_compatibility
from repoforge.generate.context_builder import DEFAULT_MAX_CONTEXT_CHARS
from repoforge.generate.context_builder import DEFAULT_MAX_PROMPT_CHARS
from repoforge.generate.context_builder import DEFAULT_MAX_REQUEST_BYTES
from repoforge.generate.context_builder import DEFAULT_MAX_SOURCE_FILES
from repoforge.generate.context_builder import DEFAULT_MAX_TEST_FILES
from repoforge.generate.engine import generate_task_specification
from repoforge.generate.engine import prepare_generation_context
from repoforge.generate.models import TaskSpecification
from repoforge.generate.provenance import _load_human_decisions
from repoforge.generate.providers import DEFAULT_MAX_OUTPUT_BYTES
from repoforge.generate.providers import DEFAULT_MAX_OUTPUT_TOKENS
from repoforge.generate.providers import DEFAULT_MAX_RETRIES
from repoforge.generate.providers import DEFAULT_TIMEOUT_SECONDS
from repoforge.generate.providers import ReplayProvider
from repoforge.generate.repair import load_and_verify_source_package
from repoforge.generate.reporter import validate_task_package_paths
from repoforge.generate.reporter import write_task_package_staged
from repoforge.harbor_packaging import package_task
from repoforge.intel.engine import analyze_repository
from repoforge.intel.errors import RepoForgeError
from repoforge.intel.git_inspector import capture_git_snapshot
from repoforge.intel.git_inspector import compare_git_snapshots
from repoforge.intel.git_inspector import enforce_clean_baseline
from repoforge.intel.git_inspector import enforce_integrity
from repoforge.intel.git_inspector import validate_repo_directory
from repoforge.intel.output_guard import OutputDestinationSpec
from repoforge.intel.output_guard import validate_output_path_set
from repoforge.intel.reporter import atomic_write_text
from repoforge.intel.reporter import write_repo_index_json
from repoforge.test_generation import generate_tests
from repoforge.verification import verify_task


class FactoryConfig(BaseModel):
    """Configuration for one unified automated factory invocation."""

    model_config = ConfigDict(extra="forbid")

    repo_path: Path
    expected_head: str | None = None
    requested_count: int | None = None
    candidate_ids: list[str] = Field(default_factory=list)
    issue_numbers: list[int] = Field(default_factory=list)
    provider_id: str = "mock"
    model_id: str = "mock-factory-v1"
    execution_mode: ExecutionMode = "offline_fixture"
    output_dir: Path = Path("artifacts/factory")
    repo_index_path: Path | None = None
    snapshot_paths: list[Path] = Field(default_factory=list)
    demand_manifest_paths: list[Path] = Field(default_factory=list)
    review_demand_paths: list[Path] = Field(default_factory=list)
    assessment_dir: Path | None = None
    include_review_required: bool = False
    design_decisions_by_issue: dict[int, Path] = Field(default_factory=dict)
    default_design_decisions_path: Path | None = None
    spec_packages_by_issue: dict[int, Path] = Field(default_factory=dict)
    default_spec_package_dir: Path | None = None
    verification_plans_by_issue: dict[int, Path] = Field(default_factory=dict)
    default_verification_plan_path: Path | None = None
    fixtures_dir: Path | None = None
    replay_root: Path | None = None
    requirements_path: Path | None = None
    collection_mode: CollectionMode = "issues"
    issue_state: Literal["open", "closed", "all"] = "open"
    max_issues: int = 100
    max_pages: int = 5
    resume: bool = False
    retry_failed: bool = False
    pause_for_approval: bool = False
    require_human_contract: bool = True
    allow_live: bool = False
    allow_custom_output_dir: bool = False
    max_chars: int = DEFAULT_MAX_CONTEXT_CHARS
    max_source_files: int = DEFAULT_MAX_SOURCE_FILES
    max_test_files: int = DEFAULT_MAX_TEST_FILES
    max_prompt_chars: int = DEFAULT_MAX_PROMPT_CHARS
    max_request_bytes: int = DEFAULT_MAX_REQUEST_BYTES
    max_output_tokens: int = DEFAULT_MAX_OUTPUT_TOKENS
    max_output_bytes: int = DEFAULT_MAX_OUTPUT_BYTES
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    max_retries: int = DEFAULT_MAX_RETRIES
    verify_timeout: float = 180.0
    protected_input_paths: list[Path] = Field(default_factory=list)


class FactoryExecutionResult(BaseModel):
    """Returned outputs from executing or resuming the unified factory."""

    model_config = ConfigDict(extra="forbid")

    state: FactoryState
    run_report: FactoryRunReport
    summary_report: FactorySummaryReport
    report_paths: dict[str, Path]
    state_path: Path
    readiness: ProviderReadinessReport


def _safe_rel(path: Path, workspace_root: Path) -> str:
    try:
        return path.resolve().relative_to(workspace_root.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def _read_optional_json_dict(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
        return loaded if isinstance(loaded, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _spec_stage_metrics(spec_dir: Path, *, disposition: str, generation_id: str | None) -> dict[str, Any]:
    meta = _read_optional_json_dict(spec_dir / "generation_metadata.json")
    exec_meta = meta.get("execution_metadata") if isinstance(meta.get("execution_metadata"), dict) else {}
    return {
        "generation_id": generation_id,
        "disposition": disposition,
        "provider_id": meta.get("provider_id"),
        "model_id": meta.get("model_id"),
        "mode_label": exec_meta.get("mode_label"),
        "response_fingerprint": meta.get("recorded_response_fingerprint"),
        "token_usage": exec_meta.get("token_usage", {}),
        "finish_reason": exec_meta.get("finish_reason"),
        "attempts": exec_meta.get("attempts"),
        "latency_ms": exec_meta.get("latency_ms"),
    }


def _test_stage_metrics(manifest: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "test_function_count": int(manifest.get("test_function_count", 0)),
        "provider_id": manifest.get("provider"),
        "model_id": manifest.get("model"),
        "mode_label": manifest.get("mode"),
        "response_fingerprint": manifest.get("response_sha256"),
        "test_patch_sha256": manifest.get("test_patch_sha256"),
        "token_usage": manifest.get("token_usage") or {},
        "finish_reason": manifest.get("finish_reason"),
        "attempts": manifest.get("attempts"),
        "latency_ms": manifest.get("latency_ms"),
    }


def _reference_stage_metrics(ref_dir: Path, *, ref_patch_sha: str) -> dict[str, Any]:
    meta = _read_optional_json_dict(ref_dir / "reference_metadata.json")
    return {
        "reference_patch_sha256": ref_patch_sha,
        "provider_id": meta.get("provider_id"),
        "model_id": meta.get("model_id"),
        "mode_label": meta.get("mode_label"),
        "response_fingerprint": meta.get("response_fingerprint"),
        "token_usage": meta.get("token_usage", {}),
        "finish_reason": meta.get("finish_reason"),
        "attempts": meta.get("attempts"),
        "latency_ms": meta.get("latency_ms"),
    }


def _fresh_subdir(parent: Path, base_name: str, is_reusable) -> Path:
    """Return base_name dir if reusable or unused; otherwise a clean indexed retry dir."""
    candidate = parent / base_name
    if not candidate.exists():
        return candidate
    if is_reusable(candidate):
        return candidate
    idx = 2
    while True:
        alt = parent / f"{base_name}-r{idx}"
        if not alt.exists() or is_reusable(alt):
            return alt
        idx += 1


def _build_default_requirements(
    *,
    issue_number: int,
    verification_report: dict[str, Any],
    output_dir: Path,
    repo_root: Path,
    workspace_root: Path,
    protected_input_paths: Sequence[Path],
    allow_custom_output_dir: bool,
) -> Path:
    deps = {k.lower(): v for k, v in verification_report["environment"]["dependencies"].items()}
    lines = ["# RepoForge runtime requirements"]
    for pkg in ("iniconfig", "packaging", "pluggy", "pygments", "pytest"):
        if pkg in deps:
            lines.append(f"{pkg}=={deps[pkg]}")
    if "pytest" not in deps:
        raise RepoForgeError("Cannot export Harbor package: verified environment is missing pytest.")
    req_path = output_dir / "requirements" / f"{issue_number}.txt"
    resolved = validate_output_path_set(
        [
            OutputDestinationSpec(
                path=req_path,
                kind="markdown",
                label="requirements.txt",
                expected_md_prefixes=("# RepoForge runtime requirements",),
            )
        ],
        repo_root=repo_root,
        workspace_root=workspace_root,
        allow_custom_output_dir=allow_custom_output_dir,
        protected_input_paths=list(protected_input_paths),
    )[0]
    resolved.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(resolved, "\n".join(lines) + "\n")
    return resolved


def _extract_verification_metrics(report: dict[str, Any]) -> VerificationMetricsSummary:
    mutations = report.get("mutations", {})
    return VerificationMetricsSummary(
        runtime_verified=bool(report.get("runtime_verified")),
        gates={str(k): bool(v) for k, v in report.get("gates", {}).items()},
        nop_summary=report.get("nop", {}).get("pytest_summary"),
        oracle_summary=report.get("oracle", {}).get("pytest_summary"),
        regression_baseline_summary=report.get("regression", {}).get("baseline", {}).get("pytest_summary"),
        regression_reference_summary=report.get("regression", {}).get("reference", {}).get("pytest_summary"),
        mutation_count=len(mutations),
        mutations_killed=sum(1 for item in mutations.values() if item.get("killed") is True),
        failed_regression_cases=list(report.get("regression", {}).get("new_failure_ids", [])),
    )


def run_factory(
    config: FactoryConfig,
    *,
    workspace_root: Path | None = None,
) -> FactoryExecutionResult:
    """Execute or safely resume the unified 10-stage automated task factory."""
    ws_root = (workspace_root or Path.cwd()).resolve()
    repo_root = validate_repo_directory(config.repo_path)
    before_snap, before_modes = capture_git_snapshot(repo_root)
    enforce_clean_baseline(before_snap, config.expected_head)
    baseline_sha = before_snap.head_sha

    owner, repo_name, remote_url = resolve_github_target(repo_root)
    output_dir = config.output_dir if config.output_dir.is_absolute() else (ws_root / config.output_dir)

    readiness = check_provider_readiness(
        provider_id=config.provider_id,
        model_id=config.model_id,
        execution_mode=config.execution_mode,
        allow_live=config.allow_live,
    )

    protected_inputs: list[Path] = list(config.protected_input_paths)
    if config.repo_index_path is not None:
        protected_inputs.append(config.repo_index_path)
    protected_inputs.extend(config.snapshot_paths)
    protected_inputs.extend(config.demand_manifest_paths)
    protected_inputs.extend(config.review_demand_paths)
    if config.default_design_decisions_path is not None:
        protected_inputs.append(config.default_design_decisions_path)
    protected_inputs.extend(config.design_decisions_by_issue.values())
    if config.default_spec_package_dir is not None:
        protected_inputs.append(config.default_spec_package_dir)
    protected_inputs.extend(config.spec_packages_by_issue.values())
    if config.default_verification_plan_path is not None:
        protected_inputs.append(config.default_verification_plan_path)
    protected_inputs.extend(config.verification_plans_by_issue.values())

    state_file = output_dir / "factory_state.json"

    # Stage 1: Repository Intelligence
    if config.repo_index_path is not None and config.repo_index_path.is_file():
        repo_index = load_and_verify_repo_index(
            config.repo_index_path,
            expected_head_sha=baseline_sha,
            live_snapshot=before_snap,
        )
        active_index_path = config.repo_index_path.resolve()
    else:
        repo_index = analyze_repository(repo_root, expected_head=baseline_sha)
        active_index_path = validate_output_path_set(
            [OutputDestinationSpec(path=output_dir / "intel" / "repo_index.json", kind="json", label="repo_index.json")],
            repo_root=repo_root,
            workspace_root=ws_root,
            allow_custom_output_dir=config.allow_custom_output_dir,
            protected_input_paths=protected_inputs,
        )[0]
        write_repo_index_json(repo_index, active_index_path)

    # Stage 2: Demand Discovery (reuse verified offline snapshots or run discover_demand)
    if not config.snapshot_paths and config.execution_mode in {"offline_fixture", "replay"}:
        raise RepoForgeError(
            "Offline/replay factory execution requires --snapshot JSON inputs (zero implicit network calls)."
        )

    snapshot_paths: list[Path] = [p.resolve() for p in config.snapshot_paths]
    demand_manifest_paths: list[Path] = [p.resolve() for p in config.demand_manifest_paths]
    review_manifest_paths: list[Path] = [p.resolve() for p in config.review_demand_paths]

    if snapshot_paths and not demand_manifest_paths:
        for idx, snap_path in enumerate(snapshot_paths):
            discovery = discover_demand(
                repo_root,
                expected_head=baseline_sha,
                from_snapshot=snap_path,
                repo_index=repo_index,
            )
            d_dir = output_dir / "demand" / f"source_{idx}"
            cand_p, rev_p, rej_p = validate_output_path_set(
                [
                    OutputDestinationSpec(
                        path=d_dir / "candidates.json",
                        kind="json",
                        label="candidates.json",
                        expected_engines=(DEMAND_MANIFEST_ENGINE,),
                    ),
                    OutputDestinationSpec(
                        path=d_dir / "review_required.json",
                        kind="json",
                        label="review_required.json",
                        expected_engines=(DEMAND_MANIFEST_ENGINE,),
                    ),
                    OutputDestinationSpec(
                        path=d_dir / "rejected.json",
                        kind="json",
                        label="rejected.json",
                        expected_engines=(DEMAND_MANIFEST_ENGINE,),
                    ),
                ],
                repo_root=repo_root,
                workspace_root=ws_root,
                allow_custom_output_dir=config.allow_custom_output_dir,
                protected_input_paths=protected_inputs,
            )
            write_candidates_json(discovery.candidate_manifest, cand_p)
            write_review_required_json(discovery.review_required_manifest, rev_p)
            write_rejected_json(discovery.rejected_manifest, rej_p)
            demand_manifest_paths.append(cand_p)
            review_manifest_paths.append(rev_p)
    elif not snapshot_paths:
        if not config.allow_live:
            raise RepoForgeError("Live GitHub demand discovery requires explicit --allow-live.")
        discovery = discover_demand(
            repo_root,
            expected_head=baseline_sha,
            collection_mode=config.collection_mode,
            state=config.issue_state,
            max_issues=config.max_issues,
            max_pages=config.max_pages,
            repo_index=repo_index,
        )
        d_dir = output_dir / "demand" / "live"
        snap_p, cand_p, rev_p, rej_p = validate_output_path_set(
            [
                OutputDestinationSpec(path=d_dir / "github_snapshot.json", kind="json", label="github_snapshot.json"),
                OutputDestinationSpec(path=d_dir / "candidates.json", kind="json", label="candidates.json"),
                OutputDestinationSpec(path=d_dir / "review_required.json", kind="json", label="review_required.json"),
                OutputDestinationSpec(path=d_dir / "rejected.json", kind="json", label="rejected.json"),
            ],
            repo_root=repo_root,
            workspace_root=ws_root,
            allow_custom_output_dir=config.allow_custom_output_dir,
            protected_input_paths=protected_inputs,
        )
        write_snapshot_json(discovery.snapshot, snap_p)
        write_candidates_json(discovery.candidate_manifest, cand_p)
        write_review_required_json(discovery.review_required_manifest, rev_p)
        write_rejected_json(discovery.rejected_manifest, rej_p)
        snapshot_paths.append(snap_p)
        demand_manifest_paths.append(cand_p)
        review_manifest_paths.append(rev_p)

    # Stage 3: Novelty & Feasibility Assessment
    if config.assessment_dir is not None:
        assess_dir = config.assessment_dir.resolve()
        eligible_path = assess_dir / "eligible_candidates.json"
        novelty_path = assess_dir / "novelty_assessments.json"
        feasibility_path = assess_dir / "feasibility_assessments.json"
        impact_path = assess_dir / "impact_analysis.json"
        review_path = assess_dir / "review_required.json"
        excluded_path = assess_dir / "excluded_candidates.json"
        if not all(
            p.is_file()
            for p in (eligible_path, novelty_path, feasibility_path, impact_path, review_path, excluded_path)
        ):
            raise RepoForgeError(f"Incomplete assessment directory supplied: '{assess_dir}'.")
    else:
        assess_res = run_assessment(
            repo_root,
            expected_head=baseline_sha,
            repo_index_path=active_index_path,
            snapshot_paths=snapshot_paths,
            candidate_manifest_paths=demand_manifest_paths,
            review_manifest_paths=review_manifest_paths,
            include_review_required=config.include_review_required,
        )
        assess_dir = output_dir / "assessment"
        eligible_path = assess_dir / "eligible_candidates.json"
        novelty_path = assess_dir / "novelty_assessments.json"
        feasibility_path = assess_dir / "feasibility_assessments.json"
        impact_path = assess_dir / "impact_analysis.json"
        review_path = assess_dir / "review_required.json"
        excluded_path = assess_dir / "excluded_candidates.json"
        validate_output_path_set(
            [
                OutputDestinationSpec(path=novelty_path, kind="json", label="novelty_assessments.json", expected_engines=(ASSESS_MANIFEST_ENGINE,)),
                OutputDestinationSpec(path=feasibility_path, kind="json", label="feasibility_assessments.json", expected_engines=(ASSESS_MANIFEST_ENGINE,)),
                OutputDestinationSpec(path=impact_path, kind="json", label="impact_analysis.json", expected_engines=(ASSESS_MANIFEST_ENGINE,)),
                OutputDestinationSpec(path=eligible_path, kind="json", label="eligible_candidates.json", expected_engines=(ASSESS_MANIFEST_ENGINE,)),
                OutputDestinationSpec(path=review_path, kind="json", label="review_required.json", expected_engines=(ASSESS_MANIFEST_ENGINE,)),
                OutputDestinationSpec(path=excluded_path, kind="json", label="excluded_candidates.json", expected_engines=(ASSESS_MANIFEST_ENGINE,)),
            ],
            repo_root=repo_root,
            workspace_root=ws_root,
            allow_custom_output_dir=config.allow_custom_output_dir,
            protected_input_paths=protected_inputs,
        )
        write_assessment_json_manifests(
            assess_res,
            novelty_out=novelty_path,
            feasibility_out=feasibility_path,
            impact_out=impact_path,
            eligible_out=eligible_path,
            review_out=review_path,
            excluded_out=excluded_path,
        )

    eligible_manifest = _read_json_model(eligible_path, EligibleCandidatesManifest, "EligibleCandidatesManifest")
    review_manifest = _read_json_model(
        review_path, ReviewRequiredAssessmentManifest, "ReviewRequiredAssessmentManifest"
    )
    excluded_manifest = _read_json_model(excluded_path, ExcludedCandidatesManifest, "ExcludedCandidatesManifest")
    novelty_manifest = _read_json_model(novelty_path, NoveltyAssessmentsManifest, "NoveltyAssessmentsManifest")
    feasibility_manifest = _read_json_model(
        feasibility_path, FeasibilityAssessmentsManifest, "FeasibilityAssessmentsManifest"
    )

    nov_by_id = {n.candidate_id: n for n in novelty_manifest.assessments}
    feas_by_id = {f.candidate_id: f for f in feasibility_manifest.assessments}
    all_decisions = [
        *eligible_manifest.decisions,
        *review_manifest.decisions,
        *excluded_manifest.decisions,
    ]
    decision_by_id = {d.candidate_id: d for d in all_decisions}
    decision_by_issue = {d.issue_number: d for d in all_decisions}

    # Candidate selection (explicit IDs/issues or ranked pool up to requested_count)
    selected_decisions = []
    if config.candidate_ids or config.issue_numbers:
        seen_cids: set[str] = set()
        for cid in config.candidate_ids:
            if cid not in decision_by_id:
                raise RepoForgeError(f"Requested candidate '{cid}' was not found in verified assessment outputs.")
            if cid not in seen_cids:
                selected_decisions.append(decision_by_id[cid])
                seen_cids.add(cid)
        for num in config.issue_numbers:
            if num not in decision_by_issue:
                raise RepoForgeError(f"Requested issue #{num} was not found in verified assessment outputs.")
            dec = decision_by_issue[num]
            if dec.candidate_id not in seen_cids:
                selected_decisions.append(dec)
                seen_cids.add(dec.candidate_id)
    else:
        pool = list(eligible_manifest.decisions)
        if config.include_review_required:
            pool.extend(review_manifest.decisions)
        if config.requested_count is not None:
            pool = pool[: config.requested_count]
        selected_decisions = pool

    run_id = compute_run_id(
        owner=owner,
        repo=repo_name,
        baseline_head_sha=baseline_sha,
        provider_id=config.provider_id,
        execution_mode=config.execution_mode,
    )

    # Load existing state on --resume and enforce compatibility
    existing_tasks: dict[str, CandidateTaskState] = {}
    resumed = False
    if config.resume and state_file.is_file():
        prior_state = load_factory_state(state_file)
        verify_resume_compatibility(
            prior_state,
            owner=owner,
            repo=repo_name,
            baseline_head_sha=baseline_sha,
            execution_mode=config.execution_mode,
            provider_id=config.provider_id,
        )
        existing_tasks = {task.candidate_id: task for task in prior_state.tasks}
        resumed = True

    tasks: list[CandidateTaskState] = []
    for dec in selected_decisions:
        nov = nov_by_id[dec.candidate_id]
        feas = feas_by_id[dec.candidate_id]
        prov_sum = CandidateProvenanceSummary(
            candidate_id=dec.candidate_id,
            issue_number=dec.issue_number,
            url=dec.url,
            title=dec.original_title,
            demand_disposition=dec.source_provenances[0].original_disposition if dec.source_provenances else None,
            demand_score=dec.source_provenances[0].demand_score if dec.source_provenances else None,
            assessment_outcome=dec.outcome,
            novelty_status=nov.novelty_status,
            feasibility_status=feas.feasibility_status,
            snapshot_fingerprints=sorted({sp.snapshot_fingerprint for sp in dec.source_provenances}),
        )
        if dec.candidate_id in existing_tasks:
            task_state = existing_tasks[dec.candidate_id]
            task_state.provenance = prov_sum
        else:
            task_state = CandidateTaskState(
                candidate_id=dec.candidate_id,
                issue_number=dec.issue_number,
                url=dec.url,
                title=dec.original_title,
                state="pending",
                provenance=prov_sum,
                stages={
                    "repository_intelligence": StageResult(
                        stage_name="repository_intelligence",
                        status="passed",
                        detail=f"Verified clean baseline {baseline_sha[:12]} ({len(repo_index.modules)} modules).",
                        artifact_paths=[_safe_rel(active_index_path, ws_root)],
                    ),
                    "demand_discovery": StageResult(
                        stage_name="demand_discovery",
                        status="passed",
                        detail=f"Loaded verified demand disposition={prov_sum.demand_disposition}.",
                        artifact_paths=[_safe_rel(p, ws_root) for p in demand_manifest_paths],
                    ),
                    "novelty_and_feasibility": StageResult(
                        stage_name="novelty_and_feasibility",
                        status="failed" if dec.outcome == "excluded" else "passed",
                        detail=f"outcome={dec.outcome}, novelty={nov.novelty_status}, feasibility={feas.feasibility_status}",
                        artifact_paths=[_safe_rel(eligible_path, ws_root), _safe_rel(review_path, ws_root)],
                    ),
                },
            )
        tasks.append(task_state)

    factory_state = FactoryState(
        run_id=run_id,
        owner=owner,
        repo=repo_name,
        baseline_head_sha=baseline_sha,
        requested_count=config.requested_count,
        provider_id=config.provider_id,
        model_id=config.model_id,
        execution_mode=config.execution_mode,
        resumed_from_existing=resumed,
        integrity_verified=True,
        repo_index_path=_safe_rel(active_index_path, ws_root),
        snapshot_paths=[_safe_rel(p, ws_root) for p in snapshot_paths],
        demand_manifest_paths=[_safe_rel(p, ws_root) for p in demand_manifest_paths],
        assessment_dir=_safe_rel(assess_dir, ws_root),
        tasks=tasks,
    )

    def persist_checkpoint() -> Path:
        blockers: list[str] = []
        if not readiness.ready and readiness.blocking_reason:
            blockers.append(readiness.blocking_reason)
        for item in factory_state.tasks:
            for b in item.blockers:
                if b not in blockers:
                    blockers.append(b)
        factory_state.remaining_blockers = blockers
        return save_factory_state(
            factory_state,
            state_file,
            repo_root=repo_root,
            workspace_root=ws_root,
            protected_input_paths=protected_inputs,
            allow_custom_output_dir=config.allow_custom_output_dir,
        )

    persist_checkpoint()

    # Stage 4-9 per candidate
    for task in factory_state.tasks:
        dec = decision_by_id[task.candidate_id]

        # Skip already-finished packaged tasks on resume after verifying Harbor bundle compatibility
        if resumed and task.state == "packaged" and task.harbor_package_dir and task.verification_dir:
            ok_pkg, pkg_sha = is_compatible_harbor_package(
                ws_root / task.harbor_package_dir,
                ver_dir=ws_root / task.verification_dir,
                baseline_head_sha=baseline_sha,
            )
            if ok_pkg:
                task.harbor_package_sha256 = pkg_sha
                continue

        # Keep failed tasks failed on resume unless explicitly retrying
        if resumed and task.state == "failed":
            if not config.retry_failed:
                continue
            task.rejection_reasons = []
            task.blockers = []

        # Never force eligibility of excluded candidates
        if dec.outcome == "excluded":
            task.state = "failed"
            task.approval_status = "rejected"
            task.rejection_reasons = list(dec.decision_reasons)
            task.stages["novelty_and_feasibility"] = StageResult(
                stage_name="novelty_and_feasibility",
                status="failed",
                detail=f"Excluded candidate: {', '.join(dec.decision_reasons)}",
                artifact_paths=[_safe_rel(excluded_path, ws_root)],
            )
            persist_checkpoint()
            continue

        fixture_bundle = discover_fixture_bundle(config.fixtures_dir, task.issue_number)
        contract_path = (
            config.design_decisions_by_issue.get(task.issue_number)
            or config.default_design_decisions_path
            or (fixture_bundle.contract_path if fixture_bundle is not None else None)
        )

        # Human authorization checkpoint when contract is missing
        if contract_path is None or not contract_path.is_file():
            task.state = "awaiting_approval"
            task.approval_status = "awaiting_approval"
            blocker = f"Issue #{task.issue_number}: waiting for human-approved design contract."
            if blocker not in task.blockers:
                task.blockers.append(blocker)
            task.stages["human_authorization"] = StageResult(
                stage_name="human_authorization",
                status="awaiting_approval",
                detail=blocker,
            )
            persist_checkpoint()
            continue

        contract_path = contract_path.resolve()
        if contract_path not in protected_inputs:
            protected_inputs.append(contract_path)

        try:
            _, _, contract_fp, _, _ = _load_human_decisions(
                contract_path,
                candidate_id=task.candidate_id,
                baseline_head_sha=baseline_sha,
            )
            task.contract_path = _safe_rel(contract_path, ws_root)
            task.contract_fingerprint = contract_fp
            task.approval_status = "approved"
            task.blockers = [b for b in task.blockers if "waiting for human-approved" not in b]
            task.stages["human_authorization"] = StageResult(
                stage_name="human_authorization",
                status="passed",
                detail=f"Contract fingerprint {contract_fp[:12]} verified for {task.candidate_id}.",
                artifact_paths=[task.contract_path],
            )
        except RepoForgeError as exc:
            task.state = "failed"
            task.approval_status = "contract_mismatch"
            task.rejection_reasons.append(str(exc))
            task.stages["human_authorization"] = StageResult(
                stage_name="human_authorization",
                status="failed",
                detail=str(exc),
                artifact_paths=[_safe_rel(contract_path, ws_root)],
            )
            persist_checkpoint()
            continue

        # Refuse live/unready provider cleanly without faking outputs
        if not readiness.ready and task.specification_dir is None:
            task.state = "blocked"
            reason = readiness.blocking_reason or "Provider is not ready."
            if reason not in task.blockers:
                task.blockers.append(reason)
            task.stages["specification_generation"] = StageResult(
                stage_name="specification_generation",
                status="blocked",
                detail=reason,
            )
            persist_checkpoint()
            continue

        task.state = "running"
        persist_checkpoint()

        # Stage 5: Specification Generation
        spec_dir_resolved: Path | None = None
        supplied_spec_dir = (
            config.spec_packages_by_issue.get(task.issue_number)
            or config.default_spec_package_dir
        )
        if supplied_spec_dir is not None:
            try:
                load_and_verify_source_package(supplied_spec_dir, workspace_root=ws_root)
                if not is_compatible_spec_package(
                    supplied_spec_dir,
                    candidate_id=task.candidate_id,
                    baseline_head_sha=baseline_sha,
                    expected_contract_fp=contract_fp,
                ):
                    raise RepoForgeError(
                        f"Supplied specification package '{supplied_spec_dir}' failed candidate/baseline/contract compatibility verification."
                    )
                spec_dir_resolved = supplied_spec_dir.resolve()
            except RepoForgeError as exc:
                task.state = "failed"
                task.rejection_reasons.append(f"specification_generation: {exc}")
                task.stages["specification_generation"] = StageResult(
                    stage_name="specification_generation",
                    status="failed",
                    detail=str(exc),
                )
                persist_checkpoint()
                continue
        elif resumed and task.specification_dir:
            cand_spec_dir = ws_root / task.specification_dir
            if is_compatible_spec_package(
                cand_spec_dir,
                candidate_id=task.candidate_id,
                baseline_head_sha=baseline_sha,
                expected_contract_fp=contract_fp,
            ):
                spec_dir_resolved = cand_spec_dir

        if spec_dir_resolved is None:
            try:
                replay_spec_provider = None
                if config.execution_mode == "replay":
                    if config.replay_root is None:
                        raise RepoForgeError("Replay mode requires --replay-root for saved task packages.")
                    meta_candidates = sorted(
                        (config.replay_root / f"task-{owner}-{repo_name}-{task.issue_number}").glob(
                            "*/generation_metadata.json"
                        )
                    )
                    if not meta_candidates:
                        raise RepoForgeError(f"No recorded specification generation_metadata.json for #{task.issue_number}.")
                    replay_spec_provider = ReplayProvider(meta_candidates[-1])

                spec_provider = build_stage_provider(
                    provider_id=config.provider_id,
                    model_id=config.model_id,
                    execution_mode=config.execution_mode,
                    allow_live=config.allow_live,
                    fixture_response_path=fixture_bundle.spec_response_path if fixture_bundle else None,
                    replay_payload_provider=replay_spec_provider,
                    stage_label=f"specification:#{task.issue_number}",
                )
                prepared = prepare_generation_context(
                    repo_root,
                    expected_head=baseline_sha,
                    candidate_id=task.candidate_id,
                    repo_index_path=active_index_path,
                    snapshot_paths=snapshot_paths,
                    eligible_path=eligible_path,
                    novelty_path=novelty_path,
                    feasibility_path=feasibility_path,
                    impact_path=impact_path,
                    review_required_path=review_path,
                    include_review_required=config.include_review_required,
                    demand_manifest_paths=demand_manifest_paths,
                    human_decisions_path=contract_path,
                    max_chars=config.max_chars,
                    max_source_files=config.max_source_files,
                    max_test_files=config.max_test_files,
                    max_prompt_chars=config.max_prompt_chars,
                    max_request_bytes=config.max_request_bytes,
                )
                gen_result = generate_task_specification(
                    repo_root,
                    expected_head=baseline_sha,
                    candidate_id=task.candidate_id,
                    provider=spec_provider,
                    repo_index_path=active_index_path,
                    snapshot_paths=snapshot_paths,
                    eligible_path=eligible_path,
                    novelty_path=novelty_path,
                    feasibility_path=feasibility_path,
                    impact_path=impact_path,
                    timeout_seconds=config.timeout_seconds,
                    max_retries=config.max_retries,
                    max_output_tokens=config.max_output_tokens,
                    max_output_bytes=config.max_output_bytes,
                    max_chars=config.max_chars,
                    max_source_files=config.max_source_files,
                    max_test_files=config.max_test_files,
                    max_prompt_chars=config.max_prompt_chars,
                    max_request_bytes=config.max_request_bytes,
                    prepared=prepared,
                )
                target_spec_parent = output_dir / "specifications" / gen_result.task_spec.task_id
                spec_dir_resolved = _fresh_subdir(
                    target_spec_parent,
                    gen_result.task_spec.generation_id,
                    lambda p: is_compatible_spec_package(
                        p,
                        candidate_id=task.candidate_id,
                        baseline_head_sha=baseline_sha,
                        expected_contract_fp=contract_fp,
                    ),
                )
                if not (spec_dir_resolved / "COMPLETE.json").is_file():
                    extra_prot = [
                        active_index_path,
                        eligible_path,
                        novelty_path,
                        feasibility_path,
                        impact_path,
                        review_path,
                        *protected_inputs,
                    ]
                    if fixture_bundle and fixture_bundle.spec_response_path:
                        extra_prot.append(fixture_bundle.spec_response_path)
                    resolved_files = validate_task_package_paths(
                        spec_dir_resolved,
                        repo_root=repo_root,
                        workspace_root=ws_root,
                        allow_custom_output_dir=config.allow_custom_output_dir,
                        protected_input_paths=extra_prot,
                    )
                    write_task_package_staged(gen_result, resolved_files=resolved_files)
                task.generation_id = gen_result.task_spec.generation_id
                task.generation_disposition = gen_result.validation_report.final_disposition
                task.specification_dir = _safe_rel(spec_dir_resolved, ws_root)
            except RepoForgeError as exc:
                task.state = "failed"
                task.rejection_reasons.append(f"specification_generation: {exc}")
                task.stages["specification_generation"] = StageResult(
                    stage_name="specification_generation",
                    status="failed",
                    detail=str(exc),
                )
                persist_checkpoint()
                continue

        spec_obj = TaskSpecification.model_validate_json((spec_dir_resolved / "task_spec.json").read_text(encoding="utf-8"))
        task.generation_id = spec_obj.generation_id
        task.generation_disposition = spec_obj.generation_status
        task.specification_dir = _safe_rel(spec_dir_resolved, ws_root)

        spec_metrics = _spec_stage_metrics(
            spec_dir_resolved,
            disposition=spec_obj.generation_status,
            generation_id=spec_obj.generation_id,
        )
        if spec_obj.generation_status == "review_required":
            task.state = "awaiting_approval"
            task.approval_status = "review_required"
            msg = f"Issue #{task.issue_number} specification routed to review_required."
            if msg not in task.blockers:
                task.blockers.append(msg)
            task.stages["specification_generation"] = StageResult(
                stage_name="specification_generation",
                status="awaiting_approval",
                detail=msg,
                artifact_paths=[task.specification_dir],
                metrics=spec_metrics,
            )
            persist_checkpoint()
            continue

        if spec_obj.generation_status != "approved_for_test_generation":
            task.state = "failed"
            task.approval_status = "rejected"
            task.rejection_reasons.append(f"Specification disposition={spec_obj.generation_status}")
            task.stages["specification_generation"] = StageResult(
                stage_name="specification_generation",
                status="failed",
                detail=f"Specification gate returned '{spec_obj.generation_status}'.",
                artifact_paths=[task.specification_dir],
                metrics=spec_metrics,
            )
            persist_checkpoint()
            continue

        task.blockers = [b for b in task.blockers if "specification routed to review_required" not in b]
        task.stages["specification_generation"] = StageResult(
            stage_name="specification_generation",
            status="passed",
            detail=f"Specification {spec_obj.generation_id} approved_for_test_generation.",
            artifact_paths=[task.specification_dir],
            metrics=spec_metrics,
        )

        if config.pause_for_approval:
            task.state = "awaiting_approval"
            task.approval_status = "awaiting_approval"
            msg = f"Issue #{task.issue_number}: paused at approval checkpoint prior to test/reference verification."
            if msg not in task.blockers:
                task.blockers.append(msg)
            persist_checkpoint()
            continue

        # Stage 6: Independent Test Generation
        test_dir_resolved: Path | None = None
        if resumed and task.test_bundle_dir:
            cand_test_dir = ws_root / task.test_bundle_dir
            if is_compatible_test_bundle(cand_test_dir, spec_dir=spec_dir_resolved, baseline_head_sha=baseline_sha):
                test_dir_resolved = cand_test_dir

        if test_dir_resolved is None:
            try:
                test_provider = build_stage_provider(
                    provider_id=config.provider_id,
                    model_id=config.model_id if config.execution_mode == "live" else f"{config.model_id}-test",
                    execution_mode=config.execution_mode,
                    allow_live=config.allow_live,
                    fixture_response_path=fixture_bundle.tests_response_path if fixture_bundle else None,
                    stage_label=f"tests:#{task.issue_number}",
                )
                test_dir_resolved = _fresh_subdir(
                    output_dir / "tests",
                    str(task.issue_number),
                    lambda p: is_compatible_test_bundle(p, spec_dir=spec_dir_resolved, baseline_head_sha=baseline_sha),
                )
                if not (test_dir_resolved / "test_manifest.json").is_file():
                    tm = generate_tests(
                        repo=repo_root,
                        repo_index_path=active_index_path,
                        package=spec_dir_resolved,
                        provider=test_provider,
                        output=test_dir_resolved,
                        workspace_root=ws_root,
                        baseline_timeout=config.verify_timeout,
                        timeout_seconds=config.timeout_seconds,
                        max_output_tokens=config.max_output_tokens,
                        max_output_bytes=config.max_output_bytes,
                        max_request_bytes=config.max_request_bytes,
                        max_retries=config.max_retries,
                    )
                else:
                    tm = json.loads((test_dir_resolved / "test_manifest.json").read_text(encoding="utf-8"))
                task.test_bundle_dir = _safe_rel(test_dir_resolved, ws_root)
                task.test_function_count = int(tm.get("test_function_count", 0))
                task.stages["independent_test_generation"] = StageResult(
                    stage_name="independent_test_generation",
                    status="passed",
                    detail=f"Generated {task.test_function_count} independent pytest functions.",
                    artifact_paths=[task.test_bundle_dir],
                    metrics=_test_stage_metrics(tm),
                )
            except RepoForgeError as exc:
                task.state = "failed"
                task.rejection_reasons.append(f"independent_test_generation: {exc}")
                task.stages["independent_test_generation"] = StageResult(
                    stage_name="independent_test_generation",
                    status="failed",
                    detail=str(exc),
                )
                persist_checkpoint()
                continue
        else:
            tm = json.loads((test_dir_resolved / "test_manifest.json").read_text(encoding="utf-8"))
            task.test_function_count = int(tm.get("test_function_count", 0))
            task.stages["independent_test_generation"] = StageResult(
                stage_name="independent_test_generation",
                status="passed",
                detail=f"Reused verified compatible test bundle ({task.test_function_count} functions).",
                artifact_paths=[task.test_bundle_dir],
                metrics=_test_stage_metrics(tm),
            )

        # Stage 7: Reference Generation & Plan Binding
        try:
            existing_ref = (ws_root / task.reference_path) if (resumed and task.reference_path) else None
            if existing_ref is not None and existing_ref.is_file():
                ref_written_path = existing_ref
                ref_meta_existing = _read_optional_json_dict(ref_written_path.with_name("reference_metadata.json"))
                ref_patch_sha = str(
                    ref_meta_existing.get("reference_patch_sha256")
                    or hashlib.sha256(ref_written_path.read_bytes()).hexdigest()
                )
            else:
                ref_provider = build_stage_provider(
                    provider_id=config.provider_id,
                    model_id=config.model_id if config.execution_mode == "live" else f"{config.model_id}-reference",
                    execution_mode=config.execution_mode,
                    allow_live=config.allow_live,
                    fixture_response_path=fixture_bundle.reference_response_path if fixture_bundle else None,
                    stage_label=f"reference:#{task.issue_number}",
                )
                ref_dir = _fresh_subdir(
                    output_dir / "references",
                    f"{task.issue_number}-{spec_obj.generation_id}",
                    lambda p: False,
                )
                ref_out = ref_dir / "reference.json"
                _, ref_written_path, ref_patch_sha = generate_scoped_reference_input(
                    repo_root=repo_root,
                    baseline=before_snap,
                    modes=before_modes,
                    specification=spec_obj,
                    repo_index=repo_index,
                    provider=ref_provider,
                    out_path=ref_out,
                    workspace_root=ws_root,
                    protected_input_paths=protected_inputs,
                    allow_custom_output_dir=config.allow_custom_output_dir,
                    timeout_seconds=config.timeout_seconds,
                    max_output_tokens=config.max_output_tokens,
                    max_output_bytes=config.max_output_bytes,
                    max_request_bytes=config.max_request_bytes,
                    max_retries=config.max_retries,
                )
            task.reference_path = _safe_rel(ref_written_path, ws_root)
            ref_metrics = _reference_stage_metrics(ref_written_path.parent, ref_patch_sha=ref_patch_sha)

            plan_path = (
                config.verification_plans_by_issue.get(task.issue_number)
                or config.default_verification_plan_path
                or (fixture_bundle.verification_plan_path if fixture_bundle else None)
            )
            if plan_path is None or not plan_path.is_file():
                task.state = "awaiting_approval"
                task.approval_status = "awaiting_verification_plan"
                msg = (
                    f"Issue #{task.issue_number}: generated scoped reference "
                    f"(patch_sha={ref_patch_sha[:12]}); awaiting human-reviewed verification_plan.json."
                )
                if msg not in task.blockers:
                    task.blockers.append(msg)
                task.stages["reference_generation"] = StageResult(
                    stage_name="reference_generation",
                    status="awaiting_approval",
                    detail=msg,
                    artifact_paths=[task.reference_path],
                    metrics=ref_metrics,
                )
                persist_checkpoint()
                continue

            plan_path = plan_path.resolve()
            if plan_path not in protected_inputs:
                protected_inputs.append(plan_path)
            task.blockers = [b for b in task.blockers if "verification_plan.json" not in b]
            task.verification_plan_path = _safe_rel(plan_path, ws_root)
            task.stages["reference_generation"] = StageResult(
                stage_name="reference_generation",
                status="passed",
                detail=f"Scoped reference applied cleanly (patch_sha={ref_patch_sha[:12]}).",
                artifact_paths=[task.reference_path, task.verification_plan_path],
                metrics=ref_metrics,
            )
        except RepoForgeError as exc:
            task.state = "failed"
            task.rejection_reasons.append(f"reference_generation: {exc}")
            task.stages["reference_generation"] = StageResult(
                stage_name="reference_generation",
                status="failed",
                detail=str(exc),
            )
            persist_checkpoint()
            continue

        # Stage 8: Runtime Verification (NOP, Oracle, Regression, Constraints, Mutations, Integrity)
        ver_dir_resolved: Path | None = None
        ver_report: dict[str, Any] | None = None
        if resumed and task.verification_dir:
            cand_ver_dir = ws_root / task.verification_dir
            if is_compatible_verification(
                cand_ver_dir,
                spec_dir=spec_dir_resolved,
                test_dir=test_dir_resolved,
                baseline_head_sha=baseline_sha,
            ):
                ver_dir_resolved = cand_ver_dir
                ver_report = json.loads((ver_dir_resolved / "verification.json").read_text(encoding="utf-8"))

        if ver_dir_resolved is None:
            try:
                ver_dir_resolved = _fresh_subdir(
                    output_dir / "verification",
                    str(task.issue_number),
                    lambda p: is_compatible_verification(
                        p,
                        spec_dir=spec_dir_resolved,
                        test_dir=test_dir_resolved,
                        baseline_head_sha=baseline_sha,
                    ),
                )
                if not (ver_dir_resolved / "verification.json").is_file():
                    ver_report = verify_task(
                        repo=repo_root,
                        index_path=active_index_path,
                        package=spec_dir_resolved,
                        contract=contract_path,
                        test_bundle=test_dir_resolved,
                        authored_reference=ref_written_path,
                        plan_path=plan_path,
                        output=ver_dir_resolved,
                        workspace_root=ws_root,
                        timeout=config.verify_timeout,
                    )
                else:
                    ver_report = json.loads((ver_dir_resolved / "verification.json").read_text(encoding="utf-8"))
            except RepoForgeError as exc:
                task.state = "failed"
                task.rejection_reasons.append(f"runtime_verification: {exc}")
                task.stages["runtime_verification"] = StageResult(
                    stage_name="runtime_verification",
                    status="failed",
                    detail=str(exc),
                )
                persist_checkpoint()
                continue

        assert ver_report is not None
        task.verification_dir = _safe_rel(ver_dir_resolved, ws_root)
        metrics = _extract_verification_metrics(ver_report)
        task.verification_metrics = metrics
        if not metrics.runtime_verified:
            failed_gates = [g for g, ok in metrics.gates.items() if not ok]
            reason = f"Failed runtime gate(s): {failed_gates}"
            if metrics.failed_regression_cases:
                reason += f"; regressions={metrics.failed_regression_cases[:10]}"
            task.state = "failed"
            task.rejection_reasons.append(reason)
            task.stages["runtime_verification"] = StageResult(
                stage_name="runtime_verification",
                status="failed",
                detail=reason,
                artifact_paths=[task.verification_dir],
                metrics=metrics.model_dump(mode="json"),
            )
            persist_checkpoint()
            continue

        task.state = "passed"
        task.stages["runtime_verification"] = StageResult(
            stage_name="runtime_verification",
            status="passed",
            detail="All 6 verification gates passed (NOP, Oracle, regression, constraints, mutations, integrity).",
            artifact_paths=[task.verification_dir],
            metrics=metrics.model_dump(mode="json"),
        )

        # Stage 9: Benchmark Packaging
        try:
            vj_path = ver_dir_resolved / "verification.json"
            vj_sha = hashlib.sha256(vj_path.read_bytes()).hexdigest()
            req_path = (
                config.requirements_path.resolve()
                if config.requirements_path is not None
                else _build_default_requirements(
                    issue_number=task.issue_number,
                    verification_report=ver_report,
                    output_dir=output_dir,
                    repo_root=repo_root,
                    workspace_root=ws_root,
                    protected_input_paths=protected_inputs,
                    allow_custom_output_dir=config.allow_custom_output_dir,
                )
            )
            harbor_dir = _fresh_subdir(
                output_dir / "harbor" / spec_obj.task_id,
                spec_obj.generation_id,
                lambda p: is_compatible_harbor_package(
                    p, ver_dir=ver_dir_resolved, baseline_head_sha=baseline_sha
                )[0],
            )
            if not (harbor_dir / "manifest.json").is_file():
                manifest = package_task(
                    repo=repo_root,
                    package=spec_dir_resolved,
                    contract=contract_path,
                    test_bundle=test_dir_resolved,
                    evidence=ver_dir_resolved,
                    verification_sha256=vj_sha,
                    requirements_path=req_path,
                    index_file=active_index_path,
                    output=harbor_dir,
                    workspace_root=ws_root,
                )
            else:
                manifest = json.loads((harbor_dir / "manifest.json").read_text(encoding="utf-8"))

            task.harbor_package_dir = _safe_rel(harbor_dir, ws_root)
            task.harbor_package_sha256 = manifest.get("package_sha256")
            task.state = "packaged"
            task.stages["benchmark_packaging"] = StageResult(
                stage_name="benchmark_packaging",
                status="passed",
                detail=f"Exported Harbor bundle sha256={str(task.harbor_package_sha256)[:12]}.",
                artifact_paths=[task.harbor_package_dir],
                metrics={"line_endings_matched": manifest.get("reference_patch_line_endings_matched", False)},
            )
        except RepoForgeError as exc:
            task.state = "failed"
            task.rejection_reasons.append(f"benchmark_packaging: {exc}")
            task.stages["benchmark_packaging"] = StageResult(
                stage_name="benchmark_packaging",
                status="failed",
                detail=str(exc),
            )
        persist_checkpoint()

    # Final target integrity verification and Stage 10 consolidated reports
    after_snap, after_modes = capture_git_snapshot(repo_root)
    integrity = compare_git_snapshots(before_snap, after_snap, baseline_sha)
    enforce_integrity(integrity)
    if before_modes != after_modes:
        raise RepoForgeError("Target repository tracked file modes changed unexpectedly during factory run.")
    factory_state.integrity_verified = integrity.verified
    state_saved_path = persist_checkpoint()

    run_report, summary_report, md_report = build_factory_reports(
        factory_state,
        github_url=remote_url,
        integrity_status={
            **integrity.model_dump(mode="json"),
            "tracked_file_count": len(after_snap.file_hashes),
            "tracked_modes_unchanged": before_modes == after_modes,
        },
        readiness=readiness,
    )
    report_paths = write_factory_reports(
        run_report,
        summary_report,
        md_report,
        output_dir=output_dir,
        repo_root=repo_root,
        workspace_root=ws_root,
        protected_input_paths=protected_inputs,
        allow_custom_output_dir=config.allow_custom_output_dir,
    )
    return FactoryExecutionResult(
        state=factory_state,
        run_report=run_report,
        summary_report=summary_report,
        report_paths=report_paths,
        state_path=state_saved_path,
        readiness=readiness,
    )
