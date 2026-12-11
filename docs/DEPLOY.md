# RepoForge AI — Deployment & Execution Posture

**Status**: `NOT_VERIFIED` (local `.venv` execution verified; fresh packaging and Dockerized Harbor execution not yet verified)

---

## 1. Current Execution Environment (`VERIFIED` locally)

- Local Windows PowerShell workspace using the pre-populated `.venv` (Python `3.13.1`, `click`, `pydantic`, `rich`, `pytest`).
- Git CLI required for worktree root, `ls-files --stage`, `status`, and `HEAD` checks.

---

## 2. Fresh Package Installation (`NOT_VERIFIED`)

[pyproject.toml](../pyproject.toml) declares PEP 517 build metadata (`setuptools>=68`, `setuptools.build_meta`, `include = ["repoforge*"]`). In a clean environment with internet/package cache access:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

This path remains `NOT_VERIFIED` in the current offline `.venv`.

---

## 3. Containerized Execution & Harbor Packaging (`PLANNED`)

- `docker` is installed in the development environment for future isolated reference execution (Engines 05–06) and Harbor task packaging (Engine 09).
- No Docker images, Harbor bundles, or remote deployments have been built or deployed yet.
