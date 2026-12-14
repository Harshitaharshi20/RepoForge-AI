"""Apply reviewed offline reference edits to an owned baseline copy."""

import ast
from collections import Counter
from collections.abc import Set
from difflib import unified_diff
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from repoforge.intel.errors import RepoForgeError
from repoforge.intel.output_guard import is_reparse_or_symlink
from repoforge.workspace import safe_relative_path


class ReferenceEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str
    function: str
    before: str = Field(min_length=1)
    after: str = Field(min_length=1)
    keyword_only_flag: str | None = Field(default=None, pattern=r"^[A-Za-z_][A-Za-z_0-9]*$")
    keyword_only_flag_default: bool = False


class ReferenceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    authored_by: str = Field(min_length=1)
    method: Literal["offline_authored_replacement"]
    independent_agent_separation: bool
    edits: list[ReferenceEdit] = Field(min_length=1)


def _function(tree, name):
    *parents, name = name.split(".")
    for parent in parents:
        classes = [node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == parent]
        if len(classes) != 1:
            raise RepoForgeError(f"Expected one baseline class named {parent!r}.")
        tree = classes[0]
    matches = [
        node for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name
    ]
    if len(matches) != 1:
        raise RepoForgeError(f"Expected one baseline function named {name!r}.")
    return matches[0]


def _imports(tree):
    return Counter(
        ast.dump(node) for node in ast.walk(tree)
        if isinstance(node, (ast.Import, ast.ImportFrom))
    )


def replace_function_body(
    source: str,
    edit: ReferenceEdit,
    *,
    allowed_flag: str | None = None,
    allowed_flag_default: bool = False,
) -> str:
    """Check a unique body edit and allow only an authorized constructor flag."""
    tree = ast.parse(source)
    function = _function(tree, edit.function)
    lines = source.splitlines(keepends=True)
    start, end = function.body[0].lineno - 1, function.end_lineno
    body = "".join(lines[start:end])
    if (
        not edit.before.endswith("\n") or not edit.after.endswith("\n")
        or "\r" in edit.before or "\r" in edit.after
        or body.count(edit.before) != 1 or body.find(edit.before) not in {
            0, *(i + 1 for i, char in enumerate(body) if char == "\n")
        }
    ):
        raise RepoForgeError(f"Edit must match a unique whole-line region in {edit.function!r}.")
    changed = "".join(lines[:start]) + body.replace(edit.before, edit.after) + "".join(lines[end:])
    flag = edit.keyword_only_flag
    if flag is not None:
        if (
            flag != allowed_flag
            or edit.keyword_only_flag_default != allowed_flag_default
            or not edit.function.endswith(".__init__")
        ):
            raise RepoForgeError("Reference flag is outside the approved constructor scope.")
        args = function.args
        if args.kwarg is not None:
            insertion = args.kwarg.lineno - 1
        else:
            insertion = start - 1
        if insertion <= function.lineno - 1:
            raise RepoForgeError("Reference constructor flag requires a multiline signature.")
        indent = " " * (function.col_offset + 4)
        separator = f"{indent}*,\n" if not args.kwonlyargs and args.vararg is None else ""
        default_literal = "True" if allowed_flag_default else "False"
        changed_lines = changed.splitlines(keepends=True)
        changed_lines.insert(insertion, f"{separator}{indent}{flag}: bool = {default_literal},\n")
        changed = "".join(changed_lines)
    if changed == source:
        raise RepoForgeError("Reference edit makes no change.")
    new_tree = ast.parse(changed)
    compile(new_tree, edit.path, "exec")
    new_function = _function(new_tree, edit.function)
    if _imports(new_tree) - _imports(tree):
        raise RepoForgeError("Reference introduces new imports.")
    if ast.get_docstring(function) != ast.get_docstring(new_function):
        raise RepoForgeError("Reference alters the function docstring.")
    if flag is not None:
        function.args.kwonlyargs.append(ast.arg(arg=flag, annotation=ast.Name(id="bool", ctx=ast.Load())))
        function.args.kw_defaults.append(ast.Constant(value=allowed_flag_default))
    function.body = [ast.Pass()]
    new_function.body = [ast.Pass()]
    if ast.dump(tree) != ast.dump(new_tree):
        raise RepoForgeError("Reference alters a signature or code outside the approved function body.")
    return changed


def apply_reference(
    checkout: Path, edits: list[ReferenceEdit], scope: set[tuple[str, str]],
    *, authorized_flag_scopes: Set[str] = frozenset(),
) -> str:
    """Apply validated edits in an owned workspace and export their canonical LF diff."""
    originals = {}
    changes = {}
    endings = {}
    for edit in edits:
        path = safe_relative_path(edit.path)
        if path.suffix != ".py" or (edit.path, edit.function) not in scope:
            raise RepoForgeError(f"Reference edit outside approved source scope: {edit.path}::{edit.function}")
        file = checkout.joinpath(*path.parts)
        if any(is_reparse_or_symlink(checkout.joinpath(*part.parts))
               for part in (path, *path.parents)) or not file.is_file():
            raise RepoForgeError(f"Unsafe reference source: {edit.path}")
        if edit.path not in originals:
            raw = file.read_bytes()
            originals[edit.path] = raw.decode("utf-8").replace("\r\n", "\n")
            endings[edit.path] = "\r\n" if b"\r\n" in raw else "\n"
            if originals[edit.path].replace("\n", endings[edit.path]).encode("utf-8") != raw:
                raise RepoForgeError(f"Reference source has mixed line endings: {edit.path}")
        source = changes.get(edit.path, originals[edit.path])
        default_literal = "True" if edit.keyword_only_flag_default else "False"
        permission = f"{edit.path}::{edit.function} accepts keyword-only {edit.keyword_only_flag}: bool = {default_literal}."
        changes[edit.path] = replace_function_body(
            source,
            edit,
            allowed_flag=edit.keyword_only_flag if permission in authorized_flag_scopes else None,
            allowed_flag_default=edit.keyword_only_flag_default,
        )

    sections = []
    for name, changed in sorted(changes.items()):
        before = originals[name]
        if before == changed:
            raise RepoForgeError(f"Reference edits cancel out in {name}.")
        sections.append(f"diff --git a/{name} b/{name}\n" + "".join(unified_diff(
            before.splitlines(keepends=True), changed.splitlines(keepends=True),
            fromfile=f"a/{name}", tofile=f"b/{name}",
        )))
        (checkout / name).write_bytes(changed.replace("\n", endings[name]).encode("utf-8"))
    return "".join(sections)
