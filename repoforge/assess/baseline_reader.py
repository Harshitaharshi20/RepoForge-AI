"""Safe, read-only baseline source, test, changelog, and documentation reader."""

from __future__ import annotations

import ast
from dataclasses import dataclass
from dataclasses import field
from pathlib import Path
import re

from repoforge.assess.errors import BaselineInspectionError
from repoforge.intel.git_inspector import filter_eligible_tracked_files
from repoforge.intel.models import RepoIndex
from repoforge.intel.output_guard import is_reparse_or_symlink
from repoforge.intel.output_guard import resolve_path_safely

MAX_INSPECT_FILE_BYTES = 512 * 1024
MAX_INSPECT_FILES = 2000

_CHANGELOG_NAME_RE = re.compile(r"^(?:changes|changelog|history|release_notes)", re.I)
_DOC_NAME_RE = re.compile(r"^(?:readme|contributing)", re.I)
_ISSUE_REF_RE = re.compile(r"\{issue\}`(\d+)`|(?:^|\s)#(\d+)\b")
_PR_REF_RE = re.compile(r"\{pr\}`(\d+)`")
_ASSERT_TYPE_RE = re.compile(r"assert_type\(([^)]+)\)")
_PYTEST_RAISES_RE = re.compile(
    r"pytest\.raises\(\s*([A-Za-z_][A-Za-z0-9_.]*)(?:[^)]*match\s*=\s*['\"]([^'\"]+)['\"])?"
)


_PERCENT_PLACEHOLDER_RE = re.compile(r"%\(([A-Za-z_][A-Za-z0-9_]*)\)[#0\- +]*[\d.*]*[diouxXeEfFgGcrsa]")


@dataclass(frozen=True)
class AstSymbolFact:
    """Detailed AST signature, body behavior, and docstring facts for a source symbol."""

    module_name: str
    relative_path: str
    name: str
    qualname: str
    kind: str
    params: list[str]
    kwonly_params: list[str]
    bases: list[str]
    docstring: str | None
    lineno: int
    end_lineno: int
    source_excerpt: str
    calls_made: list[str] = field(default_factory=list)
    dict_return_keys: list[str] = field(default_factory=list)
    uses_percent_formatting: bool = False
    formatting_placeholders: list[str] = field(default_factory=list)
    context_managers: list[str] = field(default_factory=list)
    conditional_branches: list[str] = field(default_factory=list)
    attribute_assigns: list[str] = field(default_factory=list)
    subscript_or_slice_targets: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class BehaviorGuardFact:
    """Explicit conditional raise guard extracted from tracked source AST."""

    module_name: str
    relative_path: str
    enclosing_qualname: str
    condition_text: str
    exception_type: str
    message_text: str
    lineno: int


@dataclass(frozen=True)
class EnvvarReadFact:
    """Environment variable lookup found in tracked Python source."""

    module_name: str
    relative_path: str
    envvar_name: str
    lineno: int
    snippet: str


@dataclass(frozen=True)
class TestFileFact:
    """Extracted assertion and typing facts from a tracked test file."""

    relative_path: str
    category: str
    raises_assertions: list[tuple[str, str, int]]
    assert_type_calls: list[tuple[str, int]]
    referenced_tokens: set[str]
    text_lines: list[str]


@dataclass(frozen=True)
class ChangelogRefFact:
    """Tracked changelog issue/PR mention within a version block."""

    relative_path: str
    version_heading: str
    issue_numbers: list[int]
    pr_numbers: list[int]
    text: str
    line_start: int
    line_end: int


@dataclass(frozen=True)
class DocRefFact:
    """Tracked documentation file lines for bounded search."""

    relative_path: str
    lines: list[str]


@dataclass
class BaselineFacts:
    """Read-only baseline facts collected from eligible tracked files only."""

    symbols: list[AstSymbolFact] = field(default_factory=list)
    symbols_by_name: dict[str, list[AstSymbolFact]] = field(default_factory=dict)
    symbols_by_qualname: dict[str, list[AstSymbolFact]] = field(default_factory=dict)
    call_graph: dict[str, list[str]] = field(default_factory=dict)
    guards: list[BehaviorGuardFact] = field(default_factory=list)
    envvar_reads: list[EnvvarReadFact] = field(default_factory=list)
    test_facts: list[TestFileFact] = field(default_factory=list)
    changelog_refs: list[ChangelogRefFact] = field(default_factory=list)
    changelog_by_issue: dict[int, list[ChangelogRefFact]] = field(default_factory=dict)
    doc_files: list[DocRefFact] = field(default_factory=list)
    source_texts: dict[str, list[str]] = field(default_factory=dict)
    skipped_files: list[str] = field(default_factory=list)


