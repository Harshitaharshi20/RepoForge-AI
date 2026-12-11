"""Repository-independent pyproject.toml and tracked-file layout discovery."""

from __future__ import annotations

import os
import tomllib
from pathlib import Path
from typing import Any
from typing import Literal

from repoforge.intel.errors import ConfigParseError
from repoforge.intel.git_inspector import has_symlink_or_junction_component
from repoforge.intel.models import DependencyGroup
from repoforge.intel.models import ProjectConfig

IGNORED_PACKAGE_DIRS = frozenset(
    {
        ".git",
        ".github",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        ".tox",
        ".venv",
        "__pycache__",
        "artifacts",
        "build",
        "dist",
        "docs",
        "examples",
        "reports",
        "scripts",
        "test",
        "tests",
        "venv",
    }
)


def _has_tracked_python_packages(
    root_rel: str,
    eligible_files: list[str],
) -> bool:
    """Return True if root_rel contains at least one tracked Python package (__init__.py)."""
    prefix = "" if root_rel == "." else f"{root_rel}/"
    for rel_path in eligible_files:
        if prefix and not rel_path.startswith(prefix):
            continue
        remainder = rel_path[len(prefix) :] if prefix else rel_path
        parts = remainder.split("/")
        if len(parts) == 2 and parts[1] == "__init__.py":
            pkg_dir = parts[0]
            if pkg_dir not in IGNORED_PACKAGE_DIRS and not pkg_dir.startswith("."):
                return True
    return False


def _has_tracked_files_under(dir_rel: str, eligible_files: list[str]) -> bool:
    """Return True if at least one eligible tracked file exists under dir_rel."""
    prefix = "" if dir_rel == "." else f"{dir_rel}/"
    return any(
        (not prefix or rel_path.startswith(prefix))
        for rel_path in eligible_files
    )


def _normalize_contained_rel_path(
    repo_root: Path,
    raw_path: str,
    *,
    field_name: str,
    warnings: list[str],
) -> str | None:
    """Normalize a config path relative to repo_root; reject paths outside repo_root."""
    cleaned = raw_path.strip().replace("\\", "/").rstrip("/")
    if not cleaned or cleaned == ".":
        return "."

    resolved_root = repo_root.resolve()
    raw_obj = Path(cleaned)
    if raw_obj.is_absolute():
        warnings.append(
            f"Rejected absolute configuration path '{raw_path}' in '{field_name}'."
        )
        return None

    lexical = Path(os.path.abspath(resolved_root / raw_obj))
    try:
        rel_lexical = lexical.relative_to(resolved_root).as_posix() or "."
    except ValueError:
        warnings.append(
            f"Rejected configuration path '{raw_path}' in '{field_name}': "
            "resolves outside repository root."
        )
        return None

    if rel_lexical != "." and has_symlink_or_junction_component(
        resolved_root, rel_lexical
    ):
        warnings.append(
            f"Rejected configuration path '{raw_path}' in '{field_name}': "
            "traverses a symlink or junction."
        )
        return None

    resolved_candidate = (resolved_root / rel_lexical).resolve()
    try:
        rel = resolved_candidate.relative_to(resolved_root).as_posix()
        return rel or "."
    except ValueError:
        warnings.append(
            f"Rejected configuration path '{raw_path}' in '{field_name}': "
            "resolves outside repository root."
        )
        return None


