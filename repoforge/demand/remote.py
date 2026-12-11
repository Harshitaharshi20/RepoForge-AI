"""GitHub repository owner/name resolution from Git remotes."""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlparse

from repoforge.demand.errors import RemoteResolutionError
from repoforge.intel.errors import GitCommandError
from repoforge.intel.git_inspector import get_remote_url

_OWNER_REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_SCP_SSH_RE = re.compile(
    r"^(?:[A-Za-z0-9_.-]+@)?github\.com:(?P<owner>[A-Za-z0-9_.-]+)/(?P<repo>[A-Za-z0-9_.-]+?)(?:\.git)?/?$",
    re.IGNORECASE,
)


def parse_github_remote_url(remote_url: str) -> tuple[str, str]:
    """Parse GitHub (owner, repo) from an HTTPS, SSH, or git:// remote URL."""
    cleaned = remote_url.strip()
    if not cleaned:
        raise RemoteResolutionError("Git remote URL is empty.")

    scp_match = _SCP_SSH_RE.match(cleaned)
    if scp_match:
        return scp_match.group("owner"), scp_match.group("repo")

    parsed = urlparse(cleaned)
    host = (parsed.hostname or "").lower()
    if host != "github.com":
        raise RemoteResolutionError(
            f"Unsupported non-GitHub remote URL '{remote_url}'; "
            "pass --github-repo owner/repo to specify a GitHub repository."
        )

    path_parts = [part for part in parsed.path.strip("/").split("/") if part]
    if len(path_parts) != 2:
        raise RemoteResolutionError(
            f"Could not extract 'owner/repo' from GitHub remote URL '{remote_url}'."
        )

    owner = path_parts[0]
    repo = path_parts[1][:-4] if path_parts[1].endswith(".git") else path_parts[1]
    if not _OWNER_REPO_RE.fullmatch(f"{owner}/{repo}"):
        raise RemoteResolutionError(
            f"Invalid GitHub repository identifier parsed from '{remote_url}'."
        )
    return owner, repo


def resolve_github_target(
    repo_root: Path,
    *,
    remote_name: str = "origin",
    github_repo_override: str | None = None,
) -> tuple[str, str, str]:
    """Resolve (owner, repo, remote_url) from local Git remote or explicit override."""
    if github_repo_override is not None:
        cleaned = github_repo_override.strip().strip("/")
        if not _OWNER_REPO_RE.fullmatch(cleaned):
            raise RemoteResolutionError(
                f"Invalid --github-repo value '{github_repo_override}': expected 'owner/repo'."
            )
        owner, repo = cleaned.split("/", 1)
        try:
            remote_url = get_remote_url(repo_root, remote_name)
        except GitCommandError:
            remote_url = f"https://github.com/{owner}/{repo}.git"
        return owner, repo, remote_url

    try:
        remote_url = get_remote_url(repo_root, remote_name)
    except GitCommandError as exc:
        raise RemoteResolutionError(
            f"Failed to read Git remote '{remote_name}' in '{repo_root}': {exc}"
        ) from exc

    owner, repo = parse_github_remote_url(remote_url)
    return owner, repo, remote_url
