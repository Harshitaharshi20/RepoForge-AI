"""Strict Pydantic v2 data contracts for Phase 4.3 Task Specification Generation (v1.2.0)."""

from __future__ import annotations

import hashlib
import json
from typing import Any
from typing import Literal

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field

SCHEMA_VERSION = "1.2.0"
GENERATOR_VERSION = "1.2.0"
GENERATOR_ENGINE_MARKER = "repoforge-generate-v1"
SPEC_REVISION = "1"
PROMPT_VERSION = "gen-prompt-v1.2.0"
REPAIR_PROMPT_VERSION = "gen-repair-v1.0.0"
HISTORICAL_SCHEMA_VERSIONS = frozenset({"1.0.0", "1.1.0"})

GenerationDisposition = Literal[
    "approved_for_test_generation",
    "review_required",
    "rejected",
]
RepairFindingSource = Literal["machine_detected", "human_review"]
RequirementSourceKind = Literal[
    "directly_stated",
    "repository_derived",
    "inferred_design_suggestion",
    "human_approved_decision",
]
DecisionCategory = Literal[
    "behavioral",
    "compatibility",
    "implementation_constraint",
    "scope_guard",
]
VerificationMethod = Literal[
    "unit_test",
    "cli_test",
    "static_check",
    "diff_inspection",
]
CoverageStatus = Literal[
    "covered",
    "partial",
    "missing",
    "conflicting",
    "review_required",
]


def compute_sha256_canonical(payload: Any) -> str:
    """Compute a deterministic SHA-256 hex digest over canonical JSON data."""
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _legacy_decision_dump(dec: "HumanDesignDecision | dict[str, Any]") -> dict[str, Any]:
    raw = dec.model_dump(mode="json") if isinstance(dec, BaseModel) else dict(dec)
    return {
        "decision_id": raw["decision_id"],
        "statement": raw["statement"],
        "applies_to_requirement_ids": raw.get("applies_to_requirement_ids", []),
        "applies_to_question_ids": raw.get("applies_to_question_ids", []),
        "rationale": raw.get("rationale", ""),
        "approved_by": raw.get("approved_by", "human"),
    }


def compute_human_decision_fingerprint(
    candidate_id: str,
    baseline_head_sha: str,
    decisions: list[dict[str, Any]],
    *,
    schema_version: str = "1.1.0",
    specification_revision: str | None = None,
) -> str:
    """Bind human design decisions to canonical candidate, baseline, and (in 1.2.0) spec revision."""
    if schema_version == "1.2.0":
        return compute_sha256_canonical(
            {
                "schema_version": "1.2.0",
                "candidate_id": candidate_id,
                "baseline_head_sha": baseline_head_sha,
                "specification_revision": specification_revision or SPEC_REVISION,
                "decisions": decisions,
            }
        )
    return compute_sha256_canonical(
        {
            "candidate_id": candidate_id,
            "baseline_head_sha": baseline_head_sha,
            "decisions": decisions,
        }
    )


def compute_clause_provenance_fingerprint(
    *,
    candidate_id: str,
    baseline_head_sha: str,
    clause_id: str,
    decision_id: str,
    statement: str,
    decision_category: str,
    authorized_scope: list[str],
    behavioral_dimensions: list[str],
    required_verification_method: str,
    specification_revision: str,
    decision_set_fingerprint: str,
) -> str:
    """Compute immutable provenance fingerprint for a single StableContractClause."""
    return compute_sha256_canonical(
        {
            "candidate_id": candidate_id,
            "baseline_head_sha": baseline_head_sha,
            "clause_id": clause_id,
            "decision_id": decision_id,
            "statement": statement,
            "decision_category": decision_category,
            "authorized_scope": authorized_scope,
            "behavioral_dimensions": behavioral_dimensions,
            "required_verification_method": required_verification_method,
            "specification_revision": specification_revision,
            "decision_set_fingerprint": decision_set_fingerprint,
        }
    )


class HumanDesignDecision(BaseModel):
    """Explicit human-approved behavioral or constraint decision."""

    model_config = ConfigDict(extra="forbid")

    decision_id: str
    clause_id: str | None = None
    statement: str
    decision_category: DecisionCategory = "behavioral"
    authorized_scope: list[str] = Field(default_factory=list)
    behavioral_dimensions: list[str] = Field(default_factory=list)
    required_verification_method: VerificationMethod = "unit_test"
    specification_revision: str | None = None
    applies_to_requirement_ids: list[str] = Field(default_factory=list)
    applies_to_question_ids: list[str] = Field(default_factory=list)
    applies_to_assumption_topics: list[str] = Field(default_factory=list)
    rationale: str = ""
    approved_by: str = "human"


