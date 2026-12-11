# RepoForge AI — Demand-to-Verified Coding Task Factory

*From real developer problems to verified, regression-safe coding challenges.*  
**Core Principle**: *AI proposes. RepoForge verifies. Developers remain in control.*

RepoForge AI transforms real developer feature requests into repository-grounded, independently verified coding tasks anchored to an unmodified pinned baseline (`pallets/click` `8.5.1`, commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`).

---

## Current Status

- **Engine 01 — Repository Intelligence v1**: `IMPLEMENTED`, `VERIFIED`
- **Engine 02 — Developer Demand Mining v1 (Phase 2 & 2.1)**: `IMPLEMENTED`, `VERIFIED` (Issues API & Search API bounded live `pallets/click` runs, adaptive classifier `2.1.0`, 3-way routing with `review_required.json`, and byte-identical offline replay verified — specification in [docs/engines/02_DEMAND_MINING.md](docs/engines/02_DEMAND_MINING.md))
- **Engines 03–09 — Novelty, Task Gen, Isolation, Tests, Verification, Harbor**: `PLANNED`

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