def _is_within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def _read_safe_tracked_text(
    repo_root: Path,
    rel_path: str,
    skipped_files: list[str],
) -> str | None:
    """Read a tracked file safely with symlink, junction, containment, and size bounds."""
    resolved_root = repo_root.resolve()
    raw_target = repo_root / Path(rel_path)

    if is_reparse_or_symlink(raw_target):
        skipped_files.append(f"{rel_path}: rejected symlink/junction")
        return None

    rel_parts = Path(rel_path).parts
    cur = repo_root
    for part in rel_parts[:-1]:
        cur = cur / part
        if is_reparse_or_symlink(cur):
            skipped_files.append(f"{rel_path}: parent symlink/junction '{cur.name}'")
            return None

    resolved_target = resolve_path_safely(raw_target, base_dir=resolved_root)
    if not _is_within(resolved_target, resolved_root):
        raise BaselineInspectionError(
            f"Refusing unsafe tracked path escaping repository root: '{rel_path}' -> '{resolved_target}'."
        )
    if not resolved_target.is_file():
        skipped_files.append(f"{rel_path}: not a regular file")
        return None
    try:
        size = resolved_target.stat().st_size
    except OSError as exc:
        skipped_files.append(f"{rel_path}: stat failed ({exc})")
        return None
    if size > MAX_INSPECT_FILE_BYTES:
        skipped_files.append(f"{rel_path}: exceeds {MAX_INSPECT_FILE_BYTES} bytes ({size})")
        return None
    try:
        return resolved_target.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        skipped_files.append(f"{rel_path}: read failed ({exc})")
        return None


def _extract_envvar_from_call(node: ast.Call) -> str | None:
    """Detect os.getenv('X') or os.environ.get('X') string keys."""
    func_name = ast.unparse(node.func)
    if func_name in {"os.getenv", "getenv", "os.environ.get", "environ.get"}:
        if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
            return node.args[0].value
    return None


def _extract_guard_from_if(
    if_node: ast.If,
    module_name: str,
    rel_path: str,
    enclosing_qualname: str,
) -> list[BehaviorGuardFact]:
    facts: list[BehaviorGuardFact] = []
    cond = ast.unparse(if_node.test)
    for stmt in ast.walk(ast.Module(body=if_node.body, type_ignores=[])):
        if isinstance(stmt, ast.Raise) and isinstance(stmt.exc, ast.Call):
            exc_type = ast.unparse(stmt.exc.func)
            msg = ""
            if stmt.exc.args:
                msg = ast.unparse(stmt.exc.args[0])
            facts.append(
                BehaviorGuardFact(
                    module_name=module_name,
                    relative_path=rel_path,
                    enclosing_qualname=enclosing_qualname,
                    condition_text=cond,
                    exception_type=exc_type,
                    message_text=msg,
                    lineno=stmt.lineno,
                )
            )
    return facts


