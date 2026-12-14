# RepoForge AI — Demand-to-Verified Coding Task Factory

*From real developer problems to verified, regression-safe coding challenges.*  
**Core Principle**: *AI proposes. RepoForge verifies. Developers remain in control.*

RepoForge AI transforms real developer feature requests into repository-grounded, independently verified coding tasks anchored to an unmodified pinned baseline (`pallets/click` `8.5.1`, commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`).

---

## Current Status

- **Engine 01 — Repository Intelligence v1**: `IMPLEMENTED`, `VERIFIED`
- **Engine 02 — Developer Demand Mining v1 (Phase 2 & 2.1)**: `IMPLEMENTED`, `VERIFIED` (Issues API & Search API bounded live `pallets/click` runs, adaptive classifier `2.1.0`, 3-way routing with `review_required.json`, and byte-identical offline replay verified — specification in [docs/engines/02_DEMAND_MINING.md](docs/engines/02_DEMAND_MINING.md))
- **Engine 03 — Novelty & Feasibility Verification v1**: `IMPLEMENTED`, `VERIFIED` (raw-snapshot provenance verification, read-only AST/changelog/test inspection, diversity profiling, and Click accepted-only & combined assessments verified — specification in [docs/engines/03_NOVELTY_FEASIBILITY.md](docs/engines/03_NOVELTY_FEASIBILITY.md))
- **Engine 04 — AI Task Specification Generator (`1.2.0`)**: `IMPLEMENTED`, `VERIFIED` offline (`repoforge.generate` with `StableContractClause`, deterministic `ContractCoverageMatrix`, compact prompts under `--max-prompt-chars` / `--max-request-bytes`, `MockProvider`, strict version-bound `ReplayProvider` + `inspect_historical_package()`, mocked `GeminiHTTPProvider`, and preserved historical Click `#3022` packages; live `1.2.0` Gemini API requires human contract approval, `GEMINI_API_KEY`, and `--allow-live` — specification in [docs/engines/04_TASK_GENERATION.md](docs/engines/04_TASK_GENERATION.md))
- **Engines 05–09 — Isolation, Tests, Verification, Harbor**: `PLANNED`

See [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md) and [docs/INDEX.md](docs/INDEX.md) for the full documentation hub.

---

## Environment & Setup

- **Supported Python**: `>=3.13` (verified on Python `3.13.1` in `.venv`)
- **Runtime Dependencies**: `click>=8.1`, `pydantic>=2.10`, `rich>=13.0`
- **Dev/Test Dependency**: `pytest>=8.0`
- **External CLI Requirement**: `git`

### Using the Existing Workspace `.venv`

Run from the workspace root:

```powershell
.\.venv\Scripts\python.exe -m repoforge analyze --repo target/click --expected-head cf19179e8e2fd54c601378cec9e0d21bb12b6fb1
```

### Reproducible Fresh Installation (`NOT_VERIFIED` in offline `.venv`)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

---

## CLI Commands

### `analyze` (`IMPLEMENTED`, `VERIFIED`)

```powershell
.\.venv\Scripts\python.exe -m repoforge analyze --repo target/click
```

Options: `--repo`, `--out` (default `artifacts/repo_index.json`), `--report` (default `reports/repo_intel_v1.md`), `--expected-head`, `--strict-syntax`, `--allow-custom-output-dir`. See [docs/USAGE.md](docs/USAGE.md).

### `discover` (`IMPLEMENTED`, `VERIFIED`)

```powershell
# Live bounded GitHub REST API collection
.\.venv\Scripts\python.exe -m repoforge discover --repo target/click --expected-head cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 --state all --max-issues 200 --max-pages 5

# Offline replay from a saved snapshot
.\.venv\Scripts\python.exe -m repoforge discover --repo target/click --expected-head cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 --from-snapshot artifacts/demand/github_snapshot.json
```

### `assess` (`IMPLEMENTED`, `VERIFIED` — `v1.1.0`)

```powershell
.\.venv\Scripts\python.exe -m repoforge assess --repo target/click --expected-head cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 --repo-index artifacts/repo_index.json --snapshot artifacts/demand/github_snapshot.json --snapshot artifacts/demand_search_open/github_snapshot.json --candidates artifacts/demand_v2_1/candidates.json --candidates artifacts/demand_search_open/candidates.json --review-required artifacts/demand_v2_1/review_required.json --review-required artifacts/demand_search_open/review_required.json --include-review-required --novelty-out artifacts/assessment_v1_1/novelty_assessments.json --feasibility-out artifacts/assessment_v1_1/feasibility_assessments.json --impact-out artifacts/assessment_v1_1/impact_analysis.json --eligible-out artifacts/assessment_v1_1/eligible_candidates.json --review-out artifacts/assessment_v1_1/review_required.json --excluded-out artifacts/assessment_v1_1/excluded_candidates.json --report reports/novelty_feasibility_v1_1.md
```

### `generate` (`IMPLEMENTED`, `VERIFIED` offline — `v1.2.0`)

```powershell
# Offline replay from recorded generation_metadata.json (same schema/prompt version)
.\.venv\Scripts\python.exe -m repoforge generate --repo target/click --expected-head cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 --candidate-id cand-pallets-click-3022 --snapshot artifacts/demand_search_open/github_snapshot.json --replay-from artifacts/tasks/task-pallets-click-3022/<generation-id>/generation_metadata.json --output-root artifacts/tasks_replay

# Live Gemini API generation (requires GEMINI_API_KEY env var and explicit --allow-live)
.\.venv\Scripts\python.exe -m repoforge generate --repo target/click --expected-head cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 --candidate-id cand-pallets-click-3022 --snapshot artifacts/demand_search_open/github_snapshot.json --provider gemini --model <MODEL_ID> --allow-live
```

Options: `--design-decisions`, `--max-chars` (default `32000`), `--max-prompt-chars` (default `58000`), `--max-request-bytes` (default `64000`), `--max-output-tokens` (default `4096`, max `16384`), `--mock-response`, `--replay-from`, `--allow-live`, `--output-root`, `--allow-custom-output-dir`. See [docs/USAGE.md](docs/USAGE.md).

### `repair` (`IMPLEMENTED`, `VERIFIED` offline — `gen-repair-v1.0.0`)

```powershell
# Prepare validated offline repair request JSON from a recorded package and explicit review findings
.\.venv\Scripts\python.exe -m repoforge repair --repo target/click --expected-head cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 --source-package artifacts/tasks_live_v1_2/task-pallets-click-3022/6f5003194b94 --snapshot artifacts/demand/github_snapshot.json --snapshot artifacts/demand_search_open/github_snapshot.json --demand-manifest artifacts/demand_v2_1/candidates.json --demand-manifest artifacts/demand_search_open/candidates.json --design-decisions artifacts/design_decisions/click_3022_v2.json --review-findings artifacts/repair_requests/click_3022_6f5003194b94_review_findings.json --model gemini-3.5-flash-lite --max-output-tokens 8192 --prepare-only --repair-request-out artifacts/repair_requests/click_3022_repair_preflight.json
```

### `factory` (`IMPLEMENTED`, `VERIFIED` offline — `repoforge-factory-v1`)

```powershell
# Run or safely resume the unified 10-stage automated task factory offline
.\.venv\Scripts\python.exe -m repoforge factory --repo target/click --expected-head cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 --issue-number 2683 --issue-number 1428 --issue-number 3788 --issue-number 2679 --issue-number 2992 --issue-number 3077 --provider mock --model offline-fixture-v1 --execution-mode offline_fixture --repo-index artifacts/repo_index.json --snapshot artifacts/demand/github_snapshot.json --snapshot artifacts/demand_search_open/github_snapshot.json --demand-manifest artifacts/demand_v2_1/candidates.json --demand-manifest artifacts/demand_search_open/candidates.json --review-required-demand artifacts/demand_v2_1/review_required.json --review-required-demand artifacts/demand_search_open/review_required.json --assessment-dir artifacts/assessment_v1_1 --include-review-required --fixtures-dir fixtures/milestone6 --max-chars 200000 --max-source-files 24 --max-test-files 10 --max-prompt-chars 280000 --max-request-bytes 360000 --output artifacts/factory
```

Supports `--resume`, `--retry-failed`, `--pause-for-approval`, `--candidate-id`, `--issue-number`, `--count`, `--execution-mode [offline_fixture|replay|live]`, `--provider [mock|replay|gemini]`, and writes persisted `factory_state.json`, `factory_run.json`, `factory_summary.json`, and `factory_report.md`.

---

---

## Full-Stack Web Dashboard (`apps/api` + `apps/web`)

The dashboard serves read-only repository intelligence, demand, assessment, verification, rejected challenge, and live AI/repair evidence alongside controlled factory execution.

### Option A — Single-Server Local Mode (FastAPI serving built Vite static bundle)

Build the frontend (if `apps/web/dist` is not built) and start FastAPI via `.venv`:

```powershell
npm --prefix apps/web run build
.\.venv\Scripts\python.exe -m uvicorn apps.api.main:app --host 127.0.0.1 --port 8000
```

Open: `http://127.0.0.1:8000`

### Option B — Split Development Servers (Vite HMR + FastAPI API)

Terminal 1 (Backend API):
```powershell
.\.venv\Scripts\python.exe -m uvicorn apps.api.main:app --host 127.0.0.1 --port 8000 --reload
```

Terminal 2 (Frontend Dev Server with `/api` proxy to `:8000`):
```powershell
npm --prefix apps/web run dev -- --host 127.0.0.1 --port 5173
```

Open: `http://127.0.0.1:5173`

*(By default, new factory runs use safe `offline_fixture` mode. Live Gemini runs require explicit authorization and server-side `GEMINI_API_KEY` in the API process environment.)*

---

## Running Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -rs
```

---

## Documentation Index

- [docs/INDEX.md](docs/INDEX.md) — Central navigation hub and status definitions
- [docs/VISION.md](docs/VISION.md) — Hackathon pipeline vs. future product roadmap
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — System design and module boundaries
- [docs/SECURITY.md](docs/SECURITY.md) — Safety guards, integrity checks, and threat boundaries
- [docs/VALIDATION.md](docs/VALIDATION.md) — Verified test & baseline evidence
- [AGENTS.md](AGENTS.md) — Agent rules and milestone checklist
- [CHANGELOG.md](CHANGELOG.md) — Change history
