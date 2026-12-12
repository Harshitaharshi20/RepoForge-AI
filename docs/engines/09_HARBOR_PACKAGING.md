# Engine 09: Harbor-Compatible Task Packaging Engine

## 1. Purpose
Package verified coding tasks, isolated Docker environments, evaluation tests, reference solutions, and complete Demand-to-Code Evidence Chains into Harbor-compatible task bundles for hackathon submission.

## 2. Current Implementation Status
`IMPLEMENTED` for deterministic single-task export via `repoforge package-harbor`. The output follows Harbor's published single-step Docker layout and `task.toml` schema 1.4. Harbor runtime execution and any hackathon-specific extensions remain unverified. [Task layout](https://github.com/harbor-framework/docs/blob/main/cli/tasks.mdx) · [Configuration schema](https://github.com/harbor-framework/harbor/blob/main/docs-mintlify/tasks/configuration.mdx)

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
- The Harbor task lives in `task/`. The sibling `evidence/` and `manifest.json` are operator-side provenance files outside the Docker build context. The approved runtime report is pinned by a caller-supplied SHA-256, and the exporter checks source identities, digests, and recorded cases.

## 9. Processing Workflow
1. Validate the Engine 08 pass for one task. Five distinct verified tasks remain a submission requirement.
2. Emit Harbor task bundle directory + Dockerfile + test script + evidence manifest.
3. Run container build and baseline-fail / solution-pass smoke check.

## 10. Failure Handling
- Reject packaging any task lacking complete Engine 08 verification or missing evidence-chain links.

## 11. Security Considerations
- The Docker environment contains the verified baseline and dependency pins. Harbor uploads the verifier and Oracle solution separately. The operator-side evidence may include local execution paths and should remain outside the submitted task directory.

## 12. Acceptance Criteria
- At least 5 distinct, verified Click feature tasks packaged cleanly and passing container verification.

## 13. Testing Strategy
- Structural bundle linter + Docker container verification run per packaged task.

## 14. Known Limitations
- Docker 29.1.3 was reachable. Harbor tooling and the required cached base image were absent. No image was pulled and no tooling was installed.
- The generated package bytes are deterministic for the same inputs. The Docker base uses a versioned tag, and the dependency pins specify versions. Confirm the resolved image digest and wheel hashes before claiming byte-reproducible container builds.

## 15. Related Documentation
- [HACKATHON_REQUIREMENTS.md](../HACKATHON_REQUIREMENTS.md), [SUBMISSION.md](../SUBMISSION.md), [DEPLOY.md](../DEPLOY.md), [08_VERIFICATION.md](08_VERIFICATION.md).
