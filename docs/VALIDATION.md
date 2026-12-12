# RepoForge AI — Validation & Evidence

---

## 1. Target Baseline Verification (`VERIFIED`)

- **Target**: `target/click` (`https://github.com/pallets/click.git`, Click `8.5.1`)
- **Pinned Commit**: `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
- **Upstream Pytest Baseline** ([reports/baseline.txt](../reports/baseline.txt)):
  - `2356 passed, 102 skipped, 31000 deselected, 1 xfailed in 4.75s` (stress tests deselected via Click's `pyproject.toml` `addopts = "-m 'not stress'"`).

---

## 2. RepoForge Automated & Live Integration Verification (`VERIFIED`)

- **Automated Test Suite** (`.\.venv\Scripts\python.exe -m pytest -rs`):
  - **65 automated tests passed** (Phase 1 `intel` + safety hardening + Phase 2 & 2.1 `demand` + Phase 3 & 3.1 `assess` + Phase 4 `generate` providers, replay, validator, gate, safety, generic Phase 4.1.4 context/provenance hardening regressions, and `#3022` mock case study)
  - **2 Windows privilege/sandbox tests skipped** (`test_reject_output_via_junction_or_symlink` due to `Access is denied` on `mklink /J` in sandbox, and `test_os_symlink_and_broken_symlink_handled_safely` due to `WinError 1314`; both paths are exercised deterministically via mocked and Git `120000` tests)
- **Engine 01 CLI Run Against `target/click`** (`python -m repoforge analyze --repo target/click --expected-head cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`):
  - Exit code `0`, `integrity.verified == true`
  - `179` tracked files SHA-256 verified before and after report generation
  - `17` source modules (`12,706` lines), `684` indexed symbols, `179` internal import edges
  - `59` test-directory `.py` files (`43` pytest, `12` typing checks, `1` conftest, `3` helpers), `568` indexed test cases
  - `165` heuristic test mappings (`is_runtime_coverage: false`), `0` parsing errors
  - Target `target/click` working tree clean and unchanged
- **Engine 02 Phase 2 Live Snapshot & Preserved Evidence (`pallets/click`)**:
  - Live unauthenticated command (`--state all --max-issues 200 --max-pages 5`): `5` pages fetched (`500` raw items), `428` pull requests excluded, `72` non-PR issues collected (`snapshot_fingerprint`: `4117b39e1c77d85bf5ec2a115a2361475009c1a69679454657b5d2768de93705`, file SHA-256: `7F249440933935FC5C53D48B927B61EF1956C827C568C8433C2C121A8298D57A`).
  - Phase 2 classifier breakdown: `31` `ambiguous`, `29` `bug_fix`, `9` `documentation`, `3` `maintenance` (`0` accepted feature candidates; `72` preserved in `artifacts/demand/rejected.json`).
  - Offline replay verified byte-identical SHA-256 digests across `github_snapshot.json`, `candidates.json`, `rejected.json`, and `reports/demand_report.md`.
- **Engine 02 Phase 2.1 Offline Comparative Evaluation & Replay (`pallets/click`, `artifacts/demand_v2_1/`)**:
  - Offline replay against preserved `artifacts/demand/github_snapshot.json` (`classifier_version`: `2.1.0`, `deterministic-multi-signal-v2.1`, threshold `0.60`):
    - Intent distribution: `feature_request: 1`, `enhancement: 3`, `bug_fix: 30`, `documentation: 6`, `maintenance: 11`, `ambiguous: 21` (`0` bug reports promoted).
    - 3-way disposition distribution: `accepted: 4` (`#3882`, `#3788`, `#3628`, `#3888`), `review_required: 2` (`#3822`, `#3497`), `rejected: 66`.
    - Two consecutive offline replay runs produced byte-identical SHA-256 hashes for `candidates.json` (`F7EA091A...`), `review_required.json` (`731FAFB6...`), `rejected.json` (`69F1990D...`), and `reports/demand_report_v2_1.md` (`161FFBB3...`), while leaving all preserved Phase 2 artifacts and `reports/baseline.txt` unchanged.