class HumanDesignDecisionsFile(BaseModel):
    """Versioned input binding human-approved decisions to a candidate baseline."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["1.0.0", "1.1.0", "1.2.0"] = "1.1.0"
    candidate_id: str
    baseline_head_sha: str
    specification_revision: str | None = None
    decisions: list[HumanDesignDecision] = Field(default_factory=list)
    decision_set_fingerprint: str


class StableContractClause(BaseModel):
    """Immutable canonical contract clause derived from verified human input."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    clause_id: str
    decision_id: str
    statement: str
    decision_category: DecisionCategory
    authorized_scope: list[str] = Field(default_factory=list)
    behavioral_dimensions: list[str] = Field(default_factory=list)
    required_verification_method: VerificationMethod
    specification_revision: str
    applies_to_requirement_ids: list[str] = Field(default_factory=list)
    applies_to_question_ids: list[str] = Field(default_factory=list)
    applies_to_assumption_topics: list[str] = Field(default_factory=list)
    provenance_fingerprint: str
    is_legacy_positional: bool = False
    approved_by: str = "human"


def build_human_design_decisions_file(
    *,
    candidate_id: str,
    baseline_head_sha: str,
    decisions: list[HumanDesignDecision],
    schema_version: Literal["1.0.0", "1.1.0", "1.2.0"] | None = None,
    specification_revision: str | None = None,
) -> HumanDesignDecisionsFile:
    """Safely construct and canonically fingerprint a HumanDesignDecisionsFile.

    Callers must only invoke this with explicit human-authored decisions;
    RepoForge never fabricates human approvals.
    """
    cid = candidate_id.strip()
    sha = baseline_head_sha.strip().lower()
    if not cid:
        raise ValueError("candidate_id must be non-empty.")
    if len(sha) != 40 or any(c not in "0123456789abcdef" for c in sha):
        raise ValueError("baseline_head_sha must be a 40-character hex commit SHA.")

    uses_v12 = schema_version == "1.2.0" or (
        schema_version is None
        and (
            specification_revision is not None
            or any(d.clause_id is not None or bool(d.authorized_scope) for d in decisions)
        )
    )
    resolved_ver: Literal["1.0.0", "1.1.0", "1.2.0"] = (
        "1.2.0" if uses_v12 else (schema_version or "1.1.0")
    )

    seen_ids: set[str] = set()
    seen_clauses: set[str] = set()
    for dec in decisions:
        did = dec.decision_id.strip()
        if not did or did in seen_ids:
            raise ValueError(f"Invalid or duplicate HumanDesignDecision decision_id: '{dec.decision_id}'.")
        seen_ids.add(did)
        if not dec.statement.strip():
            raise ValueError(f"HumanDesignDecision '{did}' requires a non-empty statement.")
        if resolved_ver == "1.2.0":
            cid_clause = (dec.clause_id or "").strip()
            if not cid_clause or cid_clause in seen_clauses:
                raise ValueError(
                    f"HumanDesignDecision '{did}' in schema 1.2.0 requires a unique non-empty clause_id."
                )
            seen_clauses.add(cid_clause)
            if not dec.authorized_scope:
                raise ValueError(
                    f"HumanDesignDecision '{did}' in schema 1.2.0 must declare non-empty authorized_scope."
                )
        else:
            if not dec.applies_to_requirement_ids:
                raise ValueError(
                    f"HumanDesignDecision '{did}' must explicitly bind non-empty applies_to_requirement_ids."
                )

    if resolved_ver == "1.2.0":
        spec_rev = (specification_revision or SPEC_REVISION).strip()
        if not spec_rev:
            raise ValueError("specification_revision must be non-empty for schema 1.2.0.")
        fp = compute_human_decision_fingerprint(
            cid,
            sha,
            [d.model_dump(mode="json") for d in decisions],
            schema_version="1.2.0",
            specification_revision=spec_rev,
        )
        return HumanDesignDecisionsFile(
            schema_version="1.2.0",
            candidate_id=cid,
            baseline_head_sha=sha,
            specification_revision=spec_rev,
            decisions=list(decisions),
            decision_set_fingerprint=fp,
        )

    legacy_dumps = [_legacy_decision_dump(d) for d in decisions]
    fp = compute_human_decision_fingerprint(
        cid,
        sha,
        legacy_dumps,
        schema_version=resolved_ver,
    )
    return HumanDesignDecisionsFile(
        schema_version=resolved_ver,
        candidate_id=cid,
        baseline_head_sha=sha,
        specification_revision=None,
        decisions=[HumanDesignDecision.model_validate(item) for item in legacy_dumps],
        decision_set_fingerprint=fp,
    )


