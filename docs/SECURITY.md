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

## 3. Implemented Phase 3 Assessment Security Controls (`IMPLEMENTED`, `VERIFIED`)

Implemented in [repoforge/assess/provenance.py](../repoforge/assess/provenance.py), [repoforge/assess/baseline_reader.py](../repoforge/assess/baseline_reader.py), and [repoforge/cli.py](../repoforge/cli.py):
- **Raw-Snapshot & Provenance Cross-Verification**: Self-reported `snapshot_fingerprint` fields in `candidates.json`/`review_required.json` are never trusted alone; every candidate is verified against an explicitly loaded, fingerprint-verified `GitHubSnapshot` raw issue record (`owner`, `repo`, `issue_number`, title, body, labels, state, URL). Duplicate canonical identities inside a single manifest are rejected with `ProvenanceValidationError` (while cross-snapshot deduplication preserves contributing provenance).
- **RepoIndex Hash Cross-Check**: `load_and_verify_repo_index` checks `integrity.verified == True`, `integrity.after.head_sha == baseline_head_sha`, `tracked_file_count`, `integrity.after.file_hashes`, and `summary.total_source_files` against the live clean baseline snapshot, rejecting stale or inconsistent index files.
- **Strictly Bounded Read-Only File Inspection**: `baseline_reader.py` reads only eligible Git-tracked files (`filter_eligible_tracked_files`) passing `resolve_path_safely` containment and `is_reparse_or_symlink` rejection, capped at `MAX_INSPECT_FILE_BYTES = 524288` (`512 KiB`) and `MAX_INSPECT_FILES = 2000`, and propagates any skipped files into `incomplete_inspection_warnings`. Target modules are parsed via `ast` and never imported, `eval()`ed, `exec()`ed, or executed.
- **Preserved Evidence Overwrite Guard**: `assess` automatically adds all explicit inputs plus canonical existing `artifacts/repo_index.json`, `artifacts/demand*/*.json`, `reports/demand*.md`, and prior-version Phase 3 `1.0.0` evidence (`artifacts/assessment/*.json`, `artifacts/assessment_accepted/*.json`, `reports/novelty_feasibility_report.md`, `reports/novelty_feasibility_accepted.md`) to `protected_input_paths` in `validate_output_path_set`.

---

## 4. Implemented Phase 4 Task Generation Security Controls (`IMPLEMENTED`, `VERIFIED` offline)

Implemented in [repoforge/generate/provenance.py](../repoforge/generate/provenance.py), [context_builder.py](../repoforge/generate/context_builder.py), [prompt_builder.py](../repoforge/generate/prompt_builder.py), [providers.py](../repoforge/generate/providers.py), [validator.py](../repoforge/generate/validator.py), [gate.py](../repoforge/generate/gate.py), and [reporter.py](../repoforge/generate/reporter.py):
- **Provider Isolation & Host/Credential Controls**: `generate` never defaults to a paid/network provider and requires explicit `--provider gemini --model ... --allow-live`. `GeminiHTTPProvider` restricts URLs strictly to `https://generativelanguage.googleapis.com`, rejects HTTP redirects (`_StrictNoRedirectHandler`), reads `GEMINI_API_KEY` from the environment at call time via `x-goog-api-key` headers (never in URLs or persisted artifacts), enforces response size/token and serialized request byte caps (`--max-request-bytes`), and scrubs leaked tokens/Bearer values via JSON-safe `_redact_provider_text`.
- **Untrusted Context, Immutable Contracts & Anti-Injection**: Issue text and tracked code/test excerpts are wrapped in `<UNTRUSTED_GITHUB_ISSUE>` / `<UNTRUSTED_BASELINE_EVIDENCE>` after control-char stripping, omitting internal `excerpt_fingerprint` hashes from model-facing text with zero tool-execution access. `StableContractClause` contracts (`1.2.0`) are frozen, revision/fingerprint-verified, require non-empty `authorized_scope`, never allow keyword overlap or model outputs to self-approve or silently expand legacy `1.0.0`/`1.1.0` positional `applies_to_requirement_ids`, fail closed on cross-version replay (`ReplayMismatchError`), and route missing/partial/conflicting coverage or redundant confirmation assumptions through deterministic quality gating (`runtime_verified=false`).
- **Evidence Preservation & Staged Writes**: `generate` protects all Phase 1–3 files and `artifacts/demand*` / `artifacts/assessment*` directories, refuses overwriting existing completed packages, and stages writes atomically with `COMPLETE.json` written last.

---

## 5. Security Boundaries & Limitations

- Application-level path, symlink, junction, and Git integrity checks are **not** complete OS-level filesystem sandboxing.
- Engine 06 provisions disposable tracked-file copies for reviewed offline pytest fixtures. The local runner passes a restricted environment and records target integrity. Container-based filesystem and network isolation is planned for untrusted code and reference execution.
