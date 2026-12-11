"""Custom exceptions for Developer Demand Mining Engine v1."""

from __future__ import annotations

from repoforge.intel.errors import RepoForgeError


class DemandError(RepoForgeError):
    """Base exception for Developer Demand Mining Engine v1."""


class RemoteResolutionError(DemandError):
    """Raised when GitHub owner/repository cannot be resolved from Git remote."""


class GitHubAPIError(DemandError):
    """Raised on GitHub REST API HTTP, redirect, pagination, or network errors."""


class RateLimitError(GitHubAPIError):
    """Raised when GitHub REST API rate limiting prevents further collection."""


class SnapshotValidationError(DemandError):
    """Raised when an offline GitHub snapshot fails integrity or repo-binding checks."""
