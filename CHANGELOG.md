# Changelog

All notable changes to RepoForge AI are documented in this file.

## [Unreleased]

### Phase B — Unified Automated Task Factory & Packaging Reproducibility

- Added `repoforge.factory` (`models.py`, `state.py`, `providers.py`, `reporter.py`, `orchestrator.py`) and `python -m repoforge factory` CLI command connecting Engines 01–09 with resumable `factory_state.json`, approval holds, provider readiness checks (`check_provider_readiness` + `generate_scoped_reference_input`), and machine-readable `factory_run.json` / `factory_summary.json` reports.
- Added `adapt_patch_to_archive` in `repoforge.harbor_packaging` to match newly exported `task/solution/reference.patch` hunk line endings to the exact archived `baseline.tar` bytes while preserving historical packages and `baseline.tar`; verified newly exported `#2679` bundle (`5bbaaeb44a6c`) as `DIRECT_DOCKER_VERIFIED` with `oracle_crlf_normalized_files: {}`.
- Added orchestration tests (`tests/test_factory_orchestrator.py`) and CRLF/LF packaging test (`tests/test_harbor_packaging.py::test_adapt_patch_to_archive_matches_crlf_and_lf_files`).

### Hackathon MVP Milestone 6 — Phase A Complete (`5` Direct Docker Verified Tasks, checkpoint `b7cec17`)

- Extended `repoforge.reference.ReferenceEdit` with optional `keyword_only_flag_default: bool = False` under exact `bool = True.` / `bool = False.` contract scope verification (`tests/test_runtime_verification.py`).
- Recovered `#2683` (`6efd2a02fe0c`), `#1428` (`3b59494ba4ff`), and `#3788` (`6ead3e219535`), replaced regression-conflicting `#2992` (`911995e6ffa0`, preserved untouched as `REGRESSION_CONFLICT` on `tests/test_info_dict.py`) with project-owner-approved `#2679` (`9766787f597f`, `Option(show_range=True)`), exported all Harbor bundles, and verified `#2683`, `#1428`, `#3788`, and `#2679` as `DIRECT_DOCKER_VERIFIED` alongside `#3022`.

### Hackathon MVP Milestone 6 (checkpoint `9bb0348`)

- Added class-qualified reference edits and contract-scoped keyword-only constructor flags.
- Approved offline benchmark specifications for Click #2683, #1428, #3788, and #2992 using the preserved snapshots and existing generation gate.

### Hackathon MVP Milestone 5

- Added deterministic Harbor single-step export for runtime-verified Python tasks.
- Exported and regenerated the Click #3022 benchmark bundle. Harbor runtime validation remains pending.

### Hackathon MVP Milestone 4

- Added reviewed offline reference edits, reference patch export, and deterministic NOP, Oracle, regression, constraint, mutation, and integrity gates.
- Preserved Click #3022's approved contract and independent test patch through local reference verification.

### Hackathon MVP Milestones 2 and 3

- Approved Click #3022 revision `64d3883e26d4` through the existing offline repair gate with verification plans for all 11 approved clauses.
- Added independent pytest fixture generation, scenario and clause bindings, SHA-256 provenance, and disposable tracked-file workspaces.
- Executed 71 generated baseline cases. Observed 36 expected assertion failures and 35 passes.

### Added (`IMPLEMENTED`, `VERIFIED` offline) — Phase 4.4.6 Validation-Guided Specification Repair
- **Generic Validator & Coverage Fixes (`repoforge/generate/coverage.py`, `validator.py`)**:
  - Fixed `coverage.py` so `elif ref_cons:` constraint bindings and `direct_vps` cannot mark a `behavioral`/`compatibility` clause `covered` when its required executable verification method (`unit_test` / `cli_test`) is mismatched with `static_check` / `diff_inspection` or lacks a `FunctionalRequirement -> AcceptanceCriterion -> TestScenarioPlan` chain (confirming bug on `CL-CLICK-3022-008` in `6f5003194b94`).
  - Added generic internal-location identifier and indirect-caller exclusion checks in `validator.py` so `ProposedDesignDecision` entries cannot claim `approved_by_human=true` when prescribing internal module locations or excluded indirect callers across non-prescription/exclusion clauses (confirming bug on `DD-001` in `6f5003194b94`), and failed `planned_verification_valid` cleanly when any contract clause coverage is `partial`/`missing`/`conflicting`.
