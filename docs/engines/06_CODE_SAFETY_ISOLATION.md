# Engine 06: Code Safety and Isolation Engine

## 1. Purpose
Enforce container/worktree isolation, patch scope validation, and resource limits for reference implementations, test execution, and future human-approved Git automation.

## 2. Current Implementation Status
`IMPLEMENTED` for disposable baseline copies and contained test additions. `PLANNED` for container execution and reference-patch intake.

`repoforge.workspace.provision_workspace` checks the exact clean Git HEAD and tracked hashes, then copies regular tracked files into a fresh owned directory under `artifacts/workspaces/`. It excludes Git metadata and rejects unsafe tracked entries, unsafe test paths and overwrites. The local runner applies structured additions, exports an add-only diff for downstream use, and checks the original HEAD, status, modes and file hashes again after cleanup. This local mode is intended for reviewed fixtures and uses application-level containment. Network and host filesystem isolation still require a verified execution sandbox.

## 3. Inputs
- Proposed patch diffs (`reference.patch`, `test.patch`)
- Execution environment configuration (Docker / isolated temp worktrees)

## 4. Outputs
- `SafetyAuditReport` (`allowed_paths_ok`, `network_isolated`, `target_integrity_verified`)

## 5. Responsibilities
- Guarantee isolated execution clones/containers cannot access host secrets or mutate `target/`.
- Validate patch blast radius (reject edits to unrelated files, CI workflows, or packaging backdoors).
- Provide foundation for future post-hackathon safety monitoring and regression-aware rollback ([VISION.md](../VISION.md)).

## 6. Non-Responsibilities
- Does not synthesize features or write tests.
- Does not auto-commit or auto-push changes without human approval ([ADR-0010](../adr/ADR-0010-human-controlled-git-operations.md)).

## 7. Dependencies
- Docker (`Docker 29.1.3` installed in environment), Git, Engine 01 integrity primitives.

## 8. Data Contracts
- `SafetyPolicy`, `SafetyAuditReport` (status, violations list, checked files).

## 9. Processing Workflow
1. Inspect patch diff headers and file paths before execution.
2. Spin up network-isolated ephemeral container/worktree mounted from clean baseline copy.
3. Run verification commands with timeouts and memory/CPU caps; discard container on completion.

## 10. Failure Handling
- Reject patches with path escapes, disallowed file edits, or post-run target mutations.

## 11. Security Considerations
- Network disabled during test execution; no `.env` or `GITHUB_TOKEN` injected into execution containers.

## 12. Acceptance Criteria
- Zero mutations to host workspace or `target/click`; disallowed patch paths deterministically blocked.

## 13. Testing Strategy
- Adversarial patch diffs (path traversal, `.github/workflows` edits, binary drops) tested in isolated fixtures.

## 14. Known Limitations
- Full container isolation depends on Docker daemon availability on the host.

## 15. Related Documentation
- [SECURITY.md](../SECURITY.md), [05_REFERENCE_IMPLEMENTATION.md](05_REFERENCE_IMPLEMENTATION.md), [08_VERIFICATION.md](08_VERIFICATION.md), [ADR-0009](../adr/ADR-0009-isolated-reference-implementations.md), [ADR-0010](../adr/ADR-0010-human-controlled-git-operations.md).
