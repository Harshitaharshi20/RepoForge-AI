"""Safe, bounded, receiver-aware read-only baseline context builder for Phase 4."""

from __future__ import annotations

import ast
from dataclasses import dataclass
import hashlib
from pathlib import Path
import re
import sys

from repoforge.assess.baseline_reader import AstSymbolFact
from repoforge.assess.baseline_reader import BaselineFacts
from repoforge.assess.baseline_reader import _read_safe_tracked_text
from repoforge.assess.baseline_reader import collect_baseline_facts
from repoforge.demand.models import sanitize_untrusted_text
from repoforge.generate.errors import ContextBuildError
from repoforge.generate.models import ContextEvidenceItem
from repoforge.generate.models import GenerationContextBundle
from repoforge.generate.models import PROMPT_VERSION
from repoforge.generate.models import TruncatedContextItem
from repoforge.generate.models import compute_sha256_canonical
from repoforge.generate.provenance import VerifiedGenerationInputs
from repoforge.intel.git_inspector import filter_eligible_tracked_files

DEFAULT_MAX_CONTEXT_CHARS = 32_000
DEFAULT_MAX_SOURCE_FILES = 8
DEFAULT_MAX_TEST_FILES = 4
DEFAULT_MAX_PROMPT_CHARS = 58_000
DEFAULT_MAX_REQUEST_BYTES = 64_000
DEFAULT_EXCERPT_PADDING_LINES = 15
DEFAULT_HELPER_PADDING_LINES = 5
DEFAULT_MAX_TEST_EXCERPT_LINES = 80
DEFAULT_FOCUSED_WINDOW_RADIUS = 18

_PYTHON_BUILTINS_OR_NOISE = frozenset(
    {
        "abs",
        "all",
        "any",
        "bool",
        "bytes",
        "bytearray",
        "cast",
        "classmethod",
        "dict",
        "enumerate",
        "filter",
        "float",
        "frozenset",
        "getattr",
        "hasattr",
        "int",
        "isinstance",
        "issubclass",
        "iter",
        "len",
        "list",
        "map",
        "max",
        "min",
        "next",
        "object",
        "overload",
        "print",
        "property",
        "range",
        "repr",
        "reversed",
        "set",
        "setattr",
        "sorted",
        "staticmethod",
        "str",
        "sum",
        "super",
        "tuple",
        "type",
        "zip",
        "AttributeError",
        "EOFError",
        "KeyError",
        "LookupError",
        "OSError",
        "RuntimeError",
        "TypeError",
        "ValueError",
    }
)

_UBIQUITOUS_GENERIC_METHOD_NAMES = frozenset(
    {
        "append",
        "clear",
        "close",
        "copy",
        "count",
        "decode",
        "encode",
        "endswith",
        "extend",
        "fileno",
        "findall",
        "flush",
        "format",
        "get",
        "index",
        "insert",
        "isatty",
        "items",
        "join",
        "keys",
        "lower",
        "lstrip",
        "match",
        "open",
        "pop",
        "read",
        "readline",
        "readlines",
        "remove",
        "replace",
        "rsplit",
        "rstrip",
        "search",
        "set",
        "split",
        "startswith",
        "strip",
        "sub",
        "update",
        "upper",
        "values",
        "write",
        "writelines",
    }
)

_STOPWORDS = frozenset(
    {
        "actions",
        "add",
        "all",
        "allow",
        "also",
        "already",
        "always",
        "and",
        "any",
        "appears",
        "applications",
        "are",
        "automated",
        "been",
        "before",
        "behavior",
        "behaviour",
        "between",
        "both",
        "build",
        "builds",
        "call",
        "calls",
        "candidate",
        "catering",
        "change",
        "changed",
        "changes",
        "ci",
        "could",
        "currently",
        "default",
        "defaults",
        "designed",
        "determine",
        "during",
        "ensure",
        "env",
        "environment",
        "envvar",
        "envvars",
        "explicit",
        "file",
        "files",
        "flag",
        "flags",
        "for",
        "from",
        "function",
        "functions",
        "good",
        "great",
        "help",
        "helper",
        "helpers",
        "implementation",
        "inspect",
        "inspects",
        "instead",
        "interpreter",
        "into",
        "issue",
        "just",
        "libraries",
        "like",
        "logs",
        "may",
        "method",
        "methods",
        "module",
        "modules",
        "not",
        "only",
        "option",
        "options",
        "other",
        "otherwise",
        "our",
        "out",
        "output",
        "outputting",
        "outputs",
        "override",
        "parameter",
        "parameters",
        "physical",
        "please",
        "preference",
        "preserve",
        "problematic",
        "py",
        "python",
        "rather",
        "respect",
        "return",
        "set",
        "setting",
        "should",
        "simpler",
        "simply",
        "since",
        "some",
        "specific",
        "specifically",
        "still",
        "stream",
        "streams",
        "such",
        "support",
        "supporting",
        "system",
        "systems",
        "than",
        "that",
        "the",
        "their",
        "these",
        "this",
        "those",
        "through",
        "true",
        "false",
        "none",
        "use",
        "used",
        "user",
        "users",
        "using",
        "value",
        "values",
        "variable",
        "variables",
        "viewing",
        "visually",
        "was",
        "well",
        "were",
        "when",
        "where",
        "whether",
        "which",
        "while",
        "who",
        "will",
        "with",
        "would",
    }
)


@dataclass(frozen=True)
class _ResolvedCallEdge:
    caller_key: tuple[str, int]
    target: AstSymbolFact
    lineno: int


@dataclass(frozen=True)
class _PatchSite:
    symbol: AstSymbolFact
    target_attr: str
    target_module_hint: str
    lineno: int


@dataclass(frozen=True)
class _ModuleAstSummary:
    module_name: str
    rel_path: str
    imports_symbol: dict[str, tuple[str, str]]
    imports_module: dict[str, str]
    return_type_hints: dict[str, set[str]]


def _excerpt_digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _format_numbered_excerpt(lines: list[str], start_line: int, end_line: int) -> str:
    slice_lines = lines[start_line - 1 : end_line]
    return "\n".join(
        f"{ln}: {sanitize_untrusted_text(txt)}"
        for ln, txt in zip(range(start_line, start_line + len(slice_lines)), slice_lines)
    )


def _resolve_relative_module(current_module: str, rel_path: str, level: int, mod: str | None) -> str:
    if level == 0:
        return mod or ""
    is_init = Path(rel_path).name == "__init__.py"
    parts = current_module.split(".") if is_init else current_module.split(".")[:-1]
    keep = max(0, len(parts) - (level - 1))
    base = parts[:keep]
    if mod:
        base.extend(mod.split("."))
    return ".".join(base)


