"""Apply reviewed offline reference edits to an owned baseline copy."""

import ast
from collections import Counter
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


class ReferenceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    authored_by: str = Field(min_length=1)
    method: Literal["offline_authored_replacement"]
    independent_agent_separation: bool
    edits: list[ReferenceEdit] = Field(min_length=1)


def _function(tree, name):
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


def replace_function_body(source: str, edit: ReferenceEdit) -> str:
    """Check a unique whole-line edit inside a function body and preserve its API."""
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
    if changed == source:
        raise RepoForgeError("Reference edit makes no change.")
    new_tree = ast.parse(changed)
    compile(new_tree, edit.path, "exec")
    new_function = _function(new_tree, edit.function)
    if _imports(new_tree) - _imports(tree):
        raise RepoForgeError("Reference introduces new imports.")
    if ast.get_docstring(function) != ast.get_docstring(new_function):
        raise RepoForgeError("Reference alters the function docstring.")
    function.body = [ast.Pass()]
    new_function.body = [ast.Pass()]
    if ast.dump(tree) != ast.dump(new_tree):
        raise RepoForgeError("Reference alters a signature or code outside the approved function body.")
    return changed


def apply_reference(
    checkout: Path, edits: list[ReferenceEdit], scope: set[tuple[str, str]],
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
        changes[edit.path] = replace_function_body(source, edit)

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
