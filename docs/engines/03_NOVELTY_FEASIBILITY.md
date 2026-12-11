# Engine 03: Novelty and Feasibility Verification Engine

## 1. Purpose
Verify whether each `FeatureCandidate` from Engine 02 is genuinely absent from the pinned target repository baseline (`novelty_status`) and technically feasible within a self-contained coding task (`feasibility_status`).

## 2. Current Implementation Status
`PLANNED` (not started).

## 3. Inputs
- `artifacts/repo_index.json` (`RepoIndex` from Engine 01)
- `artifacts/demand/candidates.json` (from Engine 02)
- Read-only access to tracked source, tests, docs, and `CHANGES.md` in `target/click`

## 4. Outputs
- `artifacts/feasibility/evaluated_candidates.json` (updates `novelty_status` and `feasibility_status` from `"pending"` to verified verdicts with evidence)
- `reports/novelty_feasibility_report.md`

## 5. Responsibilities
- Detect features already implemented in Click `8.5.1` (reconciling historical baseline vs. newer GitHub issue state).
- Assess architectural scope, affected modules/symbols, external dependency constraints, and testability.
- Filter out already-shipped, infeasible, or underspecified candidates with cited file/symbol evidence.

## 6. Non-Responsibilities
- Never modifies target repository files.
- Never generates reference patches or task prompts.

## 7. Dependencies
- Engine 01 (`RepoIndex`), Engine 02 (`candidates.json`).

## 8. Data Contracts
- Extends `FeatureCandidate` with `NoveltyEvidence` and `FeasibilityAssessment` (`status: "novel" | "already_implemented" | "infeasible" | "rejected"`).

## 9. Processing Workflow
1. Load `RepoIndex` and `candidates.json`; verify matching `baseline_head_sha`.
2. Search indexed modules, symbols, and tracked docs/changelogs for existing support.
3. Score scope & dependency feasibility; emit ranked novel, feasible candidates.

## 10. Failure Handling
- Reject mismatched `baseline_head_sha`; mark uncertain candidates conservatively as non-selected with explicit rationale.

## 11. Security Considerations
- Strictly read-only target inspection; external issue text remains untrusted data.

## 12. Acceptance Criteria
- Correctly rejects already-implemented features and produces >= 5 distinct novel, feasible feature candidates for Click `8.5.1`.

## 13. Testing Strategy
- Fixture repositories containing already-implemented vs. absent features; mocked/replay Click candidates.

## 14. Known Limitations
- Semantic equivalence between an issue request and existing code may require human review or carefully bounded verification.

## 15. Related Documentation
- [PIPELINE.md](../PIPELINE.md), [SYNTHESIS.md](../SYNTHESIS.md), [02_DEMAND_MINING.md](02_DEMAND_MINING.md), [04_TASK_GENERATION.md](04_TASK_GENERATION.md).