- **Engine 02 Phase 2.1 Bounded Live Search API Run & Offline Replay (`pallets/click`, `artifacts/demand_search_open/`)**:
  - Live unauthenticated command (`--collection-mode search --state open --max-issues 200 --max-pages 5`): query `repo:pallets/click is:issue is:open`, `1` page fetched, `search_total_count=76`, `search_incomplete_results=false`, `76` raw items / `76` unique open issues collected, `0` PRs (`snapshot_fingerprint`: `464ad4b12521b7a8f42267f7790f665a5fac9b6b515b1b05d871ef4859732c53`).
  - Intent breakdown: `enhancement: 11`, `feature_request: 1`, `bug_fix: 14`, `documentation: 9`, `maintenance: 3`, `ambiguous: 38`.
  - 3-way disposition breakdown: `accepted: 3` (`#2771`, `#742`, `#3022`), `review_required: 15`, `rejected: 58`.
  - Offline sandbox replay (`--from-snapshot artifacts/demand_search_open/github_snapshot.json`) succeeded without network access and produced byte-identical SHA-256 digests across `github_snapshot.json` (`56F40FCB...`), `candidates.json` (`D8FC81D9...`), `review_required.json` (`D6409266...`), `rejected.json` (`F1DDB59F...`), and `reports/demand_search_open.md` (`9512B22B...`).
- **Mocked Search API Contract Tests**: Verified offline for multi-page pagination, `is:issue` query binding, conflicting qualifiers, 1,000-result cap, and rate limits.
- **Engine 03 Phase 3 v1.0.0 Preserved Evidence (`artifacts/assessment_accepted/` & `artifacts/assessment/`)**:
  - Original v1.0.0 baseline outputs remain preserved and SHA-256 unchanged (`33DEDD8A...`, `9775525A...`, etc.) prior to v1.1.0 structural evidence hardening (`4` combined-pool `eligible` before removing phrase-based promotion & unrecognized-API clarity gaps).