def _extract_class_names_from_annotation(node: ast.AST | None) -> set[str]:
    if node is None:
        return set()
    names: set[str] = set()
    for sub in ast.walk(node):
        if isinstance(sub, ast.Name) and sub.id not in _PYTHON_BUILTINS_OR_NOISE:
            names.add(sub.id)
        elif isinstance(sub, ast.Constant) and isinstance(sub.value, str):
            for tok in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", sub.value):
                if tok not in _PYTHON_BUILTINS_OR_NOISE:
                    names.add(tok)
    return names


def _analyze_repo_dependencies(
    facts: BaselineFacts,
    module_by_path: dict[str, str],
) -> tuple[
    dict[tuple[str, int], list[_ResolvedCallEdge]],
    dict[tuple[str, int], list[_ResolvedCallEdge]],
    list[_PatchSite],
    list[str],
    dict[tuple[str, int], set[str]],
    dict[tuple[str, int], set[str]],
    dict[str, _ModuleAstSummary],
]:
    """Perform receiver-aware, static-only AST resolution without cross-class name collisions."""
    syms_by_key: dict[tuple[str, int], AstSymbolFact] = {
        (s.relative_path, s.lineno): s for s in facts.symbols
    }
    syms_by_mod_qual: dict[tuple[str, str], AstSymbolFact] = {}
    syms_by_mod_name: dict[tuple[str, str], list[AstSymbolFact]] = {}
    classes_by_mod_name: dict[tuple[str, str], AstSymbolFact] = {}
    syms_by_file: dict[str, list[AstSymbolFact]] = {}
    for sym in facts.symbols:
        syms_by_file.setdefault(sym.relative_path, []).append(sym)
        syms_by_mod_qual[(sym.module_name, sym.qualname.lower())] = sym
        syms_by_mod_name.setdefault((sym.module_name, sym.name.lower()), []).append(sym)
        if sym.kind == "class":
            classes_by_mod_name[(sym.module_name, sym.name.lower())] = sym

    trees_by_file: dict[str, ast.Module] = {}
    summaries_by_file: dict[str, _ModuleAstSummary] = {}

    for rel_path, lines in sorted(facts.source_texts.items()):
        mod_name = module_by_path.get(rel_path, "")
        try:
            tree = ast.parse("\n".join(lines), filename=rel_path)
        except SyntaxError:
            continue
        trees_by_file[rel_path] = tree

        imp_syms: dict[str, tuple[str, str]] = {}
        imp_mods: dict[str, str] = {}
        ret_hints: dict[str, set[str]] = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    local = alias.asname or alias.name.split(".")[0]
                    imp_mods[local] = alias.name
            elif isinstance(node, ast.ImportFrom):
                target_mod = _resolve_relative_module(mod_name, rel_path, node.level, node.module)
                for alias in node.names:
                    if alias.name == "*":
                        continue
                    local = alias.asname or alias.name
                    if target_mod:
                        imp_syms[local] = (target_mod, alias.name)
                        if node.module is None:
                            imp_mods[local] = f"{target_mod}.{alias.name}"
                        else:
                            imp_mods[local] = f"{target_mod}.{alias.name}"
                    else:
                        imp_mods[local] = alias.name
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                hints = _extract_class_names_from_annotation(node.returns)
                if hints:
                    ret_hints.setdefault(node.name, set()).update(hints)

        summaries_by_file[rel_path] = _ModuleAstSummary(
            module_name=mod_name,
            rel_path=rel_path,
            imports_symbol=imp_syms,
            imports_module=imp_mods,
            return_type_hints=ret_hints,
        )

    outgoing: dict[tuple[str, int], list[_ResolvedCallEdge]] = {}
    incoming: dict[tuple[str, int], list[_ResolvedCallEdge]] = {}
    patch_sites: list[_PatchSite] = []
    unresolved_calls: list[str] = []
    attr_reads_by_sym: dict[tuple[str, int], set[str]] = {}
    type_hints_by_sym: dict[tuple[str, int], set[str]] = {}

    def lookup_target(mod_name: str, sym_name: str) -> AstSymbolFact | None:
        if (mod_name, sym_name.lower()) in syms_by_mod_qual:
            return syms_by_mod_qual[(mod_name, sym_name.lower())]
        candidates = syms_by_mod_name.get((mod_name, sym_name.lower()), [])
        if len(candidates) == 1:
            return candidates[0]
        return None

    for rel_path, tree in sorted(trees_by_file.items()):
        summary = summaries_by_file[rel_path]
        file_syms = {
            (s.lineno, s.name): s for s in syms_by_file.get(rel_path, [])
        }

        def visit_body(node: ast.AST, class_name: str = "") -> None:
            if isinstance(node, ast.ClassDef):
                for child in node.body:
                    visit_body(child, class_name=node.name)
                return
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                return
            sym = file_syms.get((node.lineno, node.name))
            if sym is None:
                return
            sym_key = (sym.relative_path, sym.lineno)
            seen_edges: set[tuple[str, int]] = set()
            read_attrs: set[str] = set()
            hinted_classes: set[str] = set()

            param_names = set(sym.params) | set(sym.kwonly_params) | {"self", "cls"}
            local_var_types: dict[str, str] = {}
            for arg in [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]:
                for cls_nm in _extract_class_names_from_annotation(arg.annotation):
                    hinted_classes.add(cls_nm)
                    if cls_nm in summary.imports_symbol or (summary.module_name, cls_nm.lower()) in classes_by_mod_name:
                        local_var_types[arg.arg] = cls_nm

            local_assigned: set[str] = set()
            for sub in ast.walk(node):
                if isinstance(sub, ast.Assign):
                    for tgt in sub.targets:
                        if isinstance(tgt, ast.Name):
                            local_assigned.add(tgt.id)
                            if isinstance(sub.value, ast.Call):
                                callee_id = ast.unparse(sub.value.func).split(".")[-1]
                                if callee_id in summary.return_type_hints:
                                    hinted_classes.update(summary.return_type_hints[callee_id])
                                    for c_nm in summary.return_type_hints[callee_id]:
                                        local_var_types.setdefault(tgt.id, c_nm)
                                elif (summary.module_name, callee_id.lower()) in classes_by_mod_name or callee_id in summary.imports_symbol:
                                    hinted_classes.add(callee_id)
                                    local_var_types.setdefault(tgt.id, callee_id)
                        elif isinstance(tgt, ast.Attribute):
                            recv = ast.unparse(tgt.value)
                            if recv != "self" and tgt.attr not in _UBIQUITOUS_GENERIC_METHOD_NAMES:
                                patch_sites.append(
                                    _PatchSite(
                                        symbol=sym,
                                        target_attr=tgt.attr,
                                        target_module_hint=recv,
                                        lineno=sub.lineno,
                                    )
                                )
                elif isinstance(sub, ast.AnnAssign) and isinstance(sub.target, ast.Name):
                    local_assigned.add(sub.target.id)
                    hinted_classes.update(_extract_class_names_from_annotation(sub.annotation))

                elif isinstance(sub, ast.Attribute) and isinstance(sub.ctx, ast.Load):
                    if not (isinstance(sub.value, ast.Name) and sub.value.id in {"self", "cls"}):
                        if not sub.attr.startswith("_") and sub.attr not in _UBIQUITOUS_GENERIC_METHOD_NAMES:
                            read_attrs.add(sub.attr)

                elif isinstance(sub, ast.Call):
                    func = sub.func
                    call_str = ast.unparse(func)
                    if isinstance(func, ast.Name):
                        fname = func.id
                        if fname in _PYTHON_BUILTINS_OR_NOISE:
                            if (
                                fname == "hasattr"
                                and len(sub.args) >= 2
                                and isinstance(sub.args[1], ast.Constant)
                                and isinstance(sub.args[1].value, str)
                            ):
                                read_attrs.add(sub.args[1].value)
                            elif (
                                fname == "setattr"
                                and len(sub.args) >= 2
                                and isinstance(sub.args[1], ast.Constant)
                                and isinstance(sub.args[1].value, str)
                            ):
                                patch_sites.append(
                                    _PatchSite(
                                        symbol=sym,
                                        target_attr=sub.args[1].value,
                                        target_module_hint=ast.unparse(sub.args[0]),
                                        lineno=sub.lineno,
                                    )
                                )
                            continue
                        target: AstSymbolFact | None = None
                        if fname in summary.imports_symbol:
                            t_mod, orig = summary.imports_symbol[fname]
                            target = lookup_target(t_mod, orig)
                        if target is None:
                            target = lookup_target(summary.module_name, fname)
                        if target is not None:
                            tkey = (target.relative_path, target.lineno)
                            if tkey not in seen_edges:
                                seen_edges.add(tkey)
                                edge = _ResolvedCallEdge(sym_key, target, sub.lineno)
                                outgoing.setdefault(sym_key, []).append(edge)
                                incoming.setdefault(tkey, []).append(edge)
                        elif fname not in param_names and fname not in local_assigned:
                            unresolved_calls.append(
                                f"{rel_path}:{sym.qualname}:{sub.lineno} -> {fname}() (external or dynamic)"
                            )
                    elif isinstance(func, ast.Attribute):
                        recv_str = ast.unparse(func.value)
                        attr = func.attr
                        target = None
                        if recv_str in {"self", "cls"} and class_name:
                            target = lookup_target(summary.module_name, f"{class_name}.{attr}")
                            if target is None:
                                cls_fact = classes_by_mod_name.get((summary.module_name, class_name.lower()))
                                if cls_fact:
                                    for base in cls_fact.bases:
                                        base_name = base.rsplit(".", 1)[-1]
                                        if base_name in summary.imports_symbol:
                                            b_mod, b_orig = summary.imports_symbol[base_name]
                                            target = lookup_target(b_mod, f"{b_orig}.{attr}")
                                            if target is not None:
                                                break
                        elif recv_str in summary.imports_module:
                            t_mod = summary.imports_module[recv_str]
                            target = lookup_target(t_mod, attr)
                        elif recv_str in summary.imports_symbol:
                            t_mod, orig = summary.imports_symbol[recv_str]
                            target = lookup_target(t_mod, f"{orig}.{attr}") or lookup_target(
                                f"{t_mod}.{orig}", attr
                            )
                        elif recv_str in local_var_types:
                            cls_nm = local_var_types[recv_str]
                            if cls_nm in summary.imports_symbol:
                                b_mod, b_orig = summary.imports_symbol[cls_nm]
                                target = lookup_target(b_mod, f"{b_orig}.{attr}")
                            else:
                                target = lookup_target(summary.module_name, f"{cls_nm}.{attr}")

                        if target is not None:
                            tkey = (target.relative_path, target.lineno)
                            if tkey not in seen_edges:
                                seen_edges.add(tkey)
                                edge = _ResolvedCallEdge(sym_key, target, sub.lineno)
                                outgoing.setdefault(sym_key, []).append(edge)
                                incoming.setdefault(tkey, []).append(edge)
                        else:
                            # Never expand unresolved local/parameter receiver methods across unrelated classes
                            root_recv = recv_str.split(".", 1)[0].split("(", 1)[0]
                            is_stdlib = root_recv in sys.stdlib_module_names
                            if not is_stdlib and len(call_str) <= 64:
                                unresolved_calls.append(
                                    f"{rel_path}:{sym.qualname}:{sub.lineno} -> {call_str} (unresolved receiver '{recv_str}')"
                                )

            if read_attrs:
                attr_reads_by_sym[sym_key] = read_attrs
            if hinted_classes:
                type_hints_by_sym[sym_key] = hinted_classes

        for top in tree.body:
            visit_body(top)

    return (
        outgoing,
        incoming,
        patch_sites,
        sorted(set(unresolved_calls))[:80],
        attr_reads_by_sym,
        type_hints_by_sym,
        summaries_by_file,
    )


