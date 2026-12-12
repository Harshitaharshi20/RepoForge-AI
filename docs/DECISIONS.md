# RepoForge AI — Architecture Decision Records (Index)

This document indexes all Architecture Decision Records (ADRs) under `docs/adr/`.

---

## Implemented Decisions (`IMPLEMENTED`, `VERIFIED`)

| ID | Title | Status | Link |
| --- | --- | --- | --- |
| ADR-0001 | Deterministic AST-Based Repository Analysis | `IMPLEMENTED`, `VERIFIED` | [ADR-0001](adr/ADR-0001-deterministic-ast-repository-analysis.md) |
| ADR-0002 | Pinned Clean Git Baseline | `IMPLEMENTED`, `VERIFIED` | [ADR-0002](adr/ADR-0002-pinned-clean-git-baseline.md) |
| ADR-0003 | Tracked-File-Only Indexing | `IMPLEMENTED`, `VERIFIED` | [ADR-0003](adr/ADR-0003-tracked-file-only-indexing.md) |
| ADR-0004 | SHA-256 Repository Integrity Checks | `IMPLEMENTED`, `VERIFIED` | [ADR-0004](adr/ADR-0004-sha256-repository-integrity-checks.md) |
| ADR-0005 | Heuristic Test Mappings vs. Runtime Coverage | `IMPLEMENTED`, `VERIFIED` | [ADR-0005](adr/ADR-0005-heuristic-test-mappings-vs-runtime-coverage.md) |
| ADR-0006 | Protected Output Paths and Atomic Writes | `IMPLEMENTED`, `VERIFIED` | [ADR-0006](adr/ADR-0006-protected-output-paths-and-atomic-writes.md) |
| ADR-0015 | Disposable tracked-file copies for local baseline checks | `IMPLEMENTED`, `VERIFIED` | [ADR-0015](adr/ADR-0015-disposable-baseline-copies.md) |

---

## Proposed Decisions (`PROPOSED`)

| ID | Title | Status | Link |
| --- | --- | --- | --- |
| ADR-0007 | Real Developer Demand Mining via GitHub REST API | `IMPLEMENTED`, `VERIFIED` (Issues API live + offline; Search API live `state=open` + offline verified) | [ADR-0007](adr/ADR-0007-real-developer-demand-mining.md) |
| ADR-0008 | GitHub Snapshot Caching and Offline Replay | `IMPLEMENTED`, `VERIFIED` | [ADR-0008](adr/ADR-0008-github-snapshot-caching-and-offline-replay.md) |
| ADR-0009 | Isolated Reference Implementations | `PROPOSED` | [ADR-0009](adr/ADR-0009-isolated-reference-implementations.md) |
| ADR-0010 | Human-Controlled Git Operations | `PROPOSED` | [ADR-0010](adr/ADR-0010-human-controlled-git-operations.md) |
| ADR-0011 | Adaptive Multi-Signal Classification and Three-Way Disposition Routing | `IMPLEMENTED`, `VERIFIED` | [ADR-0011](adr/ADR-0011-adaptive-classification-and-three-way-routing.md) |
| ADR-0012 | Static Evidence-Backed Novelty, Feasibility, and Diversity Assessment | `IMPLEMENTED`, `VERIFIED` | [ADR-0012](adr/ADR-0012-novelty-and-feasibility-assessment.md) |
| ADR-0013 | Provider-Independent AI Task Specification Generation and Deterministic Replay | `IMPLEMENTED`, `VERIFIED` offline (`mock`, `replay`, mocked HTTP) | [ADR-0013](adr/ADR-0013-ai-task-specification-generation-and-replay.md) |
| ADR-0014 | Stable Behavioral Contracts, Non-Positional Approval Binding, and Coverage Matrix | `IMPLEMENTED`, `VERIFIED` offline (`1.2.0` coverage, non-positional contracts, prompt budgets, cross-version guards) | [ADR-0014](adr/ADR-0014-stable-behavioral-contracts-and-approval-coverage.md) |
