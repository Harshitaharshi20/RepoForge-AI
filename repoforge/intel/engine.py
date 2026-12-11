"""Orchestrator for Repository Intelligence Engine v1."""

from __future__ import annotations

from pathlib import Path

from repoforge.intel.ast_indexer import index_source_tree
from repoforge.intel.config_parser import parse_project_config
from repoforge.intel.errors import SyntaxInspectionError
from repoforge.intel.git_inspector import capture_git_snapshot
from repoforge.intel.git_inspector import compare_git_snapshots
from repoforge.intel.git_inspector import enforce_clean_baseline
from repoforge.intel.git_inspector import enforce_integrity
from repoforge.intel.git_inspector import filter_eligible_tracked_files
from repoforge.intel.git_inspector import validate_repo_directory
from repoforge.intel.models import GitStateSnapshot
from repoforge.intel.models import IndexSummary
from repoforge.intel.models import IntegrityVerification
from repoforge.intel.models import RepoIndex
from repoforge.intel.test_mapper import index_tests_and_map


def analyze_repository(
    repo_path: str | Path,
    *,
    expected_head: str | None = None,
    strict_syntax: bool = False,
) -> RepoIndex:
    """Perform a read-only, deterministic static analysis of a clean Git Python repository."""
    raw_path = Path(repo_path)
    resolved_root = validate_repo_directory(raw_path)

    before_snapshot, tracked_modes = capture_git_snapshot(resolved_root)
    normalized_expected = enforce_clean_baseline(
        before_snapshot, expected_head=expected_head
    )

    eligible_files, tracked_warnings = filter_eligible_tracked_files(
        resolved_root, tracked_modes
    )

    config = parse_project_config(resolved_root, eligible_files)

    packages, modules, import_graph, reexport_map, src_parse_errors = (
        index_source_tree(resolved_root, config.source_roots, eligible_files)
    )

    tests, test_mappings, test_parse_errors = index_tests_and_map(
        repo_root=resolved_root,
        config=config,
        modules=modules,
        packages=packages,
        reexport_map=reexport_map,
        eligible_files=eligible_files,
    )

    parse_errors = sorted(
        [*src_parse_errors, *test_parse_errors],
        key=lambda item: item.relative_path,
    )

    warnings = [*config.warnings, *tracked_warnings]
    if before_snapshot.tracked_symlinks:
        warnings.append(
            f"Detected {len(before_snapshot.tracked_symlinks)} tracked symlink/junction "
            "entry(ies); metadata recorded without reading external targets."
        )
    if parse_errors:
        warnings.append(
            f"Encountered {len(parse_errors)} file parse/read error(s); "
            "see 'parse_errors' for details."
        )
    if not modules:
        warnings.append("No Python source modules were indexed.")
    if not tests:
        warnings.append("No Python test files were discovered.")

    if strict_syntax and parse_errors:
        first = parse_errors[0]
        loc = f":{first.lineno}" if first.lineno else ""
        raise SyntaxInspectionError(
            f"Strict syntax check failed ({len(parse_errors)} error(s)); "
            f"first error in '{first.relative_path}{loc}': {first.message}"
        )

    after_snapshot, _ = capture_git_snapshot(resolved_root)
    integrity = compare_git_snapshots(
        before=before_snapshot,
        after=after_snapshot,
        expected_head=normalized_expected,
    )
    enforce_integrity(integrity)

    mapped_modules = {m.target_module for m in test_mappings}
    unmapped_source_modules = sorted(
        m.module_name
        for m in modules
        if m.module_name not in mapped_modules and not m.is_package_init
    )

    summary = IndexSummary(
        total_source_files=len(modules),
        total_source_lines=sum(m.line_count for m in modules),
        total_symbols=sum(len(m.symbols) for m in modules),
        total_internal_import_edges=len(import_graph),
        total_test_files=len(tests),
        total_pytest_files=sum(1 for t in tests if t.category == "pytest"),
        total_typing_files=sum(1 for t in tests if t.category == "typing_check"),
        total_test_cases=sum(len(t.test_cases) for t in tests),
        total_mappings=len(test_mappings),
        unmapped_source_modules=unmapped_source_modules,
        parse_error_count=len(parse_errors),
    )

    return RepoIndex(
        repo_name=config.name or resolved_root.name,
        repo_root=resolved_root.as_posix(),
        integrity=integrity,
        config=config,
        packages=packages,
        modules=modules,
        import_graph=import_graph,
        tests=tests,
        test_mappings=test_mappings,
        parse_errors=parse_errors,
        warnings=sorted(set(warnings)),
        summary=summary,
    )


def verify_post_write_integrity(
    repo_root: Path,
    before_snapshot: GitStateSnapshot,
    expected_head: str | None = None,
) -> IntegrityVerification:
    """Re-verify repository integrity after generated reports have been written."""
    after_snapshot, _ = capture_git_snapshot(repo_root)
    verification = compare_git_snapshots(
        before=before_snapshot,
        after=after_snapshot,
        expected_head=expected_head,
    )
    enforce_integrity(verification)
    return verification
