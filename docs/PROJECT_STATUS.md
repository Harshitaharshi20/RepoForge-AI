# RepoForge AI — Project Status

**Checkpoint**: `b7cec17` (+ Phase B Unified Automated Task Factory & CRLF/LF Packaging Reproducibility awaiting review)
**Target Repository**: `https://github.com/pallets/click` (`target/click`, Click `8.5.1`)  
**Pinned Baseline Commit**: `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`

---

## 1. Milestone Status Summary

Phase B Unified Automated Task Factory (`repoforge.factory`, CLI `python -m repoforge factory`) connects Engines 01–09 into a resumable pipeline (`pending | running | awaiting_approval | passed | failed | blocked | packaged`) writing `factory_state.json`, `factory_run.json`, `factory_summary.json`, and `factory_report.md`. In offline Click batch demonstration (`run_id=49e9454d8ef3`), `#2683`, `#1428`, `#3788`, and `#2679` completed end-to-end packaging (`packaged=4`), `#2992` failed the non-regression gate cleanly (`failed=1`), `#3077` was excluded without forcing eligibility (`failed=1`), and newly exported `#2679` Harbor bundle (`5bbaaeb44a6c`) passed `DIRECT_DOCKER_VERIFIED` with `oracle_crlf_normalized_files: {}` via `adapt_patch_to_archive`. Official `harbor` CLI runtime remains unverified (`CONFIG_NFT_FIB_INET` kernel limit). Click `#2771` remains deferred.

| Milestone | Status | Notes |
| --- | --- | --- |
| Workspace & Click Baseline Evidence | `IMPLEMENTED`, `VERIFIED` | `reports/baseline.txt` (`2356 passed, 102 skipped, 31000 deselected, 1 xfailed`) |
| Engine 01: Repository Intelligence v1 | `IMPLEMENTED`, `VERIFIED` | Safety-hardened; `output_guard.py` protects `docs/`, `CHANGELOG.md`, and `protected_input_paths` |
| Documentation System | `IMPLEMENTED`, `VERIFIED` | Core docs, 9 engine specs, 14 ADRs, and 4 Mermaid sources |
| Engine 02: Developer Demand Mining v1 (Phase 2) | `IMPLEMENTED`, `VERIFIED` | Bounded live `pallets/click` (`5` pages, `72` issues, `428` PRs excluded, `0` accepted / `72` rejected); original artifacts preserved untouched |
| Engine 02: Adaptive Discovery & Search Hardening (Phase 2.1) | `IMPLEMENTED`, `VERIFIED` | Classifier `2.1.0`, intent-vs-disposition 3-way routing (`review_required.json`), offline evaluation on preserved `state=all` snapshot (`4` accepted, `2` review_required, `66` rejected), and bounded live Search API (`state=open`: `1` page, `76` issues, `0` PRs, `3` accepted / `15` review_required / `58` rejected) + offline replay verified |
| Engine 03: Novelty & Feasibility v1.0.0 (`artifacts/assessment*`) | `IMPLEMENTED`, `VERIFIED` | Preserved untouched v1.0.0 baseline (`7` → `2` eligible; `24` → `4` eligible, `15` review_required, `5` excluded) |
| Engine 03: Phase 3.1 Structural Evidence Hardening (`1.1.0`, `artifacts/assessment*_v1_1`) | `IMPLEMENTED`, `VERIFIED` | `schema_version="1.1.0"`, `assessment_version="1.1.0"`: phrase-list rules removed, full AST structural inspection, accepted-only (`7` → `1` eligible `#3022`, `6` review_required), combined-pool (`24` → `2` eligible `#3022`/`#2683`, `17` review_required, `5` excluded) + byte-identical replay verified |
| Engine 04: AI Task Specification Generator, Contract Hardening & Validation-Guided Repair (`1.2.0`, `artifacts/tasks/`) | `IMPLEMENTED`, `VERIFIED` offline (`93 passed, 2 skipped`) | `repoforge.generate` (`coverage.py`, `validator.py`, `repair.py`, `generate` & `repair` CLI): preserved `a6279a2e65d2` (`1.0.0`), `2a5f21541310` (`1.1.0`), rejected `82aa1a63f95d` (`1.1.0`), and live `6f5003194b94` (`gemini-3.5-flash-lite`, `STOP`, `4348/8192` tokens, `review_required`); Phase 4.4.6 fixed `static_check`-for-`cli_test` substitution & unapproved internal-location/indirect-caller `DD-*` approval claims, implemented offline `repair` workflow, and prepared Click `#3022` repair request (`72c1ccde926b`, zero live API calls in Phase 4.4.6) |
| Click #3022 specification | `APPROVED_FOR_TEST_GENERATION` | Revision `64d3883e26d4` passed the existing validator and gate using a Codex-authored offline response. All 11 clauses have planned verification coverage. |
| Engines 06–07: Baseline workspace and independent tests | `IMPLEMENTED`, `VERIFIED` for the local baseline run | 11 pytest functions, 71 cases. The clean copy produced 36 expected assertion failures and 35 passes. Workspace copy and cleanup verified with target integrity checks. |
| Engines 05 and 08: Offline reference and runtime verification | `IMPLEMENTED`, `VERIFIED` (`5/5` benchmark set passing; `#2992` preserved as `REGRESSION_CONFLICT`) | Click `#3022` (`64d3883e26d4`), `#2683` (`6efd2a02fe0c`), `#1428` (`3b59494ba4ff`), `#3788` (`6ead3e219535`), and `#2679` (`9766787f597f`) passed NOP, Oracle, full `2356 passed` Click regression, constraints, integrity, and killed mutations; `#2992` (`911995e6ffa0`) preserved failing `4` `tests/test_info_dict.py` exact-equality checks |
| Engine 09: Harbor packaging | `DIRECT_DOCKER_VERIFIED` (`5/5`: `#3022`, `#2683`, `#1428`, `#3788`, `#2679` + Phase B CRLF-free `5bbaaeb44a6c`) | `adapt_patch_to_archive` aligns `task/solution/reference.patch` EOLs to archived `baseline.tar` bytes without mutating `target/click` or historical bundles; newly exported `5bbaaeb44a6c` passed Direct Docker (`nop` reward `0`, `oracle` reward `1`) with `oracle_crlf_normalized_files: {}`. Official `harbor` runtime remains `NOT_VERIFIED` (`CONFIG_NFT_FIB_INET`) |
| Unified Factory (`repoforge.factory`) | `IMPLEMENTED`, `VERIFIED` offline (`repoforge-factory-v1`) | Resumable 10-stage orchestrator (`python -m repoforge factory`), AI provider readiness & `ReferenceInput` adapters, persisted `factory_state.json` / `factory_run.json` / `factory_summary.json` / `factory_report.md`; Click offline demo `49e9454d8ef3` (`4` packaged, `1` failed regression `#2992`, `1` rejected excluded `#3077`) |

