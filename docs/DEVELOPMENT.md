# RepoForge AI — Development Guide

---

## 1. Environment & Tooling

- **Operating System**: Windows (PowerShell)
- **Python**: `>=3.13` (verified on Python `3.13.1` in `.venv`)
- **Required Runtime Packages**: `click>=8.1`, `pydantic>=2.10`, `rich>=13.0`
- **Dev Dependency**: `pytest>=8.0`
- **System Tools**: `git`, `docker` (for future isolated execution / Harbor packaging)

*(Note: Fresh PEP 517 installation via `pip install -e ".[dev]"` requires `setuptools>=68` and has not been run inside the offline workspace `.venv`.)*

---

## 2. Running Commands Safely

Run commands from the workspace root using the existing `.venv` interpreter:

```powershell
# Run automated test suite
.\.venv\Scripts\python.exe -m pytest -rs

# Run Repository Intelligence Engine v1 (IMPLEMENTED)
.\.venv\Scripts\python.exe -m repoforge analyze --repo target/click --expected-head cf19179e8e2fd54c601378cec9e0d21bb12b6fb1
```

---

## 3. Coding & Engineering Standards

1. **Preserve Target Repositories**: Never edit, format, clean, reset, or commit inside `target/`.
2. **Preserve Protected Files**: Keep `reports/baseline.txt` and `.gitignore` untouched unless explicitly instructed.
3. **No Unapproved Dependencies**: Do not run `pip install` or add dependencies without explicit approval.
4. **Deterministic Design**: Sort file lists, symbol lists, edges, and mappings deterministically; separate wall-clock retrieval timestamps from reproducible analysis outputs.
5. **Typed & Modular Code**: Use Pydantic v2 models for artifact contracts, clear custom exceptions (`RepoForgeError` subclasses) instead of raw tracebacks, and keep core logic repository-independent.
6. **Honest Evidence**: Never fabricate test results, coverage claims, or GitHub provenance.

---

## 4. Milestone Workflow

Before coding any milestone, follow [AGENTS.md](../AGENTS.md):
1. Read `docs/INDEX.md`, `docs/PROJECT_STATUS.md`, `docs/SPEC.md`, `docs/ARCHITECTURE.md`, `docs/SECURITY.md`, `docs/DEVELOPMENT.md`, and the relevant engine spec + ADRs.
2. Inspect actual code and `git status`.
3. Propose a scoped plan and await approval when required.
4. Implement with tests using temporary `tmp_path` fixtures and mocked external APIs.
5. Run tests, verify `target/click` integrity, update `PROJECT_STATUS.md`, `ROADMAP.md`, `CHANGELOG.md`, and engine docs, then wait for human review before committing.
