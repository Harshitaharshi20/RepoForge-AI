# Engine 05: Isolated Reference Implementation Engine

## 1. Purpose
Produce a clean, minimal reference implementation patch for each generated coding task inside an isolated Git clone/worktree/container so target checkouts remain completely untouched.

## 2. Current Implementation Status
`PLANNED` (not started).

## 3. Inputs
- `TaskSpecification` from Engine 04
- Clean pinned baseline commit (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`)

## 4. Outputs
- Isolated `reference.patch` diff and modified-file inventory per task under `artifacts/tasks/<task_id>/`

## 5. Responsibilities
- Provision an isolated copy/worktree/container from the pinned baseline.
- Synthesize or apply reference changes strictly within the isolated workspace.
- Capture unified diff (`git diff`) and enforce scope boundaries via Engine 06.

## 6. Non-Responsibilities
- Never modifies `target/click` or workspace repository files.
- Does not generate independent evaluation tests (owned by Engine 07).

## 7. Dependencies
- Engine 04 (`TaskSpecification`), Engine 06 (Code Safety & Isolation), `git` / `docker`.

## 8. Data Contracts
- `ReferencePatchBundle`: `task_id`, `baseline_head_sha`, `patch_sha256`, `changed_files`, `diff_stat`.

## 9. Processing Workflow
1. Create ephemeral isolated clone at pinned baseline SHA.
2. Implement feature against `TaskSpecification`.
3. Export `reference.patch` and destroy/archive ephemeral workspace safely.

## 10. Failure Handling
- Discard patches touching disallowed files, introducing syntax errors, or violating baseline immutability.

## 11. Security Considerations
- Mandatory isolation (Engine 06 + [ADR-0009](../adr/ADR-0009-isolated-reference-implementations.md)); no credentials mounted inside target execution containers.

## 12. Acceptance Criteria
- Cleanly applying `reference.patch` to a fresh baseline checkout passes existing tests and new Engine 07 tests.

## 13. Testing Strategy
- Patch-applicability checks (`git apply --check`), isolated diff validation, and target-integrity assertions.

## 14. Known Limitations
- Complex cross-module features may require iterative refinement before passing Engine 08 verification.

## 15. Related Documentation
- [06_CODE_SAFETY_ISOLATION.md](06_CODE_SAFETY_ISOLATION.md), [07_TEST_GENERATION.md](07_TEST_GENERATION.md), [ADR-0009](../adr/ADR-0009-isolated-reference-implementations.md).
