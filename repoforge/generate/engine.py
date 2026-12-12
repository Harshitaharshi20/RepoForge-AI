"""Orchestrator for Phase 4 AI Task Specification Generator."""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

from repoforge.generate.context_builder import DEFAULT_MAX_CONTEXT_CHARS
from repoforge.generate.context_builder import DEFAULT_MAX_PROMPT_CHARS
from repoforge.generate.context_builder import DEFAULT_MAX_REQUEST_BYTES
from repoforge.generate.context_builder import DEFAULT_MAX_SOURCE_FILES
from repoforge.generate.context_builder import DEFAULT_MAX_TEST_FILES
from repoforge.generate.context_builder import build_generation_context
from repoforge.generate.errors import ContextBuildError
from repoforge.generate.errors import ReplayMismatchError
from repoforge.generate.gate import apply_quality_gate
from repoforge.generate.models import GENERATOR_VERSION
from repoforge.generate.models import PROMPT_VERSION
from repoforge.generate.models import SCHEMA_VERSION
from repoforge.generate.models import SPEC_REVISION
from repoforge.generate.models import AcceptanceCriteriaArtifact
from repoforge.generate.models import EvidenceArtifact
from repoforge.generate.models import GenerationMetadata
from repoforge.generate.models import GenerationResult
from repoforge.generate.models import IssueProvenanceSummary
from repoforge.generate.models import ProviderExecutionMetadata
from repoforge.generate.models import TaskSpecification
from repoforge.generate.models import TestPlanArtifact
from repoforge.generate.models import compute_sha256_canonical
from repoforge.generate.prompt_builder import build_generation_prompts
from repoforge.generate.provenance import load_and_verify_generation_inputs
from repoforge.generate.providers import AIProvider
from repoforge.generate.providers import DEFAULT_MAX_OUTPUT_BYTES
from repoforge.generate.providers import DEFAULT_MAX_OUTPUT_TOKENS
from repoforge.generate.providers import DEFAULT_MAX_RETRIES
from repoforge.generate.providers import DEFAULT_TIMEOUT_SECONDS
from repoforge.generate.providers import GeminiHTTPProvider
from repoforge.generate.providers import GenerationRequest
from repoforge.generate.providers import ReplayProvider
from repoforge.generate.providers import validate_max_output_tokens
from repoforge.generate.reporter import render_instruction_markdown
from repoforge.generate.validator import validate_generated_draft
from repoforge.intel.git_inspector import capture_git_snapshot
from repoforge.intel.git_inspector import compare_git_snapshots
from repoforge.intel.git_inspector import enforce_clean_baseline
from repoforge.intel.git_inspector import enforce_integrity
from repoforge.intel.git_inspector import validate_repo_directory


def compute_generation_id(
    *,
    task_id: str,
    baseline_head_sha: str,
    input_artifact_fingerprints: dict[str, str],
    prompt_version: str,
    provider_id: str,
    model_id: str,
    max_output_tokens: int = DEFAULT_MAX_OUTPUT_TOKENS,
) -> str:
    """Compute a stable generation identifier bound to baseline, inputs, prompt, model, and output budget."""
    digest = compute_sha256_canonical(
        {
            "task_id": task_id,
            "baseline_head_sha": baseline_head_sha.lower(),
            "input_artifact_fingerprints": input_artifact_fingerprints,
            "prompt_version": prompt_version,
            "schema_version": SCHEMA_VERSION,
            "generator_version": GENERATOR_VERSION,
            "specification_revision": SPEC_REVISION,
            "provider_id": provider_id,
            "model_id": model_id,
            "max_output_tokens": max_output_tokens,
        }
    )
    return digest[:12]


