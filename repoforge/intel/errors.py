"""Custom exception types for RepoForge Repository Intelligence Engine."""


class RepoForgeError(Exception):
    """Base exception for all RepoForge errors."""


class InvalidRepoPathError(RepoForgeError):
    """Raised when the target repository path does not exist or is not a directory."""


class GitCommandError(RepoForgeError):
    """Raised when a required Git inspection command fails or times out."""


class IntegrityViolationError(RepoForgeError):
    """Raised when repository state is dirty, mismatched, or modified."""


class UnsafeOutputPathError(RepoForgeError):
    """Raised when an output destination violates safety or overwrite policies."""


class ConfigParseError(RepoForgeError):
    """Raised when repository configuration exists but cannot be parsed."""


class SyntaxInspectionError(RepoForgeError):
    """Raised in strict syntax mode when a Python source or test file fails to parse."""
