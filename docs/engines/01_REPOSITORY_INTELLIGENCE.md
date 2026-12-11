# Engine 01: Repository Intelligence Engine v1

## 1. Purpose
Perform deterministic, read-only static indexing of a clean Git-tracked Python repository so downstream RepoForge stages operate on verified file paths, symbols, dependencies, and test-to-source heuristics.

## 2. Current Implementation Status
`IMPLEMENTED`, `VERIFIED` (committed at `4c02a88`; package `repoforge.intel`, CLI `python -m repoforge analyze`).

## 3. Inputs
- `--repo PATH`: Clean Git repository worktree root (e.g., `target/click`).
- `--expected-head SHA` (optional): 40-char hex baseline commit SHA (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`).
- `--strict-syntax` (flag): Fail on any Python parse/read error.
- `--out PATH`, `--report PATH`, `--allow-custom-output-dir`: Output configuration.

## 4. Outputs
- `artifacts/repo_index.json` (`RepoIndex`, `engine = "repoforge-intel-v1"`).
- `reports/repo_intel_v1.md` (`# Repository Intelligence Report v1`).

## 5. Responsibilities
- Validate output destinations before analysis and write reports atomically.
- Enforce Git worktree root, clean working tree (`is_dirty == False`), and expected `HEAD`.
- Hash tracked regular files via SHA-256 and record symlink metadata (`120000` + OS links) without following external targets.
- Parse tracked `pyproject.toml` and reject escaping config paths with warnings.
- Index tracked Python packages, symbols, internal/external imports, test files, and heuristic test-to-module mappings.
- Re-verify repository integrity after report generation.

## 6. Non-Responsibilities
- Never executes target repository code or test suites.
- Never measures runtime code coverage (`is_runtime_coverage` is strictly `false`).
- Never modifies, formats, stages, or resets the target repository.
- Never calls LLM APIs or accesses the network.

## 7. Dependencies
- Python `>=3.13` stdlib (`ast`, `tomllib`, `hashlib`, `subprocess`, `tempfile`, `os`, `pathlib`).
- Installed runtime dependencies: `click`, `pydantic`, `rich`.
- External binary: `git`.

## 8. Data Contracts
- Primary schema: `RepoIndex` in [repoforge/intel/models.py](../../repoforge/intel/models.py#L221-L241) and [DATA_CONTRACTS.md](../DATA_CONTRACTS.md).

## 9. Processing Workflow
1. `validate_repo_directory` verifies worktree root via `git --no-optional-locks`.
2. `validate_output_destinations` checks `--out` and `--report` against `repo_root`, `target/`, protected files, and symlinks/junctions.
3. `capture_git_snapshot` + `enforce_clean_baseline` verify clean tree and normalized `--expected-head`.
4. `filter_eligible_tracked_files` restricts files to safe regular tracked paths.
5. `parse_project_config`, `index_source_tree`, and `index_tests_and_map` construct deterministic sorted AST/test graphs.
6. `compare_git_snapshots` + `enforce_integrity` verify zero mutations pre-write and again post-write (`verify_post_write_integrity`).

## 10. Failure Handling
- Raises typed `RepoForgeError` subclasses (`InvalidRepoPathError`, `GitCommandError`, `IntegrityViolationError`, `UnsafeOutputPathError`, `ConfigParseError`, `SyntaxInspectionError`) caught cleanly in `repoforge/cli.py` (exit code `1`, no raw tracebacks).

## 11. Security Considerations
- Sanitized Git env vars (`GIT_DIR`, `GIT_WORK_TREE`, etc.), argument-list `subprocess.run`, 30s timeouts, `--no-optional-locks`.
- Symlinks/junctions never followed to external targets; outputs restricted to `artifacts/` and `reports/` by default; existing non-RepoForge files protected.

## 12. Acceptance Criteria
- Clean read-only verification on `target/click` (`179` tracked files, `17` modules, `684` symbols, `59` test-dir files, `165` mappings, `0` parse errors).
- Deterministic byte-identical JSON across repeated runs on the same host.

## 13. Testing Strategy
- Unit tests using temporary `git init` fixture repos (`tests/test_git_integrity.py`, `tests/test_config_and_ast.py`, `tests/test_test_mapper_and_cli.py`, `tests/test_safety_hardening.py`).
- Read-only integration test against `target/click` (`tests/test_integration_click.py`).

## 14. Known Limitations
- Fresh PEP 517 installation `NOT_VERIFIED` in offline `.venv`.
- One Windows OS symlink test skipped without elevated privileges (`WinError 1314`).
- Application-level guards are not OS sandboxing.
- Static mappings are not runtime coverage; `pyproject.toml`-only config; no PEP 420 namespace packages; conditional `__getattr__` branches not statically resolved.

## 15. Related Documentation
- [ARCHITECTURE.md](../ARCHITECTURE.md), [DATA_CONTRACTS.md](../DATA_CONTRACTS.md), [SECURITY.md](../SECURITY.md), [ADR-0001](../adr/ADR-0001-deterministic-ast-repository-analysis.md) through [ADR-0006](../adr/ADR-0006-protected-output-paths-and-atomic-writes.md).
