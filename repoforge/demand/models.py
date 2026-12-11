"""Pydantic v2 data schemas for Developer Demand Mining Engine v1 (Phase 2.1)."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any
from typing import Literal

from pydantic import BaseModel
from pydantic import Field

DemandCategory = Literal[
    "feature_request",
    "enhancement",
    "bug_fix",
    "documentation",
    "question",
    "maintenance",
    "ambiguous",
]

DemandDisposition = Literal["accepted", "review_required", "rejected"]
CollectionMode = Literal["issues", "search"]

_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def sanitize_untrusted_text(value: str | None) -> str:
    """Strip unsafe ASCII control characters from external untrusted issue text."""
    if not value:
        return ""
    normalized = value.replace("\r\n", "\n").replace("\r", "\n")
    return _CONTROL_CHAR_RE.sub("", normalized)


def compute_snapshot_fingerprint(
    owner: str,
    repo: str,
    raw_issues: list[dict[str, Any]],
) -> str:
    """Compute a deterministic SHA-256 fingerprint bound to repo identity and raw issues."""
    sorted_issues = sorted(
        raw_issues,
        key=lambda item: int(item.get("number", 0)),
    )
    canonical_payload = {
        "owner": owner.strip().lower(),
        "repo": repo.strip().lower(),
        "raw_issues": sorted_issues,
    }
    encoded = json.dumps(
        canonical_payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class RetrievalMetadata(BaseModel):
    """Non-deterministic collection metadata kept strictly inside github_snapshot.json."""

    retrieved_at: str
    api_base_url: str
    collection_mode: CollectionMode = "issues"
    state_filter: Literal["open", "closed", "all"]
    max_issues: int
    max_pages: int
    pages_fetched: int
    raw_items_received: int
    pull_requests_excluded: int
    authenticated: bool
    search_total_count: int | None = None
    search_incomplete_results: bool = False


class GitHubSnapshot(BaseModel):
    """Immutable raw GitHub issue snapshot with repo-bound SHA-256 fingerprint."""

    schema_version: str = "1.0.0"
    engine: Literal["repoforge-demand-snapshot-v1"] = "repoforge-demand-snapshot-v1"
    owner: str
    repo: str
    remote_url: str
    snapshot_fingerprint: str
    retrieval: RetrievalMetadata
    raw_issues: list[dict[str, Any]] = Field(default_factory=list)


class NormalizedIssue(BaseModel):
    """Normalized processing record derived from a raw non-PR GitHub issue."""

    issue_number: int
    url: str
    state: Literal["open", "closed"]
    title: str
    body: str = ""
    labels: list[str] = Field(default_factory=list)
    author_association: str | None = None
    comments_count: int = 0
    reactions_total: int = 0
    reactions_plus_one: int = 0
    created_at: str
    updated_at: str
    closed_at: str | None = None


class IssueProvenance(BaseModel):
    """Traceable provenance tying a demand record back to its source GitHub issue."""

    owner: str
    repo: str
    issue_number: int
    url: str
    original_title: str
    original_description: str
    labels: list[str] = Field(default_factory=list)
    state: Literal["open", "closed"]
    created_at: str
    updated_at: str
    snapshot_fingerprint: str
    temporal_scope_note: str = (
        "Issue state and timestamps reflect snapshot metadata at retrieval time, "
        "not historical state at the pinned repository baseline commit."
    )


class RepoContextProvenance(BaseModel):
    """Read-only Repository Intelligence Engine v1 context linked to demand records."""

    repo_name: str
    baseline_head_sha: str
    packages: list[str] = Field(default_factory=list)
    module_hints: list[str] = Field(default_factory=list)


class LabelAnalysis(BaseModel):
    """Repository-aware semantic categorization of issue labels."""

    intent_labels: list[str] = Field(default_factory=list)
    component_labels: list[str] = Field(default_factory=list)
    rejection_labels: list[str] = Field(default_factory=list)
    triage_labels: list[str] = Field(default_factory=list)
    unknown_labels: list[str] = Field(default_factory=list)


class DemandClassification(BaseModel):
    """Deterministic multi-signal classification separating intent from suitability."""

    category: DemandCategory
    confidence: float = Field(ge=0.0, le=1.0)
    evidence: list[str] = Field(default_factory=list)
    label_analysis: LabelAnalysis = Field(default_factory=LabelAnalysis)
    has_feature_signal: bool = False
    heuristic_disclaimer: str = (
        "Deterministic rule-based classification; heuristic confidence is a rule score, "
        "not a calibrated statistical probability."
    )


class ClassifierMetadata(BaseModel):
    """Versioning and reproducibility metadata for classification outputs."""

    classifier_version: str
    classification_strategy: str
    acceptance_threshold: float
    config_fingerprint: str
    snapshot_fingerprint: str
    baseline_head_sha: str


class DuplicateLink(BaseModel):
    """Preserved relationship to a duplicate or near-duplicate issue."""

    related_issue_number: int
    related_candidate_id: str
    relationship: Literal["exact_duplicate", "near_duplicate_title", "similar_text"]
    similarity_score: float = Field(ge=0.0, le=1.0)
    evidence: list[str] = Field(default_factory=list)


class DemandScoreBreakdown(BaseModel):
    """Transparent weighted demand score using only collected issue-level signals."""

    clarity: float = Field(ge=0.0, le=1.0)
    actionability: float = Field(ge=0.0, le=1.0)
    feature_relevance: float = Field(ge=0.0, le=1.0)
    classification_confidence: float = Field(ge=0.0, le=1.0)
    demand_signal: float = Field(ge=0.0, le=1.0)
    total_score: float = Field(ge=0.0, le=100.0)
    weights: dict[str, float]
    signals_collected_note: str = (
        "Scored using issue text, static RepoIndex symbol overlap, reactions, and total "
        "comments_count only; non-maintainer comment counts are not claimed."
    )
    popularity_disclaimer: str = (
        "Community reactions and comment counts are weak demand signals, "
        "not proof of technical validity or feasibility."
    )


class FeatureCandidate(BaseModel):
    """Accepted feature/enhancement candidate prepared for Engine 03."""

    candidate_id: str
    repo_provenance: RepoContextProvenance
    provenance: IssueProvenance
    classification: DemandClassification
    disposition: Literal["accepted"] = "accepted"
    disposition_reason: str = "accepted_feature_candidate"
    disposition_evidence: list[str] = Field(default_factory=list)
    is_duplicate: bool = False
    canonical_candidate_id: str | None = None
    duplicate_links: list[DuplicateLink] = Field(default_factory=list)
    score: DemandScoreBreakdown
    novelty_status: Literal["pending"] = "pending"
    feasibility_status: Literal["pending"] = "pending"


class ReviewRequiredRequirement(BaseModel):
    """Ambiguous, borderline, or uncertain-triage requirement preserved for human review."""

    candidate_id: str
    repo_provenance: RepoContextProvenance
    provenance: IssueProvenance
    classification: DemandClassification
    disposition: Literal["review_required"] = "review_required"
    disposition_reason: str
    disposition_evidence: list[str] = Field(default_factory=list)
    duplicate_links: list[DuplicateLink] = Field(default_factory=list)
    score: DemandScoreBreakdown
    novelty_status: Literal["pending"] = "pending"
    feasibility_status: Literal["pending"] = "pending"


class RejectedRequirement(BaseModel):
    """Excluded or rejected issue preserved for auditability."""

    candidate_id: str
    repo_provenance: RepoContextProvenance
    provenance: IssueProvenance
    classification: DemandClassification
    disposition: Literal["rejected"] = "rejected"
    rejection_reason: str
    disposition_evidence: list[str] = Field(default_factory=list)
    duplicate_links: list[DuplicateLink] = Field(default_factory=list)


class DemandSummary(BaseModel):
    """Deterministic summary counts reconciling intent categories and 3-way dispositions."""

    total_issues_processed: int
    pull_requests_excluded: int
    candidates_accepted: int
    requirements_review_required: int = 0
    requirements_rejected: int
    near_duplicate_links: int
    exact_duplicates_rejected: int
    category_counts: dict[str, int] = Field(default_factory=dict)
    disposition_counts: dict[str, int] = Field(default_factory=dict)


class CandidateManifest(BaseModel):
    """Deterministic manifest written to candidates.json."""

    schema_version: str = "2.1.0"
    engine: Literal["repoforge-demand-v1"] = "repoforge-demand-v1"
    owner: str
    repo: str
    repo_name: str
    baseline_head_sha: str
    snapshot_fingerprint: str
    classifier_metadata: ClassifierMetadata
    summary: DemandSummary
    candidates: list[FeatureCandidate] = Field(default_factory=list)


class ReviewRequiredManifest(BaseModel):
    """Deterministic manifest written to review_required.json."""

    schema_version: str = "2.1.0"
    engine: Literal["repoforge-demand-v1"] = "repoforge-demand-v1"
    owner: str
    repo: str
    repo_name: str
    baseline_head_sha: str
    snapshot_fingerprint: str
    classifier_metadata: ClassifierMetadata
    summary: DemandSummary
    review_required: list[ReviewRequiredRequirement] = Field(default_factory=list)


class RejectedManifest(BaseModel):
    """Deterministic manifest written to rejected.json."""

    schema_version: str = "2.1.0"
    engine: Literal["repoforge-demand-v1"] = "repoforge-demand-v1"
    owner: str
    repo: str
    repo_name: str
    baseline_head_sha: str
    snapshot_fingerprint: str
    classifier_metadata: ClassifierMetadata
    summary: DemandSummary
    rejected: list[RejectedRequirement] = Field(default_factory=list)


class DemandDiscoveryResult(BaseModel):
    """In-memory bundle returned by discover_demand."""

    snapshot: GitHubSnapshot | None = None
    candidate_manifest: CandidateManifest
    review_required_manifest: ReviewRequiredManifest
    rejected_manifest: RejectedManifest
    warnings: list[str] = Field(default_factory=list)
