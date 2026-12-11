# RepoForge AI — Product Vision

**Tagline**: *From real developer problems to verified, regression-safe coding challenges.*  
**Core Principle**: *AI proposes. RepoForge verifies. Developers remain in control.*

---

## 1. Mission

RepoForge AI transforms real developer requirements into repository-grounded, independently verified coding challenges for the **Innodata AI Hackathon (Track 1: Coding Task Factory)**.

Instead of synthesizing synthetic toy problems or fragile bug-fix clones, RepoForge AI grounds every challenge in an unmodified, pinned open-source repository baseline (`pallets/click` `8.5.1`, commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`) and proves each task end-to-end with independent tests, verification gates, and Harbor-compatible packaging.

---

## 2. Signature Innovation: Demand-to-Code Evidence Chain

Every task emitted by RepoForge AI must preserve a complete, auditable **Demand-to-Code Evidence Chain**:

1. **Real Developer Demand**: Verifiable GitHub issue provenance (URL, timestamps, labels, snapshot fingerprint).
2. **Repository Grounding**: Exact modules, symbols, and configuration from the pinned clean baseline.
3. **Novelty & Feasibility Decision**: Proof that the feature does not already exist on the baseline and is technically scoped.
4. **Task Specification**: Unambiguous developer requirements without leaking solution patches.
5. **Isolated Reference Implementation**: Clean diff applied only inside an isolated branch/container, never mutating the pinned target checkout.
6. **Independent Test Suite**: Fail-before / pass-after tests plus existing-suite regression checks.
7. **Validation & Anti-Cheating Evidence**: Mutation/sanity checks proving tests fail on the baseline and broken variants.
8. **Harbor Package**: Reproducible container + task bundle.

---

## 3. Hackathon Scope vs. Future Product Vision

### Mandatory Hackathon Pipeline (Track 1)

| Stage | Component | Status |
| --- | --- | --- |
| 1 | Repository Intelligence | `IMPLEMENTED`, `VERIFIED` |
| 2 | Developer Demand Mining | `PROPOSED` |
| 3 | Novelty and Feasibility Verification | `PLANNED` |
| 4 | Structured Coding Task Generation | `PLANNED` |
| 5 | Isolated Reference Implementation | `PLANNED` |
| 6 | Independent Test Generation | `PLANNED` |
| 7 | Feature and Regression Verification | `PLANNED` |
| 8 | Mutation and Anti-Cheating Validation | `PLANNED` |
| 9 | Harbor-Compatible Task Packaging | `PLANNED` |
| 10 | At Least Five Distinct Validated Feature Tasks | `PLANNED` |

**Non-negotiable Hackathon Constraints**:
- Do **not** generate bug-fix tasks; tasks must represent genuine feature/enhancement requests.
- Every generated task must originate from an unmodified, pinned repository baseline.
- Never fabricate issue provenance, symbols, or verification results.

### Future Product Vision (Post-Hackathon — `PLANNED`)

Clearly separated from mandatory hackathon deliverables:
- **AI Code-Change Safety Monitoring**: Real-time blast-radius & dependency impact analysis for AI-authored edits.
- **Scoped Modifications & Impact Analysis**: Guardrails preventing unrequested edits outside declared task boundaries.
- **Regression-Aware Rollback**: Automated safe reversion when verification gates regress.
- **Intelligent Git Collaboration**: Human-approved commit structuring, pull request drafting, and merge-conflict resolution assistance.

---

## 4. Related Documentation

- [SPEC.md](SPEC.md)
- [HACKATHON_REQUIREMENTS.md](HACKATHON_REQUIREMENTS.md)
- [SYNTHESIS.md](SYNTHESIS.md)
- [ROADMAP.md](ROADMAP.md)
