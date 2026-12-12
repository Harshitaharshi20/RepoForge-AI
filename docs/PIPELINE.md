# RepoForge AI — End-to-End Pipeline

Diagram source: [assets/task_factory_pipeline.mmd](assets/task_factory_pipeline.mmd)

---

## Stage Overview

| Stage | Engine | Input | Primary Output | Status |
| --- | --- | --- | --- | --- |
| 1 | [01 Repository Intelligence](engines/01_REPOSITORY_INTELLIGENCE.md) | Clean pinned Git checkout (`target/click`) | `artifacts/repo_index.json`, `reports/repo_intel_v1.md` | `IMPLEMENTED`, `VERIFIED` |
| 2 | [02 Demand Mining](engines/02_DEMAND_MINING.md) | `RepoIndex` + GitHub remote / offline snapshot | `artifacts/demand*/*.json`, `reports/demand*.md` | `IMPLEMENTED`, `VERIFIED` |
| 3 | [03 Novelty & Feasibility](engines/03_NOVELTY_FEASIBILITY.md) | `RepoIndex` + verified snapshots + `candidates.json` | `artifacts/assessment*/*.json`, `reports/novelty_feasibility*.md` | `IMPLEMENTED`, `VERIFIED` |
| 4 | [04 Task Generation](engines/04_TASK_GENERATION.md) | Verified Phase 3 candidates + `RepoIndex` + raw snapshots | `artifacts/tasks/<task-id>/<generation-id>/*` (`COMPLETE.json`) | `IMPLEMENTED`, `VERIFIED` (offline) |
| 5 | [05 Reference Implementation](engines/05_REFERENCE_IMPLEMENTATION.md) | Task spec + isolated clone | Reference solution patch | `PLANNED` |
| 6 | [06 Code Safety & Isolation](engines/06_CODE_SAFETY_ISOLATION.md) | Isolated workspace + patch | Scoped safety & container isolation guarantees | `PLANNED` |
| 7 | [07 Test Generation](engines/07_TEST_GENERATION.md) | Task spec + `RepoIndex` test patterns | Independent feature & regression tests | `PLANNED` |
| 8 | [08 Verification](engines/08_VERIFICATION.md) | Pinned baseline + reference patch + tests | Fail-before / pass-after / mutation proof | `PLANNED` |
| 9 | [09 Harbor Packaging](engines/09_HARBOR_PACKAGING.md) | Verified tasks (>= 5 distinct feature tasks) | Harbor-compatible task packages | `PLANNED` |

---

## Pipeline Invariants

1. **No Target Mutation**: Stages 1–4 are read-only against `target/click`; Stage 5+ executes patches and tests exclusively inside isolated clones/containers.
2. **Evidence Propagation & Stable Contracts**: Every stage preserves upstream fingerprints (`baseline_head_sha`, `snapshot_fingerprint`, `candidate_id`). Stage 4 (`1.2.0`) binds approved human choices as immutable `StableContractClause` records verified through a deterministic `ContractCoverageMatrix` and enforces strict cross-version replay boundaries.
3. **Bug-Fix Exclusion**: Bug-fix, documentation, question, maintenance, and ambiguous issues are filtered out in Stage 2 before task synthesis.
