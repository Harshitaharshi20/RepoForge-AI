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

## Phase 3: Novelty & Feasibility Engine + 3.1 Structural Hardening (`IMPLEMENTED`, `VERIFIED`)

- **Deliverable**: `repoforge.assess` (`schema_version = "1.1.0"`, `assessment_version = "1.1.0"`) + `python -m repoforge assess`
- **Scope**:
  - Cross-verified demand manifests against raw `GitHubSnapshot` issues (`provenance.py`, rejecting intra-manifest duplicates) and live-verified `RepoIndex` file hashes (`baseline_head_sha`)
  - Canonical `(owner, repo, issue_number)` multi-snapshot deduplication and conflict detection
  - Strictly read-only bounded full-body AST inspection (`baseline_reader.py`: calls, dict keys, formatting placeholders, context managers, branches, rejection guards, attribute assigns, slice targets) with incomplete-inspection propagation
  - Non-phrase-based evidence novelty (`novel`, `partially_implemented`, `already_implemented`, `uncertain`), generic static feasibility (`runtime_verified=false`), separation of `example_parameters` vs `unresolved_design_choices`, feature scope separation, 7-axis task diversity, and 3-way eligibility routing without forced quotas
  - Verified on `target/click` accepted-only (`7` → `1` eligible) and combined (`24` → `2` eligible, `#3822` `already_implemented` excluded; `#2679`, `#742`, `#2771`, `#2881`, `#2992`, `#1428` structurally verified and routed to `review_required`) with byte-identical replay and archived `1.0.0` evidence protection

---

## Phase 4: AI Task Specification Generator & 4.3 Contract Hardening (`IMPLEMENTED`, `VERIFIED` offline)

- **Engine 04 (`1.2.0`)**: `repoforge.generate` + `python -m repoforge generate` (`schema_version="1.2.0"`, `generator_version="1.2.0"`, `prompt_version="gen-prompt-v1.2.0"`, `MockProvider`, strict version-bound `ReplayProvider` + `inspect_historical_package()`, stdlib `GeminiHTTPProvider`, immutable `StableContractClause` non-positional contracts, multi-decision `human_decision_ids`, deterministic `ContractCoverageMatrix`, AC → scenario & non-test `ConstraintVerificationPlan` validation, compact prompts with `--max-prompt-chars` / `--max-request-bytes`, and preserved legacy `1.0.0`/`1.1.0` packages). Phase 4.3 offline verification (`81 passed, 1 skipped` manual check), Phase 4.4.1 migration review (`click_3022_v2_proposed.json`), and Phase 4.4.2 human-authorized active contract activation (`click_3022_v2.json`, offline preflight `60,479` HTTP bytes) are complete (`runtime_verified=false`; live `1.2.0` Gemini API execution not yet run).

---

## Phase 5: Reference Implementation, Testing & Harbor Packaging (`PLANNED`)

- **Engine 05**: Reviewed offline reference edits and patch export in disposable baseline copies are implemented. Container execution remains pending.
- **Engine 06**: Disposable tracked-file workspaces and contained test additions are implemented. Container execution and reference-patch intake are pending.
- **Engine 07**: Offline independent pytest generation is implemented and exercised with Click #3022.
- **Engine 08**: NOP, Oracle, matched upstream regressions, constraint review, and task-specific mutation gates are implemented for reviewed local execution.
- **Engine 09**: Deterministic Harbor-layout export for #3022. Harbor NOP and Oracle validation and four more task bundles remain pending.

---

## Post-Hackathon: Future Product Capabilities (`PLANNED`)

- AI code-change safety monitoring, scoped impact analysis, regression-aware rollback, and human-approved Git collaboration workflows (see [VISION.md](VISION.md)).