def prepare_generation_context(
    repo_path: str | Path,
    *,
    expected_head: str | None,
    candidate_id: str,
    repo_index_path: Path,
    snapshot_paths: Sequence[Path],
    eligible_path: Path,
    novelty_path: Path,
    feasibility_path: Path,
    impact_path: Path,
    review_required_path: Path | None = None,
    include_review_required: bool = False,
    demand_manifest_paths: Sequence[Path] = (),
    human_decisions_path: Path | None = None,
    max_chars: int = DEFAULT_MAX_CONTEXT_CHARS,
    max_source_files: int = DEFAULT_MAX_SOURCE_FILES,
    max_test_files: int = DEFAULT_MAX_TEST_FILES,
    max_prompt_chars: int = DEFAULT_MAX_PROMPT_CHARS,
    max_request_bytes: int = DEFAULT_MAX_REQUEST_BYTES,
):
    """Run read-only baseline integrity checks, input provenance cross-verification, and bounded context assembly."""
    resolved_repo = validate_repo_directory(Path(repo_path))
    before_snapshot, tracked_modes = capture_git_snapshot(resolved_repo)
    normalized_expected = enforce_clean_baseline(
        before_snapshot, expected_head=expected_head
    )
    baseline_sha = normalized_expected or before_snapshot.head_sha

    verified = load_and_verify_generation_inputs(
        repo_root=resolved_repo,
        expected_head_sha=baseline_sha,
        live_snapshot=before_snapshot,
        candidate_id=candidate_id,
        repo_index_path=repo_index_path,
        snapshot_paths=snapshot_paths,
        eligible_path=eligible_path,
        novelty_path=novelty_path,
        feasibility_path=feasibility_path,
        impact_path=impact_path,
        review_required_path=review_required_path,
        include_review_required=include_review_required,
        demand_manifest_paths=demand_manifest_paths,
        human_decisions_path=human_decisions_path,
    )
    context = build_generation_context(
        verified,
        tracked_modes=tracked_modes,
        max_chars=max_chars,
        max_source_files=max_source_files,
        max_test_files=max_test_files,
        max_prompt_chars=max_prompt_chars,
        max_request_bytes=max_request_bytes,
    )
    return resolved_repo, before_snapshot, verified, context