- **Reusable Offline Specification Repair Workflow (`repoforge/generate/repair.py`, `models.py`, `cli.py`, `__init__.py`)**:
  - Added `HumanReviewFindingsFile`, `RepairFinding`, `RepairProvenance`, `RepairRequestArtifact`, `REPAIR_PROMPT_VERSION = "gen-repair-v1.0.0"`, `prepare_repair_request(...)`, `run_repair_generation(...)`, and `python -m repoforge repair` (`--prepare-only`, `--review-findings`, `--repair-request-out`, `--source-package`, `--max-output-tokens`).
  - Preserved source packages untouched, verified provenance/response digests, separated `machine_detected` (`MF-*`) from explicit `human_review` (`HR-*`) findings, retained all approved contract clauses plus targeted `<UNTRUSTED_BASELINE_EVIDENCE>` + compact `<BACKGROUND_EVIDENCE_COORDINATES>` inside prompt/request budgets (`<= 58,000` chars / `<= 64,000` bytes), and passed every repaired draft through `validate_task_draft(...)` and `apply_quality_gate(...)`.
- **Offline Verification & Click `#3022` Evidence Preservation (`tests/generate/test_phase4_4_6_repair_and_validator.py`)**:
  - Preserved `artifacts/tasks_live_v1_2/task-pallets-click-3022/6f5003194b94/` (`review_required`) byte-for-byte while verifying offline replay revalidation under tightened rules (`artifacts/tasks_replay_v1_2_reval/task-pallets-click-3022/6f5003194b94/` -> `rejected`).
  - Constructed `artifacts/repair_requests/click_3022_6f5003194b94_review_findings.json` (`12` findings `HR-001`..`HR-012`) and prepared `artifacts/repair_requests/click_3022_repair_preflight.json` (`proposed_revision_id="72c1ccde926b"`, `55,368` prompt chars, `59,898` bytes, `max_output_tokens=8192`, zero live Gemini calls).
  - Added 4 generic & Click regression test functions; full automated suite (`.\.venv\Scripts\python.exe -m pytest -rs`) passed **`93 passed, 2 skipped`** in `276.47s`.

### Added (`IMPLEMENTED`, `VERIFIED` offline) — Phase 4.4.4.1 Gemini Output Budget & Response Diagnostics
- **Configurable Bounded Output Budget (`providers.py`, `engine.py`, `cli.py`, `__init__.py`)**:
  - Kept `DEFAULT_MAX_OUTPUT_TOKENS = 4096` backward compatibility and added `--max-output-tokens` (`1..16384`, `MAX_ALLOWED_OUTPUT_TOKENS = 16384`, validated via `validate_max_output_tokens`) forwarded to Gemini `generationConfig.maxOutputTokens`.
  - Bound `max_output_tokens` into `compute_generation_id(...)`, `GenerationMetadata.generation_config`, and `ReplayProvider` mismatch verification (`ReplayMismatchError`) while keeping historical `1.0.0`/`1.1.0` `inspect_historical_package()` readability intact.
- **Pre-Parse Gemini Completion Validation & Redacted Failure Diagnostics (`providers.py`, `models.py`, `errors.py`, `reporter.py`, `cli.py`)**:
  - Inspected `promptFeedback.blockReason`, `candidates`, `finishReason` (`STOP`, `MAX_TOKENS`, `SAFETY`/`RECITATION`/policy blocks, missing, unexpected), and `usageMetadata` (including `thoughtsTokenCount`) strictly *before* calling `json.loads(...)`.
  - Refused automatic retries and JSON repair on truncated, safety-blocked, or malformed responses; attached sanitized `ProviderFailureDiagnostic` to `ProviderError` and persisted bounded failure JSON atomically to `<output_root>/_failed_diagnostics/<task-id>/<generation-id>.failure.json` without creating `COMPLETE.json`.
- **Offline Regression Tests & Preflight (`tests/generate/test_phase4_4_gemini_budget_diagnostics.py`)**:
  - Added 9 mocked/unit tests (`test_phase4_4_gemini_budget_diagnostics.py`) and updated `test_providers_and_replay.py` complete-response fixture (`"finishReason": "STOP"`); full suite verified **`89 passed, 2 skipped`** in `181.41s`; offline `8192`-token preflight confirmed (`generation_id=6f5003194b94`, `60,479` HTTP bytes).

