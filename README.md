# RepoForge AI — Repository Intelligence Engine v1

RepoForge AI converts real developer requirements into repository-grounded, independently verified coding tasks.

**Repository Intelligence Engine v1** performs deterministic, read-only static analysis of a clean Git-tracked Python repository and emits structured index and report artifacts without modifying the target repository or invoking LLM APIs.

## Supported Environment & Installation

- **Supported Python**: `>=3.13` (developed and verified on Python `3.13.1`)
- **Runtime Dependencies**: `click>=8.1`, `pydantic>=2.10`, `rich>=13.0`
- **Dev/Test Dependency**: `pytest>=8.0`
- **External CLI Requirement**: `git`

### Using the Existing Workspace `.venv`

From the workspace root (`C:\Users\harsh\RepoForgeAI`):

```powershell
.\.venv\Scripts\python.exe -m repoforge analyze --repo target/click --expected-head cf19179e8e2fd54c601378cec9e0d21bb12b6fb1
```

### Reproducible Fresh Installation (in a clean venv)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

*(Note: Fresh PEP 517 build/install requires `setuptools>=68` and has not been run inside this workspace's offline `.venv`, where dependencies are already pre-installed.)*

## CLI Usage & Options

```powershell
.\.venv\Scripts\python.exe -m repoforge analyze --repo target/click
```

- `--repo PATH` (required): Path to the target Git repository worktree root.
- `--out PATH` (default: `artifacts/repo_index.json`): Output path for the structured JSON index.
- `--report PATH` (default: `reports/repo_intel_v1.md`): Output path for the Markdown report.
- `--expected-head SHA` (optional): 40-character hex commit SHA enforced before AST scanning and after report generation.
- `--strict-syntax` (flag, default: `false`): Fail with non-zero exit code if any Python file fails AST parsing.
- `--allow-custom-output-dir` (flag, default: `false`): Allow outputs outside `artifacts/` and `reports/` while still enforcing all target-repo, protected-file, symlink/junction, and overwrite guards.

## Safety Policies

1. **Pre-Analysis Output Validation & Atomic Writes**:
   - Both `--out` and `--report` are validated before analysis and must be distinct paths.
   - By default, outputs are restricted to `artifacts/` and `reports/`.
   - Outputs inside the target repository, inside `target/`, through symlinks/junctions, or targeting protected workspace files (`reports/baseline.txt`, `.gitignore`, `AGENTS.md`, `README.md`, `pyproject.toml`, `repoforge/`, `tests/`, `.git/`, `.venv/`) are rejected.
   - Existing files can only be overwritten if they are recognized RepoForge v1 outputs (`engine == "repoforge-intel-v1"` JSON or `# Repository Intelligence Report v1` Markdown).
   - Writes use a same-directory temporary file and atomic `os.replace`, followed by post-write target repository integrity re-verification.
2. **Clean Baseline & Git Subprocess Hardening**:
   - Requires the target path to be the Git worktree root with a clean working tree (rejects staged changes, unstaged changes, and non-ignored untracked files).
   - Sanitizes inherited Git override environment variables (`GIT_DIR`, `GIT_WORK_TREE`, etc.), passes `--no-optional-locks`, and enforces subprocess timeouts.
   - Verifies `--expected-head` (normalized 40-char hex SHA) before AST indexing and again after report generation.
3. **Tracked-File-Only & Symlink-Safe Indexing**:
   - Discovers source, test, and `pyproject.toml` files exclusively from the Git tracked-file manifest (`git ls-files -z --stage`), excluding untracked and `.gitignore`d files.
   - Rejects configuration paths (`tool.ruff.src`, `tool.setuptools`, `tool.hatch`, `tool.pytest.ini_options.testpaths`, `tool.mypy.files`, `tool.pyright.include`) that escape the repository root or traverse symlinks/junctions.
   - Detects both Git mode-`120000` symlinks and OS symlinks/junctions without following external targets, recording symlink metadata safely.

## Outputs

1. `artifacts/repo_index.json` — Deterministic JSON index with Git provenance, symlink metadata, project configuration, modules, symbols, internal import edges, test inventory, and static heuristic mappings.
2. `reports/repo_intel_v1.md` — Human-readable Markdown summary report.

## Running Tests

```powershell
.\.venv\Scripts\python.exe -m pytest
```

## Known Limitations

- **Heuristic test mappings**: Static mappings (`mapping_method`, `supporting_evidence`, `confidence`) are AST/naming heuristics and do **not** represent runtime test coverage.
- **Not a full OS sandbox**: Output and repository path checks harden against traversal, symlinks, junctions, and accidental overwrites at the application layer, not via OS-level sandboxing.
- **Machine-local `repo_root`**: `RepoIndex.repo_root` records the resolved absolute path on the host machine.
- **Configuration & packaging scope**: Only `pyproject.toml` is parsed (not legacy `setup.cfg` / `setup.py`-only metadata), and PEP 420 implicit namespace packages without `__init__.py` are not indexed.
- **Dynamic `__getattr__` exports**: Module-level `__getattr__` is flagged via `has_dynamic_getattr`, without statically resolving conditional branches inside `__getattr__`.