def generate_task_specification(
    repo_path: str | Path,
    *,
    expected_head: str | None,
    candidate_id: str,
    provider: AIProvider,
    repo_index_path: Path,
    snapshot_paths: Sequence[Path],
    eligible_path: Path,
    novelty_path: Path,
    feasibility_path: Path,
    impact_path: Path,
    review_required_path: Path | None = None,
    include_review_required: bool = False,
    demand_manifest_paths: Sequence[Path] = (),
    human_decisions_path: Path | None = None,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    max_retries: int = DEFAULT_MAX_RETRIES,
    max_output_tokens: int = DEFAULT_MAX_OUTPUT_TOKENS,
    max_output_bytes: int = DEFAULT_MAX_OUTPUT_BYTES,
    max_chars: int = DEFAULT_MAX_CONTEXT_CHARS,
    max_source_files: int = DEFAULT_MAX_SOURCE_FILES,
    max_test_files: int = DEFAULT_MAX_TEST_FILES,
    max_prompt_chars: int = DEFAULT_MAX_PROMPT_CHARS,
    max_request_bytes: int = DEFAULT_MAX_REQUEST_BYTES,
    prepared: tuple | None = None,
) -> GenerationResult:
    """Execute Phase 4 Task Specification generation, validation, quality gate, and integrity check."""
    validate_max_output_tokens(max_output_tokens)
    if prepared is not None:
        resolved_repo, before_snapshot, verified, context = prepared
    else:
        resolved_repo, before_snapshot, verified, context = prepare_generation_context(
            repo_path,
            expected_head=expected_head,
            candidate_id=candidate_id,
            repo_index_path=repo_index_path,
            snapshot_paths=snapshot_paths,
            eligible_path=eligible_path,
            novelty_path=novelty_path,
            feasibility_path=feasibility_path,
            impact_path=impact_path,
            review_required_path=review_required_path,
            include_review_required=include_review_required,
            demand_manifest_paths=demand_manifest_paths,
            human_decisions_path=human_decisions_path,
            max_chars=max_chars,
            max_source_files=max_source_files,
            max_test_files=max_test_files,
            max_prompt_chars=max_prompt_chars,
            max_request_bytes=max_request_bytes,
        )

    if isinstance(provider, ReplayProvider):
        rec_meta = provider.recorded_metadata
        if (
            rec_meta.schema_version != SCHEMA_VERSION
            or rec_meta.generator_version != GENERATOR_VERSION
            or rec_meta.prompt_version != PROMPT_VERSION
        ):
            raise ReplayMismatchError(
                f"Cross-version replay rejected: recorded ({rec_meta.schema_version}/{rec_meta.generator_version}/{rec_meta.prompt_version}) "
                f"!= current ({SCHEMA_VERSION}/{GENERATOR_VERSION}/{PROMPT_VERSION}). "
                "Exact historical replay requires matching historical implementation; use inspect_historical_package() for read-only inspection."
            )
        if rec_meta.input_artifact_fingerprints != verified.input_artifact_fingerprints:
            raise ReplayMismatchError(
                "Replay input_artifact_fingerprints mismatch: upstream artifacts have changed since recorded generation."
            )
        if rec_meta.baseline_head_sha.lower() != verified.baseline_head_sha.lower():
            raise ReplayMismatchError(
                f"Replay baseline_head_sha '{rec_meta.baseline_head_sha}' mismatches '{verified.baseline_head_sha}'."
            )

    generation_id = compute_generation_id(
        task_id=context.task_id,
        baseline_head_sha=verified.baseline_head_sha,
        input_artifact_fingerprints=verified.input_artifact_fingerprints,
        prompt_version=context.prompt_version,
        provider_id=provider.provider_id,
        model_id=provider.model_id,
        max_output_tokens=max_output_tokens,
    )

    system_prompt, user_prompt = build_generation_prompts(context)
    serialized_prompt_chars = len(system_prompt) + len(user_prompt)
    request = GenerationRequest(
        provider_id=provider.provider_id,
        model_id=provider.model_id,
        schema_version=SCHEMA_VERSION,
        generator_version=GENERATOR_VERSION,
        prompt_version=context.prompt_version,
        context_fingerprint=context.context_fingerprint,
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        response_schema={},
        timeout_seconds=timeout_seconds,
        max_retries=max_retries,
        max_output_tokens=max_output_tokens,
        max_output_bytes=max_output_bytes,
        max_request_bytes=context.max_request_bytes,
        temperature=0.0,
    )
    serialized_req_bytes = len(
        GeminiHTTPProvider(model_id=provider.model_id or "model-placeholder")._build_request_body(request)
    )
    if serialized_req_bytes > context.max_request_bytes:
        raise ContextBuildError(
            f"Serialized HTTP request payload ({serialized_req_bytes} bytes) exceeds max_request_bytes={context.max_request_bytes}."
        )

    response = provider.generate(request)

    draft, validation_report = validate_generated_draft(
        response.parsed_payload,
        verified=verified,
        context=context,
        task_id=context.task_id,
        generation_id=generation_id,
    )
    disposition, reasons = apply_quality_gate(
        draft,
        validation_report,
        verified=verified,
        context=context,
    )

    req = verified.requirement
    prov_summary = IssueProvenanceSummary(
        owner=req.owner,
        repo=req.repo,
        issue_number=req.issue_number,
        url=req.url,
        original_title=req.original_title,
        snapshot_fingerprints=sorted(
            {p.snapshot_fingerprint for p in req.source_provenances}
        ),
        demand_manifest_fingerprints=sorted(
            {p.classifier_config_fingerprint for p in req.source_provenances}
        ),
    )

    if draft is not None:
        task_spec = TaskSpecification(
            schema_version=SCHEMA_VERSION,
            generator_version=GENERATOR_VERSION,
            task_id=context.task_id,
            generation_id=generation_id,
            specification_revision=SPEC_REVISION,
            candidate_id=verified.candidate_id,
            task_title=draft.task_title,
            owner=req.owner,
            repo=req.repo,
            baseline_head_sha=verified.baseline_head_sha,
            issue_provenance=prov_summary,
            source_assessment_version=verified.source_assessment_version,
            upstream_eligibility_outcome=verified.decision.outcome,
            human_decision_fingerprint=verified.human_decision_fingerprint,
            approved_contract_clauses=context.stable_contract_clauses,
            problem_statement=draft.problem_statement,
            functional_requirements=draft.functional_requirements,
            acceptance_criteria=draft.acceptance_criteria,
            implementation_constraints=draft.implementation_constraints,
            compatibility_requirements=draft.compatibility_requirements,
            non_goals=draft.non_goals,
            approved_constraint_bindings=draft.approved_constraint_bindings,
            constraint_verification_plans=draft.constraint_verification_plans,
            relevant_files_and_symbols=sorted(
                draft.relevant_files_and_symbols,
                key=lambda r: (r.file_path, r.line_start, r.evidence_id),
            ),
            test_scenarios=draft.test_scenarios,
            evidence_references=context.evidence_items,
            explicit_assumptions=draft.explicit_assumptions,
            proposed_design_decisions=draft.proposed_design_decisions,
            unresolved_questions=draft.unresolved_questions,
            contract_coverage_matrix=validation_report.contract_coverage_matrix,
            generation_status=disposition,
            status_reasons=reasons,
        )
    else:
        task_spec = TaskSpecification(
            schema_version=SCHEMA_VERSION,
            generator_version=GENERATOR_VERSION,
            task_id=context.task_id,
            generation_id=generation_id,
            specification_revision=SPEC_REVISION,
            candidate_id=verified.candidate_id,
            task_title=f"[REJECTED DRAFT] {req.original_title}",
            owner=req.owner,
            repo=req.repo,
            baseline_head_sha=verified.baseline_head_sha,
            issue_provenance=prov_summary,
            source_assessment_version=verified.source_assessment_version,
            upstream_eligibility_outcome=verified.decision.outcome,
            human_decision_fingerprint=verified.human_decision_fingerprint,
            approved_contract_clauses=context.stable_contract_clauses,
            problem_statement="Draft failed strict schema validation; see validation.json.",
            evidence_references=context.evidence_items,
            contract_coverage_matrix=validation_report.contract_coverage_matrix,
            generation_status="rejected",
            status_reasons=reasons,
        )

    acceptance_artifact = AcceptanceCriteriaArtifact(
        task_id=context.task_id,
        generation_id=generation_id,
        candidate_id=verified.candidate_id,
        baseline_head_sha=verified.baseline_head_sha,
        acceptance_criteria=task_spec.acceptance_criteria,
    )
    test_plan_artifact = TestPlanArtifact(
        task_id=context.task_id,
        generation_id=generation_id,
        candidate_id=verified.candidate_id,
        baseline_head_sha=verified.baseline_head_sha,
        test_scenarios=task_spec.test_scenarios,
        constraint_verification_plans=task_spec.constraint_verification_plans,
    )
    evidence_artifact = EvidenceArtifact(
        task_id=context.task_id,
        generation_id=generation_id,
        candidate_id=verified.candidate_id,
        baseline_head_sha=verified.baseline_head_sha,
        context_fingerprint=context.context_fingerprint,
        evidence_references=context.evidence_items,
        truncated_items=context.truncated_items,
        unresolved_calls=context.unresolved_calls,
    )

    metadata = GenerationMetadata(
        task_id=context.task_id,
        generation_id=generation_id,
        specification_revision=SPEC_REVISION,
        candidate_id=verified.candidate_id,
        baseline_head_sha=verified.baseline_head_sha,
        prompt_version=context.prompt_version,
        context_fingerprint=context.context_fingerprint,
        input_artifact_fingerprints=verified.input_artifact_fingerprints,
        provider_id=response.provider_id,
        model_id=response.model_id,
        generation_config={
            "timeout_seconds": timeout_seconds,
            "max_retries": max_retries,
            "max_output_tokens": max_output_tokens,
            "max_output_bytes": max_output_bytes,
            "temperature": 0.0,
            "max_context_chars": context.max_chars,
            "max_source_files": context.max_source_files,
            "max_test_files": context.max_test_files,
            "max_prompt_chars": context.max_prompt_chars,
            "max_request_bytes": context.max_request_bytes,
        },
        raw_context_chars=context.total_context_chars,
        serialized_prompt_chars=serialized_prompt_chars,
        serialized_request_bytes=serialized_req_bytes,
        recorded_response_fingerprint=response.response_fingerprint,
        redacted_raw_response=response.raw_text,
        truncated_response=response.truncated_response,
        validation_passed=validation_report.structural_valid
        and validation_report.reference_valid
        and validation_report.excerpt_integrity_valid
        and validation_report.scope_valid
        and validation_report.structural_traceability_valid
        and validation_report.human_authorization_valid,
        final_disposition=disposition,
        execution_metadata=ProviderExecutionMetadata(
            is_replay=response.is_replay,
            latency_ms=response.latency_ms,
            token_usage=response.token_usage,
            attempts=response.attempts,
            finish_reason=response.finish_reason,
            response_incomplete=response.response_incomplete,
            source_replay_path=response.source_replay_path,
            mode_label=response.mode_label,
        ),
    )

    after_snapshot, _ = capture_git_snapshot(resolved_repo)
    integrity = compare_git_snapshots(
        before=before_snapshot,
        after=after_snapshot,
        expected_head=verified.baseline_head_sha,
    )
    enforce_integrity(integrity)

    res = GenerationResult(
        context=context,
        task_spec=task_spec,
        acceptance_artifact=acceptance_artifact,
        test_plan_artifact=test_plan_artifact,
        evidence_artifact=evidence_artifact,
        validation_report=validation_report,
        metadata=metadata,
        instruction_markdown="",
    )
    res.instruction_markdown = render_instruction_markdown(res)
    return res
