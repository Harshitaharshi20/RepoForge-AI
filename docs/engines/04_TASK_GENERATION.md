# Engine 04: Structured Coding Task Generation Engine

## 1. Purpose
Transform verified novel, feasible feature candidates from Engine 03 into schema-validated, evidence-grounded feature-development task specifications without inventing baseline APIs, silently promoting unresolved assumptions, generating reference implementation patches, or modifying `target/` repositories.

## 2. Current Implementation Status
`IMPLEMENTED`, `VERIFIED` offline (`1.2.0`: `MockProvider`, deterministic offline `ReplayProvider` with strict version-boundary checks, mocked HTTP tests for `GeminiHTTPProvider`, Stable Behavioral Contracts, deterministic `ContractCoverageMatrix`, compact prompt/request budget enforcement, validation-guided `repair` workflow `gen-repair-v1.0.0`, generic regression suite, and read-only historical inspection of preserved `1.0.0`/`1.1.0` packages; live `6f5003194b94` recorded `review_required`, and live `repair` execution awaits explicit authorization + `GEMINI_API_KEY` + `--allow-live`). Package: `repoforge.generate`, CLI: `python -m repoforge generate` and `python -m repoforge repair`.

## 3. Inputs
- Clean Git target checkout (`--repo`, `--expected-head`)
- Verified `RepoIndex` (`artifacts/repo_index.json`), verified `GitHubSnapshot`(s), Phase 3.1 manifests (`eligible_candidates.json`, `novelty_assessments.json`, `feasibility_assessments.json`, `impact_analysis.json`, optional `review_required.json`), optional Phase 2 demand manifests (`--demand-manifest`), and optional versioned human approval (`--design-decisions`)
- Provider selection (`--provider [mock|replay|gemini]`, explicit `--replay-from` or `--mock-response`, `--model`, `--max-output-tokens`, `--allow-live`)

## 4. Outputs
Staged package under `artifacts/tasks/<task-id>/<generation-id>/` published atomically with final completion marker `COMPLETE.json`:
- `task_spec.json` (`TaskSpecification`, `schema_version = "1.2.0"`, `approved_contract_clauses`, `approved_constraint_bindings`, `constraint_verification_plans`, `contract_coverage_matrix`, `runtime_verified = false`)
- `instruction.md` (sanitized developer-facing specification including clauses, verification plans, and coverage matrix; single trailing `\n`)
- `acceptance_criteria.json`, `test_plan.json` (with `constraint_verification_plans`), `evidence.json`, `validation.json` (including `structural_traceability_valid`, `human_authorization_valid`, `planned_verification_valid`, `unconnected_evidence_ids`, `contract_coverage_matrix`), `generation_metadata.json` (`serialized_prompt_chars`, `serialized_request_bytes`), `COMPLETE.json`

## 5. Responsibilities
- Cross-verify Phase 1–3 artifacts against raw snapshots and live Git HEAD before calling any AI provider.
- Assemble bounded context (`32,000` chars, `8` source files, `4` test files) with receiver-aware AST call/attribute/monkeypatch expansion (without expanding arbitrary local receiver methods across unrelated classes), `unresolved_calls` recording, stopword/token-boundary test function ranking, `EV-*` IDs, SHA-256 excerpt fingerprints, and critical-omission tracking.
- Dispatch compact versioned untrusted-data prompts (`gen-prompt-v1.2.0`, stripping schema `title` bloat, omitting internal `excerpt_fingerprint` hashes from `<UNTRUSTED_BASELINE_EVIDENCE>`, forwarding Phase 3 rationales/uncertainties/testability notes as `assessment_constraints`, and enforcing `--max-prompt-chars` / `--max-request-bytes`) via `AIProvider` (`MockProvider`, `ReplayProvider`, `GeminiHTTPProvider`).
- Convert verified `HumanDesignDecisionsFile` entries into frozen `StableContractClause` objects (`1.2.0` requires non-empty `authorized_scope` and matching `specification_revision`; legacy `1.0.0`/`1.1.0` clauses preserve strict narrow `applies_to_requirement_ids` positional checks).
- Validate strict `GeneratedTaskDraft` schema (`extra="forbid"`), Requirement → AC → `TestScenarioPlan` consistency, `StructuredConstraintBinding` → non-test `ConstraintVerificationPlan` (`static_check` / `diff_inspection`), connected `evidence_ids_used`, deterministic `ContractClauseCoverage` matrix (`covered | partial | missing | conflicting | review_required`), assumption/question overlap checks, and quality gate routing deterministically.
- Provide `propose_v1_2_contract_migration(...)` (`approval_status="proposed_migration_unapproved"`) for unapproved migration previews and `inspect_historical_package(...)` for read-only verification of archived packages across version upgrades (while `ReplayProvider` fails closed across version mismatches).

## 6. Non-Responsibilities
- Never implements solutions, generates diffs/patches, or runs tests against `target/click` (`runtime_verified=false`).
- Never defaults to a live network provider or permits AI output to self-approve assumptions or final disposition.
- Never claims Harbor compatibility yet (`Engine 09`).