### Added (`IMPLEMENTED`, `VERIFIED` offline) — Phase 4.3 Stable Behavioral Contracts & Generation Hardening (`1.2.0`)
- **Stable Behavioral Contracts & Non-Positional Approval Binding (`models.py`, `provenance.py`, `validator.py`)**:
  - Bumped `SCHEMA_VERSION = "1.2.0"`, `GENERATOR_VERSION = "1.2.0"`, and `PROMPT_VERSION = "gen-prompt-v1.2.0"`.
  - Introduced frozen `StableContractClause` contracts with `decision_category` (`behavioral | compatibility | implementation_constraint | scope_guard`), `required_verification_method` (`unit_test | cli_test | static_check | diff_inspection`), non-empty `authorized_scope`, `specification_revision`, and `provenance_fingerprint`, plus multi-clause `human_decision_ids`, `clause_ids`, and `resolved_by_decision_ids` bindings.
  - Preserved strict legacy `1.0.0`/`1.1.0` digest compatibility and narrow positional `applies_to_requirement_ids` checks without silent broadening (`click_3022_v1.json` & live `82aa1a63f95d` preserved unchanged as `rejected`); added `propose_v1_2_contract_migration(...)` emitting `approval_status="proposed_migration_unapproved"`.
- **Deterministic Contract Coverage Engine (`repoforge/generate/coverage.py`, `validator.py`, `gate.py`)**:
  - Added deterministic `ContractClauseCoverage` matrix (`covered | partial | missing | conflicting | review_required`), AC → `TestScenarioPlan` consistency checks, non-test `StructuredConstraintBinding` / `ConstraintVerificationPlan` (`static_check`, `diff_inspection`) support, `ExplicitAssumption` & blocking `UnresolvedQuestion` overlap/contradiction detection, and connected `evidence_ids_used` tracking (`unconnected_evidence_ids`).
  - Quality gate requires complete contract coverage, valid traceability, valid human authorization, and valid planned verification (`runtime_verified=false`).
- **Prompt Budget, Evidence Forwarding, Cross-Version Replay & CLI (`context_builder.py`, `prompt_builder.py`, `providers.py`, `engine.py`, `reporter.py`, `cli.py`)**:
  - Omitted `excerpt_fingerprint` from `<UNTRUSTED_BASELINE_EVIDENCE>`, serialized JSON compactly, stripped Pydantic schema `title` bloat, forwarded Phase 3 rationales/uncertainties/testability notes as `assessment_constraints`, and enforced explicit `--max-chars` (`32000`), `--max-prompt-chars` (`58000`), and `--max-request-bytes` (`64000`) without truncating human contracts or schema.
  - Enforced strict `(schema_version, generator_version, prompt_version)` equality in `ReplayProvider` (`ReplayMismatchError`) and added read-only `inspect_historical_package(...)` for archived packages.
- **Generic Regression Tests & Docs**:
  - Added `tests/generate/test_phase4_3_contract_hardening.py` (`15` test functions covering `20` generic regression checks; full suite **`80 passed, 2 skipped`**).
  - Updated project documentation (`PROJECT_STATUS.md`, `SPEC.md`, `ARCHITECTURE.md`, `DATA_CONTRACTS.md`, `PIPELINE.md`, `SECURITY.md`, `VALIDATION.md`, `USAGE.md`, `ROADMAP.md`, `04_TASK_GENERATION.md`, `DECISIONS.md`, `INDEX.md`, `README.md`, `CHANGELOG.md`) and added `ADR-0014`.
- **Phase 4.4.1 & 4.4.2 — Click `#3022` v1.2.0 Migration Review & Human-Authorized Contract Activation (`artifacts/design_decisions/click_3022_v2.json`)**:
  - Generated and preserved unapproved migration preview `artifacts/design_decisions/click_3022_v2_proposed.json` (`EA6BA636...`) while preserving `click_3022_v1.json` (`C35D65F3...`) and rejected live `82aa1a63f95d` (`6E0BA798...`) untouched.
  - Activated human-authorized 11-clause `1.2.0` contract `artifacts/design_decisions/click_3022_v2.json` (`EB57F403...`, `specification_revision="1"`, `decision_set_fingerprint`: `8bc7408f9ce2728af6e4836e0850a37a377e0783ba7fa0b1aebe0f1630118098`) incorporating Clarifications A & B, recorded audit provenance in `artifacts/design_decisions/click_3022_v2_audit.json`, verified offline provenance acceptance & negative tampering/unapproved-proposal rejection, and confirmed `gemini-3.5-flash-lite` prompt preflight (`56,662` chars / `60,479` bytes; live execution not yet run, `runtime_verified=false`).

