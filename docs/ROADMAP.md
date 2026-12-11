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

## Phase 2: Developer Demand Mining Engine v1 (`IMPLEMENTED`, `VERIFIED`)

- **Deliverable**: `repoforge.demand` + `python -m repoforge discover`
- **Scope**:
  - Git remote owner/repo resolution (`pallets/click`)
  - GitHub REST API collection with pagination, max-page/max-issue limits, redirect/host validation, PR exclusion, rate-limit/timeout/`IncompleteRead` handling, and `GITHUB_TOKEN` redaction
  - Raw snapshot preservation and deterministic offline replay (`--from-snapshot`)
  - Bounded live `pallets/click` snapshot (`72` non-PR issues, `428` PRs excluded) preserved under `artifacts/demand/`

---

## Phase 2.1: Adaptive Demand Discovery Hardening (`IMPLEMENTED`, `VERIFIED`)

- **Scope**:
  - Multi-signal classifier `2.1.0` separating intent from 3-way disposition (`accepted`, `review_required`, `rejected`) without statistical-probability claims or Click hardcoding
  - Repository-aware label analysis (`intent`, `component`, `rejection`, `triage`, `unknown`)
  - Dedicated `review_required.json` manifest and input-snapshot overwrite guards
  - Additive Search API collection mode (`--collection-mode [issues|search]`) with strict query validation and 1,000-result cap tracking (mocked offline suite + bounded live `pallets/click` `state=open` run `76` issues / `3` accepted / `15` review_required + byte-identical offline replay verified)
  - Offline comparative evaluation on preserved `pallets/click` `state=all` snapshot (`4` accepted, `2` review_required, `66` rejected, byte-identical replay verified)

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