def _extract_relevant_test_spans(
    lines: list[str],
    *,
    rel_path: str,
    target_tokens: set[str],
    max_lines: int = DEFAULT_MAX_TEST_EXCERPT_LINES,
) -> list[tuple[int, int, str | None]]:
    """Select the highest-scoring test functions inside a test file instead of blind file headers."""
    if len(lines) <= max_lines:
        return [(1, len(lines), None)]
    try:
        tree = ast.parse("\n".join(lines), filename=rel_path)
    except SyntaxError:
        return [(1, min(len(lines), max_lines), None)]

    scored_funcs: list[tuple[int, int, int, str]] = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test"):
            end_ln = getattr(node, "end_lineno", node.lineno) or node.lineno
            body_text = "\n".join(lines[node.lineno - 1 : end_ln]).lower()
            fn_tokens = set(re.findall(r"[a-z0-9_]+", body_text)) | set(
                re.findall(r"[a-z0-9]+", body_text)
            )
            hits = sum(2 if "_" in tok else 1 for tok in target_tokens if tok in fn_tokens)
            # Small bonus when target token also appears in test function name
            name_tokens = set(re.findall(r"[a-z0-9]+", node.name.lower())) | {node.name.lower()}
            hits += 3 * sum(1 for tok in target_tokens if tok in name_tokens)
            if hits > 0:
                scored_funcs.append((-hits, node.lineno, end_ln, node.name))

    if not scored_funcs:
        return [(1, min(len(lines), max_lines), None)]

    scored_funcs.sort()
    chosen: list[tuple[int, int, str | None]] = []
    used_lines = 0
    for _, start_ln, end_ln, fn_name in scored_funcs:
        span_len = end_ln - start_ln + 1
        if used_lines > 0 and used_lines + span_len > max_lines:
            break
        capped_end = min(end_ln, start_ln + max_lines - 1)
        chosen.append((start_ln, capped_end, fn_name))
        used_lines += capped_end - start_ln + 1
        if used_lines >= max_lines - 10:
            break
    return sorted(chosen, key=lambda item: item[0])