### Added (`IMPLEMENTED`, `VERIFIED` offline) — Phase 4.1.4 Context Relevance & Provenance Hardening (`1.1.0`)
- **Receiver-Aware Context Retrieval & Generic Test Ranking (`repoforge/generate/context_builder.py`)**:
  - Replaced unqualified callee suffix matching with import/module/`self`/`cls`/annotation-aware AST resolution; recorded local/parameter receiver calls honestly in `unresolved_calls` instead of matching unrelated same-named class methods (e.g., `write()`/`flush()`).
  - Added bounded incoming-caller, attribute-owner, and monkeypatch/attribute-assignment expansion (`monkeypatch_reference`, `attribute_owner_reference`, `incoming_caller`), deduplicated overlapping excerpts, and capped non-anchor helper windows cleanly.
  - Added English stopword filtering, token-boundary path/stem scoring, monkeypatch-file affinity, and AST-based test-function excerpt selection instead of raw substring hits and blind file headers.
- **Provenance & Human-Decision Scope Hardening (`models.py`, `prompt_builder.py`, `validator.py`, `gate.py`, `provenance.py`, `reporter.py`, `engine.py`)**:
  - Added `repository_derived` as a distinct `RequirementSourceKind` (requiring verified repository `EV-*` references), bumped `SCHEMA_VERSION` & `GENERATOR_VERSION` to `"1.1.0"` and `PROMPT_VERSION` to `"gen-prompt-v1.1.0"`, and updated `task_spec`/`validation` disclaimers to distinguish excerpt matching from semantic entailment.
  - Flagged unmentioned repository symbols inside `directly_stated` requirements for human review, strictly bound `HumanDesignDecision` approvals by `applies_to_requirement_ids` / `affected_requirements`, preserved blocking unresolved questions across partial human decisions, and exported `build_human_design_decisions_file(...)`.
- **Generic Regression Suite & Hardened `#3022` Offline Validation**:
  - Added `tests/generate/test_context_and_provenance_hardening.py` using synthetic non-Click (`acme/widgetpkg`) repositories (`65 passed, 2 skipped` total suite).
  - Regenerated offline mock package `artifacts/tasks/task-pallets-click-3022/2a5f21541310/` (`30` evidence refs across `8` source files & `4` test files, `40` `unresolved_calls`, `review_required` pending human resolution of proposed benchmark choices) and verified byte-identical offline replay while preserving `a6279a2e65d2` and all Phase 1–3 evidence untouched.

### Added (`IMPLEMENTED`, `VERIFIED` offline) — Phase 4 AI Task Specification Generator (`1.0.0`)
- **Task Generation Package (`repoforge.generate`)** and `python -m repoforge generate`:
  - Cross-verified `RepoIndex`, raw `GitHubSnapshot`s, Phase 3.1 assessment manifests (`eligible_candidates.json`, `novelty_assessments.json`, `feasibility_assessments.json`, `impact_analysis.json`), optional demand manifests, and optional versioned `HumanDesignDecisionsFile` (`provenance.py`).
  - Added bounded safe context builder (`context_builder.py`, `32,000` chars / `8` source files / `4` test files, `EV-*` IDs & SHA-256 excerpt fingerprints, critical-omission tracking) and versioned untrusted-data prompt builder (`prompt_builder.py`, `gen-prompt-v1.0.0`).
  - Implemented provider-independent `AIProvider` protocol (`providers.py`) with offline `MockProvider`, deterministic `ReplayProvider`, and stdlib HTTPS `GeminiHTTPProvider` (host-allowlisted, zero redirects, `GEMINI_API_KEY` read via header at call time, bounded retries/size/tokens, secret redaction).
  - Implemented deterministic validation (`validator.py`, `extra="forbid"`, path/line/symbol/excerpt/scope/anti-patch-leak checks) and quality gate (`gate.py`, `approved_for_test_generation | review_required | rejected`, `runtime_verified=false`) plus staged atomic packaging with final `COMPLETE.json` under `artifacts/tasks/<task-id>/<generation-id>/` (`reporter.py`, clean single `\n` EOF on `instruction.md`).
