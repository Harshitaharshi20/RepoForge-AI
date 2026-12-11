# RepoForge AI — Security & Safety Model

Diagram source: [assets/repository_protection_workflow.mmd](assets/repository_protection_workflow.mmd)

---

## 1. Implemented Safety Controls (`IMPLEMENTED`, `VERIFIED`)

Implemented in [output_guard.py](../repoforge/intel/output_guard.py), [git_inspector.py](../repoforge/intel/git_inspector.py), [config_parser.py](../repoforge/intel/config_parser.py), and [reporter.py](../repoforge/intel/reporter.py):

1. **Output Destination Protection**:
   - Pre-analysis validation rejects destinations inside `repo_root` or workspace `target/`.
   - Protects `reports/baseline.txt`, `baseline.txt`, `.gitignore`, `AGENTS.md`, `README.md`, `CHANGELOG.md`, `pyproject.toml`, `repoforge/`, `tests/`, `docs/`, `.git/`, and `.venv/`.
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

## 2. Implemented Phase 2 & Phase 2.1 Security Controls (`IMPLEMENTED`, `VERIFIED`)

Implemented in [repoforge/demand/github_client.py](../repoforge/demand/github_client.py), [repoforge/demand/models.py](../repoforge/demand/models.py), [repoforge/demand/reporter.py](../repoforge/demand/reporter.py), and [repoforge/intel/output_guard.py](../repoforge/intel/output_guard.py):
- **Untrusted External Data**: GitHub issue titles, bodies, and labels are stripped of control characters, escaped in Markdown tables, and treated strictly as inert data—never executed, evaluated, or interpreted as agent instructions.
- **Credential Protection**: `GITHUB_TOKEN` (when present) is sent solely to approved GitHub API hosts (`api.github.com`), never persisted to snapshots/logs/exceptions, and scrubbed via `redact_secret` on error paths.
- **Host, Redirect & Search Query Validation**: Pagination `Link` URLs (`validate_github_api_url`) and HTTP redirects (`_SafeGitHubRedirectHandler`) reject unapproved hosts/schemes and strip `Authorization` headers on host changes. In `--collection-mode search`, `validate_search_query` parses `/search/issues` `q=` tokens to enforce exact `is:issue` and `repo:{owner}/{repo}` binding (preventing substring spoofing, multiple/conflicting `repo:`/`is:`/`state:` qualifiers, and malformed query parameters) across initial and paginated requests.
- **Protected Paths & Input Snapshot Integrity**: `output_guard.py` protects `docs/`, `CHANGELOG.md`, `review_required.json`, and any `--from-snapshot` file (`protected_input_paths`), preventing replay outputs from overwriting input snapshots and enforcing distinct destinations across all configured outputs.

---

## 3. Security Boundaries & Limitations

- Application-level path, symlink, junction, and Git integrity checks are **not** complete OS-level filesystem sandboxing.
- Isolated execution in containers/branches is planned for Engines 05–06 (`PLANNED`).