Milestones 2 and 3 verification with Python 3.13.1 and pytest 9.2.0 produced **10 focused passes** and **104 full-suite passes, 1 skipped**. The existing Windows OS symlink test skipped because the process lacked symlink creation privileges.

---

## 2. Verified Engine 01, 02 & 03 Metrics

- **Automated Tests (`pytest -rs`)**: `93` passed, `2` Windows privilege/sandbox skips (`test_reject_output_via_junction_or_symlink` & `test_os_symlink_and_broken_symlink_handled_safely`, both covered by deterministic mocks and Git `120000` tests)
- **Target Integrity**: Clean working tree; `179` tracked files SHA-256 verified before & after analysis
- **Engine 01 Inventory (`target/click`)**: `17` source modules (`12,706` lines), `684` symbols, `179` internal import edges, `59` test-directory `.py` files, `568` test cases, `165` heuristic mappings (`is_runtime_coverage: false`), `0` parse errors
- **Engine 02 Phase 2 Live Snapshot Preserved (`artifacts/demand/`)**:
  - Live bounded run (`--state all --max-issues 200 --max-pages 5`): `5` pages (`500` items), `428` PRs excluded, `72` non-PR issues collected (`snapshot_fingerprint`: `4117b39e1c77d85bf5ec2a115a2361475009c1a69679454657b5d2768de93705`, file SHA-256: `7F249440933935FC5C53D48B927B61EF1956C827C568C8433C2C121A8298D57A`).