- **Tests, Documentation & Offline `#3022` Case Study**:
  - Added `tests/generate/` covering mocked Gemini HTTP transports, replay fingerprint verification, validator/gate checks, prompt injection, and read-only Click `#3022` CLI mock/replay (`63 passed, 2 skipped` total suite).
  - Executed offline `MockProvider` case study + deterministic replay for `cand-pallets-click-3022` (`artifacts/tasks/task-pallets-click-3022/a6279a2e65d2/` → `review_required` awaiting human resolution of `PDD-1`, `PDD-2`, `REQ-3`, `ASM-1`, `Q-1`, `Q-2`).
  - Updated core docs (`PROJECT_STATUS.md`, `INDEX.md`, `SPEC.md`, `ARCHITECTURE.md`, `DATA_CONTRACTS.md`, `PIPELINE.md`, `SECURITY.md`, `VALIDATION.md`, `USAGE.md`, `ROADMAP.md`, `04_TASK_GENERATION.md`, `DECISIONS.md`, `README.md`, `CHANGELOG.md`) and added `ADR-0013` referencing checkpoint `b98e999`.

### Added (`IMPLEMENTED`, `VERIFIED`) — Phase 3.1 Structural Evidence Hardening (`1.1.0`)
- **Structural Evidence & Provenance Hardening (`repoforge.assess`, `schema_version="1.1.0"`, `assessment_version="1.1.0"`)**:
  - Removed Click-tailored prose phrase promotion in `novelty.py`; prose narrative or incidental symbol matches alone now return `uncertain` without fabricating `novel`.
  - Extended `baseline_reader.py` for bounded full-body static AST inspection (`calls_made`, `dict_return_keys`, `uses_percent_formatting`, `formatting_placeholders`, `context_managers`, `conditional_branches`, `attribute_assigns`, `subscript_or_slice_targets`, `call_graph`) with `skipped_files` propagated into `AssessmentMetadata.incomplete_inspection_warnings` and uncertainties.
  - Hardened identifier/symbol resolution (`click.Path` qualified PascalCase preservation, filename & placeholder filtering, CamelCase symbol splitting, `get_*`/`to_*` dict alias matching, and `example_parameters` vs `requested_parameters` & `unresolved_design_choices` separation).
  - Replaced issue-specific strings in `feasibility.py` with generic dependency/Python-version/docstring-constraint (`is_docstring_constraint`)/breaking-contract (`contradicts_request`) checks, ensuring recognized APIs never cancel ambiguity penalties (`runtime_verified=false`).
  - Rejected duplicate canonical candidate IDs within a single manifest (`provenance.py`), cross-verified `RepoIndex` file hashes & counts against the live clean baseline snapshot, and protected archived Phase 3 `1.0.0` evidence outputs in `cli.py`.
- **Negative Regressions & Click v1.1.0 Reassessment (`target/click` @ `cf19179e...`)**:
  - Added `tests/assess/test_structural_hardening_regressions.py` using non-Click (`acme/pyforge`) fixture repositories (`54 passed, 2 skipped` total suite).
  - Generated byte-identical replay-verified `1.1.0` outputs in `artifacts/assessment_accepted_v1_1/` (`7` → `1` eligible `#3022`, `6` review_required) and `artifacts/assessment_v1_1/` (`24` → `2` eligible `#3022` & `#2683`, `17` review_required, `5` excluded) while preserving all Phase 1, Phase 2, and Phase 3 `1.0.0` evidence untouched.

### Added (`IMPLEMENTED`, `VERIFIED`) — Phase 3 Novelty & Feasibility Engine (`1.0.0`)
- **Novelty & Feasibility Package (`repoforge.assess`)** and `python -m repoforge assess`:
  - Cross-verified `CandidateManifest` and optional `ReviewRequiredManifest` entries against authentic raw `GitHubSnapshot` records (`provenance.py`), canonically deduplicated by `(owner, repo, issue_number)`, preserved multi-snapshot provenance, and flagged conflicting snapshot records.
  - Added strictly read-only, bounded baseline inspector (`baseline_reader.py`) for tracked source AST signatures, keyword params, bases, envvar reads, conditional rejection guards, test/typing assertions, changelogs, and docs—rejecting symlinks/junctions and never importing or executing target code.
  - Added behavioral requirement extraction & multi-signal novelty (`novelty.py`), static feasibility/scope/compatibility/testability (`feasibility.py`, `runtime_verified=false`), 7-axis diversity profiling (`diversity.py`), and 3-way eligibility gating (`engine.py`) without forcing 5 tasks.
  - Emits 6 deterministic manifests (`novelty_assessments.json`, `feasibility_assessments.json`, `impact_analysis.json`, `eligible_candidates.json`, `review_required.json`, `excluded_candidates.json`) plus `novelty_feasibility_report.md` with zero machine-specific paths or wall-clock times, automatically protecting preserved Phase 1/2 evidence files.
