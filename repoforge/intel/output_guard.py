"""Output destination validation and safe overwrite guards."""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
from typing import Literal
from typing import Sequence

from repoforge.intel.errors import UnsafeOutputPathError

_PROTECTED_FILES = (
    "reports/baseline.txt",
    "baseline.txt",
    ".gitignore",
    "AGENTS.md",
    "README.md",
    "CHANGELOG.md",
    "pyproject.toml",
)

_PROTECTED_DIRS = (
    "target",
    "repoforge",
    "tests",
    "docs",
    ".git",
    ".venv",
)

_APPROVED_OUTPUT_DIRS = (
    "artifacts",
    "reports",
)

_JSON_ENGINE_MARKER = "repoforge-intel-v1"
_MARKDOWN_REPORT_PREFIX = "# Repository Intelligence Report v1"


@dataclass(frozen=True)
class OutputDestinationSpec:
    """Validation specification for a generated output file."""

    path: Path
    label: str
    kind: Literal["json", "markdown"]
    expected_engines: tuple[str, ...] = (_JSON_ENGINE_MARKER,)
    expected_md_prefixes: tuple[str, ...] = (_MARKDOWN_REPORT_PREFIX,)


def is_reparse_or_symlink(path: Path) -> bool:
    """Return True if path is a symlink or Windows junction."""
    if path.is_symlink():
        return True
    is_junction = getattr(os.path, "isjunction", None)
    if callable(is_junction):
        try:
            return bool(is_junction(path))
        except OSError:
            return False
    return False


def resolve_path_safely(raw_path: Path, base_dir: Path | None = None) -> Path:
    """Resolve existing path components (including symlinks/junctions) cleanly."""
    anchor = (base_dir or Path.cwd()).resolve()
    candidate = raw_path if raw_path.is_absolute() else (anchor / raw_path)

    missing_parts: list[str] = []
    probe = candidate
    while not probe.exists() and not is_reparse_or_symlink(probe):
        parent = probe.parent
        if parent == probe:
            break
        missing_parts.append(probe.name)
        probe = parent

    resolved_base = Path(os.path.realpath(probe))
    for part in reversed(missing_parts):
        resolved_base = resolved_base / part
    return resolved_base


def _check_no_link_escape(
    raw_path: Path, label: str, base_dir: Path, repo_root: Path
) -> Path:
    """Reject destinations that are symlinks/junctions or traverse unsafe links."""
    anchor = base_dir.resolve()
    resolved_repo = repo_root.resolve()
    lexical = raw_path if raw_path.is_absolute() else (anchor / raw_path)
    lexical_abs = Path(os.path.abspath(lexical))

    if is_reparse_or_symlink(lexical_abs):
        raise UnsafeOutputPathError(
            f"Refusing {label} path '{raw_path}': destination itself is a symlink or junction."
        )

    # Determine which path components to inspect for symlink/junction traversal:
    # - Inside workspace: inspect every component strictly below workspace root.
    # - Outside workspace (e.g. custom tmp_path): inspect components below the
    #   longest non-system prefix, and always block any link pointing into workspace/repo.
    if _is_within(lexical_abs, anchor):
        rel_parts = lexical_abs.relative_to(anchor).parts
        cur = anchor
        for part in rel_parts:
            cur = cur / part
            if is_reparse_or_symlink(cur):
                resolved_target = Path(os.path.realpath(cur))
                raise UnsafeOutputPathError(
                    f"Refusing {label} path '{raw_path}': traverses symlink/junction "
                    f"'{cur}' -> '{resolved_target}'."
                )
    else:
        probe = lexical_abs.parent
        while True:
            if (probe.exists() or is_reparse_or_symlink(probe)) and is_reparse_or_symlink(probe):
                resolved_target = Path(os.path.realpath(probe))
                if _is_within(resolved_target, anchor) or _is_within(
                    resolved_target, resolved_repo
                ):
                    raise UnsafeOutputPathError(
                        f"Refusing {label} path '{raw_path}': traverses symlink/junction "
                        f"'{probe}' -> '{resolved_target}'."
                    )
            parent = probe.parent
            if parent == probe:
                break
            probe = parent

    return resolve_path_safely(raw_path, base_dir=anchor)


def _is_within(path: Path, directory: Path) -> bool:
    try:
        path.relative_to(directory)
        return True
    except ValueError:
        return False


def _is_existing_repoforge_artifact(
    dest: Path,
    kind: Literal["json", "markdown"],
    *,
    expected_engines: tuple[str, ...] = (_JSON_ENGINE_MARKER,),
    expected_md_prefixes: tuple[str, ...] = (_MARKDOWN_REPORT_PREFIX,),
) -> bool:
    """Return True if an existing file is a recognized RepoForge output."""
    try:
        if kind == "json":
            data = json.loads(dest.read_text(encoding="utf-8"))
            return isinstance(data, dict) and data.get("engine") in expected_engines
        text = dest.read_text(encoding="utf-8").lstrip()
        return any(text.startswith(prefix) for prefix in expected_md_prefixes)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return False


