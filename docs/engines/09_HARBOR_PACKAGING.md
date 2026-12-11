# Engine 09: Harbor-Compatible Task Packaging Engine

## 1. Purpose
Package verified coding tasks, isolated Docker environments, evaluation tests, reference solutions, and complete Demand-to-Code Evidence Chains into Harbor-compatible task bundles for hackathon submission.

## 2. Current Implementation Status
`PLANNED` (not started; exact official Harbor schema details await confirmation per [HACKATHON_REQUIREMENTS.md](../HACKATHON_REQUIREMENTS.md)).

## 3. Inputs
- Verified task bundles passing Engine 08 (`TaskSpecification`, `reference.patch`, `test.patch`, `ValidationResult`)
- Evidence Chain metadata from Engines 01–08

## 4. Outputs
- Harbor-compatible task directories under `artifacts/harbor/<task_id>/`
- Bundle manifest and submission summary (`reports/submission_summary.md`)

## 5. Responsibilities
- Generate reproducible container definitions pinned to Click `8.5.1` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`).
- Package task prompt, test runner script, and reference solution in Harbor-compatible layout.
- Embed full Demand-to-Code Evidence Chain provenance without leaking solutions into evaluation prompts.
- Smoke-test packaged Harbor bundles end-to-end inside Docker.

## 6. Non-Responsibilities
- Never modifies `target/click`.
- Does not invent Harbor schema fields beyond verified specs (`NOT_VERIFIED` until official Harbor spec is confirmed).

## 7. Dependencies
- Engine 08 (`VerificationReport`), Docker (`29.1.3`).

## 8. Data Contracts
- `HarborTaskPackage` (exact field schema `NOT_VERIFIED` pending official Harbor spec confirmation).

## 9. Processing Workflow
1. Validate Engine 08 verification pass for >= 5 distinct tasks.
2. Emit Harbor task bundle directory + Dockerfile + test script + evidence manifest.
3. Run container build and baseline-fail / solution-pass smoke check.

## 10. Failure Handling
- Reject packaging any task lacking complete Engine 08 verification or missing evidence-chain links.

## 11. Security Considerations
- No secrets, tokens, or host paths embedded in container images or task bundles.

## 12. Acceptance Criteria
- At least 5 distinct, verified Click feature tasks packaged cleanly and passing container verification.

## 13. Testing Strategy
- Structural bundle linter + Docker container verification run per packaged task.

## 14. Known Limitations
- Official Harbor format specification is not yet present in the workspace (`BLOCKED` / `NOT_VERIFIED` pending confirmation).

## 15. Related Documentation
- [HACKATHON_REQUIREMENTS.md](../HACKATHON_REQUIREMENTS.md), [SUBMISSION.md](../SUBMISSION.md), [DEPLOY.md](../DEPLOY.md), [08_VERIFICATION.md](08_VERIFICATION.md).
