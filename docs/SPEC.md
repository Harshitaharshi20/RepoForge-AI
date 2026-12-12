# RepoForge AI — System Specification

**Checkpoint**: `9e65aeb` (+ Phase 3 & Phase 3.1 Structural Evidence Hardening uncommitted awaiting review)
**Target Repository**: `target/click` (`https://github.com/pallets/click`, Click `8.5.1`, baseline `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`)

---

## 1. System Scope

RepoForge AI is a local-first, CLI-driven software engineering pipeline written in Python `>=3.13` (`repoforge` package). It operates on a read-only local checkout of a target Git repository and produces structured artifacts under `artifacts/` and `reports/`.

### Implemented Scope (`IMPLEMENTED`, `VERIFIED`)

- **Repository Intelligence Engine v1** (`python -m repoforge analyze`):
  - Enforces clean Git worktree root and optional 40-char `--expected-head`.
  - Computes before/after SHA-256 hashes of all tracked entries via `git ls-files -z --stage`.
  - Parses `pyproject.toml` (`tomllib`) with fallback directory heuristics.
  - Extracts Python package/module inventory, classes, functions, methods, signatures, decorators, `__all__`, `__getattr__` flags, and internal import graphs via `ast`.
  - Discovers test files (`pytest`, `conftest`, `typing_check`, `helper`) and builds heuristic static test-to-module mappings (`is_runtime_coverage: false`).
  - Validates output paths pre-analysis, writes JSON/Markdown atomically, and re-verifies target integrity post-write.
- **Developer Demand Mining Engine v1** (`python -m repoforge discover`):
  - Resolves GitHub `owner/repo` from Git remote, collects issues via Issues API (`--collection-mode issues`) or Search API (`--collection-mode search` with `is:issue`), supports `--from-snapshot` offline replay, applies deterministic multi-signal `2.1.0` classification separating intent from 3-way disposition (`candidates.json`, `review_required.json`, `rejected.json`), preserves near-duplicates, and scores transparently with `novelty_status="pending"` / `feasibility_status="pending"`.
  - Full specification: [02_DEMAND_MINING.md](engines/02_DEMAND_MINING.md).
- **Novelty & Feasibility Engine v1** (`python -m repoforge assess`):
  - Cross-verifies candidates against authentic raw snapshots and `RepoIndex`, merges across snapshots by canonical identity, inspects tracked source/test/typing/doc/changelog files strictly read-only, evaluates behavioral novelty (`novel`, `partially_implemented`, `already_implemented`, `uncertain`), static feasibility (`feasible`, `conditional`, `infeasible`, `uncertain` with `runtime_verified=false`), feature scope, compatibility risks, diversity profiles, and 3-way eligibility under `artifacts/assessment/*.json` & `reports/novelty_feasibility_report.md`.
  - Full specification: [03_NOVELTY_FEASIBILITY.md](engines/03_NOVELTY_FEASIBILITY.md).

### Future Pipeline Scope (`PLANNED`)

- Engines 04–09: Task Generation, Reference Implementation, Code Safety & Isolation, Test Generation, Verification, and Harbor Packaging.

---

## 2. Non-Functional Requirements

| Requirement | Enforcement | Status |
| --- | --- | --- |
| Read-only target repository | Clean-tree gate, `--no-optional-locks`, before/after SHA-256 verification | `IMPLEMENTED`, `VERIFIED` |
| Deterministic outputs | Sorted files, symbols, edges, mappings, and JSON fields | `IMPLEMENTED`, `VERIFIED` |
| Protected workspace files | `output_guard.py` blocks `target/`, `reports/baseline.txt`, `.gitignore`, etc. | `IMPLEMENTED`, `VERIFIED` |
| No LLM during Phases 1–3 | Pure AST, Git, TOML, and deterministic rules | `IMPLEMENTED`, `VERIFIED` (Phases 1–3) |
| Untrusted external input safety | Issue text treated strictly as data; no code/prompt execution | `IMPLEMENTED`, `VERIFIED` (Phases 2–3) |
| Offline reproducibility | Raw API snapshots + deterministic replay manifests | `IMPLEMENTED`, `VERIFIED` (Phases 2–3) |

---

## 3. Interfaces

- **Implemented CLI (`analyze`)**: `python -m repoforge analyze --repo <PATH> [--expected-head SHA] [--out PATH] [--report PATH] [--strict-syntax] [--allow-custom-output-dir]` (`IMPLEMENTED`, `VERIFIED`)
- **Implemented CLI (`discover`)**: `python -m repoforge discover --repo <PATH> [--collection-mode issues|search] [--from-snapshot PATH] ...` (`IMPLEMENTED`, `VERIFIED`)
- **Implemented CLI (`assess`)**: `python -m repoforge assess --repo <PATH> --snapshot PATH --candidates PATH [--review-required PATH --include-review-required] ...` (`IMPLEMENTED`, `VERIFIED`)
- **Python API**: `repoforge.intel.analyze_repository`, `repoforge.demand.discover_demand`, `repoforge.assess.run_assessment` (`IMPLEMENTED`, `VERIFIED`)

---

## 4. Related Documentation

- [ARCHITECTURE.md](ARCHITECTURE.md)
- [DATA_CONTRACTS.md](DATA_CONTRACTS.md)
- [SECURITY.md](SECURITY.md)
- [USAGE.md](USAGE.md)
