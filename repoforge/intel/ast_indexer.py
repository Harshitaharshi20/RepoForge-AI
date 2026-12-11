"""Deterministic Python AST source indexer and internal import graph builder."""

from __future__ import annotations

import ast
from pathlib import Path

from repoforge.intel.config_parser import IGNORED_PACKAGE_DIRS
from repoforge.intel.models import ImportEdge
from repoforge.intel.models import ModuleNode
from repoforge.intel.models import ParseErrorInfo
from repoforge.intel.models import SymbolInfo


def _first_docstring_line(node: ast.AST) -> str | None:
    """Return the first non-empty line of a node's docstring, if present."""
    if not isinstance(
        node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
    ):
        return None
    doc = ast.get_docstring(node, clean=True)
    if not doc:
        return None
    for line in doc.splitlines():
        stripped = line.strip()
        if stripped:
            return stripped
    return None


def _expr_name(expr: ast.expr) -> str:
    """Render an AST expression concisely via ast.unparse."""
    try:
        return ast.unparse(expr)
    except Exception:
        return "<expr>"


def _format_signature(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    """Format a function or method signature concisely."""
    args = node.args
    parts: list[str] = []

    pos_args = list(args.posonlyargs) + list(args.args)
    num_pos = len(pos_args)
    num_defaults = len(args.defaults)
    default_offset = num_pos - num_defaults

    for idx, arg in enumerate(pos_args):
        if idx == len(args.posonlyargs) and args.posonlyargs:
            parts.append("/")
        text = arg.arg
        if arg.annotation is not None:
            text += f": {_expr_name(arg.annotation)}"
        if idx >= default_offset:
            text += "=..."
        parts.append(text)

    if args.vararg is not None:
        text = f"*{args.vararg.arg}"
        if args.vararg.annotation is not None:
            text += f": {_expr_name(args.vararg.annotation)}"
        parts.append(text)
    elif args.kwonlyargs:
        parts.append("*")

    for idx, arg in enumerate(args.kwonlyargs):
        text = arg.arg
        if arg.annotation is not None:
            text += f": {_expr_name(arg.annotation)}"
        if idx < len(args.kw_defaults) and args.kw_defaults[idx] is not None:
            text += "=..."
        parts.append(text)

    if args.kwarg is not None:
        text = f"**{args.kwarg.arg}"
        if args.kwarg.annotation is not None:
            text += f": {_expr_name(args.kwarg.annotation)}"
        parts.append(text)

    ret = f" -> {_expr_name(node.returns)}" if node.returns is not None else ""
    return f"({', '.join(parts)}){ret}"


def _extract_all_exports(tree: ast.Module) -> tuple[bool, list[str]]:
    """Detect module-level __all__ literal string exports."""
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign):
            targets = [
                t.id for t in stmt.targets if isinstance(t, ast.Name) and t.id == "__all__"
            ]
            if targets and isinstance(stmt.value, (ast.List, ast.Tuple)):
                names = sorted(
                    elt.value
                    for elt in stmt.value.elts
                    if isinstance(elt, ast.Constant) and isinstance(elt.value, str)
                )
                return True, names
        elif isinstance(stmt, ast.AnnAssign):
            if (
                isinstance(stmt.target, ast.Name)
                and stmt.target.id == "__all__"
                and isinstance(stmt.value, (ast.List, ast.Tuple))
            ):
                names = sorted(
                    elt.value
                    for elt in stmt.value.elts
                    if isinstance(elt, ast.Constant) and isinstance(elt.value, str)
                )
                return True, names
    return False, []


def resolve_relative_import(
    current_module: str,
    is_package_init: bool,
    target_module: str | None,
    level: int,
) -> str:
    """Resolve a relative Python import into an absolute dotted module path."""
    if level == 0:
        return target_module or ""

    parts = current_module.split(".")
    if is_package_init:
        base_parts = parts if level == 1 else parts[: -(level - 1)]
    else:
        base_parts = parts[:-level] if len(parts) >= level else []

    if target_module:
        return ".".join([*base_parts, target_module]) if base_parts else target_module
    return ".".join(base_parts)


