# Engine 07: Independent Test Generation Engine

## 1. Purpose
Generate independent feature and regression tests from `TaskSpecification` (Engine 04) and `RepoIndex` test conventions (Engine 01) to validate new behavior without relying on the reference patch's internal implementation details.

## 2. Current Implementation Status
`IMPLEMENTED` for offline-authored pytest generation and optional baseline execution via `repoforge generate-tests`. The generator checks the specification package disposition and contract coverage, verifies the repository index against the live baseline, and binds named pytest functions to the approved scenarios, acceptance criteria and clauses.

The command emits `test.patch` and `test_manifest.json` to a separate, fresh output directory. The manifest records authored provenance, input and output SHA-256 digests, test inventory, workspace provenance and deferred static constraints. An optional run also writes `baseline.log` and records case-level outcomes. Click #3022 exercised this workflow with 71 cases on the pinned baseline. Oracle and mutation verification are pending.

## 3. Inputs
- `TaskSpecification` (Engine 04)
- `RepoIndex` (`tests/` structure, `conftest.py` fixtures like `runner`, pytest options)

## 4. Outputs
- `test.patch` (independent `pytest` suite per task under `artifacts/tasks/<task_id>/`)

## 5. Responsibilities
- Generate tests verifying acceptance criteria, edge cases, CLI/API behavior, and error conditions.
- Follow target repository pytest conventions (e.g., Click's `CliRunner` fixture, `filterwarnings = ["error"]`).
- Ensure generated tests avoid private implementation coupling where public contracts suffice.

## 6. Non-Responsibilities
- Never peeks at `reference.patch` implementation internals to avoid circular/tautological assertions.
- Never writes directly into `target/click/tests/`.

## 7. Dependencies
- Engine 01 (`RepoIndex`), Engine 04 (`TaskSpecification`).

## 8. Data Contracts
- `GeneratedTestSuite`: `task_id`, `test_patch_sha256`, `test_files`, `test_count`.

## 9. Processing Workflow
1. Inspect `TaskSpecification` acceptance criteria and `RepoIndex` test patterns.
2. Generate `pytest` test file(s) as `test.patch`.
3. Hand off to Engine 08 for fail-before / pass-after and anti-cheating verification.

## 10. Failure Handling
- Reject syntactically invalid test patches or tests that pass on the unmodified baseline.

## 11. Security Considerations
- Run only inside Engine 06 isolated execution environment; no network access during test execution.

## 12. Acceptance Criteria
- Generated tests **fail** on unmodified Click `8.5.1` baseline and **pass** when `reference.patch` is applied.

## 13. Testing Strategy
- Verified by Engine 08 fail-before / pass-after and mutation gates.

## 14. Known Limitations
- Weak assertions can pass trivially or miss edge cases; requires Engine 08 mutation validation.

## 15. Related Documentation
- [04_TASK_GENERATION.md](04_TASK_GENERATION.md), [08_VERIFICATION.md](08_VERIFICATION.md), [VALIDATION.md](../VALIDATION.md).