def _detect_source_roots_and_layout(
    repo_root: Path,
    tool_cfg: dict[str, Any],
    eligible_files: list[str],
    warnings: list[str],
) -> tuple[Literal["src", "flat", "unknown"], list[str]]:
    """Detect Python source roots from config hints and tracked files."""
    candidates: list[str] = []

    ruff_cfg = tool_cfg.get("ruff", {})
    if isinstance(ruff_cfg, dict) and isinstance(ruff_cfg.get("src"), list):
        for entry in ruff_cfg["src"]:
            if isinstance(entry, str):
                norm = _normalize_contained_rel_path(
                    repo_root, entry, field_name="tool.ruff.src", warnings=warnings
                )
                if norm is not None:
                    candidates.append(norm)

    setuptools_cfg = tool_cfg.get("setuptools", {})
    if isinstance(setuptools_cfg, dict):
        packages_cfg = setuptools_cfg.get("packages", {})
        if isinstance(packages_cfg, dict):
            find_cfg = packages_cfg.get("find", {})
            if isinstance(find_cfg, dict) and isinstance(find_cfg.get("where"), list):
                for entry in find_cfg["where"]:
                    if isinstance(entry, str):
                        norm = _normalize_contained_rel_path(
                            repo_root,
                            entry,
                            field_name="tool.setuptools.packages.find.where",
                            warnings=warnings,
                        )
                        if norm is not None:
                            candidates.append(norm)

    hatch_cfg = tool_cfg.get("hatch", {})
    if isinstance(hatch_cfg, dict):
        build_cfg = hatch_cfg.get("build", {})
        if isinstance(build_cfg, dict):
            targets_cfg = build_cfg.get("targets", {})
            if isinstance(targets_cfg, dict):
                wheel_cfg = targets_cfg.get("wheel", {})
                if isinstance(wheel_cfg, dict) and isinstance(
                    wheel_cfg.get("packages"), list
                ):
                    for pkg_path in wheel_cfg["packages"]:
                        if isinstance(pkg_path, str):
                            parent = Path(pkg_path).parent.as_posix()
                            norm = _normalize_contained_rel_path(
                                repo_root,
                                parent,
                                field_name="tool.hatch.build.targets.wheel.packages",
                                warnings=warnings,
                            )
                            if norm is not None:
                                candidates.append(norm)

    existing_candidates = sorted(
        {
            rel
            for rel in candidates
            if _has_tracked_python_packages(rel, eligible_files)
        }
    )
    if existing_candidates:
        layout: Literal["src", "flat", "unknown"] = (
            "src" if "src" in existing_candidates else "flat"
        )
        return layout, existing_candidates

    if _has_tracked_python_packages("src", eligible_files):
        return "src", ["src"]

    if _has_tracked_python_packages(".", eligible_files):
        return "flat", ["."]

    warnings.append(
        "No tracked Python package directories (__init__.py) detected under 'src/' or repository root."
    )
    return "unknown", []


def _detect_test_and_typing_paths(
    repo_root: Path,
    source_roots: list[str],
    tool_cfg: dict[str, Any],
    eligible_files: list[str],
    warnings: list[str],
) -> tuple[list[str], list[str], str | None, list[str]]:
    """Discover tracked test directories, typing-check paths, and pytest options."""
    pytest_cfg = tool_cfg.get("pytest", {}).get("ini_options", {})
    test_paths: list[str] = []
    pytest_addopts: str | None = None
    pytest_markers: list[str] = []

    if isinstance(pytest_cfg, dict):
        raw_testpaths = pytest_cfg.get("testpaths")
        if isinstance(raw_testpaths, list):
            for entry in raw_testpaths:
                if isinstance(entry, str):
                    norm = _normalize_contained_rel_path(
                        repo_root,
                        entry,
                        field_name="tool.pytest.ini_options.testpaths",
                        warnings=warnings,
                    )
                    if norm is not None and _has_tracked_files_under(
                        norm, eligible_files
                    ):
                        test_paths.append(norm)
        raw_addopts = pytest_cfg.get("addopts")
        if isinstance(raw_addopts, str):
            pytest_addopts = raw_addopts
        elif isinstance(raw_addopts, list):
            pytest_addopts = " ".join(str(item) for item in raw_addopts)
        raw_markers = pytest_cfg.get("markers")
        if isinstance(raw_markers, list):
            pytest_markers = sorted(str(item) for item in raw_markers)

    if not test_paths:
        for default_dir in ("tests", "test"):
            if _has_tracked_files_under(default_dir, eligible_files):
                test_paths.append(default_dir)

    typing_candidates: set[str] = set()
    source_root_set = set(source_roots)

    mypy_cfg = tool_cfg.get("mypy", {})
    if isinstance(mypy_cfg, dict):
        mypy_files = mypy_cfg.get("files")
        if isinstance(mypy_files, list):
            for entry in mypy_files:
                if isinstance(entry, str):
                    norm = _normalize_contained_rel_path(
                        repo_root,
                        entry,
                        field_name="tool.mypy.files",
                        warnings=warnings,
                    )
                    if (
                        norm is not None
                        and norm not in source_root_set
                        and _has_tracked_files_under(norm, eligible_files)
                    ):
                        typing_candidates.add(norm)

    pyright_cfg = tool_cfg.get("pyright", {})
    if isinstance(pyright_cfg, dict):
        pyright_include = pyright_cfg.get("include")
        if isinstance(pyright_include, list):
            for entry in pyright_include:
                if isinstance(entry, str):
                    norm = _normalize_contained_rel_path(
                        repo_root,
                        entry,
                        field_name="tool.pyright.include",
                        warnings=warnings,
                    )
                    if (
                        norm is not None
                        and norm not in source_root_set
                        and _has_tracked_files_under(norm, eligible_files)
                    ):
                        typing_candidates.add(norm)

    return (
        sorted(set(test_paths)),
        sorted(typing_candidates),
        pytest_addopts,
        pytest_markers,
    )


