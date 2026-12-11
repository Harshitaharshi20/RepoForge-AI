# RepoForge AI — Validation & Evidence

---

## 1. Target Baseline Verification (`VERIFIED`)

- **Target**: `target/click` (`https://github.com/pallets/click.git`, Click `8.5.1`)
- **Pinned Commit**: `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
- **Upstream Pytest Baseline** ([reports/baseline.txt](../reports/baseline.txt)):
  - `2356 passed, 102 skipped, 31000 deselected, 1 xfailed in 4.75s` (stress tests deselected via Click's `pyproject.toml` `addopts = "-m 'not stress'"`).

---

## 2. RepoForge Engine v1 Verification (`VERIFIED`)

At checkpoint `4c02a88`:
- **Automated Test Suite** (`.\.venv\Scripts\python.exe -m pytest -rs`):
  - **25 automated tests passed**
  - **1 Windows OS symlink test skipped** due to Windows privilege constraints (`WinError 1314`, covered deterministically by mocked OS-symlink and Git `120000` symlink tests).
  - *(Note: Under restricted sandbox shells where `mklink /J` also returns `Access is denied`, `test_reject_output_via_junction_or_symlink` skips with an explicit reason while `test_reject_output_via_mocked_junction_or_symlink` executes and passes.)*
- **CLI Run Against `target/click`** (`python -m repoforge analyze --repo target/click --expected-head cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`):
  - Exit code `0`, `integrity.verified == true`
  - `179` tracked files SHA-256 verified before and after report generation
  - `17` source modules (`12,706` lines), `684` indexed symbols, `179` internal import edges
  - `59` test-directory `.py` files (`43` pytest, `12` typing checks, `1` conftest, `3` helpers), `568` indexed test cases
  - `165` heuristic test mappings (`is_runtime_coverage: false`), `0` parsing errors
  - Target `target/click` working tree clean and unchanged

---

## 3. Unverified Items (`NOT_VERIFIED`)

- **Fresh PEP 517 package build/install**: `pip install -e ".[dev]"` / wheel build in a clean environment is `NOT_VERIFIED` because `setuptools` is not installed in the offline workspace `.venv`.
- **Phase 2–9 validations**: Not yet implemented or executed (`PROPOSED` / `PLANNED`).
