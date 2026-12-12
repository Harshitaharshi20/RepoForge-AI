# Innodata AI Hackathon — Track 1 Requirements

**Track**: Innodata AI Hackathon — Track 1: Coding Task Factory  
**Status**: `IN_PROGRESS` (first task exported and runtime-verified locally)

---

## 1. Confirmed Requirements (From Project Brief)

| # | Requirement | Mapping | Status |
| --- | --- | --- | --- |
| 1 | Repository intelligence | [01_REPOSITORY_INTELLIGENCE.md](engines/01_REPOSITORY_INTELLIGENCE.md) | `IMPLEMENTED`, `VERIFIED` |
| 2 | Developer demand mining | [02_DEMAND_MINING.md](engines/02_DEMAND_MINING.md) | `IMPLEMENTED`, `VERIFIED` |
| 3 | Novelty and feasibility verification | [03_NOVELTY_FEASIBILITY.md](engines/03_NOVELTY_FEASIBILITY.md) | `IMPLEMENTED`, `VERIFIED` |
| 4 | Structured coding task generation | [04_TASK_GENERATION.md](engines/04_TASK_GENERATION.md) | Approved specification for #3022 |
| 5 | Isolated reference implementation | [05_REFERENCE_IMPLEMENTATION.md](engines/05_REFERENCE_IMPLEMENTATION.md) | Reviewed local disposable workspace for #3022 |
| 6 | Independent test generation | [07_TEST_GENERATION.md](engines/07_TEST_GENERATION.md) | 71 executable cases for #3022 |
| 7 | Feature and regression verification | [08_VERIFICATION.md](engines/08_VERIFICATION.md) | Local NOP, Oracle, and regression gates passed for #3022 |
| 8 | Mutation and anti-cheating validation | [08_VERIFICATION.md](engines/08_VERIFICATION.md) | Five intended defects detected for #3022 |
| 9 | Harbor-compatible task packaging | [09_HARBOR_PACKAGING.md](engines/09_HARBOR_PACKAGING.md) | Deterministic export for #3022. Harbor execution pending. |
| 10 | At least five distinct validated feature tasks | [SUBMISSION.md](SUBMISSION.md) | `PLANNED` |

### Hard Constraints

- **No bug-fix tasks**: Only genuine feature/enhancement tasks are eligible.
- **Pinned clean baseline**: Every task originates from unmodified `target/click` at `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` (Click `8.5.1`).
- **Evidence chain**: Maintain end-to-end Demand-to-Code Evidence Chain provenance.

---

## 2. Awaiting Confirmation (`NOT_VERIFIED`)

Official hackathon specification documents are not present inside the workspace. The first export uses upstream Harbor's documented single-step schema 1.4. Hackathon-specific metadata, required Harbor release, judging weights, deadlines, and runtime caps remain unconfirmed. [Harbor configuration](https://github.com/harbor-framework/harbor/blob/main/docs-mintlify/tasks/configuration.mdx)
