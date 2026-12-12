"""Pydantic v2 data contracts for Novelty & Feasibility Engine (Phase 3.1)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel
from pydantic import Field

SCHEMA_VERSION = "1.1.0"
ASSESSMENT_VERSION = "1.1.0"
ASSESSMENT_STRATEGY = "deterministic-structural-novelty-feasibility-v1.1"
ASSESS_ENGINE_MARKER = "repoforge-assess-v1"

NoveltyStatus = Literal[
    "novel",
    "partially_implemented",
    "already_implemented",
    "uncertain",
]
FeasibilityStatus = Literal[
    "feasible",
    "conditional",
    "infeasible",
    "uncertain",
]
FeatureScope = Literal[
    "new_feature",
    "enhancement",
    "bug_fix",
    "documentation",
    "maintenance",
    "uncertain",
]
EligibilityOutcome = Literal["eligible", "review_required", "excluded"]

EvidenceType = Literal[
    "source_symbol_match",
    "source_parameter_match",
    "ast_behavior_pattern",
    "ast_explicit_rejection",
    "envvar_read",
    "test_assertion",
    "typing_assertion",
    "doc_reference",
    "changelog_issue_ref",
    "alias_candidate",
    "missing_symbol_or_hook",
]

EvidenceRelationship = Literal[
    "implements_requested",
    "missing_in_target",
    "explicitly_blocks",
    "contradicts_request",
    "related_partial",
    "constraint_conflict",
    "uncorroborated_reference",
]


class SourceManifestRef(BaseModel):
    """Traceable origin record binding a candidate to a verified demand snapshot/manifest."""

    manifest_kind: Literal["candidates", "review_required"]
    snapshot_fingerprint: str
    classifier_version: str
    classifier_config_fingerprint: str
    original_disposition: Literal["accepted", "review_required"]
    original_category: str
    original_confidence: float = Field(ge=0.0, le=1.0)
    issue_state_at_retrieval: Literal["open", "closed"]
    updated_at: str
    demand_score: float = Field(ge=0.0, le=100.0)


class RequirementBehavior(BaseModel):
    """Individual requested or constrained behavior extracted from an issue."""

    behavior_id: str
    kind: Literal["requested_behavior", "explicit_constraint", "ambiguous_clause"]
    source_kind: Literal["directly_stated", "inferred_suggestion"]
    statement: str
    referenced_identifiers: list[str] = Field(default_factory=list)


class RequirementAnalysis(BaseModel):
    """Structured behavioral extraction preserving original developer requirement."""

    candidate_id: str
    owner: str
    repo: str
    issue_number: int
    url: str
    original_title: str
    original_description: str
    labels: list[str] = Field(default_factory=list)
    requested_apis: list[str] = Field(default_factory=list)
    requested_parameters: list[str] = Field(default_factory=list)
    example_parameters: list[str] = Field(default_factory=list)
    requested_envvars: list[str] = Field(default_factory=list)
    requested_cli_flags: list[str] = Field(default_factory=list)
    requested_placeholders: list[str] = Field(default_factory=list)
    behaviors: list[RequirementBehavior] = Field(default_factory=list)
    explicit_constraints: list[str] = Field(default_factory=list)
    ambiguous_requirements: list[str] = Field(default_factory=list)
    unresolved_design_choices: list[str] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)
    has_conflicting_snapshots: bool = False
    snapshot_conflict_notes: list[str] = Field(default_factory=list)
    source_provenances: list[SourceManifestRef] = Field(default_factory=list)


class NoveltyEvidence(BaseModel):
    """Traceable read-only baseline evidence supporting or refuting novelty."""

    evidence_type: EvidenceType
    file_path: str
    line_start: int | None = None
    line_end: int | None = None
    symbol_name: str | None = None
    observed_behavior: str = ""
    relationship_to_request: EvidenceRelationship = "missing_in_target"
    snippet_summary: str
    supports_status: NoveltyStatus
    weight: float = Field(ge=0.0, le=1.0)
    uncertainty_note: str | None = None
    is_docstring_constraint: bool = False
    constraint_subject: str | None = None


class BehaviorNoveltyResult(BaseModel):
    """Novelty judgment for a single extracted behavioral item."""

    behavior_id: str
    statement: str
    status: NoveltyStatus
    supporting_evidence_types: list[EvidenceType] = Field(default_factory=list)
    note: str


class NoveltyAssessment(BaseModel):
    """Evidence-backed novelty verdict at the pinned baseline commit."""

    candidate_id: str
    issue_number: int
    baseline_head_sha: str
    novelty_status: NoveltyStatus
    assessment_score: float = Field(ge=0.0, le=1.0)
    confidence_disclaimer: str = (
        "Heuristic uncalibrated assessment score reflecting static evidence balance, "
        "not a statistical probability."
    )
    temporal_baseline_note: str = (
        "Assessment reflects tracked files at the pinned baseline commit; GitHub issue "
        "state at retrieval does not determine novelty. Static AST inspection does not prove "
        "arbitrary semantic equivalence."
    )
    behavior_assessments: list[BehaviorNoveltyResult] = Field(default_factory=list)
    evidence: list[NoveltyEvidence] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)
    rationale: str


class CompatibilityRisk(BaseModel):
    """Identified backward-compatibility, contract, or test-invariant risk."""

    risk_category: Literal[
        "existing_test_invariant",
        "public_api_contract",
        "behavioral_default_change",
        "scope_ambiguity",
        "dependency_or_python_version",
        "platform_portability",
    ]
    severity: Literal["low", "medium", "high"]
    file_path: str | None = None
    line_number: int | None = None
    affected_symbol_or_test: str
    description: str


class TestabilityAssessment(BaseModel):
    """Static assessment of deterministic automated testability."""

    is_offline_testable: bool
    requires_external_binary: bool = False
    requires_platform_specific_guards: bool = False
    external_dependencies_detected: list[str] = Field(default_factory=list)
    related_test_files: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class SourceImpactAssessment(BaseModel):
    """Static source-module and test impact estimation at the pinned baseline."""

    candidate_id: str
    issue_number: int
    affected_modules: list[str] = Field(default_factory=list)
    affected_files: list[str] = Field(default_factory=list)
    affected_symbols: list[str] = Field(default_factory=list)
    existing_related_tests: list[str] = Field(default_factory=list)
    existing_typing_tests: list[str] = Field(default_factory=list)
    estimated_scope: Literal["small", "medium", "large"]
    dependency_impact: Literal[
        "none", "internal_only", "external_binary", "new_package_risk"
    ]
    independent_baseline_implementable: bool
    heuristic_test_disclaimer: str = (
        "Related tests reflect static RepoIndex heuristics and identifier inspection, "
        "not runtime test coverage."
    )


class FeasibilityAssessment(BaseModel):
    """Static feasibility and feature-scope evaluation."""

    candidate_id: str
    issue_number: int
    baseline_head_sha: str
    feasibility_status: FeasibilityStatus
    feature_scope: FeatureScope
    requirement_clarity: float = Field(ge=0.0, le=1.0)
    assessment_score: float = Field(ge=0.0, le=1.0)
    is_static_estimate: Literal[True] = True
    runtime_verified: Literal[False] = False
    static_estimate_disclaimer: str = (
        "Static feasibility estimate only (runtime_verified=false); does not claim "
        "passing tests or verified reference implementation."
    )
    platform_constraints: list[str] = Field(default_factory=list)
    compatibility_risks: list[CompatibilityRisk] = Field(default_factory=list)
    testability: TestabilityAssessment
    uncertainties: list[str] = Field(default_factory=list)
    rationale: str


class DiversityProfile(BaseModel):
    """Multi-axis characterization used to evaluate variation across tasks."""

    candidate_id: str
    functional_domain: str
    affected_modules: list[str] = Field(default_factory=list)
    public_api_surface: str
    implementation_pattern: str
    testing_requirements: str
    complexity_tier: Literal["small", "medium", "large"]
    compatibility_risk_tier: Literal["low", "medium", "high"]


class DiversityRelationship(BaseModel):
    """Pairwise relationship distinguishing behavioral overlap from shared infra."""

    candidate_a: str
    candidate_b: str
    relationship_type: Literal["behavioral_overlap", "shared_infrastructure_only"]
    shared_modules: list[str] = Field(default_factory=list)
    shared_domain: bool = False
    similarity_score: float = Field(ge=0.0, le=1.0)
    note: str


class EligibilityDecision(BaseModel):
    """Final Phase 3 eligibility disposition reconciling provenance, novelty, and feasibility."""

    candidate_id: str
    issue_number: int
    url: str
    original_title: str
    baseline_head_sha: str
    outcome: EligibilityOutcome
    novelty_status: NoveltyStatus
    feasibility_status: FeasibilityStatus
    feature_scope: FeatureScope
    proposed_scope_refinement: str | None = None
    decision_reasons: list[str] = Field(default_factory=list)
    source_evidence_refs: list[str] = Field(default_factory=list)
    relevant_tests: list[str] = Field(default_factory=list)
    compatibility_risks: list[str] = Field(default_factory=list)
    diversity_profile: DiversityProfile
    diversity_rank: int | None = None
    overlap_candidate_ids: list[str] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)
    source_provenances: list[SourceManifestRef] = Field(default_factory=list)


class AssessmentMetadata(BaseModel):
    """Deterministic metadata and reproducibility configuration."""

    schema_version: str = SCHEMA_VERSION
    assessment_version: str = ASSESSMENT_VERSION
    assessment_strategy: str = ASSESSMENT_STRATEGY
    config_fingerprint: str
    owner: str
    repo: str
    repo_name: str
    baseline_head_sha: str
    source_snapshot_fingerprints: list[str] = Field(default_factory=list)
    included_review_required_inputs: bool = False
    incomplete_inspection_warnings: list[str] = Field(default_factory=list)


class AssessmentSummary(BaseModel):
    """Reconciled Phase 3 summary counts across all evaluated unique candidates."""

    total_raw_records_loaded: int
    total_unique_candidates: int
    cross_snapshot_duplicates_merged: int
    conflicting_snapshot_candidates: int
    eligible_count: int
    review_required_count: int
    excluded_count: int
    novelty_counts: dict[str, int] = Field(default_factory=dict)
    feasibility_counts: dict[str, int] = Field(default_factory=dict)
    feature_scope_counts: dict[str, int] = Field(default_factory=dict)
    outcome_counts: dict[str, int] = Field(default_factory=dict)


class NoveltyAssessmentsManifest(BaseModel):
    """Manifest written to artifacts/assessment/novelty_assessments.json."""

    schema_version: str = SCHEMA_VERSION
    engine: Literal["repoforge-assess-v1"] = ASSESS_ENGINE_MARKER
    metadata: AssessmentMetadata
    summary: AssessmentSummary
    requirements: list[RequirementAnalysis] = Field(default_factory=list)
    assessments: list[NoveltyAssessment] = Field(default_factory=list)


class FeasibilityAssessmentsManifest(BaseModel):
    """Manifest written to artifacts/assessment/feasibility_assessments.json."""

    schema_version: str = SCHEMA_VERSION
    engine: Literal["repoforge-assess-v1"] = ASSESS_ENGINE_MARKER
    metadata: AssessmentMetadata
    summary: AssessmentSummary
    assessments: list[FeasibilityAssessment] = Field(default_factory=list)


class ImpactAnalysisManifest(BaseModel):
    """Manifest written to artifacts/assessment/impact_analysis.json."""

    schema_version: str = SCHEMA_VERSION
    engine: Literal["repoforge-assess-v1"] = ASSESS_ENGINE_MARKER
    metadata: AssessmentMetadata
    summary: AssessmentSummary
    impacts: list[SourceImpactAssessment] = Field(default_factory=list)
    diversity_profiles: list[DiversityProfile] = Field(default_factory=list)
    diversity_relationships: list[DiversityRelationship] = Field(default_factory=list)


class EligibleCandidatesManifest(BaseModel):
    """Manifest written to artifacts/assessment/eligible_candidates.json."""

    schema_version: str = SCHEMA_VERSION
    engine: Literal["repoforge-assess-v1"] = ASSESS_ENGINE_MARKER
    metadata: AssessmentMetadata
    summary: AssessmentSummary
    decisions: list[EligibilityDecision] = Field(default_factory=list)


class ReviewRequiredAssessmentManifest(BaseModel):
    """Manifest written to artifacts/assessment/review_required.json."""

    schema_version: str = SCHEMA_VERSION
    engine: Literal["repoforge-assess-v1"] = ASSESS_ENGINE_MARKER
    metadata: AssessmentMetadata
    summary: AssessmentSummary
    decisions: list[EligibilityDecision] = Field(default_factory=list)


class ExcludedCandidatesManifest(BaseModel):
    """Manifest written to artifacts/assessment/excluded_candidates.json."""

    schema_version: str = SCHEMA_VERSION
    engine: Literal["repoforge-assess-v1"] = ASSESS_ENGINE_MARKER
    metadata: AssessmentMetadata
    summary: AssessmentSummary
    decisions: list[EligibilityDecision] = Field(default_factory=list)


class AssessmentResult(BaseModel):
    """In-memory composite result returned by run_assessment."""

    novelty_manifest: NoveltyAssessmentsManifest
    feasibility_manifest: FeasibilityAssessmentsManifest
    impact_manifest: ImpactAnalysisManifest
    eligible_manifest: EligibleCandidatesManifest
    review_manifest: ReviewRequiredAssessmentManifest
    excluded_manifest: ExcludedCandidatesManifest