def _extract_domain_tokens(
    *,
    original_title: str,
    original_body: str,
    requested_apis: list[str],
    affected_symbols: list[str],
    anchor_symbols: list[AstSymbolFact],
    repo_name: str,
    owner_name: str,
) -> tuple[set[str], set[str]]:
    """Extract clean symbol tokens and domain tokens using token boundaries and stopword filtering."""
    symbol_tokens: set[str] = set()
    for api in (*requested_apis, *affected_symbols):
        last = api.rsplit(".", 1)[-1].lower()
        if last and last not in _STOPWORDS:
            symbol_tokens.add(last)
            for part in re.findall(r"[a-z0-9]+", last):
                if len(part) >= 3 and part not in _STOPWORDS:
                    symbol_tokens.add(part)
    for sym in anchor_symbols:
        nm = sym.name.lower()
        if len(nm) >= 3 and nm not in _STOPWORDS and nm not in _UBIQUITOUS_GENERIC_METHOD_NAMES:
            symbol_tokens.add(nm)

    ignore = _STOPWORDS | {repo_name.lower(), owner_name.lower()}
    domain_tokens: set[str] = set(symbol_tokens)
    issue_text = f"{original_title}\n{original_body}"
    for tick in re.findall(r"`([^`]+)`", issue_text):
        for ident in re.findall(r"[A-Za-z_][A-Za-z0-9_]{2,}", tick):
            low = ident.lower()
            if low not in ignore:
                domain_tokens.add(low)
    for cap_or_env in re.findall(r"\b[A-Z][A-Z0-9_]{2,}\b", issue_text):
        low = cap_or_env.lower()
        if low not in ignore:
            domain_tokens.add(low)
    for word in re.findall(r"[A-Za-z][A-Za-z0-9_]{2,}", original_title):
        low = word.lower()
        if low not in ignore:
            domain_tokens.add(low)
            for part in low.split("_"):
                if len(part) >= 3 and part not in ignore:
                    domain_tokens.add(part)

    return symbol_tokens, domain_tokens