def _extract_symbol_body_facts(
    node: ast.AST,
) -> tuple[
    list[str],
    list[str],
    bool,
    list[str],
    list[str],
    list[str],
    list[str],
    list[str],
]:
    """Extract bounded static behavior facts from a function, method, or class AST."""
    calls: set[str] = set()
    dict_keys: set[str] = set()
    dict_vars: dict[str, set[str]] = {}
    returned_vars: set[str] = set()
    uses_percent = False
    placeholders: set[str] = set()
    ctx_managers: set[str] = set()
    branches: list[str] = []
    seen_branches: set[str] = set()
    attr_assigns: set[str] = set()
    subscripts: set[str] = set()

    for sub in ast.walk(node):
        if isinstance(sub, ast.Call):
            callee = ast.unparse(sub.func)
            if len(callee) <= 80:
                calls.add(callee)
        elif isinstance(sub, ast.With):
            for item in sub.items:
                ctx_expr = ast.unparse(item.context_expr)
                # Strip call parens/args for concise normalized context manager identity.
                if isinstance(item.context_expr, ast.Call):
                    ctx_expr = ast.unparse(item.context_expr.func)
                if len(ctx_expr) <= 80:
                    ctx_managers.add(ctx_expr)
        elif isinstance(sub, ast.AsyncWith):
            for item in sub.items:
                ctx_expr = ast.unparse(item.context_expr)
                if isinstance(item.context_expr, ast.Call):
                    ctx_expr = ast.unparse(item.context_expr.func)
                if len(ctx_expr) <= 80:
                    ctx_managers.add(ctx_expr)
        elif isinstance(sub, ast.If):
            cond = ast.unparse(sub.test)
            if cond not in seen_branches and len(branches) < 40:
                seen_branches.add(cond)
                branches.append(cond)
        elif isinstance(sub, ast.BinOp) and isinstance(sub.op, ast.Mod):
            if isinstance(sub.left, ast.Constant) and isinstance(sub.left.value, str):
                uses_percent = True
                for ph in _PERCENT_PLACEHOLDER_RE.findall(sub.left.value):
                    placeholders.add(f"%({ph})s")
            elif isinstance(sub.right, (ast.Dict, ast.Tuple)) or (
                isinstance(sub.left, ast.Name)
                and any(
                    kw in sub.left.id.lower()
                    for kw in ("msg", "message", "fmt", "format", "epilog", "help", "text")
                )
            ):
                uses_percent = True
            if isinstance(sub.right, ast.Dict):
                uses_percent = True
                for k in sub.right.keys:
                    if isinstance(k, ast.Constant) and isinstance(k.value, str):
                        placeholders.add(f"%({k.value})s")
        elif isinstance(sub, ast.Assign):
            for tgt in sub.targets:
                if (
                    isinstance(tgt, ast.Attribute)
                    and isinstance(tgt.value, ast.Name)
                    and tgt.value.id == "self"
                ):
                    attr_assigns.add(tgt.attr)
                elif isinstance(tgt, ast.Name) and isinstance(sub.value, ast.Dict):
                    keys = {
                        k.value
                        for k in sub.value.keys
                        if isinstance(k, ast.Constant) and isinstance(k.value, str)
                    }
                    dict_vars.setdefault(tgt.id, set()).update(keys)
                elif (
                    isinstance(tgt, ast.Subscript)
                    and isinstance(tgt.value, ast.Name)
                    and isinstance(tgt.slice, ast.Constant)
                    and isinstance(tgt.slice.value, str)
                ):
                    dict_vars.setdefault(tgt.value.id, set()).add(tgt.slice.value)
        elif isinstance(sub, ast.Return):
            if isinstance(sub.value, ast.Dict):
                for k in sub.value.keys:
                    if isinstance(k, ast.Constant) and isinstance(k.value, str):
                        dict_keys.add(k.value)
            elif isinstance(sub.value, ast.Name):
                returned_vars.add(sub.value.id)
        elif isinstance(sub, ast.Subscript):
            if isinstance(sub.slice, ast.Slice):
                rendered = ast.unparse(sub)
                if len(rendered) <= 60:
                    subscripts.add(rendered)

    for var_name in returned_vars:
        dict_keys.update(dict_vars.get(var_name, ()))

    return (
        sorted(calls),
        sorted(dict_keys),
        uses_percent,
        sorted(placeholders),
        sorted(ctx_managers),
        branches,
        sorted(attr_assigns),
        sorted(subscripts),
    )


