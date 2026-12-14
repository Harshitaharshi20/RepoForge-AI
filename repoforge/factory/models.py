"""Pydantic v2 data contracts for the unified RepoForge automated task factory."""

from __future__ import annotations

from typing import Any
from typing import Literal

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field

FACTORY_SCHEMA_VERSION = "1.0.0"
FACTORY_VERSION = "1.0.0"
FACTORY_ENGINE_MARKER = "repoforge-factory-v1"

TaskLifecycleState = Literal[
    "pending",
    "running",
    "awaiting_approval",
    "passed",
    "failed",
    "blocked",
    "packaged",
]
ExecutionMode = Literal["offline_fixture", "replay", "live"]
StageStatus = Literal["passed", "failed", "skipped", "blocked", "awaiting_approval"]


class StageResult(BaseModel):
    """Structured result recorded for one pipeline stage of a candidate task."""

    model_config = ConfigDict(extra="forbid")

    stage_name: str
    status: StageStatus
    detail: str
    artifact_paths: list[str] = Field(default_factory=list)
    metrics: dict[str, Any] = Field(default_factory=dict)


class ProviderReadinessReport(BaseModel):
    """Readiness evaluation for AI generation providers without exposing secrets."""

    model_config = ConfigDict(extra="forbid")

    provider_id: str
    model_id: str
    execution_mode: ExecutionMode
    ready: bool
    requires_network: bool
    credential_env_var: str | None = None
    credential_present: bool = False
    blocking_reason: str | None = None


class CandidateProvenanceSummary(BaseModel):
    """Provenance and discovery/assessment lineage bound to one candidate."""

    model_config = ConfigDict(extra="forbid")

    candidate_id: str
    issue_number: int
    url: str
    title: str
    demand_disposition: str | None = None
    demand_score: float | None = None
    assessment_outcome: str
    novelty_status: str
    feasibility_status: str
    snapshot_fingerprints: list[str] = Field(default_factory=list)


class VerificationMetricsSummary(BaseModel):
    """Executable verification outcomes recorded for a candidate."""

    model_config = ConfigDict(extra="forbid")

    runtime_verified: bool
    gates: dict[str, bool] = Field(default_factory=dict)
    nop_summary: str | None = None
    oracle_summary: str | None = None
    regression_baseline_summary: str | None = None
    regression_reference_summary: str | None = None
    mutation_count: int = 0
    mutations_killed: int = 0
    failed_regression_cases: list[str] = Field(default_factory=list)


class CandidateTaskState(BaseModel):
    """Persistent state and evidence links for one candidate across factory stages."""

    model_config = ConfigDict(extra="forbid")

    candidate_id: str
    issue_number: int
    url: str
    title: str
    state: TaskLifecycleState = "pending"
    provenance: CandidateProvenanceSummary | None = None
    stages: dict[str, StageResult] = Field(default_factory=dict)
    approval_status: str = "pending"
    contract_path: str | None = None
    contract_fingerprint: str | None = None
    specification_dir: str | None = None
    generation_id: str | None = None
    generation_disposition: str | None = None
    test_bundle_dir: str | None = None
    test_function_count: int | None = None
    reference_path: str | None = None
    verification_plan_path: str | None = None
    verification_dir: str | None = None
    verification_metrics: VerificationMetricsSummary | None = None
    harbor_package_dir: str | None = None
    harbor_package_sha256: str | None = None
    rejection_reasons: list[str] = Field(default_factory=list)
    blockers: list[str] = Field(default_factory=list)


class FactoryState(BaseModel):
    """Persisted checkpoint of an incremental factory run for safe resume."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = FACTORY_SCHEMA_VERSION
    factory_version: str = FACTORY_VERSION
    engine: Literal["repoforge-factory-v1"] = FACTORY_ENGINE_MARKER
    run_id: str
    owner: str
    repo: str
    baseline_head_sha: str
    requested_count: int | None = None
    provider_id: str
    model_id: str
    execution_mode: ExecutionMode
    resumed_from_existing: bool = False
    integrity_verified: bool = True
    repo_index_path: str
    snapshot_paths: list[str] = Field(default_factory=list)
    demand_manifest_paths: list[str] = Field(default_factory=list)
    assessment_dir: str
    tasks: list[CandidateTaskState] = Field(default_factory=list)
    remaining_blockers: list[str] = Field(default_factory=list)


class FactoryRunReport(BaseModel):
    """Complete machine-readable factory run manifest (`factory_run.json`)."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = FACTORY_SCHEMA_VERSION
    factory_version: str = FACTORY_VERSION
    engine: Literal["repoforge-factory-v1"] = FACTORY_ENGINE_MARKER
    run_id: str
    repository: dict[str, str]
    baseline_commit: str
    provider_and_mode: ProviderReadinessReport
    integrity_status: dict[str, Any]
    counts: dict[str, int]
    tasks: list[CandidateTaskState]
    remaining_blockers: list[str] = Field(default_factory=list)


class FactorySummaryReport(BaseModel):
    """Compact summary report for dashboard and CLI reporting (`factory_summary.json`)."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = FACTORY_SCHEMA_VERSION
    factory_version: str = FACTORY_VERSION
    engine: Literal["repoforge-factory-v1"] = FACTORY_ENGINE_MARKER
    run_id: str
    repository: dict[str, str]
    baseline_commit: str
    provider_id: str
    model_id: str
    execution_mode: ExecutionMode
    integrity_verified: bool
    requested_count: int | None = None
    state_counts: dict[str, int]
    packaged_packages: list[dict[str, Any]] = Field(default_factory=list)
    rejected_candidates: list[dict[str, Any]] = Field(default_factory=list)
    awaiting_approval_candidates: list[dict[str, Any]] = Field(default_factory=list)
    failed_tasks: list[dict[str, Any]] = Field(default_factory=list)
    blocked_tasks: list[dict[str, Any]] = Field(default_factory=list)
    remaining_blockers: list[str] = Field(default_factory=list)