- **Engine 03 Phase 3.1 Structural Evidence Hardening (`1.1.0`, `artifacts/assessment_accepted_v1_1/` & `artifacts/assessment_v1_1/`)**:
  - **Accepted-only (`7` unique candidates)**: `1` `eligible` (`#3022`), `6` `review_required`, `0` `excluded`; two consecutive CLI runs produced byte-identical SHA-256 digests (`95FD8EC7...`, `6E1F980E...`, `387829CA...`, `15BCB945...`, `A82D2F1F...`, `DD440E18...`, `E541A2E3...`).
  - **Combined-pool (`24` unique candidates)**: `2` `eligible` (`#3022`, `#2683`), `17` `review_required` (including `#2679` for placement ambiguity, `#742` for missing settled API identifier, `#2771` & `#2881` & `#2992` & `#1428` surfaced with structural AST/guard/dict/context evidence), `5` `excluded` (`#3822` `already_implemented`, `#2917`, `#3077`, `#3081`, `#3406`); two consecutive CLI runs produced byte-identical SHA-256 digests (`0974EC2D...`, `84029FCF...`, `1C642EBC...`, `32522996...`, `12A237F5...`, `92659319...`, `A3FD9583...`).
  - Target `target/click` working tree clean (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`), and all preserved Phase 1, Phase 2, and Phase 3 v1.0.0 evidence remained byte-identical.
- **Engine 04 Phase 4 Offline Mock Case Studies & Deterministic Replay (`pallets/click` `#3022`)**:
  - **Preserved v1.0.0 (`artifacts/tasks/task-pallets-click-3022/a6279a2e65d2/`)**: `19` evidence refs (`31,965` chars), `review_required`, byte-identical replay hashes preserved (`E4304207...`, `323BE49A...`, etc.).
  - **Hardened v1.1.0 (`artifacts/tasks/task-pallets-click-3022/2a5f21541310/`)**: `30` evidence refs (`31,697` chars across `8` source files & `4` test files, `40` `unresolved_calls` recorded honestly without unrelated class expansion), classifying `Context.color` compatibility as `repository_derived`; `structural=True`, `reference=True`, `excerpt_integrity=True`, `scope=True`, gated as `review_required` (pending human resolution of proposed benchmark choices `PDD-1`, `PDD-2`, `REQ-4`, `ASM-1`, `Q-1`, `Q-2`), `runtime_verified=false`.
  - Offline replay (`--replay-from ...generation_metadata.json`) reproduced byte-identical SHA-256 hashes across `task_spec.json` (`C33E1C57...`), `instruction.md` (`14DF4F85...`), `acceptance_criteria.json` (`CC9DD7DC...`), `test_plan.json` (`E31FEB49...`), `evidence.json` (`C513107A...`), `validation.json` (`B63B111B...`), and `COMPLETE.json` (`8269CA53...`).
  - **Preserved `1.1.0` live (`artifacts/tasks_live/task-pallets-click-3022/82aa1a63f95d/`)**: Preserved untouched (`rejected` under its original `1.1.0` contract because `PDD-1` claimed `HD-003` outside `applies_to_requirement_ids`; inspected read-only via `inspect_historical_package()`, and cross-version replay against `1.2.0` is blocked with `ReplayMismatchError`).
- **Engine 04 Phase 4.3 Stable Behavioral Contract & Hardening (`1.2.0`)**:
  - Added `tests/generate/test_phase4_3_contract_hardening.py` (`15` test functions covering all `20` generic regression checks using synthetic non-Click `acme/palettedsp` repositories plus recorded `82aa1a63f95d` verification); manual Phase 4.3 verification recorded `81 passed, 1 skipped, 0 failed` (`205.49s`).
  - **Phase 4.4.4.1 & Live `1.2.0` (`6f5003194b94`)**: Added `tests/generate/test_phase4_4_gemini_budget_diagnostics.py` (`9` tests covering `MAX_TOKENS`, malformed JSON, `STOP`, `8192`/`16384` forwarding, safety blocks, redacted failure diagnostics, replay budget enforcement, and historical readability). Live `gemini-3.5-flash-lite` generation produced preserved package `artifacts/tasks_live_v1_2/task-pallets-click-3022/6f5003194b94/` (`finishReason="STOP"`, `4348/8192` output tokens, `attempts=1`, `review_required`, `runtime_verified=false`).
  - **Phase 4.4.6 Validation-Guided Specification Repair (`1.2.0`, offline)**: Fixed `coverage.py` verification-method substitution (`static_check` passing for `cli_test`) and `validator.py` unapproved internal-location / excluded indirect-caller `ProposedDesignDecision` self-approval (`DD-001`), added `repoforge.generate.repair` (`gen-repair-v1.0.0`, `python -m repoforge repair`), verified offline replay revalidation of `6f5003194b94` into `artifacts/tasks_replay_v1_2_reval/` (`rejected`, leaving original `6f5003194b94/` byte-identical `61C75DEF...`), built Click `#3022` repair request (`artifacts/repair_requests/click_3022_repair_preflight.json`, `proposed_revision_id="72c1ccde926b"`, `55,368` prompt chars, `59,898` bytes, `max_output_tokens=8192`, `6` machine findings + `12` explicit human review findings), and added `4` regression test functions (`tests/generate/test_phase4_4_6_repair_and_validator.py`); complete suite (`.\.venv\Scripts\python.exe -m pytest -rs`) passed **`93 passed, 2 skipped`** in `276.47s` (zero live Gemini calls during Phase 4.4.6).

---

## 3. Unverified Items (`NOT_VERIFIED`)

- **Live Gemini API `1.2.0` targeted repair execution**: `repoforge.generate.repair` (`gen-repair-v1.0.0`), offline mock repair validation, incomplete-repair rejection, and Click `#3022` repair request preflight (`artifacts/repair_requests/click_3022_repair_preflight.json`, `proposed_revision_id="72c1ccde926b"`, `59,898` bytes) are verified offline; live execution of the repair request is `NOT_VERIFIED` (zero live API calls executed in Phase 4.4.6; `runtime_verified=false`).
- **Runtime verification of eligible candidates (`runtime_verified=false`)**: Phase 3 & Phase 4 validations are static only; compiling/testing candidate solutions is `NOT_VERIFIED` until Engines 05–08.
- **Live Search API multi-page / `>1,000`-result cap behavior**: Live `pallets/click` `state=open` returned `76` total issues in `1` page (`per_page=100`); multi-page live Search pagination and `1,000`-result cap cutoff were verified via mocks only (`NOT_VERIFIED` live).
- **Measured ground-truth classification accuracy**: Precision/recall against a human-annotated benchmark dataset is `NOT_VERIFIED` (heuristic confidence scores are not calibrated probabilities).
- **Fresh PEP 517 package build/install**: `pip install -e ".[dev]"` / wheel build in a clean environment is `NOT_VERIFIED` because `setuptools` is not installed in the offline workspace `.venv`.
- **Harbor checks**: Format validation and container smoke tests remain pending.

## 4. Click #3022 offline repair and fail-before evidence

- Revision `64d3883e26d4` passed the existing specification validator and quality gate with `approved_for_test_generation`. The archived live revision remains historical evidence. The repaired revision used a Codex-authored response through MockProvider.
- The gate recorded all 11 clauses as covered. The fixture binds 10 clauses to executable scenarios. `CVP-001` records the deferred static review of dependency metadata, public signatures, unrelated diffs, existing tests, and target integrity.
- The add-only test patch passed `git apply --check --no-index` in a disposable baseline copy. Running 71 generated cases with pytest produced 36 assertion failures and 35 passes. The expected failures covered environment conflict, nonempty values, inactive settings with an active counterpart, and per-call evaluation.
- The focused RepoForge suite passed 10 tests in 12.60 seconds. The full suite passed 104 tests with 1 Windows OS symlink privilege skip in 162.71 seconds.
- The original `target/click` remained clean at the pinned HEAD and all 179 tracked SHA-256 hashes matched the repository index. The run used a local process and a disposable copy. It provides fail-before evidence.

## 5. Click #3022 runtime verification

- Final evidence is under `artifacts/verification/task-pallets-click-3022/64d3883e26d4-final/`. All required gates passed. The patched `echo` evaluates environment preferences on each ordinary text call after explicit argument and context resolution. The binary path, pager policy, and terminal fallback remain intact.
- NOP reproduced the 36 expected assertion identities and 35 passes. Oracle passed all 71 cases. The initial run is preserved separately. It exposed pytest capture replacing stdout and stderr between fixture setup and the test call. Subsequent feature runs used `--capture=no` with the same test patch.
- Fresh baseline and reference regressions each returned 2,356 passed, 102 skipped, 31,000 deselected, and 1 xfailed with matching case outcomes and no new failures. Both used the existing Python 3.13.1 environment, pytest 9.2.0, and Click's configured non-stress selection.
- The CVP-001 review is bound to the reference patch hash and records one function-body edit, with no signature, dependency, existing-test, or unrelated source changes. The approved contract and original target hashes matched. All five applicable mutations were killed by their named assertion tests after a clean Oracle.
- Codex authored both the prior tests and the later reference. The reference intake did not receive the evaluation bundle. Execution used reviewed local disposable workspaces.
- RepoForge verification passed 14 focused tests in 19.60 seconds and 108 full-suite tests with one Windows symlink privilege skip in 218.57 seconds.

## 6. Click #3022 Harbor export

- The exporter accepted the approved specification, contract, independent test bundle, and pinned Milestone 4 verification report. It confirmed all runtime gates before packaging the 179-file Git archive.
- The primary bundle is `artifacts/harbor/task-pallets-click-3022/64d3883e26d4/`. A second export to `64d3883e26d4-replay/` matched all 15 files byte for byte. The package SHA-256 is `2fcb6a2c12156703618816ad27e209336c35132cbcd21c7b3c02c6bbbd057c9d`.
- Both patch applicability preflights and both shell syntax checks passed. Harbor NOP and Oracle were unrun. The local Docker daemon was reachable, and the required base image and Harbor tooling were unavailable locally.
- RepoForge packaging tests passed 7 tests in 0.61 seconds. The complete suite passed 115 tests with one Windows symlink privilege skip in 162.97 seconds.

## 7. Click #3022 Harbor runtime attempt

- Harbor `0.28.0` installed in `%LOCALAPPDATA%\RepoForge\harbor-0.28.0`. Its version check and `pip check` passed. Build and trial evidence is under `artifacts/harbor-runs/click-3022-20261212-231400/`.
- The approved `linux/amd64` base `python:3.13.1-bookworm` resolved to `sha256:331d6556baf032897f36a9ef4b52688d7f4809d14927dab9fb2400651e4aaa89`. The Docker build passed the baseline archive checksum and labeled the image with the pinned Click revision.
- Native Harbor rejected `network_mode = "no-network"` before starting the NOP verifier. The installed Docker backend requires an nftables kernel probe. A repeat with pulls disabled exited 1. Docker Desktop's kernel `6.6.87.2-microsoft-standard-WSL2` exposed no `CONFIG_NFT_FIB_INET` setting in `/proc/config.gz`. A WSL distribution sharing that daemon would use the same kernel.
- The Harbor job recorded zero completed trials and produced no `evaluation.json`, `pytest.xml`, or `reward.txt`. Oracle was never started. The original task package and reward logic were preserved. The target remained clean at the pinned HEAD, with all 179 tracked SHA-256 hashes and modes unchanged.

## 8. Click #3022 direct Docker verification

- **`DIRECT_DOCKER_VERIFIED`**. The original built image `sha256:d71761c4ee4e9f73cfb36b79630744439a94053adc09e979edb253d01345caef` ran in fresh disposable Linux/amd64 containers with `--pull=never --network none`. Tests were mounted read-only in both runs, and the solution was mounted read-only only for Oracle.
- NOP ran the packaged verifier against the original image and recorded reward 0, 36 expected assertion failures with matching case identities, and 35 passes. Oracle ran the packaged solution and verifier and recorded reward 1 with all 71 cases passing. Both result sets had zero skips and collection errors.
- The first Oracle attempt stopped at `git apply --check` because the image's copy of `src/click/utils.py` contained CRLF and the reference patch uses LF. The retry checked that file's original archived SHA-256 and normalized CRLF only in the disposable Oracle container before invoking the unchanged solution entry point.
- Evidence and the exact Docker commands are under `artifacts/direct-docker-runs/click-3022-64d3883e26d4-lf/`. The initial failure remains under `artifacts/direct-docker-runs/click-3022-64d3883e26d4/`. Package hashes and all 179 original target SHA-256 hashes and tracked modes matched after the run. Harbor runtime verification remains blocked.