def propose_v1_2_contract_migration(
    legacy_file: HumanDesignDecisionsFile,
    *,
    clause_specs: dict[str, dict[str, Any]],
    specification_revision: str = SPEC_REVISION,
) -> dict[str, Any]:
    """Produce an UNAPPROVED proposed v1.2.0 migration preview for human review."""
    migrated_clauses: list[dict[str, Any]] = []
    for dec in legacy_file.decisions:
        meta = clause_specs.get(dec.decision_id, {})
        clause_id = str(meta.get("clause_id") or f"CLAUSE-{dec.decision_id}")
        category = str(meta.get("decision_category") or "behavioral")
        auth_scope = list(meta.get("authorized_scope") or [dec.statement])
        dims = list(meta.get("behavioral_dimensions") or [])
        ver_method = str(meta.get("required_verification_method") or "unit_test")
        migrated_clauses.append(
            {
                "decision_id": dec.decision_id,
                "clause_id": clause_id,
                "statement": dec.statement,
                "decision_category": category,
                "authorized_scope": auth_scope,
                "behavioral_dimensions": dims,
                "required_verification_method": ver_method,
                "specification_revision": specification_revision,
                "legacy_applies_to_requirement_ids": list(dec.applies_to_requirement_ids),
                "applies_to_question_ids": list(dec.applies_to_question_ids),
                "applies_to_assumption_topics": list(meta.get("applies_to_assumption_topics") or []),
                "rationale": dec.rationale,
                "approved_by": dec.approved_by,
            }
        )
    return {
        "schema_version": "1.2.0",
        "approval_status": "proposed_migration_unapproved",
        "requires_human_authorization": True,
        "source_legacy_schema_version": legacy_file.schema_version,
        "source_legacy_fingerprint": legacy_file.decision_set_fingerprint,
        "candidate_id": legacy_file.candidate_id,
        "baseline_head_sha": legacy_file.baseline_head_sha,
        "specification_revision": specification_revision,
        "decisions": migrated_clauses,
    }


class ContextEvidenceItem(BaseModel):
    """Safe read-only snippet & assessment evidence bound to canonical repo coordinates."""

    evidence_id: str
    file_path: str
    line_start: int | None = None
    line_end: int | None = None
    symbol_name: str | None = None
    excerpt_fingerprint: str | None = None
    excerpt: str = ""
    evidence_type: str
    source_artifact_ref: str


class TruncatedContextItem(BaseModel):
    """Record of omitted or truncated context due to configurable context limits."""

    item_type: Literal["source_file", "test_file", "snippet", "assessment_item"]
    identifier: str
    reason: str
    is_critical: bool = False


class GenerationContextBundle(BaseModel):
    """Bounded, fingerprint-verified generation context passed to prompt builder."""

    candidate_id: str
    task_id: str
    owner: str
    repo: str
    baseline_head_sha: str
    prompt_version: str = PROMPT_VERSION
    context_fingerprint: str
    max_chars: int
    max_source_files: int
    max_test_files: int
    max_prompt_chars: int = 58_000
    max_request_bytes: int = 64_000
    total_context_chars: int
    original_issue_number: int
    original_issue_title: str
    original_issue_body: str
    original_issue_url: str
    issue_labels: list[str] = Field(default_factory=list)
    evidence_items: list[ContextEvidenceItem] = Field(default_factory=list)
    truncated_items: list[TruncatedContextItem] = Field(default_factory=list)
    unresolved_calls: list[str] = Field(default_factory=list)
    has_critical_omissions: bool = False
    api_signatures: list[str] = Field(default_factory=list)
    compatibility_constraints: list[str] = Field(default_factory=list)
    assessment_constraints: list[str] = Field(default_factory=list)
    human_approved_decisions: list[HumanDesignDecision] = Field(default_factory=list)
    stable_contract_clauses: list[StableContractClause] = Field(default_factory=list)
    human_decision_fingerprint: str | None = None
    human_decision_schema_version: str | None = None


