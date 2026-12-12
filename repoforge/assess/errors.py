"""Custom exceptions for RepoForge Novelty & Feasibility Engine (Phase 3)."""

from repoforge.intel.errors import RepoForgeError


class AssessError(RepoForgeError):
    """Base exception for all Phase 3 assessment errors."""


class InputManifestError(AssessError):
    """Raised when an input artifact JSON cannot be read or fails schema validation."""


class ProvenanceValidationError(AssessError):
    """Raised when candidate/snapshot provenance, identities, or baseline SHAs conflict."""


class BaselineInspectionError(AssessError):
    """Raised when read-only target inspection fails safety or containment checks."""