## 7. Dependencies
- Engines 01–03 (`repoforge.intel`, `repoforge.demand`, `repoforge.assess`), Python stdlib HTTP (`urllib.request`). No external LLM SDKs added to `pyproject.toml`.

## 8. Data Contracts
- Defined in [repoforge/generate/models.py](../../repoforge/generate/models.py), [repoforge/generate/coverage.py](../../repoforge/generate/coverage.py), [repoforge/generate/repair.py](../../repoforge/generate/repair.py), and [DATA_CONTRACTS.md](../DATA_CONTRACTS.md) (`schema_version = "1.2.0"`, `generator_version = "1.2.0"`, `repair_prompt_version = "gen-repair-v1.0.0"`, `engine = "repoforge-generate-v1"`, preserving legacy hash/positional compatibility for `1.0.0`/`1.1.0` `HumanDesignDecisionsFile` inputs without silent expansion). Helpers: `build_human_design_decisions_file(...)`, `propose_v1_2_contract_migration(...)`, `evaluate_contract_coverage(...)`, `inspect_historical_package(...)`, `prepare_repair_request(...)`, `run_repair_generation(...)`.

## 9. Processing Workflow
1. Enforce clean baseline & SHA, cross-verify Phase 1–3 inputs, and build bounded context bundle (`EV-*`).
2. Compute deterministic `generation_id` and pre-validate all 8 output destinations (protecting all Phase 1–3 evidence and refusing overwrites of completed generation packages).
3. Call selected `AIProvider` (`MockProvider`, `ReplayProvider` checking all replay fingerprints, or stdlib `GeminiHTTPProvider` if authorized).
4. Run deterministic validation + quality gate (`apply_quality_gate`) + post-write target Git integrity check, then stage and publish `COMPLETE.json`.

## 10. Failure Handling
- Typed `GenerationError` subclasses (`GenerationInputError`, `GenerationProvenanceError`, `ContextBuildError`, `ProviderError`, `TaskValidationError`, `ReplayMismatchError`) cleanly handle invalid `--max-output-tokens`, tampered inputs, timeouts, unsafe redirects, secret leaks, malformed JSON, `MAX_TOKENS` output truncation, safety blocks, missing/unexpected `finishReason`, and fingerprint drift. Failed provider calls inspect `finishReason`/`usageMetadata`/`promptFeedback` before JSON parsing, never auto-retry truncated/malformed/safety-blocked responses, never create `COMPLETE.json`, and persist bounded credential-redacted `ProviderFailureDiagnostic` JSON under `<output_root>/_failed_diagnostics/`.

## 11. Security Considerations
- No tool execution for model; issue text & baseline snippets wrapped in `<UNTRUSTED_*>` tags; `GEMINI_API_KEY` read only at call time via header (`x-goog-api-key`), blocked from URLs/redirects, and redacted from exceptions & saved `redacted_raw_response`; post-generation path/line/symbol validation rejects hallucinations.

## 12. Acceptance Criteria
- Preserved historical `1.0.0` (`a6279a2e65d2`), `1.1.0` offline (`2a5f21541310`), and live `1.1.0` (`82aa1a63f95d`, `rejected` for `HD-003` outside `applies_to_requirement_ids`) Click `#3022` packages untouched (`inspect_historical_package(...)` verified read-only).
- Phase 4.3 (`1.2.0`) verified offline across 15 test functions covering all 20 generic contract/coverage/budget/replay regression checks (`acme/palettedsp` fixture repo) plus unapproved Click `#3022` v1.2.0 migration preview (`proposed_migration_unapproved`).

## 13. Testing Strategy
- `tests/generate/` covering providers, mocked Gemini HTTP retries/timeouts/redirects/redaction, replay mismatches, schema/ID/excerpt/path/semantic validation, self-approval/prompt-injection blocking, interrupted staging, and Click `#3022` replay integration.

## 14. Known Limitations
- Live Gemini `1.2.0` `generate` executed `6f5003194b94` (`review_required`, preserved untouched); live execution of the Phase 4.4.6 Click `#3022` `repair` request (`72c1ccde926b`) is `NOT_VERIFIED` pending explicit authorization, `GEMINI_API_KEY`, and `--allow-live`.
- Repeated live LLM calls are non-deterministic; determinism applies to `ReplayProvider` reproduction of a recorded response and downstream validation/gating.
- An issue excerpt match is necessary for `directly_stated` provenance but never sufficient to establish semantic entailment (`runtime_verified=false`).
- Proposed benchmark contracts for `#3022` remain unapproved until a human-authored `HumanDesignDecisionsFile` is explicitly supplied; target runtime tests have not been executed (`runtime_verified=false`).

## 15. Related Documentation
- [PIPELINE.md](../PIPELINE.md), [DATA_CONTRACTS.md](../DATA_CONTRACTS.md), [SECURITY.md](../SECURITY.md), [ADR-0013](../adr/ADR-0013-ai-task-specification-generation-and-replay.md), [ADR-0014](../adr/ADR-0014-stable-behavioral-contracts-and-approval-coverage.md).