class FunctionalRequirement(BaseModel):
    """Observable functional requirement with stable ID and explicit provenance kind."""

    model_config = ConfigDict(extra="forbid")

    req_id: str
    title: str
    description: str
    source_kind: RequirementSourceKind
    source_issue_excerpt: str | None = None
    source_evidence_ids: list[str] = Field(default_factory=list)
    human_decision_id: str | None = None
    human_decision_ids: list[str] = Field(default_factory=list)
    is_blocking: bool = False


class AcceptanceCriterion(BaseModel):
    """Observable verification criterion mapped back to functional requirements."""

    model_config = ConfigDict(extra="forbid")

    ac_id: str
    requirement_ids: list[str]
    criterion: str
    verification_type: VerificationMethod
    observable_outcome: str
    evidence_ids: list[str] = Field(default_factory=list)


class StructuredConstraintBinding(BaseModel):
    """Structured compatibility, implementation, or scope guard constraint bound to contract clauses."""

    model_config = ConfigDict(extra="forbid")

    constraint_id: str
    category: Literal["compatibility", "implementation_constraint", "scope_guard"]
    statement: str
    clause_ids: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    verification_method: VerificationMethod = "static_check"


class ConstraintVerificationPlan(BaseModel):
    """Non-test verification plan for architectural constraints and scope guards."""

    model_config = ConfigDict(extra="forbid")

    plan_id: str
    constraint_ids: list[str] = Field(default_factory=list)
    clause_ids: list[str] = Field(default_factory=list)
    verification_method: Literal["static_check", "diff_inspection"]
    inspection_target: str
    pass_condition: str


class RelevantFileSymbol(BaseModel):
    """Baseline file/symbol reference grounded to tracked source and Evidence ID."""

    model_config = ConfigDict(extra="forbid")

    file_path: str
    symbol_name: str | None = None
    line_start: int
    line_end: int
    role: str
    evidence_id: str


class TestScenarioPlan(BaseModel):
    """Independent test scenario derived from requirements and acceptance criteria."""

    model_config = ConfigDict(extra="forbid")

    scenario_id: str
    title: str
    requirement_ids: list[str]
    acceptance_criterion_ids: list[str]
    scenario_kind: Literal["feature", "edge_case", "regression", "compatibility"]
    verification_method: VerificationMethod = "unit_test"
    setup_summary: str
    expected_behavior: str


class ExplicitAssumption(BaseModel):
    """Explicit technical assumption declared in the specification."""

    model_config = ConfigDict(extra="forbid")

    assumption_id: str
    statement: str
    impact_if_wrong: str
    requires_human_confirmation: bool = True
    resolved_by_decision_ids: list[str] = Field(default_factory=list)


class ProposedDesignDecision(BaseModel):
    """Proposed or human-approved design choice kept distinct from issue text."""

    model_config = ConfigDict(extra="forbid")

    decision_id: str
    statement: str
    source_kind: Literal["inferred_design_suggestion", "human_approved_decision"] = (
        "inferred_design_suggestion"
    )
    rationale: str
    affected_requirements: list[str] = Field(default_factory=list)
    human_decision_id: str | None = None
    human_decision_ids: list[str] = Field(default_factory=list)
    approved_by_human: bool = False


class UnresolvedQuestion(BaseModel):
    """Material open question requiring clarification before test/code synthesis."""

    model_config = ConfigDict(extra="forbid")

    question_id: str
    question: str
    why_it_matters: str
    is_blocking: bool
    related_requirement_ids: list[str] = Field(default_factory=list)
    resolved_by_decision_ids: list[str] = Field(default_factory=list)


