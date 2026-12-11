# ADR-0006: Protected Output Paths and Atomic Writes

- **Status**: `IMPLEMENTED`, `VERIFIED`

## Context
During the Phase 1 security review, unguarded `--out` and `--report` CLI options were found capable of writing inside `target/click` or overwriting protected workspace files (such as `reports/baseline.txt` or `.gitignore`) after `analyze_repository` had already completed integrity verification.

## Decision
Introduce pre-analysis output path validation (`output_guard.py`) restricting outputs by default to `artifacts/` and `reports/`, blocking `repo_root`, `target/`, protected workspace files/directories, symlink/junction traversals, identical destinations, and overwrites of unrelated existing files while allowing regeneration of recognized RepoForge artifacts. Write files atomically via same-directory temp files + `os.replace` (`reporter.py`) and re-verify target integrity post-write (`verify_post_write_integrity`).

## Alternatives Considered
- **Post-write integrity check only**: Rejected because preventing writes before touching the filesystem protects both `target/` and workspace files like `reports/baseline.txt`.

## Consequences
- Safe regeneration of `artifacts/repo_index.json` and `reports/repo_intel_v1.md` is preserved.
- Phase 2 extends `_PROTECTED_DIRS` / `_PROTECTED_FILES` to include `docs/` and `CHANGELOG.md` (`PROPOSED`).

## Trade-Offs
- Custom output paths outside `artifacts/` and `reports/` require explicit `--allow-custom-output-dir`.
- Guards operate at the application layer rather than as OS-level filesystem sandboxing.

## Supporting Evidence
- [repoforge/intel/output_guard.py](../../repoforge/intel/output_guard.py)
- [repoforge/intel/reporter.py](../../repoforge/intel/reporter.py)
- [repoforge/cli.py](../../repoforge/cli.py#L80-L99)
- [tests/test_safety_hardening.py](../../tests/test_safety_hardening.py)
