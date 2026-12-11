"""Static test file discovery and heuristic source-to-test mapping."""

from __future__ import annotations

import ast
from collections import defaultdict
from pathlib import Path
from typing import Literal

from repoforge.intel.models import MappingEvidence
from repoforge.intel.models import MappingMethod
from repoforge.intel.models import ModuleNode
from repoforge.intel.models import ParseErrorInfo
from repoforge.intel.models import ProjectConfig
from repoforge.intel.models import TestCaseInfo
from repoforge.intel.models import TestFileInfo
from repoforge.intel.models import TestTargetMapping


def _expr_name(expr: ast.expr) -> str:
    try:
        return ast.unparse(expr)
    except Exception:
        return "<expr>"


def _classify_test_file(
    rel_path: str, file_name: str, typing_paths: list[str]
) -> Literal["pytest", "conftest", "typing_check", "helper"]:
    """Classify a file discovered under test_paths without repo-specific hardcoding."""
    if file_name == "conftest.py":
        return "conftest"
    for typing_root in typing_paths:
        prefix = typing_root.rstrip("/") + "/"
        if rel_path == typing_root or rel_path.startswith(prefix):
            return "typing_check"
    if file_name.startswith("test_") or file_name.endswith("_test.py"):
        return "pytest"
    return "helper"


def _extract_markers(decorator_list: list[ast.expr]) -> list[str]:
    """Extract pytest marker names from function/class decorators."""
    markers: set[str] = set()
    for dec in decorator_list:
        target = dec.func if isinstance(dec, ast.Call) else dec
        rendered = _expr_name(target)
        if ".mark." in rendered:
            markers.add(rendered.split(".mark.", 1)[1])
        elif rendered.startswith("mark."):
            markers.add(rendered.split("mark.", 1)[1])
    return sorted(markers)


def _is_fixture_decorator(decorator_list: list[ast.expr]) -> bool:
    for dec in decorator_list:
        target = dec.func if isinstance(dec, ast.Call) else dec
        rendered = _expr_name(target)
        if rendered == "fixture" or rendered.endswith(".fixture"):
            return True
    return False


def _extract_test_structure(
    tree: ast.Module,
) -> tuple[list[str], list[str], list[TestCaseInfo]]:
    """Extract fixture definitions, markers, and test case signatures from a test AST."""
    fixtures_defined: set[str] = set()
    markers_used: set[str] = set()
    test_cases: list[TestCaseInfo] = []

    def handle_func(
        node: ast.FunctionDef | ast.AsyncFunctionDef,
        qual_prefix: str = "",
        class_markers: list[str] | None = None,
    ) -> None:
        if _is_fixture_decorator(node.decorator_list):
            fixtures_defined.add(node.name)
            return
        if not node.name.startswith("test_"):
            return

        fn_markers = _extract_markers(node.decorator_list)
        combined_markers = sorted(set(fn_markers) | set(class_markers or []))
        markers_used.update(combined_markers)

        arg_names = [
            a.arg
            for a in [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]
            if a.arg not in {"self", "cls"}
        ]
        qualname = f"{qual_prefix}.{node.name}" if qual_prefix else node.name
        test_cases.append(
            TestCaseInfo(
                name=node.name,
                qualname=qualname,
                lineno=node.lineno,
                end_lineno=node.end_lineno or node.lineno,
                markers=combined_markers,
                fixtures=sorted(set(arg_names)),
                is_parametrized="parametrize" in combined_markers,
            )
        )

    for stmt in tree.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            handle_func(stmt)
        elif isinstance(stmt, ast.ClassDef) and stmt.name.startswith("Test"):
            cls_markers = _extract_markers(stmt.decorator_list)
            for item in stmt.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    handle_func(item, qual_prefix=stmt.name, class_markers=cls_markers)

    test_cases.sort(key=lambda tc: (tc.lineno, tc.qualname))
    return sorted(fixtures_defined), sorted(markers_used), test_cases