class GeneratedTaskDraft(BaseModel):
    """Strict schema expected back from the AI provider (never owns final disposition)."""

    model_config = ConfigDict(extra="forbid")

    task_title: str
    problem_statement: str
    functional_requirements: list[FunctionalRequirement]
    acceptance_criteria: list[AcceptanceCriterion]
    implementation_constraints: list[str] = Field(default_factory=list)
    compatibility_requirements: list[str] = Field(default_factory=list)
    non_goals: list[str]
    approved_constraint_bindings: list[StructuredConstraintBinding] = Field(default_factory=list)
    constraint_verification_plans: list[ConstraintVerificationPlan] = Field(default_factory=list)
    relevant_files_and_symbols: list[RelevantFileSymbol]
    test_scenarios: list[TestScenarioPlan]
    evidence_ids_used: list[str] = Field(default_factory=list)
    explicit_assumptions: list[ExplicitAssumption] = Field(default_factory=list)
    proposed_design_decisions: list[ProposedDesignDecision] = Field(default_factory=list)
    unresolved_questions: list[UnresolvedQuestion] = Field(default_factory=list)


class ContractClauseCoverage(BaseModel):
    """Per-clause traceability entry in the deterministic Contract Coverage Matrix."""

    clause_id: str
    decision_id: str
    decision_category: DecisionCategory
    required_verification_method: VerificationMethod
    referenced_requirements: list[str] = Field(default_factory=list)
    referenced_constraints: list[str] = Field(default_factory=list)
    referenced_acceptance_criteria: list[str] = Field(default_factory=list)
    referenced_test_scenarios: list[str] = Field(default_factory=list)
    referenced_verification_plans: list[str] = Field(default_factory=list)
    coverage_status: CoverageStatus
    missing_links: list[str] = Field(default_factory=list)
    conflict_warnings: list[str] = Field(default_factory=list)


class IssueProvenanceSummary(BaseModel):
    """Immutable upstream issue identity & manifest binding."""

    owner: str
    repo: str
    issue_number: int
    url: str
    original_title: str
    snapshot_fingerprints: list[str] = Field(default_factory=list)
    demand_manifest_fingerprints: list[str] = Field(default_factory=list)


class TaskSpecification(BaseModel):
    """Canonical validated Phase 4 Task Specification written to task_spec.json."""

    schema_version: str = SCHEMA_VERSION
    generator_version: str = GENERATOR_VERSION
    engine: Literal["repoforge-generate-v1"] = GENERATOR_ENGINE_MARKER
    task_id: str
    generation_id: str
    specification_revision: str = SPEC_REVISION
    candidate_id: str
    task_title: str
    owner: str
    repo: str
    baseline_head_sha: str
    issue_provenance: IssueProvenanceSummary
    source_assessment_version: str
    upstream_eligibility_outcome: str
    human_decision_fingerprint: str | None = None
    approved_contract_clauses: list[StableContractClause] = Field(default_factory=list)
    problem_statement: str
    functional_requirements: list[FunctionalRequirement] = Field(default_factory=list)
    acceptance_criteria: list[AcceptanceCriterion] = Field(default_factory=list)
    implementation_constraints: list[str] = Field(default_factory=list)
    compatibility_requirements: list[str] = Field(default_factory=list)
    non_goals: list[str] = Field(default_factory=list)
    approved_constraint_bindings: list[StructuredConstraintBinding] = Field(default_factory=list)
    constraint_verification_plans: list[ConstraintVerificationPlan] = Field(default_factory=list)
    relevant_files_and_symbols: list[RelevantFileSymbol] = Field(default_factory=list)
    test_scenarios: list[TestScenarioPlan] = Field(default_factory=list)
    evidence_references: list[ContextEvidenceItem] = Field(default_factory=list)
    explicit_assumptions: list[ExplicitAssumption] = Field(default_factory=list)
    proposed_design_decisions: list[ProposedDesignDecision] = Field(default_factory=list)
    unresolved_questions: list[UnresolvedQuestion] = Field(default_factory=list)
    contract_coverage_matrix: list[ContractClauseCoverage] = Field(default_factory=list)
    generation_status: GenerationDisposition
    status_reasons: list[str] = Field(default_factory=list)
    runtime_verified: Literal[False] = False
    validation_disclaimer: str = (
        "Static structural, traceability, and baseline-grounding validation only (runtime_verified=false); "
        "does not claim semantic entailment, semantic correctness, or runtime test passage."
    )


class AcceptanceCriteriaArtifact(BaseModel):
    """Standalone acceptance_criteria.json manifest."""

    schema_version: str = SCHEMA_VERSION
    engine: Literal["repoforge-generate-v1"] = GENERATOR_ENGINE_MARKER
    task_id: str
    generation_id: str
    candidate_id: str
    baseline_head_sha: str
    acceptance_criteria: list[AcceptanceCriterion] = Field(default_factory=list)