def _collect_ast_source_facts(
    module_name: str,
    rel_path: str,
    text: str,
    facts: BaselineFacts,
) -> None:
    lines = text.splitlines()
    facts.source_texts[rel_path] = lines
    try:
        tree = ast.parse(text, filename=rel_path)
    except SyntaxError as exc:
        facts.skipped_files.append(f"{rel_path}: syntax error at line {exc.lineno}")
        return

    def visit_node(node: ast.AST, class_prefix: str = "") -> None:
        if isinstance(node, ast.ClassDef):
            bases = [ast.unparse(b) for b in node.bases]
            doc = ast.get_docstring(node)
            params: list[str] = []
            kwonly: list[str] = []
            class_attrs: set[str] = set()
            for item in node.body:
                if isinstance(item, ast.FunctionDef) and item.name == "__init__":
                    params = [a.arg for a in item.args.posonlyargs + item.args.args if a.arg != "self"]
                    kwonly = [a.arg for a in item.args.kwonlyargs]
                    _, _, _, _, _, _, init_attrs, _ = _extract_symbol_body_facts(item)
                    class_attrs.update(init_attrs)
                    break
            end_ln = getattr(node, "end_lineno", node.lineno) or node.lineno
            excerpt = "\n".join(lines[node.lineno - 1 : min(end_ln, node.lineno + 30)])
            qual = f"{class_prefix}{node.name}"
            sym_fact = AstSymbolFact(
                module_name=module_name,
                relative_path=rel_path,
                name=node.name,
                qualname=qual,
                kind="class",
                params=params,
                kwonly_params=kwonly,
                bases=bases,
                docstring=doc,
                lineno=node.lineno,
                end_lineno=end_ln,
                source_excerpt=excerpt,
                attribute_assigns=sorted(class_attrs),
            )
            facts.symbols.append(sym_fact)
            facts.symbols_by_name.setdefault(node.name.lower(), []).append(sym_fact)
            facts.symbols_by_qualname.setdefault(qual.lower(), []).append(sym_fact)
            for child in node.body:
                visit_node(child, f"{class_prefix}{node.name}.")
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            qual = f"{class_prefix}{node.name}"
            doc = ast.get_docstring(node)
            params = [
                a.arg
                for a in node.args.posonlyargs + node.args.args
                if a.arg not in {"self", "cls"}
            ]
            kwonly = [a.arg for a in node.args.kwonlyargs]
            end_ln = getattr(node, "end_lineno", node.lineno) or node.lineno
            excerpt = "\n".join(lines[node.lineno - 1 : min(end_ln, node.lineno + 35)])
            (
                calls_made,
                dict_return_keys,
                uses_percent,
                placeholders,
                ctx_managers,
                branches,
                attr_assigns,
                subscripts,
            ) = _extract_symbol_body_facts(node)
            sym_fact = AstSymbolFact(
                module_name=module_name,
                relative_path=rel_path,
                name=node.name,
                qualname=qual,
                kind="method" if class_prefix else "function",
                params=params,
                kwonly_params=kwonly,
                bases=[],
                docstring=doc,
                lineno=node.lineno,
                end_lineno=end_ln,
                source_excerpt=excerpt,
                calls_made=calls_made,
                dict_return_keys=dict_return_keys,
                uses_percent_formatting=uses_percent,
                formatting_placeholders=placeholders,
                context_managers=ctx_managers,
                conditional_branches=branches,
                attribute_assigns=attr_assigns,
                subscript_or_slice_targets=subscripts,
            )
            facts.symbols.append(sym_fact)
            facts.symbols_by_name.setdefault(node.name.lower(), []).append(sym_fact)
            facts.symbols_by_qualname.setdefault(qual.lower(), []).append(sym_fact)
            facts.call_graph[f"{module_name}.{qual}"] = calls_made
            for sub in ast.walk(node):
                if isinstance(sub, ast.If):
                    facts.guards.extend(
                        _extract_guard_from_if(sub, module_name, rel_path, qual)
                    )
                elif isinstance(sub, ast.Call):
                    env_name = _extract_envvar_from_call(sub)
                    if env_name:
                        snippet = lines[sub.lineno - 1].strip() if sub.lineno <= len(lines) else env_name
                        facts.envvar_reads.append(
                            EnvvarReadFact(
                                module_name=module_name,
                                relative_path=rel_path,
                                envvar_name=env_name,
                                lineno=sub.lineno,
                                snippet=snippet,
                            )
                        )
                elif isinstance(sub, ast.Subscript):
                    target = ast.unparse(sub.value)
                    if target in {"os.environ", "environ"} and isinstance(sub.slice, ast.Constant) and isinstance(sub.slice.value, str):
                        snippet = lines[sub.lineno - 1].strip() if sub.lineno <= len(lines) else sub.slice.value
                        facts.envvar_reads.append(
                            EnvvarReadFact(
                                module_name=module_name,
                                relative_path=rel_path,
                                envvar_name=sub.slice.value,
                                lineno=sub.lineno,
                                snippet=snippet,
                            )
                        )

    for top_node in tree.body:
        visit_node(top_node)