def _resolve_reexport(
    module_name: str,
    symbol_name: str,
    reexport_map: dict[tuple[str, str], tuple[str, str]],
    max_hops: int = 4,
) -> tuple[str, str] | None:
    """Follow re-export chains up to max_hops to locate defining module and symbol."""
    cur_mod, cur_sym = module_name, symbol_name
    visited: set[tuple[str, str]] = set()
    for _ in range(max_hops):
        key = (cur_mod, cur_sym)
        if key in visited:
            break
        visited.add(key)
        nxt = reexport_map.get(key)
        if nxt is None:
            return (cur_mod, cur_sym) if cur_mod != module_name else None
        cur_mod, cur_sym = nxt
    return (cur_mod, cur_sym) if cur_mod != module_name else None


def _build_lookup_indices(
    modules: list[ModuleNode],
) -> tuple[
    set[str],
    dict[str, list[str]],
    dict[str, list[tuple[str, str]]],
    dict[str, set[str]],
]:
    """Build module and symbol lookup tables from indexed source modules."""
    known_modules = {m.module_name for m in modules}
    leaf_to_modules: dict[str, list[str]] = defaultdict(list)
    symbol_to_modules: dict[str, list[tuple[str, str]]] = defaultdict(list)
    direct_symbols_by_module: dict[str, set[str]] = defaultdict(set)

    for mod in modules:
        leaf = mod.module_name.rsplit(".", 1)[-1]
        if not mod.is_package_init:
            leaf_to_modules[leaf.lower()].append(mod.module_name)
        for sym in mod.symbols:
            if sym.kind != "reexport" and "." not in sym.qualname:
                direct_symbols_by_module[mod.module_name].add(sym.name)
                symbol_to_modules[sym.name.lower()].append(
                    (mod.module_name, sym.name)
                )

    for key in leaf_to_modules:
        leaf_to_modules[key].sort()
    for key in symbol_to_modules:
        symbol_to_modules[key].sort()

    return known_modules, leaf_to_modules, symbol_to_modules, direct_symbols_by_module


def _confidence_tier(score: float) -> Literal["high", "medium", "low"]:
    if score >= 0.80:
        return "high"
    if score >= 0.60:
        return "medium"
    return "low"


def _add_signal(
    signals: dict[str, list[MappingEvidence]],
    symbols_by_target: dict[str, set[str]],
    target_module: str,
    method: MappingMethod,
    evidence: str,
    confidence: float,
    target_symbol: str | None = None,
) -> None:
    signals[target_module].append(
        MappingEvidence(
            mapping_method=method,
            supporting_evidence=[evidence],
            confidence=confidence,
        )
    )
    if target_symbol:
        symbols_by_target[target_module].add(target_symbol)