class TestPlanArtifact(BaseModel):
    """Standalone test_plan.json manifest."""

    schema_version: str = SCHEMA_VERSION
    engine: Literal["repoforge-generate-v1"] = GENERATOR_ENGINE_MARKER
    task_id: str
    generation_id: str
    candidate_id: str
    baseline_head_sha: str
    test_scenarios: list[TestScenarioPlan] = Field(default_factory=list)
    constraint_verification_plans: list[ConstraintVerificationPlan] = Field(default_factory=list)


class EvidenceArtifact(BaseModel):
    """Standalone evidence.json manifest."""

    schema_version: str = SCHEMA_VERSION
    engine: Literal["repoforge-generate-v1"] = GENERATOR_ENGINE_MARKER
    task_id: str
    generation_id: str
    candidate_id: str
    baseline_head_sha: str
    context_fingerprint: str
    evidence_references: list[ContextEvidenceItem] = Field(default_factory=list)
    truncated_items: list[TruncatedContextItem] = Field(default_factory=list)
    unresolved_calls: list[str] = Field(default_factory=list)


class ValidationCheckItem(BaseModel):
    """Single deterministic check result."""

    check_name: str
    passed: bool
    severity: Literal["info", "warning", "blocking", "error"]
    detail: str


class TaskValidationReport(BaseModel):
    """Deterministic validation report written to validation.json."""

    schema_version: str = SCHEMA_VERSION
    engine: Literal["repoforge-generate-v1"] = GENERATOR_ENGINE_MARKER
    task_id: str
    generation_id: str
    candidate_id: str
    baseline_head_sha: str
    structural_valid: bool
    reference_valid: bool
    excerpt_integrity_valid: bool
    scope_valid: bool
    structural_traceability_valid: bool = True
    human_authorization_valid: bool = True
    planned_verification_valid: bool = True
    unconnected_evidence_ids: list[str] = Field(default_factory=list)
    contract_coverage_matrix: list[ContractClauseCoverage] = Field(default_factory=list)
    semantic_support_warnings: list[str] = Field(default_factory=list)
    blocking_reasons: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    checks: list[ValidationCheckItem] = Field(default_factory=list)
    final_disposition: GenerationDisposition
    disposition_reasons: list[str] = Field(default_factory=list)
    runtime_verified: Literal[False] = False
    disclaimer: str = (
        "Deterministic structural traceability, reference integrity, planned verification linkage, "
        "and excerpt-presence checks do not establish semantic entailment, semantic correctness, or runtime verification."
    )


class ProviderFailureDiagnostic(BaseModel):
    """Bounded, credential-redacted diagnostic record for failed AI provider calls."""

    schema_version: str = SCHEMA_VERSION
    engine: Literal["repoforge-generate-v1"] = GENERATOR_ENGINE_MARKER
    failure_category: Literal[
        "output_truncated",
        "safety_blocked",
        "missing_candidate",
        "missing_finish_reason",
        "unexpected_finish_reason",
        "empty_response",
        "malformed_json",
        "invalid_response_structure",
        "oversized_response",
        "http_error",
        "transport_error",
    ]
    model_id: str
    provider_id: str
    max_output_tokens: int
    finish_reason: str | None = None
    response_incomplete: bool = False
    token_usage: dict[str, int] = Field(default_factory=dict)
    attempts: int = 1
    latency_ms: int = 0
    response_fingerprint: str | None = None
    redacted_raw_response_excerpt: str | None = None
    error_message: str
    runtime_verified: Literal[False] = False


class ProviderExecutionMetadata(BaseModel):
    """Run-specific execution metadata separated from canonical deterministic task content."""

    is_replay: bool = False
    latency_ms: int = 0
    token_usage: dict[str, int] = Field(default_factory=dict)
    attempts: int = 1
    finish_reason: str | None = None
    response_incomplete: bool = False
    source_replay_path: str | None = None
    mode_label: Literal["mock", "replay", "live"] = "mock"


