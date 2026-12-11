"""Read-only Git provenance, clean-baseline enforcement, and SHA-256 integrity checks."""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
from pathlib import Path

from repoforge.intel.errors import GitCommandError
from repoforge.intel.errors import IntegrityViolationError
from repoforge.intel.errors import InvalidRepoPathError
from repoforge.intel.models import GitStateSnapshot
from repoforge.intel.models import IntegrityDiff
from repoforge.intel.models import IntegrityVerification
from repoforge.intel.models import SymlinkMetadata
from repoforge.intel.output_guard import is_reparse_or_symlink

_HASH_CHUNK_SIZE = 65536
_DEFAULT_GIT_TIMEOUT = 30.0
_SHA40_RE = re.compile(r"^[0-9a-f]{40}$")
_GIT_INHERITED_ENV_VARS = frozenset(
    {
        "GIT_DIR",
        "GIT_WORK_TREE",
        "GIT_INDEX_FILE",
        "GIT_OBJECT_DIRECTORY",
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        "GIT_COMMON_DIR",
        "GIT_NAMESPACE",
        "GIT_PREFIX",
    }
)


def _sanitized_git_env() -> dict[str, str]:
    """Return environment without inherited Git repository override variables."""
    return {
        key: value
        for key, value in os.environ.items()
        if key not in _GIT_INHERITED_ENV_VARS
    }