def _derive_file_mappings(
    rel_path: str,
    tree: ast.Module,
    packages_set: set[str],
    known_modules: set[str],
    leaf_to_modules: dict[str, list[str]],
    symbol_to_modules: dict[str, list[tuple[str, str]]],
    direct_symbols_by_module: dict[str, set[str]],
    reexport_map: dict[tuple[str, str], tuple[str, str]],
) -> tuple[list[str], list[TestTargetMapping]]:
    """Infer heuristic static test-to-source mappings with explicit evidence."""
    internal_imports: set[str] = set()
    signals: dict[str, list[MappingEvidence]] = defaultdict(list)
    symbols_by_target: dict[str, set[str]] = defaultdict(set)
    pkg_aliases: dict[str, str] = {}

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                top_pkg = alias.name.split(".")[0]
                if top_pkg not in packages_set:
                    continue
                internal_imports.add(alias.name)
                local_alias = alias.asname or alias.name
                pkg_aliases[local_alias] = alias.name
                if alias.name in known_modules and "." in alias.name:
                    _add_signal(
                        signals,
                        symbols_by_target,
                        alias.name,
                        "direct_module_import",
                        f"import {alias.name} (line {node.lineno})",
                        0.95,
                    )
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            top_pkg = node.module.split(".")[0]
            if top_pkg not in packages_set:
                continue
            internal_imports.add(node.module)
            for alias in node.names:
                if alias.name == "*":
                    if node.module in known_modules:
                        _add_signal(
                            signals,
                            symbols_by_target,
                            node.module,
                            "direct_module_import",
                            f"from {node.module} import * (line {node.lineno})",
                            0.90,
                        )
                    continue

                candidate_submod = f"{node.module}.{alias.name}"
                if candidate_submod in known_modules:
                    local_alias = alias.asname or alias.name
                    pkg_aliases[local_alias] = candidate_submod
                    _add_signal(
                        signals,
                        symbols_by_target,
                        candidate_submod,
                        "direct_module_import",
                        f"from {node.module} import {alias.name} (line {node.lineno})",
                        0.95,
                    )
                    continue

                resolved = _resolve_reexport(node.module, alias.name, reexport_map)
                if resolved is not None and resolved[0] in known_modules:
                    target_mod, target_sym = resolved
                    _add_signal(
                        signals,
                        symbols_by_target,
                        target_mod,
                        "reexport_resolution",
                        f"from {node.module} import {alias.name} (line {node.lineno}) "
                        f"resolved via re-export to {target_mod}.{target_sym}",
                        0.85,
                        target_symbol=target_sym,
                    )
                elif node.module in known_modules:
                    _add_signal(
                        signals,
                        symbols_by_target,
                        node.module,
                        "symbol_import",
                        f"from {node.module} import {alias.name} (line {node.lineno})",
                        0.90,
                        target_symbol=alias.name,
                    )

    # Detect attribute references on imported package aliases (e.g., `pkg.Choice`).
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            imported_mod = pkg_aliases.get(node.value.id)
            if not imported_mod:
                continue
            resolved = _resolve_reexport(imported_mod, node.attr, reexport_map)
            if resolved is not None and resolved[0] in known_modules:
                target_mod, target_sym = resolved
                _add_signal(
                    signals,
                    symbols_by_target,
                    target_mod,
                    "symbol_reference",
                    f"attribute reference {node.value.id}.{node.attr} (line {node.lineno}) "
                    f"resolved to {target_mod}.{target_sym}",
                    0.55,
                    target_symbol=target_sym,
                )
            elif node.attr in direct_symbols_by_module.get(imported_mod, set()):
                _add_signal(
                    signals,
                    symbols_by_target,
                    imported_mod,
                    "symbol_reference",
                    f"attribute reference {node.value.id}.{node.attr} (line {node.lineno}) "
                    f"matches symbol in {imported_mod}",
                    0.75,
                    target_symbol=node.attr,
                )

    # Naming-convention heuristics (file stem and parent test_<module> directory).
    path_obj = Path(rel_path)
    stem = path_obj.stem
    for prefix in ("test_", "typing_"):
        if stem.startswith(prefix):
            stem = stem[len(prefix) :]
            break
    if stem.endswith("_test"):
        stem = stem[: -len("_test")]
    norm_stem = stem.lstrip("_").lower()

    if norm_stem and norm_stem in leaf_to_modules:
        for mod_name in leaf_to_modules[norm_stem]:
            _add_signal(
                signals,
                symbols_by_target,
                mod_name,
                "naming_convention",
                f"test filename '{path_obj.name}' matches module '{mod_name}'",
                0.70,
            )

    parent_name = path_obj.parent.name
    if parent_name.startswith("test_"):
        parent_stem = parent_name[len("test_") :].lower()
        if parent_stem in leaf_to_modules:
            for mod_name in leaf_to_modules[parent_stem]:
                _add_signal(
                    signals,
                    symbols_by_target,
                    mod_name,
                    "naming_convention",
                    f"parent test directory '{parent_name}' matches module '{mod_name}'",
                    0.65,
                )

    if norm_stem and norm_stem in symbol_to_modules:
        matched_targets = symbol_to_modules[norm_stem]
        if len(matched_targets) == 1:
            target_mod, target_sym = matched_targets[0]
            _add_signal(
                signals,
                symbols_by_target,
                target_mod,
                "naming_convention",
                f"test filename '{path_obj.name}' matches unique symbol '{target_sym}' in '{target_mod}'",
                0.65,
                target_symbol=target_sym,
            )

    # Aggregate signals deterministically per (test_file, target_module).
    mappings: list[TestTargetMapping] = []
    for target_module in sorted(signals):
        raw_evidences = signals[target_module]
        by_method: dict[MappingMethod, list[str]] = defaultdict(list)
        max_conf_by_method: dict[MappingMethod, float] = {}

        for item in raw_evidences:
            by_method[item.mapping_method].extend(item.supporting_evidence)
            prev = max_conf_by_method.get(item.mapping_method, 0.0)
            if item.confidence > prev:
                max_conf_by_method[item.mapping_method] = item.confidence

        merged_details = [
            MappingEvidence(
                mapping_method=method,
                supporting_evidence=sorted(set(by_method[method])),
                confidence=max_conf_by_method[method],
            )
            for method in sorted(
                by_method,
                key=lambda m: (-max_conf_by_method[m], m),
            )
        ]

        primary = merged_details[0]
        corroboration_bonus = 0.03 * max(0, len(merged_details) - 1)
        agg_confidence = round(min(0.98, primary.confidence + corroboration_bonus), 2)
        all_evidence = sorted(
            {ev for detail in merged_details for ev in detail.supporting_evidence}
        )

        mappings.append(
            TestTargetMapping(
                test_file=rel_path,
                target_module=target_module,
                target_symbols=sorted(symbols_by_target[target_module]),
                mapping_method=primary.mapping_method,
                confidence=agg_confidence,
                confidence_level=_confidence_tier(agg_confidence),
                supporting_evidence=all_evidence,
                evidence_details=merged_details,
            )
        )

    return sorted(internal_imports), mappings


