# Changelog

All notable changes to RepoForge AI are documented in this file.

## [Unreleased]

### Documentation (`IN_PROGRESS`)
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