def _discover_package_files(
    repo_root: Path,
    source_roots: list[str],
    eligible_files: list[str],
) -> tuple[list[str], list[tuple[str, str, Path, str, bool]]]:
    """Discover tracked Python packages and source files deterministically.

    Returns:
        packages: Sorted list of top-level package names.
        files: Sorted list of (module_name, relative_path, abs_path, package_name, is_init).
    """
    packages: set[str] = set()
    discovered: dict[str, tuple[str, str, Path, str, bool]] = {}

    for root_rel in sorted(set(source_roots)):
        prefix = "" if root_rel == "." else f"{root_rel}/"
        root_packages: set[str] = set()

        for rel_path in eligible_files:
            if prefix and not rel_path.startswith(prefix):
                continue
            remainder = rel_path[len(prefix) :] if prefix else rel_path
            parts = remainder.split("/")
            if len(parts) == 2 and parts[1] == "__init__.py":
                pkg_dir = parts[0]
                if pkg_dir not in IGNORED_PACKAGE_DIRS and not pkg_dir.startswith("."):
                    root_packages.add(pkg_dir)

        packages.update(root_packages)

        for rel_path in eligible_files:
            if not rel_path.endswith(".py"):
                continue
            if prefix and not rel_path.startswith(prefix):
                continue
            remainder = rel_path[len(prefix) :] if prefix else rel_path
            parts = remainder.split("/")
            if len(parts) < 2:
                continue
            pkg_name = parts[0]
            if pkg_name not in root_packages:
                continue
            if any(
                part in IGNORED_PACKAGE_DIRS or part.startswith(".")
                for part in parts[1:-1]
            ):
                continue

            py_path = repo_root / rel_path
            is_init = parts[-1] == "__init__.py"
            if is_init:
                module_parts = parts[:-1]
            else:
                module_parts = [*parts[:-1], Path(parts[-1]).stem]
            module_name = ".".join(module_parts)
            discovered[rel_path] = (
                module_name,
                rel_path,
                py_path,
                pkg_name,
                is_init,
            )

    sorted_files = [discovered[key] for key in sorted(discovered)]
    return sorted(packages), sorted_files


def _is_type_checking_guard(test: ast.expr) -> bool:
    """Return True if an `if` condition checks TYPE_CHECKING."""
    if isinstance(test, ast.Name) and test.id == "TYPE_CHECKING":
        return True
    if isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING":
        return True
    return False


def _collect_imports(
    tree: ast.Module,
    module_name: str,
    is_init: bool,
    packages_set: set[str],
) -> tuple[list[ImportEdge], list[str], list[str], dict[str, tuple[str, str]]]:
    """Walk AST to collect internal import edges, external roots, and re-exports."""
    edges: list[ImportEdge] = []
    internal_targets: set[str] = set()
    external_roots: set[str] = set()
    reexports: dict[str, tuple[str, str]] = {}

    def walk_body(stmts: list[ast.stmt], in_type_checking: bool) -> None:
        for stmt in stmts:
            if isinstance(stmt, ast.Import):
                for alias in stmt.names:
                    top_pkg = alias.name.split(".")[0]
                    if top_pkg in packages_set:
                        internal_targets.add(alias.name)
                        edges.append(
                            ImportEdge(
                                source_module=module_name,
                                target_module=alias.name,
                                imported_names=[alias.asname or alias.name],
                                is_relative=False,
                                is_type_checking=in_type_checking,
                                lineno=stmt.lineno,
                            )
                        )
                    else:
                        external_roots.add(top_pkg)
            elif isinstance(stmt, ast.ImportFrom):
                resolved = resolve_relative_import(
                    module_name, is_init, stmt.module, stmt.level
                )
                top_pkg = resolved.split(".")[0] if resolved else ""
                if top_pkg in packages_set:
                    imported_names = sorted(alias.name for alias in stmt.names)
                    internal_targets.add(resolved)
                    edges.append(
                        ImportEdge(
                            source_module=module_name,
                            target_module=resolved,
                            imported_names=imported_names,
                            is_relative=stmt.level > 0,
                            is_type_checking=in_type_checking,
                            lineno=stmt.lineno,
                        )
                    )
                    if not in_type_checking:
                        for alias in stmt.names:
                            if alias.name == "*":
                                continue
                            local_name = alias.asname or alias.name
                            if is_init or alias.asname == alias.name:
                                reexports[local_name] = (resolved, alias.name)
                elif top_pkg:
                    external_roots.add(top_pkg)
            elif isinstance(stmt, ast.If):
                tc = in_type_checking or _is_type_checking_guard(stmt.test)
                walk_body(stmt.body, tc)
                walk_body(stmt.orelse, in_type_checking)
            elif isinstance(stmt, (ast.Try, ast.With, ast.AsyncWith)):
                walk_body(stmt.body, in_type_checking)
                if isinstance(stmt, ast.Try):
                    for handler in stmt.handlers:
                        walk_body(handler.body, in_type_checking)
                    walk_body(stmt.orelse, in_type_checking)
                    walk_body(stmt.finalbody, in_type_checking)

    walk_body(tree.body, False)
    edges.sort(key=lambda e: (e.lineno, e.target_module, ",".join(e.imported_names)))
    return (
        edges,
        sorted(internal_targets),
        sorted(external_roots),
        reexports,
    )


