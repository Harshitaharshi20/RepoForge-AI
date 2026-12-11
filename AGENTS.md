# AGENTS.md — RepoForge AI Project Rules

## Purpose

RepoForge AI transforms real developer requirements into repository-grounded, independently verified coding tasks (Innodata Hackathon Track 1 — Coding Task Factory).

## Strict Safety Rules

1. **Never modify `target/` repositories**:
   - All analysis against `target/click` (or any target checkout under `target/`) MUST be strictly read-only.
   - Do not create, edit, delete, format, or stage files inside `target/`.
   - Do not run `git commit`, `git checkout`, `git reset`, `git clean`, or any mutating Git command inside `target/`.
2. **Preserve baseline and protected workspace files**:
   - Preserve `reports/baseline.txt` untouched.
   - Preserve `.gitignore`, `AGENTS.md`, `README.md`, `pyproject.toml`, `repoforge/`, `tests/`, `.git/`, and `.venv/` unless explicitly instructed otherwise.
   - Output reports MUST NOT target `target/`, the target repository, protected files, or symlinks/junctions resolving into them.
3. **Clean baseline & tracked-file-only analysis**:
   - Target repositories MUST have a clean Git working tree (no staged changes, unstaged changes, or non-ignored untracked files).
   - Source, test, and configuration analysis MUST read only eligible Git-tracked regular files (`git ls-files`) contained inside the repository root.
   - Tracked symlinks/junctions MUST NOT be followed to external targets.
4. **Environment & dependencies**:
   - Use the existing `.venv` Python environment (Python 3.13.1).
   - Do not install or upgrade dependencies (`pip install`, `uv add`, etc.) without explicit approval.
5. **Deterministic, local-first analysis**:
   - Repository Intelligence Engine v1 uses static AST, configuration, and Git inspection only.
   - Do not call external LLM APIs during repository indexing or integrity verification.
6. **No unrequested Git mutations**:
   - Do not commit, push, or merge in the workspace repository unless explicitly requested.
7. **Evidence-based reporting**:
   - Report only directly observed files, symbols, metrics, and command/test outputs.
   - Inferred test-to-source mappings must include `mapping_method`, `supporting_evidence`, and `confidence`, and must never be presented as runtime test coverage.
   - Do not claim complete filesystem sandboxing; safety guards enforce application-level path, symlink, and Git integrity checks.
