# Engine 04: Structured Coding Task Generation Engine

## 1. Purpose
Convert verified novel, feasible feature candidates into clear, self-contained, repository-grounded coding task specifications without leaking reference solution diffs or generating bug-fix tasks.

## 2. Current Implementation Status
`PLANNED` (not started).

## 3. Inputs
- Evaluated candidates from Engine 03
- `RepoIndex` (`artifacts/repo_index.json`)

## 4. Outputs
- Per-task specification files under `artifacts/tasks/<task_id>/task_spec.json` and `prompt.md`

## 5. Responsibilities
- Formulate clear behavioral requirements, public API expectations, edge cases, and non-goals grounded in Click `8.5.1`.
- Enforce non-bug-fix policy and pinned baseline provenance (`cf19179e...`).
- Prevent leakage of internal implementation hints or solution patches into task prompts.

## 6. Non-Responsibilities
- Never implements solutions or writes tests directly.
- Never mutates `target/click`.

## 7. Dependencies
- Engine 01 (`RepoIndex`), Engine 03 (evaluated candidates).

## 8. Data Contracts
- `TaskSpecification`: `task_id`, `candidate_id`, `baseline_head_sha`, `title`, `problem_statement`, `acceptance_criteria`, `out_of_scope`, `evidence_chain_ref`.

## 9. Processing Workflow
1. Select approved candidates from Engine 03.
2. Bind repository context (target package/API entrypoints) from `RepoIndex`.
3. Generate and schema-validate task specifications and leak-free prompts.

## 10. Failure Handling
- Reject tasks missing acceptance criteria, referencing non-existent baseline symbols, or resembling bug fixes.

## 11. Security Considerations
- Sanitize untrusted GitHub issue text before incorporating requirements; maintain output path guards.

## 12. Acceptance Criteria
- At least 5 distinct, self-contained feature task specifications grounded in `target/click` `8.5.1`.

## 13. Testing Strategy
- Schema validation, non-leakage linting, and baseline-symbol existence checks.

## 14. Known Limitations
- Prompt clarity ultimately depends on upstream demand specificity and acceptance-criteria precision.

## 15. Related Documentation
- [VISION.md](../VISION.md), [SYNTHESIS.md](../SYNTHESIS.md), [03_NOVELTY_FEASIBILITY.md](03_NOVELTY_FEASIBILITY.md), [05_REFERENCE_IMPLEMENTATION.md](05_REFERENCE_IMPLEMENTATION.md).
