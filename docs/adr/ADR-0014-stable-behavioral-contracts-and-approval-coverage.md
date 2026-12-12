# ADR-0014: Stable Behavioral Contracts, Non-Positional Approval Binding, and Coverage Matrix

- **Status**: `IMPLEMENTED`, `VERIFIED` offline (Phase 4.3 `1.2.0`: unit/regression tests, cross-version replay guards, compact prompt/request budget checks, and Click `#3022` unapproved migration preview verified; `click_3022_v1.json` and live `82aa1a63f95d` preserved unchanged as `rejected` under `1.1.0`; zero live Gemini calls executed in Phase 4.3)

## Context
During the first live Gemini generation diagnostic audit (`artifacts/tasks_live/task-pallets-click-3022/82aa1a63f95d/`, schema `1.1.0`), Gemini emitted a valid `GeneratedTaskDraft` referencing `HD-003` inside composite design decision `PDD-1` affecting `REQ-1`, `REQ-2`, `REQ-3`, `REQ-4`, which was correctly rejected under `1.1.0` because `HD-003` authorized `applies_to_requirement_ids = ["REQ-1", "REQ-4"]`. Positional AI-generated `REQ-*` identifiers are unstable across model runs and revisions, human approvals span multiple categories (`behavioral`, `compatibility`, `implementation_constraint`, `scope_guard`), `coverage` across all approved decisions was not explicitly tracked, `excerpt_fingerprint` hashes inflated prompts unnecessarily, and Phase 3 empty `compatibility_risks` hid non-empty assessment rationales/uncertainties.

## Decision
1. **Bump Engine 04 contracts to `1.2.0`**: `SCHEMA_VERSION = "1.2.0"`, `GENERATOR_VERSION = "1.2.0"`, and `PROMPT_VERSION = "gen-prompt-v1.2.0"`, while preserving strict legacy `1.0.0`/`1.1.0` hash calculation and narrow positional `applies_to_requirement_ids` enforcement without silent broadening.
2. **Introduce Immutable `StableContractClause`**: Derive frozen, provenance-fingerprinted `StableContractClause` objects (`clause_id`, `decision_id`, `statement`, `decision_category`, `authorized_scope`, `behavioral_dimensions`, `required_verification_method`, `specification_revision`, `provenance_fingerprint`) for schema `1.2.0` contracts (and require non-empty `authorized_scope` in `1.2.0`). Provide read-only `propose_v1_2_contract_migration(...)` returning `approval_status="proposed_migration_unapproved"` so legacy decisions never silently self-approve.
3. **Support Multi-Clause Binding + Deterministic Contract Coverage Matrix (`repoforge/generate/coverage.py`)**:
   - Support multi-decision arrays (`human_decision_ids`, `clause_ids`, `resolved_by_decision_ids`) on `FunctionalRequirement`, `ProposedDesignDecision`, `StructuredConstraintBinding`, `ConstraintVerificationPlan`, `ExplicitAssumption`, and `UnresolvedQuestion`, validating every clause independently.
   - Compute deterministic `ContractClauseCoverage` (`covered`, `partial`, `missing`, `conflicting`, `review_required`) sorted by `(clause_id, decision_id)` linking behavioral/compatibility clauses through `Requirement -> AC -> TestScenarioPlan`, and implementation constraints/scope guards through `StructuredConstraintBinding -> ConstraintVerificationPlan` (`static_check` / `diff_inspection`) without fake unit tests.
   - Detect contradictory assertions, redundant confirmation assumptions (`ExplicitAssumption.requires_human_confirmation=True`), overlapping blocking questions, unconnected `evidence_ids_used`, and AC-to-scenario inconsistencies cleanly via deterministic gate blocking.
4. **Prompt & Cross-Version Replay Hardening**:
   - Serialize JSON sections compactly, strip redundant schema `title` annotations, omit internal `excerpt_fingerprint` hashes from `<UNTRUSTED_BASELINE_EVIDENCE>`, forward Phase 3 rationales/testability notes/uncertainties via `assessment_constraints`, and enforce explicit `--max-prompt-chars` (`58,000`) and `--max-request-bytes` (`64,000`) without truncating human contracts or schema.
   - Reject cross-version `ReplayProvider` replay across `(schema_version, generator_version, prompt_version)` mismatches (`ReplayMismatchError`) and expose read-only `inspect_historical_package(...)` for archived `1.0.0`/`1.1.0` artifacts.

## Alternatives Considered
- **Silently reinterpreting legacy `1.1.0` positional `applies_to_requirement_ids` under `1.2.0` rules**: Rejected because narrowing/broadening prior human approvals retroactively violates authorization boundaries (`82aa1a63f95d` must remain rejected under its `1.1.0` contract).
- **Relying on keyword overlap as proof of human authorization**: Rejected; keyword/anchor tokens are restricted strictly to diagnostic alignment and conflict routing.

## Consequences
- Every historical package (`a6279a2e65d2`, `2a5f21541310`, `82aa1a63f95d`) and `click_3022_v1.json` remains preserved untouched (`inspect_historical_package` verifies integrity read-only).
- Live `1.2.0` generation for Click `#3022` remains gated until the human reviewer explicitly approves a `1.2.0` `HumanDesignDecisionsFile`.

## Supporting Evidence
- [repoforge/generate/coverage.py](../../repoforge/generate/coverage.py)
- [repoforge/generate/models.py](../../repoforge/generate/models.py)
- [tests/generate/test_phase4_3_contract_hardening.py](../../tests/generate/test_phase4_3_contract_hardening.py)
