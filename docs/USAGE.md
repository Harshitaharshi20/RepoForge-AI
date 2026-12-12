# RepoForge AI — CLI Usage Guide

---

## 1. Implemented Command: `analyze` (`IMPLEMENTED`, `VERIFIED`)

Analyze a clean Git-tracked Python repository read-only and emit structured repository intelligence:

```powershell
.\.venv\Scripts\python.exe -m repoforge analyze --repo target/click --expected-head cf19179e8e2fd54c601378cec9e0d21bb12b6fb1
```

### Options

| Option | Default | Description |
| --- | --- | --- |
| `--repo PATH` | Required | Path to target Git repository worktree root |
| `--out PATH` | `artifacts/repo_index.json` | Output path for JSON repository index |
| `--report PATH` | `reports/repo_intel_v1.md` | Output path for Markdown summary report |
| `--expected-head SHA` | `None` | 40-char hex commit SHA enforced pre-scan and post-write |
| `--strict-syntax` | `False` | Exit non-zero if any tracked `.py` file fails AST parsing |
| `--allow-custom-output-dir` | `False` | Allow outputs outside `artifacts/` and `reports/` (safety guards remain active) |

---

## 2. Implemented Command: `discover` (`IMPLEMENTED`, `VERIFIED`)

Discover developer feature demand from GitHub issues or replay deterministically from a saved snapshot:

```powershell
# Live GitHub REST API collection (VERIFIED bounded run on pallets/click; default issues mode)
.\.venv\Scripts\python.exe -m repoforge discover --repo target/click --expected-head cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 --state all --max-issues 200 --max-pages 5

# Search API collection mode (`is:issue` + `repo:owner/repo` validated; VERIFIED bounded live run on pallets/click)
.\.venv\Scripts\python.exe -m repoforge discover --repo target/click --expected-head cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 --collection-mode search --state open --max-issues 200 --max-pages 5 --snapshot-out artifacts/demand_search_open/github_snapshot.json --candidates-out artifacts/demand_search_open/candidates.json --review-out artifacts/demand_search_open/review_required.json --rejected-out artifacts/demand_search_open/rejected.json --report reports/demand_search_open.md

# Offline replay from saved snapshot (VERIFIED byte-identical; writes separate outputs without touching original artifacts)
.\.venv\Scripts\python.exe -m repoforge discover --repo target/click --expected-head cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 --from-snapshot artifacts/demand/github_snapshot.json --candidates-out artifacts/demand_v2_1/candidates.json --review-out artifacts/demand_v2_1/review_required.json --rejected-out artifacts/demand_v2_1/rejected.json --report reports/demand_report_v2_1.md
```

### Options

| Option | Default | Description |
| --- | --- | --- |
| `--repo PATH` | Required | Path to target Git repository worktree root |
| `--expected-head SHA` | `None` | 40-char hex commit SHA enforced pre-scan and post-write |
| `--remote TEXT` | `origin` | Git remote name used to resolve GitHub `owner/repo` |
| `--github-repo TEXT` | `None` | Explicit `owner/repo` override |
| `--collection-mode` | `issues` | Collection endpoint: `issues` (`/repos/{owner}/{repo}/issues`) or `search` (`/search/issues` with `is:issue`) |
| `--state` | `open` | Issue state filter (`open`, `closed`, `all`) |
| `--max-issues INT` | `100` | Maximum non-PR issues to collect (Search API caps accessible results at `1,000`) |
| `--max-pages INT` | `5` | Maximum GitHub REST API pages to fetch |
| `--from-snapshot PATH` | `None` | Replay offline from a saved `github_snapshot.json` (no network calls; protected against overwrite) |
| `--snapshot-out PATH` | `artifacts/demand/github_snapshot.json` | Raw snapshot JSON output (live mode) |
| `--candidates-out PATH` | `artifacts/demand/candidates.json` | Accepted feature candidates JSON output |
| `--review-out PATH` | `artifacts/demand/review_required.json` | Borderline/conflicted/triage requirements requiring human review |
| `--rejected-out PATH` | `artifacts/demand/rejected.json` | Rejected/excluded requirements JSON output |
| `--report PATH` | `reports/demand_report.md` | Markdown demand summary report output |
| `--allow-custom-output-dir` | `False` | Allow outputs outside `artifacts/` and `reports/` (safety guards remain active) |