- **Engine 02 Phase 2.1 Offline Comparative Evaluation (`artifacts/demand_v2_1/` & `reports/demand_report_v2_1.md`)**:
  - Replayed offline against the preserved `72`-issue snapshot with classifier `2.1.0` (`deterministic-multi-signal-v2.1`, threshold `0.60`).
  - Intent distribution: `feature_request: 1`, `enhancement: 3`, `bug_fix: 30`, `documentation: 6`, `maintenance: 11`, `ambiguous: 21` (`0` bug reports promoted to accepted or review_required).
  - 3-way disposition distribution: `accepted: 4` (`#3882`, `#3788`, `#3628`, `#3888`), `review_required: 2` (`#3822`, `#3497`), `rejected: 66` (`72` reconciled total).
  - Deterministic offline replay produced byte-identical SHA-256 digests across two consecutive runs while leaving original `artifacts/demand/*` and `reports/demand_report.md` byte-identical.
  - `novelty_status` and `feasibility_status` remain `pending` (no Phase 3 claims).
- **Engine 02 Bounded Live Search API Run (`artifacts/demand_search_open/` & `reports/demand_search_open.md`)**:
  - Live unauthenticated command (`--collection-mode search --state open --max-issues 200 --max-pages 5`): query `repo:pallets/click is:issue is:open`, `1` page fetched, `search_total_count=76`, `search_incomplete_results=false`, `76` raw items / `76` unique open issues collected, `0` PRs (`snapshot_fingerprint`: `464ad4b12521b7a8f42267f7790f665a5fac9b6b515b1b05d871ef4859732c53`).
  - Intent distribution: `enhancement: 11`, `feature_request: 1`, `bug_fix: 14`, `documentation: 9`, `maintenance: 3`, `ambiguous: 38`.
  - 3-way disposition distribution: `accepted: 3` (`#2771`, `#742`, `#3022`), `review_required: 15`, `rejected: 58` (`76` reconciled total).
  - Offline sandbox replay (`--from-snapshot artifacts/demand_search_open/github_snapshot.json`) ran without network access and produced byte-identical SHA-256 hashes across snapshot, manifests, and report.
  - Multi-page Search pagination and the `1,000`-result cap cutoff were verified via offline mocks (`NOT_VERIFIED` live because `state=open` fit in `1` page of `76` results).
- **Engine 03 Phase 3 & Phase 3.1 (`pallets/click`)**:
  - **Preserved v1.0.0 (`artifacts/assessment_accepted/` & `artifacts/assessment/`)**: Preserved byte-identical (`7` → `2` eligible, `24` → `4` eligible).
  - **Corrected v1.1.0 (`artifacts/assessment_accepted_v1_1/` & `artifacts/assessment_v1_1/`)**:
    - **Accepted-only (`7` candidates)**: `1` `eligible` (`#3022`), `6` `review_required` (`#2771`, `#742`, `#3628`, `#3788`, `#3882`, `#3888`), `0` `excluded`.
    - **Combined-pool (`24` unique candidates = `7` accepted + `17` review_required)**: `2` `eligible` (`#3022`, `#2683`), `17` `review_required` (including `#2679` for `parameter or option` placement ambiguity and `#742` for missing settled API option name alongside AST `_match_short_opt` inspection), `5` `excluded` (`#3822` `already_implemented`, `#2917`/`#3406` `maintenance`, `#3077`/`#3081` `documentation`).
    - Both runs reproduced byte-identical SHA-256 hashes across all 6 JSON manifests and Markdown reports (`runtime_verified=false` static estimate only); all prior Phase 1, Phase 2, and Phase 3 v1.0.0 evidence remained byte-identical.