def _run_git(
    repo_root: Path,
    args: list[str],
    *,
    timeout: float = _DEFAULT_GIT_TIMEOUT,
) -> bytes:
    """Execute a read-only git command inside repo_root and return raw stdout."""
    cmd = ["git", "--no-optional-locks", "-C", str(repo_root), *args]
    try:
        completed = subprocess.run(
            cmd,
            capture_output=True,
            check=False,
            env=_sanitized_git_env(),
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise GitCommandError(
            f"Git command timed out after {timeout:.1f}s ({' '.join(args)}) in '{repo_root}'."
        ) from exc
    except FileNotFoundError as exc:
        raise GitCommandError(
            "Git executable not found on PATH; cannot verify repository state."
        ) from exc
    except OSError as exc:
        raise GitCommandError(
            f"Failed to invoke Git for '{repo_root}': {exc}"
        ) from exc

    if completed.returncode != 0:
        stderr = completed.stderr.decode("utf-8", errors="replace").strip()
        detail = stderr or f"exit code {completed.returncode}"
        raise GitCommandError(
            f"Git command failed ({' '.join(args)}) in '{repo_root}': {detail}"
        )
    return completed.stdout


def has_symlink_or_junction_component(repo_root: Path, rel_path: str) -> bool:
    """Return True if any path component under repo_root is a symlink or junction."""
    cur = repo_root
    for part in Path(rel_path).parts:
        cur = cur / part
        if is_reparse_or_symlink(cur):
            return True
    return False


def _hash_regular_file_sha256(path: Path) -> str:
    """Compute SHA-256 hex digest of a non-symlink regular file."""
    if not path.exists() or not path.is_file():
        return "__MISSING__"
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(_HASH_CHUNK_SIZE)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _inspect_tracked_entry(
    resolved_root: Path,
    rel_path: str,
    git_mode: str,
) -> tuple[str, SymlinkMetadata | None]:
    """Hash a tracked path safely without following symlinks to external targets."""
    full_path = resolved_root / rel_path

    # Verify path stays lexically inside resolved_root.
    try:
        full_abs = Path(os.path.abspath(full_path))
        full_abs.relative_to(resolved_root)
    except ValueError:
        return "__OUTSIDE_ROOT__", None

    # Check intermediate parent components for symlinks/junctions before touching leaf.
    parent_rel = Path(rel_path).parent
    if str(parent_rel) != "." and has_symlink_or_junction_component(
        resolved_root, parent_rel.as_posix()
    ):
        return (
            "__SYMLINK_ANCESTOR__",
            SymlinkMetadata(
                relative_path=rel_path,
                git_mode=git_mode,
                os_is_symlink=False,
                target=None,
                is_broken=False,
            ),
        )

    if git_mode == "160000":
        return "__GITLINK__", None

    os_link = is_reparse_or_symlink(full_path)
    if git_mode == "120000" or os_link:
        if full_path.is_symlink():
            try:
                target = os.readlink(full_path)
                is_broken = not full_path.exists()
                digest = hashlib.sha256(
                    b"symlink:" + target.encode("utf-8", errors="surrogateescape")
                ).hexdigest()
            except OSError:
                target = None
                is_broken = True
                digest = "__SYMLINK_UNREADABLE__"
            return (
                digest,
                SymlinkMetadata(
                    relative_path=rel_path,
                    git_mode=git_mode,
                    os_is_symlink=True,
                    target=target,
                    is_broken=is_broken,
                ),
            )

        if os_link:
            # Windows junction or non-symlink reparse point.
            target = None
            try:
                target = os.readlink(full_path)
            except OSError:
                target = None
            digest = hashlib.sha256(
                b"junction:" + (target or "").encode("utf-8", errors="surrogateescape")
            ).hexdigest()
            return (
                digest,
                SymlinkMetadata(
                    relative_path=rel_path,
                    git_mode=git_mode,
                    os_is_symlink=True,
                    target=target,
                    is_broken=not full_path.exists(),
                ),
            )

        # Windows Git with core.symlinks=false checks out 120000 as a text stub file.
        if full_path.is_file():
            raw_bytes = full_path.read_bytes()
            target_text = raw_bytes.decode("utf-8", errors="replace").strip()
            digest = hashlib.sha256(b"git-symlink-stub:" + raw_bytes).hexdigest()
            return (
                digest,
                SymlinkMetadata(
                    relative_path=rel_path,
                    git_mode=git_mode,
                    os_is_symlink=False,
                    target=target_text,
                    is_broken=False,
                ),
            )

        return (
            "__MISSING__",
            SymlinkMetadata(
                relative_path=rel_path,
                git_mode=git_mode,
                os_is_symlink=False,
                target=None,
                is_broken=True,
            ),
        )

    return _hash_regular_file_sha256(full_path), None


def _parse_porcelain_z(raw: bytes) -> list[str]:
    """Parse NUL-delimited `git status --porcelain=v1 -z` output deterministically."""
    if not raw:
        return []
    tokens = raw.decode("utf-8", errors="replace").split("\0")
    entries: list[str] = []
    idx = 0
    while idx < len(tokens):
        token = tokens[idx]
        if not token:
            idx += 1
            continue
        status_code = token[:2]
        path_part = token[3:] if len(token) > 3 else ""
        if ("R" in status_code or "C" in status_code) and idx + 1 < len(tokens):
            orig_path = tokens[idx + 1]
            entries.append(f"{status_code} {orig_path} -> {path_part}")
            idx += 2
        else:
            entries.append(f"{status_code} {path_part}")
            idx += 1
    return sorted(entries)


def _parse_ls_files_stage_z(raw: bytes) -> dict[str, str]:
    """Parse `git ls-files -z --stage` into sorted `{rel_path: git_mode}`."""
    if not raw:
        return {}
    entries: dict[str, str] = {}
    for record in raw.decode("utf-8", errors="replace").split("\0"):
        if not record:
            continue
        meta, sep, path_part = record.partition("\t")
        if not sep or not path_part:
            continue
        mode = meta.split(" ", 1)[0]
        norm_path = path_part.replace("\\", "/")
        entries[norm_path] = mode
    return dict(sorted(entries.items()))


def normalize_expected_head(expected_head: str | None) -> str | None:
    """Normalize and validate an expected 40-character hexadecimal Git SHA."""
    if expected_head is None:
        return None
    normalized = expected_head.strip().lower()
    if not _SHA40_RE.fullmatch(normalized):
        raise IntegrityViolationError(
            f"Invalid expected HEAD SHA '{expected_head}': "
            "must be a 40-character hexadecimal commit SHA."
        )
    return normalized


def get_remote_url(
    repo_root: Path,
    remote_name: str = "origin",
    *,
    timeout: float = _DEFAULT_GIT_TIMEOUT,
) -> str:
    """Return the configured URL for a Git remote using read-only Git inspection."""
    resolved_root = validate_repo_directory(repo_root, timeout=timeout)
    raw = _run_git(
        resolved_root, ["remote", "get-url", remote_name], timeout=timeout
    )
    return raw.decode("utf-8", errors="replace").strip()


def validate_repo_directory(
    repo_root: Path,
    *,
    timeout: float = _DEFAULT_GIT_TIMEOUT,
) -> Path:
    """Validate that repo_root exists, is a directory, and is the Git worktree root."""
    if not repo_root.exists():
        raise InvalidRepoPathError(f"Repository path does not exist: '{repo_root}'")
    if not repo_root.is_dir():
        raise InvalidRepoPathError(
            f"Repository path is not a directory: '{repo_root}'"
        )

    resolved_root = repo_root.resolve()
    inside = _run_git(
        resolved_root, ["rev-parse", "--is-inside-work-tree"], timeout=timeout
    ).decode("utf-8", errors="replace").strip()
    if inside != "true":
        raise GitCommandError(
            f"Directory '{resolved_root}' is not inside a Git working tree."
        )

    toplevel_raw = _run_git(
        resolved_root, ["rev-parse", "--show-toplevel"], timeout=timeout
    ).decode("utf-8", errors="replace").strip()
    toplevel_resolved = Path(toplevel_raw).resolve()
    if toplevel_resolved != resolved_root:
        raise GitCommandError(
            f"Directory '{resolved_root}' is a subdirectory of Git worktree "
            f"'{toplevel_resolved}'; pass the repository root instead."
        )

    return resolved_root


def capture_git_snapshot(
    repo_root: Path,
    *,
    timeout: float = _DEFAULT_GIT_TIMEOUT,
) -> tuple[GitStateSnapshot, dict[str, str]]:
    """Capture HEAD, branch, status, tracked modes, and SHA-256 hashes safely."""
    resolved_root = validate_repo_directory(repo_root, timeout=timeout)

    head_sha = _run_git(resolved_root, ["rev-parse", "HEAD"], timeout=timeout).decode(
        "utf-8", errors="replace"
    ).strip().lower()
    branch = _run_git(
        resolved_root, ["rev-parse", "--abbrev-ref", "HEAD"], timeout=timeout
    ).decode("utf-8", errors="replace").strip()

    status_raw = _run_git(
        resolved_root,
        ["status", "--porcelain=v1", "-z", "--untracked-files=all"],
        timeout=timeout,
    )
    status_lines = _parse_porcelain_z(status_raw)

    stage_raw = _run_git(resolved_root, ["ls-files", "-z", "--stage"], timeout=timeout)
    tracked_modes = _parse_ls_files_stage_z(stage_raw)

    file_hashes: dict[str, str] = {}
    tracked_symlinks: list[SymlinkMetadata] = []

    for rel_path, git_mode in tracked_modes.items():
        digest, symlink_meta = _inspect_tracked_entry(resolved_root, rel_path, git_mode)
        file_hashes[rel_path] = digest
        if symlink_meta is not None:
            tracked_symlinks.append(symlink_meta)

    tracked_symlinks.sort(key=lambda item: item.relative_path)

    snapshot = GitStateSnapshot(
        head_sha=head_sha,
        branch=branch,
        is_dirty=bool(status_lines),
        status_lines=status_lines,
        tracked_file_count=len(tracked_modes),
        file_hashes=file_hashes,
        tracked_symlinks=tracked_symlinks,
    )
    return snapshot, tracked_modes


def enforce_clean_baseline(
    snapshot: GitStateSnapshot,
    expected_head: str | None = None,
) -> str | None:
    """Enforce expected HEAD and clean Git working tree before analysis."""
    normalized_expected = normalize_expected_head(expected_head)
    if normalized_expected is not None and snapshot.head_sha != normalized_expected:
        raise IntegrityViolationError(
            f"Baseline HEAD '{snapshot.head_sha}' did not match expected "
            f"'{normalized_expected}'."
        )

    if snapshot.is_dirty:
        preview = "; ".join(snapshot.status_lines[:5])
        extra = (
            f" (+{len(snapshot.status_lines) - 5} more)"
            if len(snapshot.status_lines) > 5
            else ""
        )
        raise IntegrityViolationError(
            "Clean baseline required: target repository has uncommitted or "
            f"untracked changes ({preview}{extra})."
        )

    return normalized_expected


def is_safe_tracked_regular_file(
    resolved_root: Path,
    rel_path: str,
    git_mode: str,
) -> tuple[bool, str | None]:
    """Check whether a tracked entry is a safe non-symlink file inside resolved_root."""
    if git_mode == "160000":
        return False, f"Skipped gitlink/submodule entry '{rel_path}'."
    if git_mode == "120000":
        return False, f"Skipped tracked symlink '{rel_path}' (git mode 120000)."
    if has_symlink_or_junction_component(resolved_root, rel_path):
        return (
            False,
            f"Skipped tracked path '{rel_path}' containing a symlink or junction.",
        )

    full_path = resolved_root / rel_path
    try:
        full_abs = Path(os.path.abspath(full_path))
        full_abs.relative_to(resolved_root)
    except ValueError:
        return False, f"Skipped tracked path '{rel_path}' outside repository root."

    if not full_path.is_file():
        return False, f"Skipped missing or non-regular tracked file '{rel_path}'."
    return True, None


def filter_eligible_tracked_files(
    resolved_root: Path,
    tracked_modes: dict[str, str],
) -> tuple[list[str], list[str]]:
    """Filter tracked manifest to safe regular files, returning sorted paths and warnings."""
    eligible: list[str] = []
    warnings: list[str] = []
    for rel_path in sorted(tracked_modes):
        ok, reason = is_safe_tracked_regular_file(
            resolved_root, rel_path, tracked_modes[rel_path]
        )
        if ok:
            eligible.append(rel_path)
        elif reason and (
            rel_path.endswith(".py") or rel_path == "pyproject.toml"
        ):
            warnings.append(reason)
    return eligible, warnings


def compare_git_snapshots(
    before: GitStateSnapshot,
    after: GitStateSnapshot,
    expected_head: str | None = None,
) -> IntegrityVerification:
    """Compare pre-analysis and post-analysis Git snapshots."""
    normalized_expected = normalize_expected_head(expected_head)

    before_paths = set(before.file_hashes)
    after_paths = set(after.file_hashes)

    added_tracked = sorted(after_paths - before_paths)
    removed_tracked = sorted(before_paths - after_paths)
    modified_files = sorted(
        path
        for path in (before_paths & after_paths)
        if before.file_hashes[path] != after.file_hashes[path]
    )

    head_changed = before.head_sha != after.head_sha
    status_changed = before.status_lines != after.status_lines

    diff = IntegrityDiff(
        head_changed=head_changed,
        status_changed=status_changed,
        added_tracked=added_tracked,
        removed_tracked=removed_tracked,
        modified_files=modified_files,
    )

    expected_head_matched: bool | None = None
    if normalized_expected is not None:
        expected_head_matched = (
            before.head_sha == normalized_expected
            and after.head_sha == normalized_expected
        )

    no_mutations = not (
        head_changed
        or status_changed
        or added_tracked
        or removed_tracked
        or modified_files
    )
    verified = (
        no_mutations
        and (expected_head_matched is not False)
        and (not before.is_dirty)
        and (not after.is_dirty)
    )

    if verified:
        note = (
            f"Verified clean read-only integrity: HEAD {after.head_sha} unchanged, "
            f"{after.tracked_file_count} tracked files SHA-256 identical before and after analysis."
        )
    else:
        reasons: list[str] = []
        if before.is_dirty or after.is_dirty:
            reasons.append("working tree is not clean")
        if expected_head_matched is False:
            reasons.append(
                f"HEAD '{after.head_sha}' did not match expected '{normalized_expected}'"
            )
        if head_changed:
            reasons.append(
                f"HEAD changed from '{before.head_sha}' to '{after.head_sha}'"
            )
        if status_changed:
            reasons.append("working-tree status changed during analysis")
        if modified_files:
            reasons.append(f"modified tracked files: {', '.join(modified_files)}")
        if added_tracked:
            reasons.append(f"added tracked files: {', '.join(added_tracked)}")
        if removed_tracked:
            reasons.append(f"removed tracked files: {', '.join(removed_tracked)}")
        note = "Integrity verification FAILED: " + "; ".join(reasons)

    return IntegrityVerification(
        verified=verified,
        expected_head=normalized_expected,
        expected_head_matched=expected_head_matched,
        before=before,
        after=after,
        diff=diff,
        note=note,
    )


def enforce_integrity(verification: IntegrityVerification) -> None:
    """Raise IntegrityViolationError if verification failed."""
    if not verification.verified:
        raise IntegrityViolationError(verification.note)