See [02_DEMAND_MINING.md](engines/02_DEMAND_MINING.md).

---

## 3. Implemented Command: `assess` (`IMPLEMENTED`, `VERIFIED`)

Verify novelty, static feasibility, feature scope, diversity, and 3-way eligibility against a pinned baseline without mutating or executing target code:

```powershell
# Accepted-only pool into isolated assessment directory
.\.venv\Scripts\python.exe -m repoforge assess --repo target/click --expected-head cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 --repo-index artifacts/repo_index.json --snapshot artifacts/demand/github_snapshot.json --snapshot artifacts/demand_search_open/github_snapshot.json --candidates artifacts/demand_v2_1/candidates.json --candidates artifacts/demand_search_open/candidates.json --novelty-out artifacts/assessment_accepted/novelty_assessments.json --feasibility-out artifacts/assessment_accepted/feasibility_assessments.json --impact-out artifacts/assessment_accepted/impact_analysis.json --eligible-out artifacts/assessment_accepted/eligible_candidates.json --review-out artifacts/assessment_accepted/review_required.json --excluded-out artifacts/assessment_accepted/excluded_candidates.json --report reports/novelty_feasibility_accepted.md

# Combined accepted + review-required pool into default outputs
.\.venv\Scripts\python.exe -m repoforge assess --repo target/click --expected-head cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 --repo-index artifacts/repo_index.json --snapshot artifacts/demand/github_snapshot.json --snapshot artifacts/demand_search_open/github_snapshot.json --candidates artifacts/demand_v2_1/candidates.json --candidates artifacts/demand_search_open/candidates.json --review-required artifacts/demand_v2_1/review_required.json --review-required artifacts/demand_search_open/review_required.json --include-review-required
```

### Options

| Option | Default | Description |
| --- | --- | --- |
| `--repo PATH` | Required | Path to target Git repository worktree root |
| `--expected-head SHA` | `None` | 40-char hex commit SHA enforced pre/post verification |
| `--repo-index PATH` | `None` | Optional existing `RepoIndex` JSON (rebuilt read-only if omitted) |
| `--snapshot PATH` | Required (repeatable) | Verified `GitHubSnapshot` JSON used to cross-verify raw issues |
| `--candidates PATH` | Repeatable | Phase 2 `candidates.json` manifest(s) |
| `--review-required PATH` | Repeatable | Phase 2 `review_required.json` manifest(s) |
| `--include-review-required` | `False` | Also assess requirements from `--review-required` manifests |
| `--novelty-out PATH` | `artifacts/assessment/novelty_assessments.json` | Novelty assessments JSON output |
| `--feasibility-out PATH` | `artifacts/assessment/feasibility_assessments.json` | Static feasibility & scope JSON output |
| `--impact-out PATH` | `artifacts/assessment/impact_analysis.json` | Source impact & diversity relationships JSON output |
| `--eligible-out PATH` | `artifacts/assessment/eligible_candidates.json` | Diversity-ranked eligible candidates JSON output |
| `--review-out PATH` | `artifacts/assessment/review_required.json` | Conditional/uncertain review-required JSON output |
| `--excluded-out PATH` | `artifacts/assessment/excluded_candidates.json` | Already-implemented / non-feature excluded JSON output |
| `--report PATH` | `reports/novelty_feasibility_report.md` | Markdown assessment report output |
| `--allow-custom-output-dir` | `False` | Allow outputs outside `artifacts/` and `reports/` |

- Preserves `artifacts/repo_index.json`, `artifacts/demand*/*.json`, `reports/demand*.md`, and archived Phase 3 `1.0.0` evidence automatically against accidental overwrites when running `assess`. Use dedicated `--*-out` paths such as `artifacts/assessment_v1_1/` when comparing runs.

See [03_NOVELTY_FEASIBILITY.md](engines/03_NOVELTY_FEASIBILITY.md).

---

## 4. Task Specification Generation (`generate` — `IMPLEMENTED`, `VERIFIED` offline)