def parse_project_config(
    repo_root: Path,
    eligible_files: list[str],
) -> ProjectConfig:
    """Parse repository configuration from tracked pyproject.toml with safe fallbacks."""
    warnings: list[str] = []
    eligible_set = set(eligible_files)
    pyproject_path = repo_root / "pyproject.toml"

    if "pyproject.toml" not in eligible_set:
        if pyproject_path.exists() or pyproject_path.is_symlink():
            warnings.append(
                "Skipped untracked, ignored, or symlinked 'pyproject.toml'; "
                "using tracked-file directory heuristics."
            )
        else:
            warnings.append(
                "No tracked pyproject.toml found; using directory heuristics for source and test discovery."
            )
        layout, source_roots = _detect_source_roots_and_layout(
            repo_root, {}, eligible_files, warnings
        )
        test_paths, typing_paths, _, _ = _detect_test_and_typing_paths(
            repo_root, source_roots, {}, eligible_files, warnings
        )
        return ProjectConfig(
            config_found=False,
            config_file=None,
            name=repo_root.name,
            layout=layout,
            source_roots=source_roots,
            test_paths=test_paths,
            typing_paths=typing_paths,
            warnings=sorted(set(warnings)),
        )

    try:
        raw_bytes = pyproject_path.read_bytes()
        data = tomllib.loads(raw_bytes.decode("utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        raise ConfigParseError(
            f"Failed to parse '{pyproject_path}': {exc}"
        ) from exc

    project_tbl = data.get("project", {})
    if not isinstance(project_tbl, dict):
        project_tbl = {}
    build_tbl = data.get("build-system", {})
    if not isinstance(build_tbl, dict):
        build_tbl = {}
    tool_tbl = data.get("tool", {})
    if not isinstance(tool_tbl, dict):
        tool_tbl = {}

    runtime_deps = sorted(
        str(item)
        for item in project_tbl.get("dependencies", [])
        if isinstance(project_tbl.get("dependencies"), list)
    )

    dep_groups: list[DependencyGroup] = []
    raw_groups = data.get("dependency-groups", {})
    if isinstance(raw_groups, dict):
        for group_name in sorted(raw_groups):
            items = raw_groups[group_name]
            if isinstance(items, list):
                dep_groups.append(
                    DependencyGroup(
                        name=str(group_name),
                        dependencies=sorted(str(item) for item in items),
                    )
                )

    optional_deps = project_tbl.get("optional-dependencies", {})
    if isinstance(optional_deps, dict):
        for group_name in sorted(optional_deps):
            items = optional_deps[group_name]
            if isinstance(items, list):
                dep_groups.append(
                    DependencyGroup(
                        name=f"optional:{group_name}",
                        dependencies=sorted(str(item) for item in items),
                    )
                )

    layout, source_roots = _detect_source_roots_and_layout(
        repo_root, tool_tbl, eligible_files, warnings
    )
    test_paths, typing_paths, pytest_addopts, pytest_markers = (
        _detect_test_and_typing_paths(
            repo_root, source_roots, tool_tbl, eligible_files, warnings
        )
    )

    mypy_cfg = tool_tbl.get("mypy", {})
    ruff_cfg = tool_tbl.get("ruff", {})

    return ProjectConfig(
        config_found=True,
        config_file="pyproject.toml",
        name=project_tbl.get("name") or repo_root.name,
        version=project_tbl.get("version"),
        description=project_tbl.get("description"),
        requires_python=project_tbl.get("requires-python"),
        build_backend=build_tbl.get("build-backend"),
        layout=layout,
        source_roots=source_roots,
        test_paths=test_paths,
        typing_paths=typing_paths,
        runtime_dependencies=runtime_deps,
        dependency_groups=dep_groups,
        pytest_addopts=pytest_addopts,
        pytest_markers=pytest_markers,
        mypy_config=mypy_cfg if isinstance(mypy_cfg, dict) else {},
        ruff_config=ruff_cfg if isinstance(ruff_cfg, dict) else {},
        warnings=sorted(set(warnings)),
    )
