# Changelog

All notable changes to RepoForge AI are documented in this file.

## [Unreleased]

### Added (`IMPLEMENTED`, `VERIFIED` offline) — Phase 2.1 Adaptive Demand Discovery Hardening
- **Adaptive Multi-Signal Classifier `2.1.0`** (`repoforge/demand/classifier.py`):
  - Separated developer intent (`feature_request`, `enhancement`, `bug_fix`, `documentation`, `question`, `maintenance`, `ambiguous`) from task suitability disposition (`accepted`, `review_required`, `rejected`) while keeping acceptance threshold at `0.60`.
  - Repository-aware label analysis (`LabelAnalysis`) distinguishing `intent_labels`, `component_labels` (generic terms + dynamic `RepoIndex` vocabulary; `typing` treated as context), `rejection_labels`, `triage_labels`, and `unknown_labels`.
  - Precision-hardened rules capturing `"support"`/`"native"` requests and API extensions, avoiding false `documentation` routing on incidental doc mentions, catching release/cleanup trackers, and preserving rejection-label vs. triage distinctions.
  - Explicit classifier versioning (`classifier_version`, `classification_strategy`, `acceptance_threshold`, `config_fingerprint`, `snapshot_fingerprint`, `baseline_head_sha`) on output manifests (`schema_version: "2.1.0"`).
- **Three-Way Routing & Safety Hardening**:
  - Dedicated `review_required.json` manifest (`ReviewRequiredManifest`) and CLI flags `--review-out` and `--collection-mode [issues|search]`.
  - Extended `output_guard.validate_output_path_set` with `protected_input_paths` so `--from-snapshot` cannot be overwritten during offline replay.
- **GitHub Issue Search Collection Mode** (`repoforge/demand/github_client.py`):
  - Preserved default `--collection-mode issues` and added `/search/issues` collection (`is:issue` + `repo:{owner}/{repo}`) with strict parsed query validation, `1,000`-result cap tracking (`search_total_count`, `search_incomplete_results`), cross-page issue deduplication, and rate-limit/credential guards.
- **Bounded Live Search API Verification (`pallets/click`, `state=open`)**:
  - Executed `--collection-mode search --state open --max-issues 200 --max-pages 5` into `artifacts/demand_search_open/` & `reports/demand_search_open.md`: query `repo:pallets/click is:issue is:open`, `1` page fetched, `search_total_count=76`, `search_incomplete_results=false`, `76` unique open issues collected, `0` PRs (`3` accepted: `#2771`, `#742`, `#3022`; `15` review_required; `58` rejected), and verified byte-identical offline sandbox replay.
- **Offline Comparative Evaluation & Tests**:
  - Added `tests/demand/test_phase2_1_adaptive_and_search.py` (`44 passed, 2 skipped` total suite).
  - Offline comparative replay against preserved `artifacts/demand/github_snapshot.json` into `artifacts/demand_v2_1/` & `reports/demand_report_v2_1.md`: `4` accepted (`#3882`, `#3788`, `#3628`, `#3888`), `2` review_required (`#3822`, `#3497`), `66` rejected (`0` promoted bug reports), byte-identical across repeated offline runs while original Phase 2 artifacts remained unmodified.

### Added (`IMPLEMENTED`, `VERIFIED`) — Phase 2 Developer Demand Mining Engine v1
- **Developer Demand Mining Engine v1** (`repoforge.demand`) and `python -m repoforge discover`:
  - Git remote GitHub `owner/repo` resolution (`remote.py`, `git_inspector.get_remote_url`).
  - Hardened stdlib GitHub REST API collector (`github_client.py`) with pagination, `--max-issues` / `--max-pages` bounds, PR exclusion, rate-limit/HTTP/timeout/`IncompleteRead` handling, pagination URL & redirect host validation, and `GITHUB_TOKEN` redaction.
  - Immutable raw snapshot preservation (`github_snapshot.json`) bound to repository identity via SHA-256 `snapshot_fingerprint` and offline `--from-snapshot` replay rejecting mismatched repositories.
  - Deterministic 7-category classifier (`classifier.py`), near-duplicate-preserving deduplicator (`deduplicator.py`), and transparent collected-signals-only scorer (`scorer.py`) keeping `novelty_status="pending"` and `feasibility_status="pending"`.
  - Extended `output_guard.py` (`validate_output_path_set`) to protect `docs/` and `CHANGELOG.md` and validate multi-output sets.
  - Mocked GitHub, safety, and `target/click` offline replay test suite under `tests/demand/` (`38 passed, 2 skipped` at Phase 2 checkpoint).
  - Verified bounded live `pallets/click` run (`5` pages, `500` items, `428` PRs excluded, `72` issues processed, `0` accepted / `72` rejected) and byte-identical offline replay.

### Documentation (`IMPLEMENTED`)
- Updated `02_DEMAND_MINING.md`, `DATA_CONTRACTS.md`, `SECURITY.md`, `VALIDATION.md`, `PROJECT_STATUS.md`, `ROADMAP.md`, `USAGE.md`, `DECISIONS.md`, `README.md`, `CHANGELOG.md`, `ADR-0007`, `ADR-0008`, and added `ADR-0011` for Phase 2 & Phase 2.1.

## [0.2.0-docs] — Checkpoint `f0e8f70`

### Added (`IMPLEMENTED`, `VERIFIED`)
- Established `docs/` documentation system: index, vision, specification, architecture, roadmap, development guide, data contracts, pipeline, synthesis, security, validation, usage, deploy, releasing, hackathon requirements, submission readiness, and project status.
- Added 9 engine specifications under `docs/engines/` (`01_REPOSITORY_INTELLIGENCE.md` `IMPLEMENTED`/`VERIFIED`, `02_DEMAND_MINING.md` `PROPOSED`, `03`–`09` `PLANNED`).
- Added 10 Architecture Decision Records (`ADR-0001`–`ADR-0010`) under `docs/adr/` and 4 Mermaid architecture diagrams under `docs/assets/`.
- Updated `AGENTS.md` as central AI agent workflow entry point and refreshed `README.md`.

## [0.1.0] — Checkpoint `4c02a88`

### Added (`IMPLEMENTED`, `VERIFIED`)
- **Repository Intelligence Engine v1** (`repoforge.intel`) with `python -m repoforge analyze`:
  - Read-only Git worktree root validation, clean-baseline enforcement, `--expected-head` pinning, `--no-optional-locks`, env isolation, and timeouts.
  - SHA-256 verification of all tracked files before and after analysis and post-write.
  - Symlink/junction detection (Git `120000` and OS symlinks/junctions) without following external targets.
  - Pre-analysis output path validation (`output_guard.py`) protecting `target/`, `reports/baseline.txt`, `.gitignore`, and workspace files, plus atomic writes (`reporter.py`).
  - Repository-independent `pyproject.toml` config parser and tracked-file-only AST & test-mapping indexers.
  - Automated unit, safety-hardening, and `target/click` integration test suite (`tests/`).
- Initialized workspace and captured Click `8.5.1` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`) baseline evidence in `reports/baseline.txt` (`66044f8`).