- **Automated Tests & Genuine Click Verification (`target/click` @ `cf19179e...`)**:
  - Added `tests/assess/` covering provenance tampering, cross-snapshot dedup/conflicts, no target execution, symlink rejection, protected outputs, novelty/feasibility/diversity matrix, and Click read-only integration (`50 passed, 2 skipped` total suite).
  - Executed deterministic replay-verified assessments on `pallets/click`: accepted-only (`7` → `2` eligible, `5` review_required, `0` excluded) and combined-pool (`24` → `4` eligible, `15` review_required, `5` excluded with `#3822` caught as `already_implemented`).

### Documentation (`IMPLEMENTED`)
- Updated `PROJECT_STATUS.md` (checkpoint `9e65aeb`, cleaned line 3 whitespace), `INDEX.md`, `SPEC.md`, `ARCHITECTURE.md`, `PIPELINE.md`, `DATA_CONTRACTS.md`, `SECURITY.md`, `VALIDATION.md`, `USAGE.md`, `ROADMAP.md`, `HACKATHON_REQUIREMENTS.md`, `SUBMISSION.md`, `DECISIONS.md`, `03_NOVELTY_FEASIBILITY.md`, `README.md`, `CHANGELOG.md`, and added `ADR-0012`.

### Added (`IMPLEMENTED`, `VERIFIED` offline) — Phase 2.1 Adaptive Demand Discovery Hardening
- **Adaptive Multi-Signal Classifier `2.1.0`** (`repoforge/demand/classifier.py`):
  - Separated developer intent (`feature_request`, `enhancement`, `bug_fix`, `documentation`, `question`, `maintenance`, `ambiguous`) from task suitability disposition (`accepted`, `review_required`, `rejected`) while keeping acceptance threshold at `0.60`.
  - Repository-aware label analysis (`LabelAnalysis`) distinguishing `intent_labels`, `component_labels` (generic terms + dynamic `RepoIndex` vocabulary; `typing` treated as context), `rejection_labels`, `triage_labels`, and `unknown_labels`.
  - Precision-hardened rules capturing `"support"`/`"native"` requests and API extensions, avoiding false `documentation` routing on incidental doc mentions, catching release/cleanup trackers, and preserving rejection-label vs. triage distinctions.
  - Explicit classifier versioning (`classifier_version`, `classification_strategy`, `acceptance_threshold`, `config_fingerprint`, `snapshot_fingerprint`, `baseline_head_sha`) on output manifests (`schema_version: "2.1.0"`).
- **Three-Way Routing & Safety Hardening**:
  - Dedicated `review_required.json` manifest (`ReviewRequiredManifest`) and CLI flags `--review-out` and `--collection-mode [issues|search]`.
  - Extended `output_guard.validate_output_path_set` with `protected_input_paths` so `--from-snapshot` cannot be overwritten during offline replay.
- **GitHub Issue Search Collection Mode** (`repoforge/demand/github_client.py`):
  - Preserved default `--collection-mode issues` and added `/search/issues` collection (`is:issue` + `repo:{owner}/{repo}`) with strict parsed query validation, `1,000`-result cap tracking (`search_total_count`, `search_incomplete_results`), cross-page issue deduplication, and rate-limit/credential guards.
- **Bounded Live Search API Verification (`pallets/click`, `state=open`)**:
  - Executed `--collection-mode search --state open --max-issues 200 --max-pages 5` into `artifacts/demand_search_open/` & `reports/demand_search_open.md`: query `repo:pallets/click is:issue is:open`, `1` page fetched, `search_total_count=76`, `search_incomplete_results=false`, `76` unique open issues collected, `0` PRs (`3` accepted: `#2771`, `#742`, `#3022`; `15` review_required; `58` rejected), and verified byte-identical offline sandbox replay.
