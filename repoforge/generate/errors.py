"""Typed error hierarchy for Phase 4 AI Task Specification Generator."""

from __future__ import annotations

from repoforge.intel.errors import RepoForgeError


class GenerationError(RepoForgeError):
    """Base error for Phase 4 task specification generation failures."""


class GenerationInputError(GenerationError):
    """Raised when required CLI/assessment/decision inputs are missing or malformed."""


class GenerationProvenanceError(GenerationError):
    """Raised when repository baseline, assessment manifests, or snapshot provenance fail verification."""


class ContextBuildError(GenerationError):
    """Raised when bounded baseline context assembly encounters unsafe or missing repository state."""


class ProviderError(GenerationError):
    """Raised when an AI provider call fails, times out, violates host/redirect policy, or returns invalid JSON."""

    def __init__(self, message: str, *, diagnostic: object | None = None) -> None:
        super().__init__(message)
        self.diagnostic = diagnostic


class RetryableProviderError(ProviderError):
    """Transient provider error eligible for bounded retries (429/5xx/network timeout)."""


class TaskValidationError(GenerationError):
    """Raised when deterministic validation rejects generated task outputs."""


class ReplayMismatchError(GenerationError):
    """Raised when replay inputs/context/prompt/model/response fingerprints do not match recorded metadata."""
