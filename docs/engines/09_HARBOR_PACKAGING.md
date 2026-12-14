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
- The direct Docker fallback runs the packaged scripts with read-only test and Oracle-only solution mounts, a writable verifier output mount, and `--network none`. It reports `DIRECT_DOCKER_VERIFIED` only when rewards, case identities, and target integrity match. This result is separate from Harbor runtime verification.

## 14. Known Limitations
- Harbor 0.28.0 is now installed in a separate Windows environment and the approved task image built with Docker 29.1.3. The runtime attempt stopped before NOP verification because the installed backend requires `CONFIG_NFT_FIB_INET` to enforce the task's no-network policy. A Docker daemon with that kernel capability and access to Harbor's pinned egress sidecar base is needed to continue. See [validation evidence](../VALIDATION.md).
- The generated package bytes are deterministic for the same inputs. The Docker base uses a versioned tag, and the dependency pins specify versions. Confirm the resolved image digest and wheel hashes before claiming byte-reproducible container builds.
- The historical Click #3022 image contains CRLF in `src/click/utils.py` while its archived `reference.patch` uses LF; that historical package remains preserved untouched (`--oracle-lf-path` used in Direct Docker). Starting in Phase B, `adapt_patch_to_archive(...)` in `repoforge.harbor_packaging` aligns newly exported `task/solution/reference.patch` hunk line endings to the exact archived `baseline.tar` bytes (preserving original `baseline.tar` and `evidence/reference.patch` bytes), verified via `DIRECT_DOCKER_VERIFIED` on `5bbaaeb44a6c` with `oracle_crlf_normalized_files: {}`.

## 15. Related Documentation
- [HACKATHON_REQUIREMENTS.md](../HACKATHON_REQUIREMENTS.md), [SUBMISSION.md](../SUBMISSION.md), [DEPLOY.md](../DEPLOY.md), [08_VERIFICATION.md](08_VERIFICATION.md).