- **Offline Comparative Evaluation & Tests**:
  - Added `tests/demand/test_phase2_1_adaptive_and_search.py` (`44 passed, 2 skipped` total suite).
  - Offline comparative replay against preserved `artifacts/demand/github_snapshot.json` into `artifacts/demand_v2_1/` & `reports/demand_report_v2_1.md`: `4` accepted (`#3882`, `#3788`, `#3628`, `#3888`), `2` review_required (`#3822`, `#3497`), `66` rejected (`0` promoted bug reports), byte-identical across repeated offline runs while original Phase 2 artifacts remained unmodified.

### Added (`IMPLEMENTED`, `VERIFIED`) — Phase 2 Developer Demand Mining Engine v1
- **Developer Demand Mining Engine v1** (`repoforge.demand`) and `python -m repoforge discover`:
  - Git remote GitHub `owner/repo` resolution (`remote.py`, `git_inspector.get_remote_url`).
  - Hardened stdlib GitHub REST API collector (`github_client.py`) with pagination, `--max-issues` / `--max-pages` bounds, PR exclusion, rate-limit/HTTP/timeout/`IncompleteRead` handling, pagination URL & redirect host validation, and `GITHUB_TOKEN` redaction.
  - Immutable raw snapshot preservation (`github_snapshot.json`) bound to repository identity via SHA-256 `snapshot_fingerprint` and offline `--from-snapshot` replay rejecting mismatched repositories.
  - Deterministic 7-category classifier (`classifier.py`), near-duplicate-preserving deduplicator (`deduplicator.py`), and transparent collected-signals-only scorer (`scorer.py`) keeping `novelty_status="pending"` and `feasibility_status="pending"`.
  - Extended `output_guard.py` (`validate_output_path_set`) to protect `docs/` and `CHANGELOG.md` and validate multi-output sets.
  - Mocked GitHub, safety, and `target/click` offline replay test suite under `tests/demand/` (`38 passed, 2 skipped` at Phase 2 checkpoint).
  - Verified bounded live `pallets/click` run (`5` pages, `500` items, `428` PRs excluded, `72` issues processed, `0` accepted / `72` rejected) and byte-identical offline replay.

### Documentation (`IMPLEMENTED`)
- Updated `02_DEMAND_MINING.md`, `DATA_CONTRACTS.md`, `SECURITY.md`, `VALIDATION.md`, `PROJECT_STATUS.md`, `ROADMAP.md`, `USAGE.md`, `DECISIONS.md`, `README.md`, `CHANGELOG.md`, `ADR-0007`, `ADR-0008`, and added `ADR-0011` for Phase 2 & Phase 2.1.

## [0.2.0-docs] — Checkpoint `f0e8f70`

### Added (`IMPLEMENTED`, `VERIFIED`)
- Established `docs/` documentation system: index, vision, specification, architecture, roadmap, development guide, data contracts, pipeline, synthesis, security, validation, usage, deploy, releasing, hackathon requirements, submission readiness, and project status.
- Added 9 engine specifications under `docs/engines/` (`01_REPOSITORY_INTELLIGENCE.md` `IMPLEMENTED`/`VERIFIED`, `02_DEMAND_MINING.md` `PROPOSED`, `03`–`09` `PLANNED`).
- Added 10 Architecture Decision Records (`ADR-0001`–`ADR-0010`) under `docs/adr/` and 4 Mermaid architecture diagrams under `docs/assets/`.
- Updated `AGENTS.md` as central AI agent workflow entry point and refreshed `README.md`.

## [0.1.0] — Checkpoint `4c02a88`

### Added (`IMPLEMENTED`, `VERIFIED`)
- **Repository Intelligence Engine v1** (`repoforge.intel`) with `python -m repoforge analyze`:
  - Read-only Git worktree root validation, clean-baseline enforcement, `--expected-head` pinning, `--no-optional-locks`, env isolation, and timeouts.
  - SHA-256 verification of all tracked files before and after analysis and post-write.
  - Symlink/junction detection (Git `120000` and OS symlinks/junctions) without following external targets.
  - Pre-analysis output path validation (`output_guard.py`) protecting `target/`, `reports/baseline.txt`, `.gitignore`, and workspace files, plus atomic writes (`reporter.py`).
  - Repository-independent `pyproject.toml` config parser and tracked-file-only AST & test-mapping indexers.
  - Automated unit, safety-hardening, and `target/click` integration test suite (`tests/`).
- Initialized workspace and captured Click `8.5.1` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`) baseline evidence in `reports/baseline.txt` (`66044f8`).