```powershell
# Offline mock task generation (e.g., #3022 case study)
.\.venv\Scripts\python.exe -m repoforge generate --repo target/click --expected-head cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 --candidate-id cand-pallets-click-3022 --snapshot artifacts/demand_search_open/github_snapshot.json --demand-manifest artifacts/demand_search_open/candidates.json --provider mock --mock-response <MOCK_DRAFT_JSON>

# Deterministic offline replay from recorded generation_metadata.json
.\.venv\Scripts\python.exe -m repoforge generate --repo target/click --expected-head cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 --candidate-id cand-pallets-click-3022 --snapshot artifacts/demand_search_open/github_snapshot.json --demand-manifest artifacts/demand_search_open/candidates.json --replay-from artifacts/tasks/task-pallets-click-3022/<generation-id>/generation_metadata.json --output-root artifacts/tasks_replay

# Live Gemini API generation (requires GEMINI_API_KEY env var and explicit --allow-live)
.\.venv\Scripts\python.exe -m repoforge generate --repo target/click --expected-head cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 --candidate-id cand-pallets-click-3022 --snapshot artifacts/demand_search_open/github_snapshot.json --provider gemini --model <MODEL_ID> --allow-live
```

- Outputs staged packages under `artifacts/tasks/<task-id>/<generation-id>/` (`task_spec.json`, `instruction.md`, `acceptance_criteria.json`, `test_plan.json`, `evidence.json`, `generation_metadata.json`, `validation.json`, and final `COMPLETE.json`; `schema_version = "1.2.0"`). Failed provider calls never create `COMPLETE.json` and save bounded sanitized diagnostics under `<output_root>/_failed_diagnostics/<task-id>/<generation-id>.failure.json`.
- Supports `--review-required` + `--include-review-required`, `--design-decisions <HumanDesignDecisionsFile>`, explicit prompt/request budgets (`--max-chars`, `--max-prompt-chars`, `--max-request-bytes`), and configurable output token budget `--max-output-tokens` (default `4096`, max `16384`, recommended `8192` for multi-clause Gemini generation) while protecting all Phase 1–3 evidence against accidental overwrite.
- `ReplayProvider` enforces exact `(schema_version, generator_version, prompt_version)` equality and recorded `max_output_tokens` matching across generations; use Python helper `repoforge.generate.inspect_historical_package(package_dir)` for read-only verification of preserved `1.0.0`/`1.1.0` artifacts and `propose_v1_2_contract_migration(...)` for unapproved contract migration previews.

### Targeted Specification Repair (`repair` — `IMPLEMENTED`, `VERIFIED` offline)

```powershell
# Prepare validated offline repair request JSON (requires explicit --review-findings for human findings)
.\.venv\Scripts\python.exe -m repoforge repair --repo target/click --expected-head cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 --source-package artifacts/tasks_live_v1_2/task-pallets-click-3022/6f5003194b94 --snapshot artifacts/demand/github_snapshot.json --snapshot artifacts/demand_search_open/github_snapshot.json --demand-manifest artifacts/demand_v2_1/candidates.json --demand-manifest artifacts/demand_search_open/candidates.json --design-decisions artifacts/design_decisions/click_3022_v2.json --review-findings artifacts/repair_requests/click_3022_6f5003194b94_review_findings.json --model gemini-3.5-flash-lite --max-output-tokens 8192 --prepare-only --repair-request-out artifacts/repair_requests/click_3022_repair_preflight.json

# Execute repair via MockProvider / ReplayProvider / Gemini (Gemini requires GEMINI_API_KEY and --allow-live)
.\.venv\Scripts\python.exe -m repoforge repair --repo target/click --expected-head cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 --source-package <SOURCE_PACKAGE_DIR> --snapshot <SNAPSHOT_JSON> --design-decisions <DECISIONS_JSON> --review-findings <FINDINGS_JSON> --provider mock --mock-response <MOCK_DRAFT_JSON>
```

- Preserves the original `--source-package` untouched and verifies every input provenance/response digest before constructing `<MACHINE_DETECTED_VALIDATION_FINDINGS>` (`MF-*`), `<HUMAN_REVIEW_FINDINGS>` (`HR-*`), `<ORIGINAL_RECORDED_DRAFT>`, and targeted `<UNTRUSTED_BASELINE_EVIDENCE>`.

See [04_TASK_GENERATION.md](engines/04_TASK_GENERATION.md).


## Click #3022 offline repair and independent tests

