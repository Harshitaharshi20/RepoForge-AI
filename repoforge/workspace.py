"""Provision disposable copies of verified, tracked baseline files."""

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path, PurePosixPath
import re
from tempfile import TemporaryDirectory

from repoforge.intel.errors import RepoForgeError
from repoforge.intel.git_inspector import (
    capture_git_snapshot,
    compare_git_snapshots,
    enforce_clean_baseline,
    enforce_integrity,
    is_safe_tracked_regular_file,
)
from repoforge.intel.models import GitStateSnapshot
from repoforge.intel.output_guard import is_reparse_or_symlink, validate_single_output_path


def safe_relative_path(value: str) -> PurePosixPath:
    parts = value.split("/")
    if any(
        not re.fullmatch(r"[A-Za-z0-9_.-]+", part)
        or part in {".", ".."}
        or part.endswith(".")
        or part.casefold() == ".git"
        or re.fullmatch(r"(?i:con|prn|aux|nul|com[0-9]|lpt[0-9])", part.split(".")[0])
        for part in parts
    ):
        raise RepoForgeError(f"Unsafe repository-relative path: {value!r}")
    return PurePosixPath(value)


def _write_test_additions(
    checkout: Path,
    additions: Mapping[str, bytes],
    test_roots: set[PurePosixPath],
) -> None:
    """Apply only structured test additions. No external diff is interpreted."""
    destinations = []
    seen = set()
    for name, content in sorted(additions.items()):
        path = safe_relative_path(name)
        if (
            not any(root in path.parents for root in test_roots)
            or not path.name.startswith("test_")
            or path.suffix != ".py"
            or name.casefold() in seen
        ):
            raise RepoForgeError(f"Expected a unique new pytest file inside an indexed test root: {name!r}")
        destination = checkout.joinpath(*path.parts)
        parents = (checkout.joinpath(*parent.parts) for parent in path.parents)
        if destination.exists() or is_reparse_or_symlink(destination) or any(
            is_reparse_or_symlink(parent) or (parent.exists() and not parent.is_dir())
            for parent in parents
        ):
            raise RepoForgeError(f"Test addition collides with an existing or unsafe path: {name!r}")
        destinations.append((destination, content))
        seen.add(name.casefold())
    for destination, content in destinations:
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("xb") as stream:
            stream.write(content)


@contextmanager
def provision_workspace(
    repo: Path,
    baseline: GitStateSnapshot,
    modes: Mapping[str, str],
    *,
    workspace_root: Path,
    additions: Mapping[str, bytes],
    test_roots: set[PurePosixPath],
) -> Iterator[Path]:
    """Yield an owned copy with no Git metadata, then discard it on exit."""
    repo = repo.resolve(strict=True)
    current, current_modes = capture_git_snapshot(repo)
    enforce_clean_baseline(current, baseline.head_sha)
    enforce_integrity(compare_git_snapshots(baseline, current))
    if current_modes != modes:
        raise RepoForgeError("Target tracked modes changed before provisioning.")
    parent = validate_single_output_path(
        workspace_root / "artifacts" / "workspaces" / "workspace.json",
        kind="json",
        repo_root=repo,
        workspace_root=workspace_root,
    ).parent
    parent.mkdir(parents=True, exist_ok=True)
    try:
        with TemporaryDirectory(prefix="repoforge-", dir=parent) as folder:
            checkout = Path(folder)
            for name, mode in sorted(modes.items()):
                path = safe_relative_path(name)
                safe, reason = is_safe_tracked_regular_file(repo, name, mode)
                if not safe:
                    raise RepoForgeError(f"Cannot provision tracked file {name!r}: {reason}")
                data = (repo / name).read_bytes()
                if sha256(data).hexdigest() != baseline.file_hashes[name]:
                    raise RepoForgeError(f"Baseline changed while copying {name!r}")
                destination = checkout.joinpath(*path.parts)
                destination.parent.mkdir(parents=True, exist_ok=True)
                with destination.open("xb") as stream:
                    stream.write(data)
                if mode == "100755":
                    destination.chmod(0o755)
            _write_test_additions(checkout, additions, test_roots)
            yield checkout
    finally:
        after, after_modes = capture_git_snapshot(repo)
        enforce_integrity(compare_git_snapshots(baseline, after))
        if after_modes != modes:
            raise RepoForgeError("Target tracked modes changed during provisioning.")