def build_generation_context(
    verified: VerifiedGenerationInputs,
    *,
    tracked_modes: dict[str, str],
    max_chars: int = DEFAULT_MAX_CONTEXT_CHARS,
    max_source_files: int = DEFAULT_MAX_SOURCE_FILES,
    max_test_files: int = DEFAULT_MAX_TEST_FILES,
    max_prompt_chars: int = DEFAULT_MAX_PROMPT_CHARS,
    max_request_bytes: int = DEFAULT_MAX_REQUEST_BYTES,
    excerpt_padding_lines: int = DEFAULT_EXCERPT_PADDING_LINES,
) -> GenerationContextBundle:
    """Assemble bounded, fingerprint-verified read-only context from tracked files only."""
    if max_chars < 1000:
        raise ContextBuildError("max_chars must be >= 1000.")
    if max_source_files < 1:
        raise ContextBuildError("max_source_files must be >= 1.")
    if max_prompt_chars < max_chars:
        raise ContextBuildError("max_prompt_chars must be >= max_chars.")
    if max_request_bytes < max_prompt_chars:
        raise ContextBuildError("max_request_bytes must be >= max_prompt_chars.")

    eligible_files, tracked_warnings = filter_eligible_tracked_files(
        verified.repo_root, tracked_modes
    )
    facts = collect_baseline_facts(
        repo_root=verified.repo_root,
        tracked_modes=tracked_modes,
        repo_index=verified.repo_index,
    )

    truncated: list[TruncatedContextItem] = []
    has_critical_omissions = False
    for warn in tracked_warnings:
        truncated.append(
            TruncatedContextItem(
                item_type="source_file",
                identifier=warn,
                reason="Skipped unsafe/symlink tracked entry.",
                is_critical=True,
            )
        )
        has_critical_omissions = True

    for skip_msg in facts.skipped_files:
        if skip_msg not in tracked_warnings:
            is_imp = any(f in skip_msg for f in verified.impact.affected_files)
            truncated.append(
                TruncatedContextItem(
                    item_type="source_file",
                    identifier=skip_msg,
                    reason="Baseline inspection limit or safety guard.",
                    is_critical=is_imp,
                )
            )
            if is_imp:
                has_critical_omissions = True

    req = verified.requirement
    feas = verified.feasibility
    imp = verified.impact
    nov = verified.novelty
    task_id = f"task-{req.owner.lower()}-{req.repo.lower()}-{req.issue_number}"

    raw_issue_title = sanitize_untrusted_text(verified.raw_issue.get("title")).strip()
    raw_issue_body = sanitize_untrusted_text(verified.raw_issue.get("body"))
    raw_issue_url = str(verified.raw_issue.get("html_url") or req.url).strip()

    module_by_path = {m.relative_path: m.module_name for m in verified.repo_index.modules}
    (
        outgoing_edges,
        incoming_edges,
        patch_sites,
        unresolved_calls,
        attr_reads_by_sym,
        type_hints_by_sym,
        summaries_by_file,
    ) = _analyze_repo_dependencies(facts, module_by_path)

    evidence_items: list[ContextEvidenceItem] = []
    used_source_files: list[str] = []
    used_test_files: list[str] = []
    pending_sources: list[dict[str, Any]] = []
    total_chars = len(raw_issue_title) + len(raw_issue_body)
    ev_counter = 0

    def next_ev_id() -> str:
        nonlocal ev_counter
        ev_counter += 1
        return f"EV-{ev_counter}"

    def _overlaps_pool(
        pool: list[dict[str, Any]] | list[ContextEvidenceItem],
        rel_path: str,
        start: int,
        end: int,
        *,
        core_start: int | None = None,
        core_end: int | None = None,
    ) -> bool:
        new_len = max(1, end - start + 1)
        for existing in pool:
            ex_path = existing["file_path"] if isinstance(existing, dict) else existing.file_path
            ex_s = existing["line_start"] if isinstance(existing, dict) else existing.line_start
            ex_e = existing["line_end"] if isinstance(existing, dict) else existing.line_end
            if ex_path != rel_path or ex_s is None or ex_e is None:
                continue
            if (
                core_start is not None
                and core_end is not None
                and core_start >= ex_s
                and core_end <= ex_e
            ):
                return True
            ov_start = max(start, ex_s)
            ov_end = min(end, ex_e)
            if ov_end >= ov_start:
                ov_len = ov_end - ov_start + 1
                if ov_len >= 0.70 * new_len or (start >= ex_s and end <= ex_e):
                    return True
        return False

    def _commit_prioritized_sources() -> None:
        nonlocal total_chars, has_critical_omissions
        effective_budget = int(max_chars * 0.78)
        kept: list[dict[str, Any]] = []
        deferred_trunc: list[tuple[int, TruncatedContextItem]] = []

        for is_crit_pass in (True, False):
            for cand in pending_sources:
                if cand["is_critical"] != is_crit_pass:
                    continue
                rel_path = cand["file_path"]
                start = cand["line_start"]
                end = cand["line_end"]
                excerpt = cand["excerpt"]
                if _overlaps_pool(
                    kept,
                    rel_path,
                    start,
                    end,
                    core_start=cand["core_start"],
                    core_end=cand["core_end"],
                ):
                    continue
                if rel_path not in used_source_files and len(used_source_files) >= max_source_files:
                    deferred_trunc.append(
                        (
                            cand["seq"],
                            TruncatedContextItem(
                                item_type="source_file",
                                identifier=rel_path,
                                reason=f"Exceeded file limit ({max_source_files}).",
                                is_critical=cand["is_critical"],
                            ),
                        )
                    )
                    if cand["is_critical"]:
                        has_critical_omissions = True
                    continue
                if total_chars + len(excerpt) > effective_budget:
                    remaining = max(0, effective_budget - total_chars)
                    if remaining >= 240:
                        clipped = excerpt[:remaining].rsplit("\n", 1)[0]
                        if clipped:
                            if rel_path not in used_source_files:
                                used_source_files.append(rel_path)
                            total_chars += len(clipped)
                            kept.append(
                                {
                                    **cand,
                                    "line_end": start + len(clipped.splitlines()) - 1,
                                    "excerpt": clipped,
                                }
                            )
                    deferred_trunc.append(
                        (
                            cand["seq"],
                            TruncatedContextItem(
                                item_type="snippet",
                                identifier=f"{rel_path}:{start}-{end}",
                                reason=f"Context character budget reached ({effective_budget}).",
                                is_critical=cand["is_critical"],
                            ),
                        )
                    )
                    if cand["is_critical"]:
                        has_critical_omissions = True
                    continue
                if rel_path not in used_source_files:
                    used_source_files.append(rel_path)
                total_chars += len(excerpt)
                kept.append(cand)

        kept.sort(key=lambda item: item["seq"])
        for item in kept:
            ex_text = item["excerpt"]
            evidence_items.append(
                ContextEvidenceItem(
                    evidence_id=next_ev_id(),
                    file_path=item["file_path"],
                    line_start=item["line_start"],
                    line_end=item["line_end"],
                    symbol_name=item["symbol_name"],
                    excerpt_fingerprint=_excerpt_digest(ex_text),
                    excerpt=ex_text,
                    evidence_type=item["evidence_type"],
                    source_artifact_ref=item["source_ref"],
                )
            )
        deferred_trunc.sort(key=lambda entry: entry[0])
        for _, item in deferred_trunc:
            truncated.append(item)

    def add_file_excerpt(
        *,
        rel_path: str,
        line_start: int | None,
        line_end: int | None,
        symbol_name: str | None,
        evidence_type: str,
        source_ref: str,
        is_test: bool = False,
        is_critical: bool = False,
        exact_bounds: bool = False,
        pad_lines: int | None = None,
    ) -> bool:
        nonlocal total_chars, has_critical_omissions
        if rel_path not in eligible_files:
            truncated.append(
                TruncatedContextItem(
                    item_type="test_file" if is_test else "source_file",
                    identifier=rel_path,
                    reason="Path is not an eligible Git-tracked regular file.",
                    is_critical=is_critical,
                )
            )
            if is_critical:
                has_critical_omissions = True
            return False

        file_list = used_test_files if is_test else used_source_files
        file_cap = max_test_files if is_test else max_source_files
        if rel_path not in file_list and len(file_list) >= file_cap:
            truncated.append(
                TruncatedContextItem(
                    item_type="test_file" if is_test else "source_file",
                    identifier=rel_path,
                    reason=f"Exceeded file limit ({file_cap}).",
                    is_critical=is_critical,
                )
            )
            if is_critical:
                has_critical_omissions = True
            return False

        skip_notes: list[str] = []
        raw_text = _read_safe_tracked_text(verified.repo_root, rel_path, skip_notes)
        if raw_text is None:
            reason = skip_notes[0] if skip_notes else "Unsafe or unreadable file."
            truncated.append(
                TruncatedContextItem(
                    item_type="test_file" if is_test else "source_file",
                    identifier=rel_path,
                    reason=reason,
                    is_critical=is_critical,
                )
            )
            if is_critical:
                has_critical_omissions = True
            return False

        lines = raw_text.splitlines()
        if not lines:
            return False

        if exact_bounds:
            start = max(1, line_start or 1)
            end = min(len(lines), line_end or len(lines))
        else:
            pad = 0 if is_test else (pad_lines if pad_lines is not None else excerpt_padding_lines)
            start = max(1, (line_start or 1) - pad)
            end_default = (
                min(len(lines), (line_start or 1) + DEFAULT_MAX_TEST_EXCERPT_LINES - 1)
                if is_test
                else min(len(lines), (line_end or len(lines)) + pad)
            )
            end = min(len(lines), max(start, end_default))
            if not is_test and not is_critical:
                end = min(end, start + 45)

        if not is_test:
            # Queue source snippets in canonical Stage 1..5 order for two-phase budget admission
            if _overlaps_pool(pending_sources, rel_path, start, end, core_start=line_start, core_end=line_end):
                return True
            excerpt = _format_numbered_excerpt(lines, start, end)
            pending_sources.append(
                {
                    "seq": len(pending_sources),
                    "file_path": rel_path,
                    "line_start": start,
                    "line_end": end,
                    "core_start": line_start,
                    "core_end": line_end,
                    "symbol_name": symbol_name,
                    "excerpt": excerpt,
                    "evidence_type": evidence_type,
                    "source_ref": source_ref,
                    "is_critical": is_critical,
                }
            )
            return True

        if _overlaps_pool(evidence_items, rel_path, start, end, core_start=line_start, core_end=line_end):
            return True

        effective_budget = max_chars if is_test else int(max_chars * 0.78)
        excerpt = _format_numbered_excerpt(lines, start, end)
        if total_chars + len(excerpt) > effective_budget:
            remaining = max(0, effective_budget - total_chars)
            if remaining >= 240:
                clipped = excerpt[:remaining].rsplit("\n", 1)[0]
                if clipped:
                    if rel_path not in file_list:
                        file_list.append(rel_path)
                    total_chars += len(clipped)
                    evidence_items.append(
                        ContextEvidenceItem(
                            evidence_id=next_ev_id(),
                            file_path=rel_path,
                            line_start=start,
                            line_end=start + len(clipped.splitlines()) - 1,
                            symbol_name=symbol_name,
                            excerpt_fingerprint=_excerpt_digest(clipped),
                            excerpt=clipped,
                            evidence_type=evidence_type,
                            source_artifact_ref=source_ref,
                        )
                    )
            truncated.append(
                TruncatedContextItem(
                    item_type="snippet",
                    identifier=f"{rel_path}:{start}-{end}",
                    reason=f"Context character budget reached ({effective_budget}).",
                    is_critical=is_critical,
                )
            )
            if is_critical:
                has_critical_omissions = True
            return False

        if rel_path not in file_list:
            file_list.append(rel_path)
        total_chars += len(excerpt)
        evidence_items.append(
            ContextEvidenceItem(
                evidence_id=next_ev_id(),
                file_path=rel_path,
                line_start=start,
                line_end=end,
                symbol_name=symbol_name,
                excerpt_fingerprint=_excerpt_digest(excerpt),
                excerpt=excerpt,
                evidence_type=evidence_type,
                source_artifact_ref=source_ref,
            )
        )
        return True

    # 1. Highest priority: Phase 3 NoveltyEvidence excerpts
    for ev in sorted(nov.evidence, key=lambda e: (e.file_path, e.line_start or 0, e.evidence_type)):
        if ev.file_path in eligible_files:
            add_file_excerpt(
                rel_path=ev.file_path,
                line_start=ev.line_start,
                line_end=ev.line_end,
                symbol_name=ev.symbol_name,
                evidence_type=ev.evidence_type,
                source_ref="novelty_assessments.json",
                is_critical=True,
            )

    # 2. Primary API / Impacted symbol anchors (strictly matching real symbols, never unresolved receiver calls)
    probe_names: set[str] = {
        s.rsplit(".", 1)[-1].lower() for s in (*req.requested_apis, *imp.affected_symbols)
    }
    anchor_syms: list[AstSymbolFact] = []
    seen_sym_keys: set[tuple[str, int]] = set()
    for sym in facts.symbols:
        if sym.name.lower() in probe_names or sym.qualname.lower() in probe_names:
            key = (sym.relative_path, sym.lineno)
            if key not in seen_sym_keys:
                seen_sym_keys.add(key)
                anchor_syms.append(sym)
    anchor_syms.sort(key=lambda s: (s.relative_path, s.lineno))

    # 3. Resolved 1-hop outgoing callees (skipping ubiquitous bare method collisions)
    callee_syms: list[AstSymbolFact] = []
    for sym in anchor_syms:
        for edge in outgoing_edges.get((sym.relative_path, sym.lineno), []):
            tgt = edge.target
            if tgt.name.lower() in _UBIQUITOUS_GENERIC_METHOD_NAMES:
                continue
            key = (tgt.relative_path, tgt.lineno)
            if key not in seen_sym_keys:
                seen_sym_keys.add(key)
                callee_syms.append(tgt)
    callee_syms.sort(key=lambda s: (s.relative_path, s.lineno))

    # Prioritize helper callees whose name or parameters align with non-stopword issue tokens
    pre_tokens = {
        part
        for tok in re.findall(r"[A-Za-z][A-Za-z0-9_]{2,}", f"{raw_issue_title} {' '.join(req.requested_apis)}")
        for part in (tok.lower(), *tok.lower().split("_"))
        if len(part) >= 3 and part not in _STOPWORDS
    }
    callee_syms.sort(
        key=lambda s: (
            0
            if (
                set(re.findall(r"[a-z0-9]+", s.name.lower()))
                | {p.lower() for p in (*s.params, *s.kwonly_params)}
            )
            & pre_tokens
            else 1,
            s.relative_path,
            s.lineno,
        )
    )
    core_syms = [*anchor_syms, *callee_syms]

    def _emit_core_sym(sym: AstSymbolFact, *, critical_only: bool) -> None:
        is_primary = sym.name.lower() in probe_names or len(anchor_syms) <= 2
        if sym.end_lineno - sym.lineno > 60:
            if not critical_only:
                return
            # Focused bounded excerpt around long symbol definitions (e.g. style/echo)
            cap_lines = 95 if is_primary else 45
            add_file_excerpt(
                rel_path=sym.relative_path,
                line_start=sym.lineno,
                line_end=min(sym.end_lineno, sym.lineno + cap_lines),
                symbol_name=sym.qualname,
                evidence_type="source_symbol_match",
                source_ref="repo_index.json+ast",
                is_critical=True,
                exact_bounds=True,
            )
            return
        if is_primary != critical_only:
            return
        add_file_excerpt(
            rel_path=sym.relative_path,
            line_start=sym.lineno,
            line_end=sym.end_lineno,
            symbol_name=sym.qualname,
            evidence_type="source_symbol_match",
            source_ref="repo_index.json+ast",
            is_critical=is_primary,
            pad_lines=(excerpt_padding_lines if sym in anchor_syms else DEFAULT_HELPER_PADDING_LINES),
        )

    symbol_tokens, domain_tokens = _extract_domain_tokens(
        original_title=raw_issue_title,
        original_body=raw_issue_body,
        requested_apis=req.requested_apis,
        affected_symbols=imp.affected_symbols,
        anchor_symbols=core_syms,
        repo_name=req.repo,
        owner_name=req.owner,
    )

    # 4. Bounded attribute-owner resolution (e.g., Context.color from globals.py -> Context, or hasattr(stream, "color"))
    relevant_attrs: set[str] = set()
    relevant_classes: set[str] = set()
    for sym in core_syms:
        skey = (sym.relative_path, sym.lineno)
        relevant_classes.update(type_hints_by_sym.get(skey, set()))
        for attr in attr_reads_by_sym.get(skey, set()):
            alow = attr.lower()
            if alow in domain_tokens or any(alow == tok or tok.endswith(f"_{alow}") for tok in domain_tokens):
                relevant_attrs.add(alow)

    attr_owner_targets: list[tuple[int, AstSymbolFact, str]] = []
    if relevant_attrs:
        for sym in facts.symbols:
            if sym.kind == "class" and any(a.lower() in relevant_attrs for a in sym.attribute_assigns):
                key = (sym.relative_path, sym.lineno)
                if key in seen_sym_keys:
                    continue
                is_type_linked = sym.name in relevant_classes
                attr_name = next(a for a in sym.attribute_assigns if a.lower() in relevant_attrs)
                attr_owner_targets.append((0 if is_type_linked else 1, sym, attr_name))
        attr_owner_targets.sort(key=lambda item: (item[0], item[1].relative_path, item[1].lineno))

    # 5. Bounded monkeypatch / override references & incoming callers of core symbols
    core_keys = {(s.relative_path, s.lineno) for s in core_syms}
    core_names = {s.name for s in core_syms if s.name.lower() not in _UBIQUITOUS_GENERIC_METHOD_NAMES}
    core_mods = {s.module_name.rsplit(".", 1)[-1] for s in core_syms}

    patch_candidates: list[tuple[int, int, _PatchSite]] = []
    for ps in patch_sites:
        if ps.target_attr not in core_names:
            continue
        ps_key = (ps.symbol.relative_path, ps.symbol.lineno)
        if ps_key in seen_sym_keys:
            continue
        mod_hint_last = ps.target_module_hint.rsplit(".", 1)[-1]
        hint_match = 0 if (mod_hint_last in core_mods or ps.target_module_hint in {"utils", "_compat"}) else 1
        patch_candidates.append((hint_match, ps.lineno, ps))
    patch_candidates.sort(key=lambda item: (item[0], item[2].symbol.relative_path, item[1]))

    incoming_candidates: list[tuple[int, int, int, _ResolvedCallEdge]] = []
    for ckey in core_keys:
        for edge in incoming_edges.get(ckey, []):
            caller_key = edge.caller_key
            if caller_key in seen_sym_keys:
                continue
            caller_sym = next(
                (s for s in facts.symbols if (s.relative_path, s.lineno) == caller_key),
                None,
            )
            if caller_sym is None:
                continue
            tgt = edge.target
            tgt_tokens = set(re.findall(r"[a-z0-9]+", tgt.name.lower())) | {
                *(p.lower() for p in tgt.params),
                *(p.lower() for p in tgt.kwonly_params),
            }
            is_domain_helper = 0 if (tgt_tokens & domain_tokens or tgt in anchor_syms) else 1
            is_secondary_helper = 0 if tgt not in anchor_syms else 1
            incoming_candidates.append((is_domain_helper, is_secondary_helper, edge.lineno, edge))
    incoming_candidates.sort(
        key=lambda item: (item[0], item[1], item[3].caller_key[0], item[2])
    )

    def _add_focused_site(sym: AstSymbolFact, focus_lineno: int, evidence_type: str, is_critical: bool) -> None:
        key = (sym.relative_path, sym.lineno)
        seen_sym_keys.add(key)
        lines = facts.source_texts.get(sym.relative_path, [])
        if sym.end_lineno - sym.lineno <= 55:
            add_file_excerpt(
                rel_path=sym.relative_path,
                line_start=sym.lineno,
                line_end=sym.end_lineno,
                symbol_name=sym.qualname,
                evidence_type=evidence_type,
                source_ref="repo_index.json+ast",
                is_critical=is_critical,
                exact_bounds=False,
                pad_lines=DEFAULT_HELPER_PADDING_LINES,
            )
            return
        w_start = max(sym.lineno, focus_lineno - DEFAULT_FOCUSED_WINDOW_RADIUS)
        w_end = min(sym.end_lineno, min(len(lines), focus_lineno + DEFAULT_FOCUSED_WINDOW_RADIUS))
        add_file_excerpt(
            rel_path=sym.relative_path,
            line_start=w_start,
            line_end=w_end,
            symbol_name=sym.qualname,
            evidence_type=evidence_type,
            source_ref="repo_index.json+ast",
            is_critical=is_critical,
            exact_bounds=True,
        )

    # Admit queued source excerpts in canonical discovery order (Stage 1 -> 2 -> 4 -> 5),
    # committed with critical-over-noncritical budget priority before test selection.
    for sym in core_syms:
        _emit_core_sym(sym, critical_only=True)
        _emit_core_sym(sym, critical_only=False)

    for priority, sym, attr_name in attr_owner_targets[:4]:
        lines = facts.source_texts.get(sym.relative_path, [])
        assign_line = sym.lineno
        pat = re.compile(rf"\bself\.{re.escape(attr_name)}\b")
        for ln in range(sym.lineno, min(len(lines), sym.end_lineno) + 1):
            if pat.search(lines[ln - 1]):
                assign_line = ln
                break
        _add_focused_site(sym, assign_line, "attribute_owner_reference", is_critical=(priority == 0))

    seen_patch_syms: set[tuple[str, int]] = set()
    for _, lineno, ps in patch_candidates[:4]:
        pkey = (ps.symbol.relative_path, ps.symbol.lineno)
        if pkey in seen_patch_syms:
            continue
        seen_patch_syms.add(pkey)
        _add_focused_site(ps.symbol, lineno, "monkeypatch_reference", is_critical=True)

    seen_caller_syms: set[tuple[str, int]] = set()
    for _, _, lineno, edge in incoming_candidates[:8]:
        if edge.caller_key in seen_caller_syms or edge.caller_key in seen_sym_keys:
            continue
        caller_sym = next(
            (s for s in facts.symbols if (s.relative_path, s.lineno) == edge.caller_key),
            None,
        )
        if caller_sym is None:
            continue
        seen_caller_syms.add(edge.caller_key)
        _add_focused_site(caller_sym, lineno, "incoming_caller", is_critical=False)

    _commit_prioritized_sources()

    # 6. Prioritized test ranking using token boundaries, stopwords, API/symbol references, and source affinity
    patch_stems = {
        Path(ps.symbol.relative_path).stem.lower().lstrip("_")
        for _, _, ps in patch_candidates
    }
    source_stems = {
        Path(p).stem.lower().lstrip("_")
        for p in used_source_files
        if Path(p).stem != "__init__" and len(Path(p).stem.lstrip("_")) >= 3
    }
    test_facts_by_path = {tf.relative_path: tf for tf in facts.test_facts}
    candidate_test_paths = sorted(set(imp.existing_related_tests) | set(test_facts_by_path.keys()))

    def _score_test_file(rel_tf: str) -> tuple[int, str]:
        tf_fact = test_facts_by_path.get(rel_tf)
        path_tokens = set(re.findall(r"[a-z0-9]+", rel_tf.lower()))
        # Also keep stem segments without extension/leading test_
        stem_parts = {
            part
            for seg in Path(rel_tf).with_suffix("").parts
            for part in seg.lower().split("_")
            if len(part) >= 3 and part != "test"
        }
        score = 0
        for tok in symbol_tokens:
            if tok in path_tokens or tok in stem_parts:
                score += 12
        for tok in domain_tokens - symbol_tokens:
            if tok in path_tokens or tok in stem_parts:
                score += 5
        for stem in patch_stems:
            if stem in path_tokens or stem in stem_parts:
                score += 10
        for stem in source_stems:
            if stem in path_tokens or stem in stem_parts:
                score += 4
        if tf_fact is not None:
            ref = tf_fact.referenced_tokens
            score += 4 * sum(1 for tok in symbol_tokens if tok in ref)
            score += 2 * sum(1 for tok in (domain_tokens - symbol_tokens) if tok in ref)
            # Only reward tests with direct symbol/domain hits or explicit source affinity
        return (-score, rel_tf)

    ranked_tests = [
        rel_tf
        for score_neg, rel_tf in sorted((_score_test_file(tf) for tf in candidate_test_paths))
        if score_neg < 0
    ]
    if not ranked_tests:
        ranked_tests = sorted(imp.existing_related_tests)

    test_target_tokens = symbol_tokens | domain_tokens
    for tf_path in ranked_tests:
        tf_fact = test_facts_by_path.get(tf_path)
        if tf_fact is not None:
            spans = _extract_relevant_test_spans(
                tf_fact.text_lines,
                rel_path=tf_path,
                target_tokens=test_target_tokens,
                max_lines=DEFAULT_MAX_TEST_EXCERPT_LINES,
            )
            added_any = False
            for st, en, fn_name in spans:
                ok = add_file_excerpt(
                    rel_path=tf_path,
                    line_start=st,
                    line_end=en,
                    symbol_name=fn_name,
                    evidence_type="test_assertion",
                    source_ref="impact_analysis.json",
                    is_test=True,
                    is_critical=False,
                    exact_bounds=True,
                )
                added_any = added_any or ok
            if not added_any and tf_path not in used_test_files and len(used_test_files) >= max_test_files:
                continue
        else:
            add_file_excerpt(
                rel_path=tf_path,
                line_start=1,
                line_end=DEFAULT_MAX_TEST_EXCERPT_LINES,
                symbol_name=None,
                evidence_type="test_assertion",
                source_ref="impact_analysis.json",
                is_test=True,
                is_critical=False,
                exact_bounds=True,
            )

    # Build deduplicated API signatures across retrieved source symbols
    all_sig_syms = [*core_syms]
    for s in facts.symbols:
        if (s.relative_path, s.lineno) in seen_sym_keys and s not in all_sig_syms:
            all_sig_syms.append(s)

    # Deduplicate API signatures: omit signatures whose full definition window is already shown verbatim in evidence_items
    def _sig_covered_verbatim(rel_path: str, lineno: int, end_lineno: int) -> bool:
        for ev in evidence_items:
            if (
                ev.file_path == rel_path
                and ev.line_start is not None
                and ev.line_end is not None
                and ev.line_start <= lineno
                and ev.line_end >= min(end_lineno, lineno + 12)
            ):
                return True
        return False

    api_signatures: list[str] = []
    seen_sigs: set[str] = set()
    for sym in all_sig_syms[:20]:
        if _sig_covered_verbatim(sym.relative_path, sym.lineno, sym.end_lineno):
            continue
        params_txt = ", ".join([*sym.params, *sym.kwonly_params])
        sig = f"{sym.module_name}.{sym.qualname}({params_txt}) [{sym.relative_path}:{sym.lineno}-{sym.end_lineno}]"
        if sig not in seen_sigs:
            seen_sigs.add(sig)
            api_signatures.append(sig)

    compat_constraints = sorted(
        {
            *(f"{r.severity}:{r.risk_category}: {r.description}" for r in feas.compatibility_risks),
            *feas.platform_constraints,
            *req.explicit_constraints,
        }
    )
    assessment_constraints = sorted(
        {
            *(f"testability_note: {n}" for n in feas.testability.notes if n and n.strip()),
            *(f"feasibility_uncertainty: {u}" for u in feas.uncertainties if u and u.strip()),
            *(f"novelty_uncertainty: {u}" for u in nov.uncertainties if u and u.strip()),
            *(f"ambiguous_requirement: {a}" for a in req.ambiguous_requirements if a and a.strip()),
            *(f"unresolved_design_choice: {u}" for u in req.unresolved_design_choices if u and u.strip()),
            *(
                [f"scope_refinement: {verified.decision.proposed_scope_refinement}"]
                if verified.decision.proposed_scope_refinement
                else []
            ),
            *(
                [f"feasibility_rationale: {feas.rationale}"]
                if feas.rationale and feas.rationale.strip()
                else []
            ),
            *(
                [f"novelty_rationale: {nov.rationale}"]
                if nov.rationale and nov.rationale.strip()
                else []
            ),
        }
    )

    # Order unresolved_calls so calls inside retrieved source files come first
    used_src_set = set(used_source_files)
    prioritized_unresolved = sorted(
        unresolved_calls,
        key=lambda item: (0 if item.split(":", 1)[0] in used_src_set else 1, item),
    )[:40]

    context_payload = {
        "candidate_id": req.candidate_id,
        "task_id": task_id,
        "baseline_head_sha": verified.baseline_head_sha,
        "prompt_version": PROMPT_VERSION,
        "issue_title": raw_issue_title,
        "issue_body": raw_issue_body,
        "evidence": [
            {
                "evidence_id": e.evidence_id,
                "file_path": e.file_path,
                "line_start": e.line_start,
                "line_end": e.line_end,
                "excerpt_fingerprint": e.excerpt_fingerprint,
            }
            for e in evidence_items
        ],
        "api_signatures": api_signatures,
        "compatibility_constraints": compat_constraints,
        "assessment_constraints": assessment_constraints,
        "unresolved_calls": prioritized_unresolved,
        "clause_fingerprints": [cl.provenance_fingerprint for cl in verified.stable_contract_clauses],
        "human_decision_fingerprint": verified.human_decision_fingerprint,
        "human_decision_schema_version": verified.human_decision_schema_version,
    }
    ctx_fp = compute_sha256_canonical(context_payload)

    return GenerationContextBundle(
        candidate_id=req.candidate_id,
        task_id=task_id,
        owner=req.owner,
        repo=req.repo,
        baseline_head_sha=verified.baseline_head_sha,
        prompt_version=PROMPT_VERSION,
        context_fingerprint=ctx_fp,
        max_chars=max_chars,
        max_source_files=max_source_files,
        max_test_files=max_test_files,
        max_prompt_chars=max_prompt_chars,
        max_request_bytes=max_request_bytes,
        total_context_chars=total_chars,
        original_issue_number=req.issue_number,
        original_issue_title=raw_issue_title,
        original_issue_body=raw_issue_body,
        original_issue_url=raw_issue_url,
        issue_labels=list(req.labels),
        evidence_items=evidence_items,
        truncated_items=truncated,
        unresolved_calls=prioritized_unresolved,
        has_critical_omissions=has_critical_omissions,
        api_signatures=api_signatures,
        compatibility_constraints=compat_constraints,
        assessment_constraints=assessment_constraints,
        human_approved_decisions=list(verified.human_decisions),
        stable_contract_clauses=list(verified.stable_contract_clauses),
        human_decision_fingerprint=verified.human_decision_fingerprint,
        human_decision_schema_version=verified.human_decision_schema_version,
    )
