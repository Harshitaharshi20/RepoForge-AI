"""Phase 4 AI Task Specification Generator."""

from __future__ import annotations

from repoforge.generate.errors import ContextBuildError
from repoforge.generate.errors import GenerationError
from repoforge.generate.errors import GenerationInputError
from repoforge.generate.errors import GenerationProvenanceError
from repoforge.generate.errors import ProviderError
from repoforge.generate.errors import ReplayMismatchError
from repoforge.generate.errors import RetryableProviderError
from repoforge.generate.errors import TaskValidationError

from repoforge.generate.coverage import evaluate_contract_coverage
from repoforge.generate.models import ContractClauseCoverage
from repoforge.generate.models import HumanDesignDecision
from repoforge.generate.models import HumanDesignDecisionsFile
from repoforge.generate.models import HumanReviewFindingsFile
from repoforge.generate.models import ProviderFailureDiagnostic
from repoforge.generate.models import RepairFinding
from repoforge.generate.models import RepairProvenance
from repoforge.generate.models import RepairRequestArtifact
from repoforge.generate.models import StableContractClause
from repoforge.generate.models import build_human_design_decisions_file
from repoforge.generate.models import compute_clause_provenance_fingerprint
from repoforge.generate.models import compute_human_decision_fingerprint
from repoforge.generate.models import propose_v1_2_contract_migration
from repoforge.generate.providers import DEFAULT_MAX_OUTPUT_TOKENS
from repoforge.generate.providers import MAX_ALLOWED_OUTPUT_TOKENS
from repoforge.generate.providers import inspect_historical_package
from repoforge.generate.providers import validate_max_output_tokens
from repoforge.generate.repair import extract_machine_repair_findings
from repoforge.generate.repair import load_human_review_findings
from repoforge.generate.repair import prepare_repair_request
from repoforge.generate.repair import run_repair_generation
from repoforge.generate.repair import write_repair_request_artifact

__all__ = [
    "ContextBuildError",
    "ContractClauseCoverage",
    "DEFAULT_MAX_OUTPUT_TOKENS",
    "GenerationError",
    "GenerationInputError",
    "GenerationProvenanceError",
    "HumanDesignDecision",
    "HumanDesignDecisionsFile",
    "HumanReviewFindingsFile",
    "MAX_ALLOWED_OUTPUT_TOKENS",
    "ProviderError",
    "ProviderFailureDiagnostic",
    "RepairFinding",
    "RepairProvenance",
    "RepairRequestArtifact",
    "ReplayMismatchError",
    "RetryableProviderError",
    "StableContractClause",
    "TaskValidationError",
    "build_human_design_decisions_file",
    "compute_clause_provenance_fingerprint",
    "compute_human_decision_fingerprint",
    "evaluate_contract_coverage",
    "extract_machine_repair_findings",
    "inspect_historical_package",
    "load_human_review_findings",
    "prepare_repair_request",
    "propose_v1_2_contract_migration",
    "run_repair_generation",
    "validate_max_output_tokens",
    "write_repair_request_artifact",
]
