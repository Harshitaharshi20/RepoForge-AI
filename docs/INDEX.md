# RepoForge AI Documentation Index

**Project**: RepoForge AI — Demand-to-Verified Coding Task Factory  
**Tagline**: *From real developer problems to verified, regression-safe coding challenges.*  
**Core Principle**: *AI proposes. RepoForge verifies. Developers remain in control.*  
**Current Checkpoint**: `b98e999` (+ uncommitted Phase 4 / 4.3 `1.2.0` AI Task Specification Generator awaiting review)

---

## Status Legend

| Label | Meaning |
| --- | --- |
| `IMPLEMENTED` | Code exists in the repository at the current checkpoint. |
| `VERIFIED` | Executed and confirmed by automated tests or direct tool output. |
| `IN_PROGRESS` | Actively under implementation. |
| `APPROVED_DESIGN` | Specification reviewed and approved for implementation. |
| `PROPOSED` | Detailed design written; awaiting approval. |
| `PLANNED` | Future milestone scope; not yet designed in detail or started. |
| `BLOCKED` | Waiting on missing prerequisites, credentials, or external input. |
| `NOT_VERIFIED` | Claim, packaging path, or check not yet executed in this environment. |

---

## Required Reading Order for Agents & Developers

1. [INDEX.md](INDEX.md) — Navigation hub and status legend
2. [PROJECT_STATUS.md](PROJECT_STATUS.md) — Current verified state, metrics, and limitations
3. [SPEC.md](SPEC.md) — System specification and boundaries
4. [ARCHITECTURE.md](ARCHITECTURE.md) — System architecture and module boundaries
5. [SECURITY.md](SECURITY.md) — Threat model, safety guards, and untrusted-data rules
6. [DEVELOPMENT.md](DEVELOPMENT.md) — Environment, workflow, and verification standards
7. Relevant Engine Specification under [engines/](engines/01_REPOSITORY_INTELLIGENCE.md)
8. Relevant Architecture Decision Records under [DECISIONS.md](DECISIONS.md) and `adr/`

---

## Core Documentation

| Document | Purpose | Primary Status |
| --- | --- | --- |
| [VISION.md](VISION.md) | Product vision, hackathon scope vs. future product roadmap | `IMPLEMENTED` (scope defined) |
| [SPEC.md](SPEC.md) | Functional & non-functional system specification | `IMPLEMENTED` / `PROPOSED` |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Package layout, boundaries, and diagrams | `IMPLEMENTED` / `PROPOSED` |
| [ROADMAP.md](ROADMAP.md) | Phased delivery plan across hackathon & post-hackathon | `IMPLEMENTED` / `PLANNED` |
| [DEVELOPMENT.md](DEVELOPMENT.md) | Local setup, coding rules, and test workflow | `IMPLEMENTED` |
| [DECISIONS.md](DECISIONS.md) | Index of Architecture Decision Records | `IMPLEMENTED` / `PROPOSED` |
| [DATA_CONTRACTS.md](DATA_CONTRACTS.md) | Versioned schemas and artifact contracts | `IMPLEMENTED` / `PROPOSED` |
| [PIPELINE.md](PIPELINE.md) | End-to-end 10-stage task factory workflow | `IMPLEMENTED` / `PLANNED` |
| [SYNTHESIS.md](SYNTHESIS.md) | Demand-to-Code Evidence Chain synthesis model | `PROPOSED` / `PLANNED` |
| [SECURITY.md](SECURITY.md) | Safety controls, integrity checks, and limitations | `IMPLEMENTED` |
| [VALIDATION.md](VALIDATION.md) | Test suites, verification evidence, and check results | `VERIFIED` / `NOT_VERIFIED` |
| [USAGE.md](USAGE.md) | Implemented & planned CLI usage reference | `IMPLEMENTED` / `PROPOSED` |
| [DEPLOY.md](DEPLOY.md) | Local, Docker, and CI execution posture | `NOT_VERIFIED` |
| [RELEASING.md](RELEASING.md) | Versioning, changelog, and release checklist | `PROPOSED` |
| [HACKATHON_REQUIREMENTS.md](HACKATHON_REQUIREMENTS.md) | Innodata AI Hackathon Track 1 requirements tracker | `IN_PROGRESS` |
| [SUBMISSION.md](SUBMISSION.md) | Hackathon submission readiness checklist | `PLANNED` |
| [PROJECT_STATUS.md](PROJECT_STATUS.md) | Ground-truth checkpoint & metrics snapshot | `VERIFIED` |

---

## Engine Specifications

| Engine | Document | Status |
| --- | --- | --- |
| 01 | [01_REPOSITORY_INTELLIGENCE.md](engines/01_REPOSITORY_INTELLIGENCE.md) | `IMPLEMENTED`, `VERIFIED` |
| 02 | [02_DEMAND_MINING.md](engines/02_DEMAND_MINING.md) | `IMPLEMENTED`, `VERIFIED` |
| 03 | [03_NOVELTY_FEASIBILITY.md](engines/03_NOVELTY_FEASIBILITY.md) | `IMPLEMENTED`, `VERIFIED` |
| 04 | [04_TASK_GENERATION.md](engines/04_TASK_GENERATION.md) | `IMPLEMENTED`, `VERIFIED` (offline mock, replay & mocked HTTP) |
| 05 | [05_REFERENCE_IMPLEMENTATION.md](engines/05_REFERENCE_IMPLEMENTATION.md) | `PLANNED` |
| 06 | [06_CODE_SAFETY_ISOLATION.md](engines/06_CODE_SAFETY_ISOLATION.md) | `PLANNED` |
| 07 | [07_TEST_GENERATION.md](engines/07_TEST_GENERATION.md) | `PLANNED` |
| 08 | [08_VERIFICATION.md](engines/08_VERIFICATION.md) | `PLANNED` |
| 09 | [09_HARBOR_PACKAGING.md](engines/09_HARBOR_PACKAGING.md) | `PLANNED` |

---

## Architecture Decision Records & Diagrams

- ADR Index: [DECISIONS.md](DECISIONS.md)
- Existing ADRs (`IMPLEMENTED` / `VERIFIED`): `adr/ADR-0001` through `adr/ADR-0008`, `adr/ADR-0011`, `adr/ADR-0012`, `adr/ADR-0013`, `adr/ADR-0014`
- Proposed ADRs (`PROPOSED`): `adr/ADR-0009`, `adr/ADR-0010`
- Mermaid Diagram Sources:
  - [system_architecture.mmd](assets/system_architecture.mmd)
  - [task_factory_pipeline.mmd](assets/task_factory_pipeline.mmd)
  - [evidence_chain.mmd](assets/evidence_chain.mmd)
  - [repository_protection_workflow.mmd](assets/repository_protection_workflow.mmd)
- Root files: [README.md](../README.md), [AGENTS.md](../AGENTS.md), [CHANGELOG.md](../CHANGELOG.md)
