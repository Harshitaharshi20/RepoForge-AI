# ADR-0002: Pinned Clean Git Baseline

- **Status**: `IMPLEMENTED`, `VERIFIED`

## Context
Generated coding tasks must originate from a known, unmodified target baseline (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` for Click `8.5.1`). Analyzing an initially dirty working tree or an arbitrary subdirectory risks grounding downstream tasks in uncommitted local edits or mismatched commits.

## Decision
Require `--repo` to be the Git worktree root (`rev-parse --show-toplevel`), enforce a clean working tree (`is_dirty == False`, rejecting staged, unstaged, and non-ignored untracked files) in `enforce_clean_baseline`, and validate normalized 40-character `--expected-head` SHAs before AST indexing and again post-write.

## Alternatives Considered
- **Permitting dirty repositories with a warning or `--allow-dirty` flag**: Rejected during safety hardening so baseline provenance remains unambiguous and unpolluted.
- **Post-scan SHA verification only**: Rejected during safety hardening; failing fast before AST parsing avoids wasted work on mismatched baselines.

## Consequences
- Downstream artifacts carry verified `baseline_head_sha` provenance.
- Developers must clean or commit local edits in a target checkout before indexing.

## Trade-Offs
- Stricter precondition on local checkouts in exchange for reproducible, trustworthy task baselines.

## Supporting Evidence
- [repoforge/intel/git_inspector.py](../../repoforge/intel/git_inspector.py) (`validate_repo_directory`, `enforce_clean_baseline`)
- [repoforge/intel/engine.py](../../repoforge/intel/engine.py)
- [tests/test_safety_hardening.py](../../tests/test_safety_hardening.py) (`test_initially_dirty_repositories_rejected`, `test_incorrect_baseline_sha_rejected_before_ast_scanning`)
