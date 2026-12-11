# RepoForge AI — System Specification

**Checkpoint**: `4c02a88`  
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

### Next Milestone Scope (`PROPOSED`)

- **Developer Demand Mining Engine v1** (`python -m repoforge discover`):
  - Derives GitHub `owner/repo` from Git remote, collects issues via GitHub REST API (excluding PRs), supports offline snapshot replay, classifies into 7 categories, detects duplicates, scores demand transparently, and emits `artifacts/demand/*.json` and `reports/demand_report.md` with `novelty_status="pending"` and `feasibility_status="pending"`.
  - Full specification: [02_DEMAND_MINING.md](engines/02_DEMAND_MINING.md).

### Future Pipeline Scope (`PLANNED`)

- Engines 03–09: Novelty/Feasibility, Task Generation, Reference Implementation, Code Safety & Isolation, Test Generation, Verification, and Harbor Packaging.

---

## 2. Non-Functional Requirements

| Requirement | Enforcement | Status |
| --- | --- | --- |
| Read-only target repository | Clean-tree gate, `--no-optional-locks`, before/after SHA-256 verification | `IMPLEMENTED`, `VERIFIED` |
| Deterministic outputs | Sorted files, symbols, edges, mappings, and JSON fields | `IMPLEMENTED`, `VERIFIED` |
| Protected workspace files | `output_guard.py` blocks `target/`, `reports/baseline.txt`, `.gitignore`, etc. | `IMPLEMENTED`, `VERIFIED` |
| No LLM during Phase 1 & Phase 2 | Pure AST, Git, TOML, and deterministic rules | `IMPLEMENTED` (Phase 1), `PROPOSED` (Phase 2) |
| Untrusted external input safety | Issue text treated strictly as data; no code/prompt execution | `PROPOSED` (Phase 2) |
| Offline reproducibility | Raw API snapshots with SHA-256 fingerprint + replay mode | `PROPOSED` (Phase 2) |

---

## 3. Interfaces

- **Implemented CLI**: `python -m repoforge analyze --repo <PATH> [--expected-head SHA] [--out PATH] [--report PATH] [--strict-syntax] [--allow-custom-output-dir]` (`IMPLEMENTED`, `VERIFIED`)
- **Planned CLI**: `python -m repoforge discover --repo <PATH> ...` (`PROPOSED`)
- **Python API**: `repoforge.intel.analyze_repository`, `repoforge.intel.verify_post_write_integrity` (`IMPLEMENTED`, `VERIFIED`)

---

## 4. Related Documentation

- [ARCHITECTURE.md](ARCHITECTURE.md)
- [DATA_CONTRACTS.md](DATA_CONTRACTS.md)
- [SECURITY.md](SECURITY.md)
- [USAGE.md](USAGE.md)