def _collect_changelog_facts(rel_path: str, text: str, facts: BaselineFacts) -> None:
    lines = text.splitlines()
    current_heading = "unreleased"
    entry_lines: list[str] = []
    entry_start = 1

    def flush(end_line: int) -> None:
        if not entry_lines:
            return
        chunk = " ".join(part.strip() for part in entry_lines if part.strip())
        if not chunk:
            return
        issues: list[int] = []
        for g1, g2 in _ISSUE_REF_RE.findall(chunk):
            val = int(g1 or g2)
            if val not in issues:
                issues.append(val)
        prs = [int(m) for m in _PR_REF_RE.findall(chunk)]
        if issues or prs:
            ref = ChangelogRefFact(
                relative_path=rel_path,
                version_heading=current_heading,
                issue_numbers=issues,
                pr_numbers=prs,
                text=chunk,
                line_start=entry_start,
                line_end=end_line,
            )
            facts.changelog_refs.append(ref)
            for num in issues:
                facts.changelog_by_issue.setdefault(num, []).append(ref)

    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()
        if stripped.startswith("#"):
            flush(idx - 1)
            entry_lines = []
            current_heading = stripped.lstrip("#").strip()
            entry_start = idx + 1
        elif stripped.startswith("- "):
            flush(idx - 1)
            entry_lines = [stripped[2:]]
            entry_start = idx
        elif entry_lines and stripped:
            entry_lines.append(stripped)
        elif entry_lines and not stripped:
            flush(idx - 1)
            entry_lines = []
            entry_start = idx + 1
    flush(len(lines))


def _collect_test_facts(rel_path: str, category: str, text: str, facts: BaselineFacts) -> None:
    lines = text.splitlines()
    raises_assertions: list[tuple[str, str, int]] = []
    assert_type_calls: list[tuple[str, int]] = []
    for idx, line in enumerate(lines, start=1):
        for exc_name, match_str in _PYTEST_RAISES_RE.findall(line):
            raises_assertions.append((exc_name, match_str or "", idx))
        for call_body in _ASSERT_TYPE_RE.findall(line):
            assert_type_calls.append((call_body.strip(), idx))

    tokens = {
        tok.lower()
        for tok in re.findall(r"[A-Za-z_][A-Za-z0-9_]{2,}", text)
    }
    facts.test_facts.append(
        TestFileFact(
            relative_path=rel_path,
            category=category,
            raises_assertions=raises_assertions,
            assert_type_calls=assert_type_calls,
            referenced_tokens=tokens,
            text_lines=lines,
        )
    )


def collect_baseline_facts(
    *,
    repo_root: Path,
    tracked_modes: dict[str, str],
    repo_index: RepoIndex,
) -> BaselineFacts:
    """Inspect eligible tracked source, test, changelog, and doc files safely read-only."""
    eligible_files, tracked_warnings = filter_eligible_tracked_files(
        repo_root, tracked_modes
    )
    facts = BaselineFacts(skipped_files=list(tracked_warnings))

    module_by_path = {mod.relative_path: mod.module_name for mod in repo_index.modules}
    test_cat_by_path = {tf.relative_path: tf.category for tf in repo_index.tests}

    inspected = 0
    for rel_path in sorted(eligible_files):
        if inspected >= MAX_INSPECT_FILES:
            facts.skipped_files.append(f"Reached MAX_INSPECT_FILES={MAX_INSPECT_FILES}")
            break

        if rel_path in module_by_path:
            inspected += 1
            text = _read_safe_tracked_text(repo_root, rel_path, facts.skipped_files)
            if text is not None:
                _collect_ast_source_facts(module_by_path[rel_path], rel_path, text, facts)
        elif rel_path in test_cat_by_path:
            inspected += 1
            text = _read_safe_tracked_text(repo_root, rel_path, facts.skipped_files)
            if text is not None:
                _collect_test_facts(rel_path, test_cat_by_path[rel_path], text, facts)
        elif rel_path.lower().endswith((".md", ".rst", ".txt")):
            name = Path(rel_path).name
            if _CHANGELOG_NAME_RE.match(name):
                inspected += 1
                text = _read_safe_tracked_text(repo_root, rel_path, facts.skipped_files)
                if text is not None:
                    _collect_changelog_facts(rel_path, text, facts)
            elif rel_path.lower().startswith("docs/") or _DOC_NAME_RE.match(name):
                inspected += 1
                text = _read_safe_tracked_text(repo_root, rel_path, facts.skipped_files)
                if text is not None:
                    facts.doc_files.append(
                        DocRefFact(relative_path=rel_path, lines=text.splitlines())
                    )

    return facts
