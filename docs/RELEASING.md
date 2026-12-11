# RepoForge AI — Releasing & Changelog Process

**Status**: `PROPOSED`

---

## 1. Versioning Policy

- `repoforge` currently tracks pre-1.0 milestone versions in [pyproject.toml](../pyproject.toml) (`0.1.0`) and [repoforge/\_\_init\_\_.py](../repoforge/__init__.py) (`0.1.0`).
- Significant milestones are recorded in [CHANGELOG.md](../CHANGELOG.md) and [PROJECT_STATUS.md](PROJECT_STATUS.md).

---

## 2. Pre-Release / Milestone Checklist

1. Confirm `target/` repositories have clean working trees at their pinned baseline commits.
2. Run the full test suite (`.\.venv\Scripts\python.exe -m pytest -rs`) and record exact pass/fail/skip counts.
3. Re-run CLI verification on `target/click` with `--expected-head`.
4. Verify protected files (`reports/baseline.txt`, `.gitignore`) are unmodified.
5. Update `CHANGELOG.md`, `PROJECT_STATUS.md`, `ROADMAP.md`, and affected engine docs.
6. Obtain human review before creating any Git commit, tag, or push.
