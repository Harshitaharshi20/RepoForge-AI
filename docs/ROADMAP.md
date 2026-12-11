# RepoForge AI — Roadmap

---

## Phase 1: Repository Intelligence Engine v1 (`IMPLEMENTED`, `VERIFIED`)

- **Checkpoint**: `4c02a88`
- **Deliverables**:
  - Read-only Git provenance, clean baseline enforcement, and SHA-256 integrity checks
  - Safe output path guards and atomic report generation
  - Repository-independent `pyproject.toml` and tracked-file AST/test indexing
  - CLI command `python -m repoforge analyze`
  - Unit & integration tests (`25` passed, `1` Windows OS symlink test skipped)
  - Verified artifacts on `target/click` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`)

---

## Phase 2: Developer Demand Mining Engine v1 (`PROPOSED`)

- **Target Deliverable**: `python -m repoforge discover`
- **Scope**:
  - Git remote owner/repo resolution (`pallets/click`)
  - GitHub REST API collection with pagination, PR exclusion, rate-limit/timeout handling, and `GITHUB_TOKEN` redaction
  - Raw snapshot preservation and offline replay
  - Deterministic 7-category classification, duplicate linking, and transparent scoring
  - Mocked unit tests + offline replay integration before live GitHub collection

---

## Phase 3: Novelty & Feasibility Engine (`PLANNED`)

- Cross-check `candidates.json` against `RepoIndex`, changelogs, and codebase symbols.
- Transition `novelty_status` and `feasibility_status` from `"pending"` to evidence-backed verdicts.

---

## Phase 4: Task Generation & Isolated Reference Pipeline (`PLANNED`)

- **Engine 04**: Structured coding task generation (non-bug-fix feature specs).
- **Engine 05**: Isolated reference implementation (branched/containerized, never in `target/`).
- **Engine 06**: Code safety & isolation enforcement.

---

## Phase 5: Independent Testing, Verification & Harbor Packaging (`PLANNED`)

- **Engine 07**: Independent feature & regression test generation.
- **Engine 08**: Baseline-fail / patch-pass verification + mutation/anti-cheating checks.
- **Engine 09**: Harbor-compatible task bundle packaging for at least 5 validated feature tasks.

---

## Post-Hackathon: Future Product Capabilities (`PLANNED`)

- AI code-change safety monitoring, scoped impact analysis, regression-aware rollback, and human-approved Git collaboration workflows (see [VISION.md](VISION.md)).