class GenerationMetadata(BaseModel):
    """Reproducibility manifest written to generation_metadata.json."""

    schema_version: str = SCHEMA_VERSION
    generator_version: str = GENERATOR_VERSION
    engine: Literal["repoforge-generate-v1"] = GENERATOR_ENGINE_MARKER
    task_id: str
    generation_id: str
    specification_revision: str = SPEC_REVISION
    candidate_id: str
    baseline_head_sha: str
    prompt_version: str
    context_fingerprint: str
    input_artifact_fingerprints: dict[str, str] = Field(default_factory=dict)
    provider_id: str
    model_id: str
    generation_config: dict[str, Any] = Field(default_factory=dict)
    raw_context_chars: int = 0
    serialized_prompt_chars: int = 0
    serialized_request_bytes: int = 0
    recorded_response_fingerprint: str
    redacted_raw_response: str
    truncated_response: bool = False
    validation_passed: bool
    final_disposition: GenerationDisposition
    execution_metadata: ProviderExecutionMetadata
    reproducibility_note: str = (
        "Replay mode deterministically reproduces canonical task artifacts from the recorded response; "
        "repeated live LLM API calls are not guaranteed to return identical outputs."
    )
    runtime_verified: Literal[False] = False


class PackageCompletionMarker(BaseModel):
    """Completion marker written atomically last so interrupted writes are never treated as complete."""

    schema_version: str = SCHEMA_VERSION
    engine: Literal["repoforge-generate-v1"] = GENERATOR_ENGINE_MARKER
    task_id: str
    generation_id: str
    final_disposition: GenerationDisposition
    completed_files: list[str] = Field(default_factory=list)
    runtime_verified: Literal[False] = False


class GenerationResult(BaseModel):
    """Composite in-memory Phase 4 generation result."""

    context: GenerationContextBundle
    task_spec: TaskSpecification
    acceptance_artifact: AcceptanceCriteriaArtifact
    test_plan_artifact: TestPlanArtifact
    evidence_artifact: EvidenceArtifact
    validation_report: TaskValidationReport
    metadata: GenerationMetadata
    instruction_markdown: str


class RepairFinding(BaseModel):
    """Structured deficiency input driving validation-guided specification repair."""

    model_config = ConfigDict(extra="forbid")

    finding_id: str
    source_kind: RepairFindingSource
    clause_ids: list[str] = Field(default_factory=list)
    decision_ids: list[str] = Field(default_factory=list)
    target_ids: list[str] = Field(default_factory=list)
    category: str
    severity: Literal["error", "blocking", "warning", "review"] = "blocking"
    summary: str
    required_action: str


class HumanReviewFindingsFile(BaseModel):
    """Explicit human semantic review findings bound to a source task generation package."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["1.2.0"] = "1.2.0"
    task_id: str
    original_generation_id: str
    reviewer: str = "human"
    findings: list[RepairFinding] = Field(default_factory=list)


class RepairProvenance(BaseModel):
    """Tamper-evident provenance chain linking a proposed revision back to source generation and findings."""

    source_package_dir: str
    original_task_id: str
    original_generation_id: str
    original_schema_version: str
    original_disposition: GenerationDisposition
    original_response_fingerprint: str
    contract_fingerprint: str
    baseline_head_sha: str
    proposed_revision_id: str
    findings_fingerprint: str
    repair_prompt_fingerprint: str
    input_artifact_fingerprints: dict[str, str] = Field(default_factory=dict)


class RepairRequestArtifact(BaseModel):
    """Bounded, provenance-verified offline repair request manifest."""

    schema_version: str = SCHEMA_VERSION
    engine: Literal["repoforge-generate-v1"] = GENERATOR_ENGINE_MARKER
    repair_prompt_version: str = REPAIR_PROMPT_VERSION
    task_id: str
    candidate_id: str
    provider_id: str
    model_id: str
    max_output_tokens: int
    max_prompt_chars: int
    max_request_bytes: int
    original_response_chars: int
    serialized_prompt_chars: int
    serialized_request_bytes: int
    retained_clause_ids: list[str] = Field(default_factory=list)
    retained_evidence_ids: list[str] = Field(default_factory=list)
    omitted_background_evidence_ids: list[str] = Field(default_factory=list)
    machine_findings: list[RepairFinding] = Field(default_factory=list)
    human_findings: list[RepairFinding] = Field(default_factory=list)
    provenance: RepairProvenance
    system_prompt: str
    user_prompt: str
    runtime_verified: Literal[False] = False
