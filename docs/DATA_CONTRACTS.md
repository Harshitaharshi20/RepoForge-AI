# RepoForge AI — Data Contracts

All persisted JSON artifacts are backed by Pydantic v2 models with deterministic field ordering and explicit schema/engine identifiers.

---

## 1. Engine 01 Contract: `RepoIndex` (`IMPLEMENTED`, `VERIFIED`)

- **Artifact**: `artifacts/repo_index.json`
- **Source Model**: `RepoIndex` in [repoforge/intel/models.py](../repoforge/intel/models.py#L221-L241)
- **Identifiers**: `schema_version = "1.0.0"`, `engine = "repoforge-intel-v1"`

| Top-Level Field | Type | Description |
| --- | --- | --- |
| `repo_name`, `repo_root` | `str` | Package/repo name and resolved POSIX host path |
| `coverage_disclaimer` | `str` | Explicit disclaimer that mappings are static heuristics |
| `integrity` | `IntegrityVerification` | `before` & `after` `GitStateSnapshot`, `IntegrityDiff`, `expected_head` check |
| `config` | `ProjectConfig` | Parsed `pyproject.toml` metadata, layout (`src`/`flat`/`unknown`), paths, warnings |
| `packages` | `list[str]` | Sorted top-level tracked Python packages |
| `modules` | `list[ModuleNode]` | Sorted modules with line counts, symbols, `__all__`, `__getattr__`, imports |
| `import_graph` | `list[ImportEdge]` | Directed internal imports (`is_relative`, `is_type_checking`, `lineno`) |
| `tests` | `list[TestFileInfo]` | Classified test files (`pytest`, `conftest`, `typing_check`, `helper`) & test cases |
| `test_mappings` | `list[TestTargetMapping]` | Heuristic mappings with `mapping_method`, `confidence`, `supporting_evidence`, `is_runtime_coverage: false` |
| `parse_errors`, `warnings` | `list[...]` | Recorded syntax/read errors and path/symlink warnings |
| `summary` | `IndexSummary` | Deterministic aggregate counts and `unmapped_source_modules` |

---

## 2. Engine 02 Contracts (`IMPLEMENTED`, `VERIFIED`)

Defined in [repoforge/demand/models.py](../repoforge/demand/models.py) and [02_DEMAND_MINING.md](engines/02_DEMAND_MINING.md):

| Artifact | Engine Marker | Deterministic Across Replay? | Key Contract Guarantees |
| --- | --- | --- | --- |
| `artifacts/demand/github_snapshot.json` | `repoforge-demand-snapshot-v1` | Snapshot payload is immutable once saved | Separates `retrieved_at` from canonical `raw_issues`; binds `snapshot_fingerprint` to `owner`, `repo`, and canonical raw records; records `collection_mode`, `search_total_count`, `search_incomplete_results` |
| `artifacts/demand/candidates.json` | `repoforge-demand-v1` (`schema_version = "2.1.0"`) | **Yes** (no `retrieved_at` inside candidate records) | `ClassifierMetadata`, `disposition="accepted"`, stable `candidate_id`, `IssueProvenance`, `DemandClassification` (`LabelAnalysis`), `DuplicateLink`s, `DemandScoreBreakdown`, `novelty_status="pending"`, `feasibility_status="pending"` |
| `artifacts/demand/review_required.json` | `repoforge-demand-v1` (`schema_version = "2.1.0"`) | **Yes** | `ClassifierMetadata`, `disposition="review_required"` with `disposition_reason`, `disposition_evidence`, `DemandScoreBreakdown`, `novelty_status="pending"`, `feasibility_status="pending"` for borderline/conflicted/triage items |
| `artifacts/demand/rejected.json` | `repoforge-demand-v1` (`schema_version = "2.1.0"`) | **Yes** | `ClassifierMetadata`, `disposition="rejected"`, preserves non-feature/ambiguous/duplicate records with explicit `rejection_reason` and `disposition_evidence`; `accepted + review_required + rejected == total_issues_processed` |
| `reports/demand_report.md` | `# Developer Demand Mining Report v1` | **Yes** | Summarizes counts, scores, duplicate links, and disclaimers |

---

## 3. Engine 03 Contracts (`IMPLEMENTED`, `VERIFIED`)

Defined in [repoforge/assess/models.py](../repoforge/assess/models.py) and [03_NOVELTY_FEASIBILITY.md](engines/03_NOVELTY_FEASIBILITY.md). As of Phase 3.1 Structural Evidence Hardening, all six JSON manifests share `schema_version = "1.1.0"`, `assessment_version = "1.1.0"`, `assessment_strategy = "deterministic-structural-novelty-feasibility-v1.1"`, `engine = "repoforge-assess-v1"`, `AssessmentMetadata` (`config_fingerprint`, `baseline_head_sha`, `source_snapshot_fingerprints`, `incomplete_inspection_warnings`), and reconciled `AssessmentSummary` (`eligible_count + review_required_count + excluded_count == total_unique_candidates`), with zero wall-clock timestamps or absolute machine-specific paths:

- **v1.1.0 Structural Fields & Compatibility**:
  - `NoveltyEvidence` adds `observed_behavior`, `relationship_to_request` (`implements_requested | missing_in_target | explicitly_blocks | contradicts_request | related_partial | constraint_conflict | uncorroborated_reference`), `uncertainty_note`, `is_docstring_constraint`, and `constraint_subject`.
  - `RequirementAnalysis` separates `example_parameters` from `requested_parameters` and adds `requested_placeholders` and `unresolved_design_choices`.
  - Preserved Phase 3 `1.0.0` manifests under `artifacts/assessment/` and `artifacts/assessment_accepted/` remain untouched and schema-versioned (`1.0.0`); Phase 2.1 `CandidateManifest` / `ReviewRequiredManifest` (`2.1.0`) inputs remain backward-compatible.

| Artifact | Primary Payload Models | Deterministic Across Replay? | Key Contract Guarantees |
| --- | --- | --- | --- |
| `artifacts/assessment_v1_1/novelty_assessments.json` | `RequirementAnalysis`, `NoveltyAssessment` | **Yes** | Decomposes `directly_stated` vs `inferred_suggestion` behaviors; separates `example_parameters`; records structured `NoveltyEvidence` AST/guard/constraint relations & `incomplete_inspection_warnings` |
| `artifacts/assessment_v1_1/feasibility_assessments.json` | `FeasibilityAssessment`, `CompatibilityRisk`, `TestabilityAssessment` | **Yes** | Evaluates `feasibility_status`, separates `feature_scope`, preserves ambiguity penalties with recognized APIs, always sets `runtime_verified = false` |
| `artifacts/assessment_v1_1/impact_analysis.json` | `SourceImpactAssessment`, `DiversityProfile`, `DiversityRelationship` | **Yes** | Records affected modules/symbols/tests and distinguishes `behavioral_overlap` from `shared_infrastructure_only` |
| `artifacts/assessment_v1_1/eligible_candidates.json` | `EligibilityDecision` (`outcome = "eligible"`) | **Yes** | Only validated-provenance, novel, feasible feature candidates; assigned greedy `diversity_rank` |
| `artifacts/assessment_v1_1/review_required.json` | `EligibilityDecision` (`outcome = "review_required"`) | **Yes** | Routes conditional, uncertain, conflicting-snapshot, and partial-implementation candidates for review |
| `artifacts/assessment_v1_1/excluded_candidates.json` | `EligibilityDecision` (`outcome = "excluded"`) | **Yes** | Excludes `already_implemented`, `infeasible`, and non-feature (`bug_fix`, `documentation`, `maintenance`) items |
| `reports/novelty_feasibility_v1_1.md` | `# Novelty & Feasibility Assessment Report v1` | **Yes** | Summarizes provenance, disposition distributions, incomplete inspection warnings, diversity rankings, and compatibility risks |

---

## 4. Engine 04 Contracts (`IMPLEMENTED`, `VERIFIED` offline)

Defined in [repoforge/generate/models.py](../repoforge/generate/models.py), [repoforge/generate/coverage.py](../repoforge/generate/coverage.py), and [04_TASK_GENERATION.md](engines/04_TASK_GENERATION.md). As of Phase 4.3 Stable Behavioral Contract & Task Generation Hardening, persisted task-package JSON manifests under `artifacts/tasks/<task-id>/<generation-id>/` share `schema_version = "1.2.0"`, `generator_version = "1.2.0"`, `engine = "repoforge-generate-v1"`, `runtime_verified = false`, and bind deterministically to `baseline_head_sha`, `candidate_id`, `prompt_version = "gen-prompt-v1.2.0"`, and canonical `context_fingerprint` (archived `1.0.0`/`1.1.0` packages remain preserved untouched; `HumanDesignDecisionsFile` supports `"1.0.0"`, `"1.1.0"` strict legacy positional contracts, and `"1.2.0"` clause-bound contracts with `authorized_scope` and `specification_revision`):

| Artifact | Primary Payload Models | Deterministic Across Replay? | Key Contract Guarantees |
| --- | --- | --- | --- |
| `task_spec.json` | `TaskSpecification`, `StableContractClause`, `StructuredConstraintBinding`, `ContractClauseCoverage` | **Yes** | Strictly separates `directly_stated`, `repository_derived` (must cite verified repo `EV-*`), `inferred_design_suggestion`, and `human_approved_decision` (bound via `human_decision_ids` to frozen `StableContractClause`s); records full `contract_coverage_matrix`; owns `generation_status` via deterministic gate |
| `instruction.md` | `# Task Specification: ...` | **Yes** | Developer-facing specification including clauses, verification plans, and coverage matrix; single trailing `\n` |
| `acceptance_criteria.json` | `AcceptanceCriteriaArtifact` | **Yes** | Traceable `ac_id` items covering every `req_id` |
| `test_plan.json` | `TestPlanArtifact`, `TestScenarioPlan`, `ConstraintVerificationPlan` | **Yes** | Independent unit/CLI tests plus `static_check` / `diff_inspection` verification plans for architectural/scope constraints |
| `evidence.json` | `EvidenceArtifact`, `ContextEvidenceItem` | **Yes** | Records `EV-*` coordinates, `excerpt_fingerprint` SHA-256s (omitted from model prompts), `assessment_constraints`, `truncated_items`, and `unresolved_calls` |
| `validation.json` | `TaskValidationReport` | **Yes** | Reports `structural_valid`, `reference_valid`, `excerpt_integrity_valid`, `scope_valid`, `structural_traceability_valid`, `human_authorization_valid`, `planned_verification_valid`, `unconnected_evidence_ids`, `contract_coverage_matrix`, and disclaimers |
| `generation_metadata.json` | `GenerationMetadata`, `ProviderExecutionMetadata` | Canonical fields **Yes**; `execution_metadata` separates run telemetry | Records `schema_version`, `generator_version`, `prompt_version`, `generation_config["max_output_tokens"]`, `serialized_prompt_chars`, `serialized_request_bytes`, `context_fingerprint`, `input_artifact_fingerprints`, `finish_reason`, `response_incomplete`, redacted raw response & `recorded_response_fingerprint` |
| `COMPLETE.json` | `PackageCompletionMarker` | **Yes** | Written atomically last so interrupted writes never look complete; never written on provider failure |
| `_failed_diagnostics/<task-id>/<generation-id>.failure.json` | `ProviderFailureDiagnostic` | Telemetry / Error record | Separate sanitized diagnostic for failed provider calls (`failure_category`, `max_output_tokens`, `finish_reason`, `response_incomplete`, `token_usage`, `response_fingerprint`, redacted excerpt; never contains credentials or `COMPLETE.json`) |
| `artifacts/repair_requests/<name>.json` | `HumanReviewFindingsFile`, `RepairRequestArtifact`, `RepairProvenance` | **Yes** | Binds `source_package_dir`, `original_generation_id`, `original_response_fingerprint`, `contract_fingerprint`, `proposed_revision_id`, explicit `RepairFinding` items (`machine_detected` vs `human_review`), `findings_fingerprint`, and `repair_prompt_fingerprint` (`gen-repair-v1.0.0`) |

---

## 5. Downstream Contracts (Engines 05–09 — `PLANNED`)

- **Engine 05–06**: `ReferencePatchBundle` (isolated patch diff + safety scan).
- **Engine 07–08**: `ValidationReport` (fail-before / pass-after / mutation checks).
- **Engine 09**: Harbor 1.4 single-step task directory (`task.toml`, `instruction.md`, `environment/`, `tests/`, `solution/`). The sibling RepoForge `manifest.json` binds the approved source inputs, runtime evidence, archive, and emitted bytes. Its `package_sha256` hashes the sorted JSON file-digest map, excluding the manifest itself.
