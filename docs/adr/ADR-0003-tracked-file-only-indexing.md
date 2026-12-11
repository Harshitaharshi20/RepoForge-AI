# ADR-0003: Tracked-File-Only Indexing

- **Status**: `IMPLEMENTED`, `VERIFIED`

## Context
Filesystem directory scans (`rglob("*.py")`) can accidentally include untracked scratch scripts, `.gitignore`d build outputs, or external paths referenced via configuration traversal, creating mismatches between what is hashed in Git snapshots and what is indexed.

## Decision
Use `git ls-files -z --stage` as the authoritative manifest for `pyproject.toml`, source packages, and test files (`filter_eligible_tracked_files`), combined with strict path containment inside `repo_root`.

## Alternatives Considered
- **Filesystem `Path.rglob("*.py")` with directory ignore lists**: Initially implemented in v1 prototype, then replaced during safety hardening because it could index gitignored `.py` files and diverged from Git tracked-file hashing.

## Consequences
- Source, test, and config discovery share a single consistent manifest of safe regular tracked files.
- Untracked and `.gitignore`d files are deterministically excluded.

## Trade-Offs
- Requires target repositories to be Git-tracked (`git ls-files`); non-Git folders are rejected.

## Supporting Evidence
- [repoforge/intel/git_inspector.py](../../repoforge/intel/git_inspector.py) (`filter_eligible_tracked_files`)
- [repoforge/intel/config_parser.py](../../repoforge/intel/config_parser.py), [repoforge/intel/ast_indexer.py](../../repoforge/intel/ast_indexer.py), [repoforge/intel/test_mapper.py](../../repoforge/intel/test_mapper.py)
- [tests/test_safety_hardening.py](../../tests/test_safety_hardening.py) (`test_untracked_and_ignored_python_files_excluded`, `test_configuration_path_traversal_rejected_with_warnings`)
