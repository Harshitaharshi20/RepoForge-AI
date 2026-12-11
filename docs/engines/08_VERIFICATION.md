# Engine 08: Feature, Regression & Anti-Cheating Verification Engine

## 1. Purpose
Independently verify that every generated coding task has valid fail-before / pass-after behavior, preserves all upstream baseline tests, and resists trivial/cheating solutions via mutation checks.

## 2. Current Implementation Status
`PLANNED` (not started).

## 3. Inputs
- Clean pinned baseline (`cf19179e...`)
- `reference.patch` (Engine 05) and `test.patch` (Engine 07)
- Upstream baseline evidence ([reports/baseline.txt](../../reports/baseline.txt))

## 4. Outputs
- `ValidationResult` per task (`baseline_fail_ok`, `patch_pass_ok`, `regression_pass_ok`, `mutation_kill_rate`, `status`)
- `reports/verification_report.md`

## 5. Responsibilities
- **Gate 1 (Fail-Before)**: Apply `test.patch` to clean baseline → confirm new feature tests fail.
- **Gate 2 (Pass-After)**: Apply `reference.patch` + `test.patch` → confirm new feature tests pass.
- **Gate 3 (Regression)**: Run full upstream test suite inside isolated environment → confirm zero regressions vs. `reports/baseline.txt` (`2356 passed`).
- **Gate 4 (Mutation / Anti-Cheating)**: Mutate reference changes (no-op, inverted conditions, missing checks) → confirm `test.patch` catches broken implementations.

## 6. Non-Responsibilities
- Never fabricates or extrapolates test counts; reports exact observed pytest results.
- Never mutates `target/click`.

## 7. Dependencies
- Engines 05, 06, 07; Docker / isolated Python environment.

## 8. Data Contracts
- `VerificationReport`: `task_id`, `baseline_head_sha`, `gate_results`, `pytest_summary`, `mutation_results`, `verified: bool`.

## 9. Processing Workflow
1. Provision isolated baseline container via Engine 06.
2. Execute Gates 1–4 sequentially and capture full stdout/stderr logs.
3. Promote only tasks passing all 4 gates to Engine 09.

## 10. Failure Handling
- Any gate failure disqualifies or flags the task for regeneration; partial passes are never marked `VERIFIED`.

## 11. Security Considerations
- Runs offline in isolated containers; anti-cheating checks detect hardcoded outputs or test tampering.

## 12. Acceptance Criteria
- >= 5 distinct Click feature tasks pass all 4 verification gates with reproducible logs.

## 13. Testing Strategy
- Self-tests using known-good, known-broken, and baseline-passing synthetic task bundles.

## 14. Known Limitations
- Mutation operators may not cover every semantic defect; upstream Click stress tests (`31000 deselected`) follow upstream `addopts`.

## 15. Related Documentation
- [VALIDATION.md](../VALIDATION.md), [06_CODE_SAFETY_ISOLATION.md](06_CODE_SAFETY_ISOLATION.md), [07_TEST_GENERATION.md](07_TEST_GENERATION.md), [09_HARBOR_PACKAGING.md](09_HARBOR_PACKAGING.md).
