# Engine 03: Novelty and Feasibility Verification Engine

## 1. Purpose
Verify whether each developer requirement from Engine 02 (`candidates.json` and optionally `review_required.json`) is genuinely absent from the pinned target repository baseline (`novelty_status`), statically feasible within a self-contained coding task (`feasibility_status`), within non-bug-fix feature-development scope (`feature_scope`), and how eligible candidates vary across functional domains and modules (`DiversityProfile`).

## 2. Current Implementation Status
`IMPLEMENTED`, `VERIFIED` (`1.1.0` Structural Evidence Hardening verified across synthetic non-Click suite and read-only `target/click` accepted-only + combined-pool assessments with byte-identical replay). Package: `repoforge.assess`, CLI: `python -m repoforge assess`.

## 3. Inputs
- Clean Git target checkout (`--repo PATH`, optional `--expected-head SHA`)
- Verified `RepoIndex` (`--repo-index`, or computed read-only on demand)
- One or more verified `GitHubSnapshot` files (`--snapshot`, repeatable; required to cross-verify raw issue payloads)
- One or more Phase 2 `CandidateManifest` files (`--candidates`, repeatable)
- Optional `ReviewRequiredManifest` files (`--review-required` with `--include-review-required`)

## 4. Outputs
Default paths (isolated per run via CLI flags when comparing pools):
- `artifacts/assessment/novelty_assessments.json` (`RequirementAnalysis` + `NoveltyAssessment`)
- `artifacts/assessment/feasibility_assessments.json` (`FeasibilityAssessment` with `runtime_verified: false`)
- `artifacts/assessment/impact_analysis.json` (`SourceImpactAssessment`, `DiversityProfile`, `DiversityRelationship`)
- `artifacts/assessment/eligible_candidates.json` (`EligibilityDecision` where `outcome="eligible"`, diversity-ranked)
- `artifacts/assessment/review_required.json` (`EligibilityDecision` where `outcome="review_required"`)
- `artifacts/assessment/excluded_candidates.json` (`EligibilityDecision` where `outcome="excluded"`)
- `reports/novelty_feasibility_report.md` (deterministic Markdown assessment report)

## 5. Responsibilities
- Cross-verify every candidate record against its authentic raw snapshot entry (`owner`, `repo`, `issue_number`, title, body, labels, state, URL).
- Deduplicate across manifests/snapshots by canonical `(owner, repo, issue_number)` while preserving all contributing `SourceManifestRef` records and flagging conflicting snapshots for review.
- Read only eligible tracked source, test, typing, changelog, and documentation files safely (symlink/junction rejection, containment, size/file bounds, zero target imports or execution).
- Classify novelty (`novel`, `partially_implemented`, `already_implemented`, `uncertain`) from multi-signal AST/signature/guard/envvar/test/typing/changelog evidence without conflating issue state or missing keywords with novelty.
- Evaluate static feasibility (`feasible`, `conditional`, `infeasible`, `uncertain`), separate feature scope (`new_feature`, `enhancement`, `bug_fix`, `documentation`, `maintenance`, `uncertain`), and assign 3-way eligibility (`eligible`, `review_required`, `excluded`) without forcing a 5-task quota.

## 6. Non-Responsibilities
- Never modifies target repository files, imports target modules, or executes target/reference code (`runtime_verified=false`).
- Never generates reference implementation patches, tests, or task prompts (Engines 04–08).

## 7. Dependencies
- Engine 01 (`repoforge.intel` Git integrity, path containment, `output_guard`, atomic writes, `RepoIndex`), Engine 02 (`repoforge.demand` verified snapshots and manifests).

## 8. Data Contracts
- Defined in [repoforge/assess/models.py](../../repoforge/assess/models.py) and [DATA_CONTRACTS.md](../DATA_CONTRACTS.md) (`schema_version = "1.1.0"`, `assessment_version = "1.1.0"`, `engine = "repoforge-assess-v1"`).

## 9. Processing Workflow
1. Pre-validate all 7 output paths via `output_guard.validate_output_path_set` (protecting all inputs plus canonical `artifacts/repo_index.json`, `artifacts/demand*`, and `reports/demand*.md`).
2. Enforce clean Git baseline & `expected_head`, load/verify `RepoIndex`, load/verify snapshots and demand manifests, and deduplicate canonically.
3. Collect read-only `BaselineFacts` from eligible tracked files within `MAX_INSPECT_FILE_BYTES` / `MAX_INSPECT_FILES` limits.
4. Run behavioral requirement decomposition, novelty, impact/feasibility/scope, eligibility, and diversity analysis.
5. Verify post-write repository integrity and emit deterministic manifests & Markdown report (zero machine-specific paths or wall-clock times).

## 10. Failure Handling
- Reject missing raw snapshots, mismatched `baseline_head_sha`, tampered candidate fields, unsafe output/symlink paths, or repo modifications via typed `AssessError`/`RepoForgeError` errors.

## 11. Security Considerations
- Strictly static read-only inspection (`ast` + bounded UTF-8 reads); never runs target code, `eval`, `exec`, or untrusted issue text; protects original Phase 1/2 evidence even when omitted from CLI arguments.

## 12. Acceptance Criteria
- Correctly excludes shipped features (`#3822` `already_implemented`), eliminates uncorroborated phrase-based promotion, preserves qualified PascalCase/method/AST evidence (`_OptionParser._match_short_opt`, `Command.format_epilog`, `Context.to_info_dict`, `Option._validate`), routes genuinely ambiguous or conflicting cases cleanly to `review_required` (`#2679`, `#742`, `#2771`, `#2881`, `#2992`, `#1428`) without forcing 5 tasks, and replays byte-identically.

## 13. Testing Strategy
- Automated synthetic non-Click (`acme/mycli`, `acme/pyforge`) + read-only Click integration suite under `tests/assess/` covering provenance tampering, intra-manifest duplicate rejection, stale `RepoIndex` file hashes, conflicting snapshots, AST rejection guards, formatting placeholders, returned dict keys, context-manager wrapping, example vs. requested param separation, incomplete inspection warnings, bug-fix exclusion, symlink rejection, archived evidence protection, and deterministic replay (`54 passed, 2 skipped` total).

## 14. Known Limitations
- Static AST equivalence cannot verify arbitrary runtime control-flow or dynamic metaprogramming; superficial symbol matches without structural proof of absence stay `uncertain` (`review_required`).
- `feasibility_status` reflects static structural checks only (`runtime_verified=false`); passing builds/tests remain unverified until Engines 05–08.

## 15. Related Documentation
- [PIPELINE.md](../PIPELINE.md), [DATA_CONTRACTS.md](../DATA_CONTRACTS.md), [SECURITY.md](../SECURITY.md), [ADR-0012](../adr/ADR-0012-novelty-and-feasibility-assessment.md).