def index_tests_and_map(
    repo_root: Path,
    config: ProjectConfig,
    modules: list[ModuleNode],
    packages: list[str],
    reexport_map: dict[tuple[str, str], tuple[str, str]],
    eligible_files: list[str],
) -> tuple[list[TestFileInfo], list[TestTargetMapping], list[ParseErrorInfo]]:
    """Discover tracked test files, parse test metadata, and build heuristic mappings."""
    packages_set = set(packages)
    known_modules, leaf_to_modules, symbol_to_modules, direct_symbols_by_module = (
        _build_lookup_indices(modules)
    )

    test_files_map: dict[str, Path] = {}
    for test_root_rel in sorted(set(config.test_paths)):
        prefix = "" if test_root_rel == "." else f"{test_root_rel}/"
        for rel_path in eligible_files:
            if not rel_path.endswith(".py"):
                continue
            if prefix and not rel_path.startswith(prefix):
                continue
            remainder = rel_path[len(prefix) :] if prefix else rel_path
            parts = remainder.split("/")
            if any(part == "__pycache__" or part.startswith(".") for part in parts[:-1]):
                continue
            test_files_map[rel_path] = repo_root / rel_path

    test_infos: list[TestFileInfo] = []
    all_mappings: list[TestTargetMapping] = []
    parse_errors: list[ParseErrorInfo] = []

    for rel_path in sorted(test_files_map):
        abs_path = test_files_map[rel_path]
        try:
            text = abs_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            parse_errors.append(
                ParseErrorInfo(
                    relative_path=rel_path,
                    category="read_error",
                    message=str(exc),
                )
            )
            continue

        try:
            tree = ast.parse(text, filename=rel_path)
        except SyntaxError as exc:
            parse_errors.append(
                ParseErrorInfo(
                    relative_path=rel_path,
                    category="syntax_error",
                    lineno=exc.lineno,
                    offset=exc.offset,
                    message=exc.msg or "invalid syntax",
                )
            )
            continue

        category = _classify_test_file(
            rel_path, abs_path.name, config.typing_paths
        )
        fixtures_defined, markers_used, test_cases = _extract_test_structure(tree)
        internal_imports, mappings = _derive_file_mappings(
            rel_path=rel_path,
            tree=tree,
            packages_set=packages_set,
            known_modules=known_modules,
            leaf_to_modules=leaf_to_modules,
            symbol_to_modules=symbol_to_modules,
            direct_symbols_by_module=direct_symbols_by_module,
            reexport_map=reexport_map,
        )

        if category in {"pytest", "typing_check"}:
            all_mappings.extend(mappings)

        test_infos.append(
            TestFileInfo(
                relative_path=rel_path,
                category=category,
                line_count=len(text.splitlines()),
                fixtures_defined=fixtures_defined,
                markers_used=markers_used,
                internal_imports=internal_imports,
                test_cases=test_cases,
            )
        )

    test_infos.sort(key=lambda t: t.relative_path)
    all_mappings.sort(key=lambda m: (m.test_file, m.target_module))
    parse_errors.sort(key=lambda p: p.relative_path)

    return test_infos, all_mappings, parse_errors