- **Engine 04 Phase 4 / 4.3 Case Studies & Contract Hardening (`pallets/click` `#3022`)**:
  - **Preserved `1.0.0` (`artifacts/tasks/task-pallets-click-3022/a6279a2e65d2/`)**: `19` evidence refs (`31,965` chars), `MockProvider` (`mock-task-spec-v1`), `review_required`, byte-identical replay verified.
  - **Preserved `1.1.0` offline (`artifacts/tasks/task-pallets-click-3022/2a5f21541310/`)**: `30` evidence refs (`31,697` chars across `8` source files & `4` test files, `40` `unresolved_calls` recorded safely), `review_required`, `runtime_verified=false`.
  - **Preserved `1.1.0` live (`artifacts/tasks_live/task-pallets-click-3022/82aa1a63f95d/`)**: Generated via `gemini-2.5-flash-lite` under `click_3022_v1.json` (`1.1.0`) and preserved untouched as `rejected` (`HD-003` claimed in `PDD-1` outside `applies_to_requirement_ids = ["REQ-1", "REQ-4"]`). Cross-version replay against `1.2.0` is strictly rejected (`ReplayMismatchError`), while `inspect_historical_package(...)` verifies archived integrity read-only.
  - **Phase 4.3 Contract Hardening (`1.2.0`)**: Verified offline across generic unit/regression tests (`81` passed, `1` Windows privilege skip in manual verification; `runtime_verified=false`).
  - **Phase 4.4.4.1 Output Budget & Completion Diagnostics (`1.2.0`)**: Following an observed live `gemini-3.5-flash-lite` failure (`Unterminated string starting at: line 386 column 22 (char 13654)` with `DEFAULT_MAX_OUTPUT_TOKENS = 4096` and zero retained partial output), added configurable `--max-output-tokens` (default `4096`, max `16384`), pre-parse `finishReason`/`promptFeedback`/`usageMetadata` inspection, and redacted `<output_root>/_failed_diagnostics/` persistence. Subsequent live retry produced `artifacts/tasks_live_v1_2/task-pallets-click-3022/6f5003194b94/` (`gemini-3.5-flash-lite`, `finishReason: STOP`, `4348` output tokens under `8192` budget, `attempts: 1`, gated `review_required`, `runtime_verified=false`).
  - **Phase 4.4.6 Validation-Guided Specification Repair (`1.2.0`, offline)**: Audited `6f5003194b94` against `click_3022_v2.json` and confirmed all 10 findings (`HD-006`, `HD-009`, `HD-010`, `HD-001`, `HD-002`, `HD-004`, `HD-005`, `HD-008`, `HD-011`, `DD-001`). Fixed generic `coverage.py` bug where `elif ref_cons:` skipped verification-method matching (falsely marking `CL-CLICK-3022-008` `covered` via `static_check` instead of `cli_test`) and generic `validator.py` bug allowing `DD-001` (`_compat`/`utils` + excluded indirect caller `prompt`) to claim `approved_by_human=true` under non-prescription/exclusion clauses; historical offline replay into `artifacts/tasks_replay_v1_2_reval/task-pallets-click-3022/6f5003194b94/` records `rejected` under the tightened rules while preserving original `6f5003194b94/` byte-for-byte. Added `repoforge.generate.repair` (`gen-repair-v1.0.0`, `python -m repoforge repair`) separating `machine_detected` (`MF-*`) and explicit `human_review` (`HR-*`) findings, constructed Click `#3022` repair request (`artifacts/repair_requests/click_3022_repair_preflight.json`, `proposed_revision_id="72c1ccde926b"`, `55,368` prompt chars, `59,898` request bytes, `max_output_tokens=8192`, zero live Gemini calls), and verified `93 passed, 2 skipped` (`tests/generate/test_phase4_4_6_repair_and_validator.py`).

---

## 3. Known Phase 1 Limitations (`NOT_VERIFIED` / `BLOCKED`)

1. **Fresh package installation `NOT_VERIFIED`**: `setuptools` is absent in the offline `.venv`; `pip install -e ".[dev]"` has not been run.
2. **Windows OS symlink test skipped**: OS symlink creation requires elevated privileges / Developer Mode on Windows (`WinError 1314`); covered via Git `120000` symlink tests and mocked unit tests.
3. **Application-level guards only**: Path, symlink, junction, and Git checks are application-layer defenses, not OS filesystem sandboxing.
4. **Static mappings are not runtime coverage**: All `TestTargetMapping` entries are static AST/naming heuristics.
5. **Host-specific `repo_root`**: `RepoIndex.repo_root` records the resolved absolute host path.
6. **Configuration & package scope**: Parses `pyproject.toml` only (`setup.cfg`/`setup.py`-only repos fall back to heuristics); PEP 420 implicit namespace packages without `__init__.py` are not indexed; conditional `__getattr__` exports are flagged without static branch resolution.