def _extract_symbols(
    tree: ast.Module,
    reexports: dict[str, tuple[str, str]],
) -> tuple[list[SymbolInfo], bool]:
    """Extract classes, functions, methods, and explicit re-exports."""
    symbols: list[SymbolInfo] = []
    has_dynamic_getattr = False

    for stmt in tree.body:
        if isinstance(stmt, ast.ClassDef):
            symbols.append(
                SymbolInfo(
                    name=stmt.name,
                    qualname=stmt.name,
                    kind="class",
                    lineno=stmt.lineno,
                    end_lineno=stmt.end_lineno or stmt.lineno,
                    decorators=[_expr_name(d) for d in stmt.decorator_list],
                    bases=[_expr_name(b) for b in stmt.bases],
                    docstring_first_line=_first_docstring_line(stmt),
                    is_public=not stmt.name.startswith("_"),
                )
            )
            for item in stmt.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    is_async = isinstance(item, ast.AsyncFunctionDef)
                    symbols.append(
                        SymbolInfo(
                            name=item.name,
                            qualname=f"{stmt.name}.{item.name}",
                            kind="async_method" if is_async else "method",
                            lineno=item.lineno,
                            end_lineno=item.end_lineno or item.lineno,
                            signature=_format_signature(item),
                            decorators=[_expr_name(d) for d in item.decorator_list],
                            docstring_first_line=_first_docstring_line(item),
                            is_public=(
                                not stmt.name.startswith("_")
                                and not item.name.startswith("_")
                            ),
                        )
                    )
        elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if stmt.name == "__getattr__":
                has_dynamic_getattr = True
            is_async = isinstance(stmt, ast.AsyncFunctionDef)
            symbols.append(
                SymbolInfo(
                    name=stmt.name,
                    qualname=stmt.name,
                    kind="async_function" if is_async else "function",
                    lineno=stmt.lineno,
                    end_lineno=stmt.end_lineno or stmt.lineno,
                    signature=_format_signature(stmt),
                    decorators=[_expr_name(d) for d in stmt.decorator_list],
                    docstring_first_line=_first_docstring_line(stmt),
                    is_public=not stmt.name.startswith("_"),
                )
            )

    existing_names = {sym.name for sym in symbols}
    for local_name in sorted(reexports):
        if local_name in existing_names:
            continue
        target_mod, target_sym = reexports[local_name]
        symbols.append(
            SymbolInfo(
                name=local_name,
                qualname=local_name,
                kind="reexport",
                lineno=1,
                end_lineno=1,
                is_public=not local_name.startswith("_"),
                reexport_target=f"{target_mod}.{target_sym}",
            )
        )

    symbols.sort(key=lambda s: (s.lineno, s.qualname, s.kind))
    return symbols, has_dynamic_getattr


def index_source_tree(
    repo_root: Path,
    source_roots: list[str],
    eligible_files: list[str],
) -> tuple[
    list[str],
    list[ModuleNode],
    list[ImportEdge],
    dict[tuple[str, str], tuple[str, str]],
    list[ParseErrorInfo],
]:
    """Parse all eligible tracked Python source modules under source_roots."""
    packages, files = _discover_package_files(repo_root, source_roots, eligible_files)
    packages_set = set(packages)

    modules: list[ModuleNode] = []
    all_edges: list[ImportEdge] = []
    reexport_map: dict[tuple[str, str], tuple[str, str]] = {}
    parse_errors: list[ParseErrorInfo] = []

    for module_name, rel_path, abs_path, pkg_name, is_init in files:
        try:
            raw_bytes = abs_path.read_bytes()
            text = raw_bytes.decode("utf-8")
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

        line_count = len(text.splitlines())
        has_all, all_exports = _extract_all_exports(tree)
        edges, internal_imports, external_imports, mod_reexports = _collect_imports(
            tree, module_name, is_init, packages_set
        )
        symbols, has_dynamic_getattr = _extract_symbols(tree, mod_reexports)

        for exported_name, target in mod_reexports.items():
            reexport_map[(module_name, exported_name)] = target

        all_edges.extend(edges)
        modules.append(
            ModuleNode(
                module_name=module_name,
                relative_path=rel_path,
                package_name=pkg_name,
                is_package_init=is_init,
                line_count=line_count,
                byte_size=len(raw_bytes),
                has_all=has_all,
                all_exports=all_exports,
                has_dynamic_getattr=has_dynamic_getattr,
                imports_internal=internal_imports,
                imports_external=external_imports,
                symbols=symbols,
            )
        )

    modules.sort(key=lambda m: m.module_name)
    all_edges.sort(
        key=lambda e: (e.source_module, e.lineno, e.target_module, ",".join(e.imported_names))
    )
    parse_errors.sort(key=lambda p: p.relative_path)

    return packages, modules, all_edges, reexport_map, parse_errors