Run from the workspace root with the existing virtual environment and preserved Phase 1–4 artifacts. The two fixtures under `fixtures/click_3022/` were authored offline by Codex. The repair command uses MockProvider and the existing validator and quality gate. The generated revision is deterministically named for the repair request. Use a new output root if reproducing an existing run.

```powershell
.\.venv\Scripts\python.exe -B -m repoforge repair --repo target/click --expected-head cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 --source-package artifacts/tasks_live_v1_2/task-pallets-click-3022/6f5003194b94 --snapshot artifacts/demand/github_snapshot.json --snapshot artifacts/demand_search_open/github_snapshot.json --demand-manifest artifacts/demand_v2_1/candidates.json --demand-manifest artifacts/demand_search_open/candidates.json --design-decisions artifacts/design_decisions/click_3022_v2.json --review-findings artifacts/repair_requests/click_3022_6f5003194b94_review_findings.json --provider mock --model codex-offline-fixture --mock-response fixtures/click_3022/codex_repair_response.json --output-root artifacts/tasks_codex_offline
.\.venv\Scripts\python.exe -B -m repoforge generate-tests --repo target/click --spec-package artifacts/tasks_codex_offline/task-pallets-click-3022/64d3883e26d4 --mock-response fixtures/click_3022/codex_pytest_response.json --output artifacts/independent_tests/task-pallets-click-3022/64d3883e26d4 --baseline-timeout 60
```

The second command writes `test.patch`, `test_manifest.json`, and `baseline.log`. Use reviewed fixtures with `--baseline-timeout` because pytest executes their Python code in a local process. Omit that option for patch generation and path checks without executing the fixture. The terminal fail-before status distinguishes assertion failures from execution problems. For Click #3022 the expected baseline result is 36 assertion failures and 35 passes.

## Click #3022 reference and runtime verification

After reproducing the approved specification and independent test package, run the following command with a fresh output directory.

```powershell
.\.venv\Scripts\python.exe -B -m repoforge verify-task --repo target/click --spec-package artifacts/tasks_codex_offline/task-pallets-click-3022/64d3883e26d4 --contract artifacts/design_decisions/click_3022_v2.json --test-bundle artifacts/independent_tests/task-pallets-click-3022/64d3883e26d4 --authored-reference fixtures/click_3022/codex_reference.json --plan fixtures/click_3022/verification_plan.json --output artifacts/verification/task-pallets-click-3022/64d3883e26d4-final
```

Feature gates use `--capture=no` so the test fixtures can replace stdout and stderr across pytest phases. Regression gates retain default pytest capture and Click's configured non-stress selection. The command writes the reference patch, mutation patches, pytest logs, and the machine-readable gate report. Reviewed local execution uses the existing virtual environment and disposable tracked-file copies.

## Click #3022 Harbor export

Use a fresh output directory. The verification SHA-256 is the reviewed digest of the completed Milestone 4 report.

```powershell
.\.venv\Scripts\python.exe -B -m repoforge package-harbor --repo target/click --spec-package artifacts/tasks_codex_offline/task-pallets-click-3022/64d3883e26d4 --contract artifacts/design_decisions/click_3022_v2.json --test-bundle artifacts/independent_tests/task-pallets-click-3022/64d3883e26d4 --evidence artifacts/verification/task-pallets-click-3022/64d3883e26d4-final --verification-sha256 cfd14fb7f8820ad1d7fb0c323e9190362ea6655f615483d2af2b2bae885ab83e --requirements fixtures/click_3022/harbor_requirements.txt --output artifacts/harbor/task-pallets-click-3022/64d3883e26d4
```

Pass only the nested `task/` to Harbor. The sibling evidence and manifest are for operator review. The upstream single-step smoke commands are `harbor run -p <bundle>/task -a nop` and `harbor run -p <bundle>/task -a oracle`. NOP should yield reward 0 with the recorded assertion identities. Oracle should yield reward 1 with the full case inventory passing. Both use `/logs/verifier/reward.txt`. The package also writes pytest XML, a log and an evaluation JSON when the verifier reaches pytest. [Harbor agents](https://github.com/harbor-framework/docs/blob/main/cli/run.mdx) · [Verifier conventions](https://github.com/harbor-framework/harbor/blob/main/skills/create-task/SKILL.md)
