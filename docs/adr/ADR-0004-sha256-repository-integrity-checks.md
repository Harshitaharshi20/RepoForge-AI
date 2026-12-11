# ADR-0004: SHA-256 Repository Integrity Checks

- **Status**: `IMPLEMENTED`, `VERIFIED`

## Context
RepoForge must guarantee that read-only analysis never mutates `target/click`—including silent file edits, untracked file creation, or symlink traversal—and must sanitize Git subprocess invocation against inherited `GIT_DIR`/`GIT_WORK_TREE` overrides.

## Decision
Capture pre-analysis, post-analysis, and post-write `GitStateSnapshot`s containing `HEAD`, branch, `git status --porcelain=v1 -z`, and per-file SHA-256 digests of all tracked entries (`179` files in Click). Hash Git mode-`120000` symlinks and OS symlinks/junctions via link target / stub bytes without reading external files, and invoke `git --no-optional-locks` with sanitized env and 30s timeouts.

## Alternatives Considered
- **Checking only `git status --porcelain` without content hashing** *(Newly evaluated alternative)*: Rejected because SHA-256 hashing provides cryptographic proof of unchanged file contents and explicit diff reporting (`IntegrityDiff`).
- **Reading symlink target contents when hashing**: Rejected because following symlinks can read files outside the repository root.

## Consequences
- Any unexpected modification to `HEAD`, working-tree status, or tracked file contents raises `IntegrityViolationError`.
- Windows `core.symlinks=false` stubs (`120000`) and OS symlinks/junctions are both handled safely and recorded in `SymlinkMetadata`.

## Trade-Offs
- Adds minimal linear I/O hashing cost (~179 files in Click) before and after analysis.

## Supporting Evidence
- [repoforge/intel/git_inspector.py](../../repoforge/intel/git_inspector.py)
- [tests/test_git_integrity.py](../../tests/test_git_integrity.py)
- [tests/test_safety_hardening.py](../../tests/test_safety_hardening.py) (`test_tracked_git_symlink_120000_handled_without_reading_external_target`, `test_inherited_git_env_vars_ignored`, `test_git_subprocess_timeout_raises_clear_error`)
