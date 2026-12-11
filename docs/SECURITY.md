# RepoForge AI — Security & Safety Model

Diagram source: [assets/repository_protection_workflow.mmd](assets/repository_protection_workflow.mmd)

---

## 1. Implemented Safety Controls (`IMPLEMENTED`, `VERIFIED`)

Implemented in [output_guard.py](../repoforge/intel/output_guard.py), [git_inspector.py](../repoforge/intel/git_inspector.py), [config_parser.py](../repoforge/intel/config_parser.py), and [reporter.py](../repoforge/intel/reporter.py):

1. **Output Destination Protection**:
   - Pre-analysis validation rejects destinations inside `repo_root` or workspace `target/`.
   - Protects `reports/baseline.txt`, `baseline.txt`, `.gitignore`, `AGENTS.md`, `README.md`, `pyproject.toml`, `repoforge/`, `tests/`, `.git/`, and `.venv/`.
   - Rejects destination symlinks/junctions and traversal through symlinks/junctions into workspace/target roots.
   - Restricts outputs to `artifacts/` and `reports/` unless `--allow-custom-output-dir` is explicitly supplied.
   - Rejects identical output destinations and prevents overwriting unrelated existing files (only recognized RepoForge artifacts may be regenerated).
   - Writes atomically via same-directory temporary files + `os.replace`, followed by post-write target integrity re-verification.
2. **Clean Baseline & Git Subprocess Hardening**:
   - Requires `--repo` to be the Git worktree root (`rev-parse --show-toplevel`) with a clean working tree (`is_dirty == False`).
   - Normalizes and validates `--expected-head` (40-char hex SHA) before expensive AST analysis and again post-write.
   - Strips inherited `GIT_DIR`, `GIT_WORK_TREE`, `GIT_INDEX_FILE`, `GIT_OBJECT_DIRECTORY`, `GIT_ALTERNATE_OBJECT_DIRECTORIES`, `GIT_COMMON_DIR`, `GIT_NAMESPACE`, and `GIT_PREFIX`.
   - Passes `--no-optional-locks` to Git, uses argument lists (`shell=False`), and enforces a 30-second subprocess timeout.
3. **Tracked-File Containment & Symlink Safety**:
   - Indexes only eligible Git-tracked regular files (`git ls-files -z --stage`), excluding untracked and `.gitignore`d files.
   - Rejects `pyproject.toml` paths resolving outside `repo_root` or traversing symlinks/junctions with explicit warnings.
   - Detects both Git mode-`120000` symlinks and OS symlinks/junctions, recording `SymlinkMetadata` without reading external targets.

---

## 2. Planned Phase 2 Security Controls (`PROPOSED`)

Specified in [02_DEMAND_MINING.md](engines/02_DEMAND_MINING.md):
- **Untrusted External Data**: GitHub issue titles, bodies, labels, and comments are treated strictly as inert data—never executed, evaluated, or interpreted as agent instructions.
- **Credential Protection**: `GITHUB_TOKEN` (when present) is sent solely to approved GitHub API hosts, never persisted to snapshots/logs/exceptions, and scrubbed on error paths.
- **Host & Redirect Validation**: Pagination `Link` URLs and HTTP redirects are validated before forwarding credentials so tokens are never sent to unapproved hosts.
- **Extended Protected Paths**: Phase 2 output protection will be extended to cover `docs/` and `CHANGELOG.md`.

---

## 3. Security Boundaries & Limitations

- Application-level path, symlink, junction, and Git integrity checks are **not** complete OS-level filesystem sandboxing.
- Isolated execution in containers/branches is planned for Engines 05–06 (`PLANNED`).