def validate_single_output_path(
    raw_path: Path,
    *,
    kind: Literal["json", "markdown"],
    repo_root: Path,
    workspace_root: Path,
    allow_custom_output_dir: bool = False,
    label: str | None = None,
    expected_engines: tuple[str, ...] = (_JSON_ENGINE_MARKER,),
    expected_md_prefixes: tuple[str, ...] = (_MARKDOWN_REPORT_PREFIX,),
) -> Path:
    """Validate an output path against target, protected, and overwrite rules."""
    resolved_label = label or ("JSON index" if kind == "json" else "Markdown report")
    resolved_workspace = workspace_root.resolve()
    resolved_repo = repo_root.resolve()
    resolved_dest = _check_no_link_escape(
        raw_path, resolved_label, resolved_workspace, resolved_repo
    )

    # 1. Reject inside target repository.
    if _is_within(resolved_dest, resolved_repo):
        raise UnsafeOutputPathError(
            f"Refusing {resolved_label} path '{raw_path}': resolved path '{resolved_dest}' "
            f"is inside target repository '{resolved_repo}'."
        )

    # 2. Reject protected directories inside workspace (including target/ and docs/).
    for dir_name in _PROTECTED_DIRS:
        protected_dir = (resolved_workspace / dir_name).resolve()
        if _is_within(resolved_dest, protected_dir):
            raise UnsafeOutputPathError(
                f"Refusing {resolved_label} path '{raw_path}': '{resolved_dest}' lies inside "
                f"protected workspace directory '{dir_name}/'."
            )

    # 3. Reject protected workspace files.
    for rel_file in _PROTECTED_FILES:
        protected_file = (resolved_workspace / rel_file).resolve()
        if resolved_dest == protected_file:
            raise UnsafeOutputPathError(
                f"Refusing {resolved_label} path '{raw_path}': '{rel_file}' is a protected workspace file."
            )

    # 4. Restrict to approved output directories by default.
    if not allow_custom_output_dir:
        approved = [
            (resolved_workspace / d).resolve() for d in _APPROVED_OUTPUT_DIRS
        ]
        if not any(_is_within(resolved_dest, root) for root in approved):
            raise UnsafeOutputPathError(
                f"Refusing {resolved_label} path '{raw_path}': output must reside inside "
                "approved workspace directories ('artifacts/' or 'reports/'), "
                "or pass --allow-custom-output-dir."
            )

    # 5. Reject directories and unrelated existing files.
    if resolved_dest.exists():
        if resolved_dest.is_dir():
            raise UnsafeOutputPathError(
                f"Refusing {resolved_label} path '{raw_path}': destination is an existing directory."
            )
        if not _is_existing_repoforge_artifact(
            resolved_dest,
            kind,
            expected_engines=expected_engines,
            expected_md_prefixes=expected_md_prefixes,
        ):
            raise UnsafeOutputPathError(
                f"Refusing to overwrite unrelated existing file '{resolved_dest}'; "
                "only existing RepoForge outputs may be regenerated in place."
            )

    return resolved_dest


def validate_output_path_set(
    specs: Sequence[OutputDestinationSpec],
    *,
    repo_root: Path,
    workspace_root: Path | None = None,
    allow_custom_output_dir: bool = False,
    protected_input_paths: Sequence[Path] = (),
) -> list[Path]:
    """Validate a set of output destinations, distinctness, and input-file protection."""
    ws = (workspace_root or Path.cwd()).resolve()
    resolved_inputs = {
        resolve_path_safely(Path(inp), base_dir=ws): Path(inp)
        for inp in protected_input_paths
    }
    resolved_paths: list[Path] = []
    seen: dict[Path, str] = {}

    for spec in specs:
        candidate_resolved = resolve_path_safely(spec.path, base_dir=ws)
        if candidate_resolved in resolved_inputs:
            raise UnsafeOutputPathError(
                f"Refusing {spec.label} path '{spec.path}': cannot overwrite input "
                f"file '{resolved_inputs[candidate_resolved]}'."
            )
        resolved = validate_single_output_path(
            spec.path,
            kind=spec.kind,
            repo_root=repo_root,
            workspace_root=ws,
            allow_custom_output_dir=allow_custom_output_dir,
            label=spec.label,
            expected_engines=spec.expected_engines,
            expected_md_prefixes=spec.expected_md_prefixes,
        )
        if resolved in seen:
            raise UnsafeOutputPathError(
                f"Refusing identical output destinations for {seen[resolved]} and "
                f"{spec.label}: '{resolved}'."
            )
        seen[resolved] = spec.label
        resolved_paths.append(resolved)

    return resolved_paths


def validate_output_destinations(
    *,
    out_path: Path,
    report_path: Path,
    repo_root: Path,
    workspace_root: Path | None = None,
    allow_custom_output_dir: bool = False,
) -> tuple[Path, Path]:
    """Validate both JSON and Markdown output destinations before analysis."""
    ws = (workspace_root or Path.cwd()).resolve()
    resolved_out = validate_single_output_path(
        out_path,
        kind="json",
        repo_root=repo_root,
        workspace_root=ws,
        allow_custom_output_dir=allow_custom_output_dir,
    )
    resolved_report = validate_single_output_path(
        report_path,
        kind="markdown",
        repo_root=repo_root,
        workspace_root=ws,
        allow_custom_output_dir=allow_custom_output_dir,
    )

    if resolved_out == resolved_report:
        raise UnsafeOutputPathError(
            f"Refusing identical JSON and Markdown output destination: '{resolved_out}'."
        )

    return resolved_out, resolved_report
