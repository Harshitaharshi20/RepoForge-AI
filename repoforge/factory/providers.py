"""Provider readiness checks, fixture adapters, and AI-backed reference generation."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any
from typing import Mapping
from typing import Sequence

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import ValidationError

from repoforge.factory.models import ExecutionMode
from repoforge.factory.models import ProviderReadinessReport
from repoforge.generate.errors import ProviderError
from repoforge.generate.models import TaskSpecification
from repoforge.generate.providers import AIProvider
from repoforge.generate.providers import DEFAULT_MAX_OUTPUT_BYTES
from repoforge.generate.providers import DEFAULT_MAX_OUTPUT_TOKENS
from repoforge.generate.providers import DEFAULT_TIMEOUT_SECONDS
from repoforge.generate.providers import GeminiHTTPProvider
from repoforge.generate.providers import GenerationRequest
from repoforge.generate.providers import MockProvider
from repoforge.intel.errors import RepoForgeError
from repoforge.intel.git_inspector import enforce_clean_baseline
from repoforge.intel.models import RepoIndex
from repoforge.intel.output_guard import OutputDestinationSpec
from repoforge.intel.output_guard import validate_output_path_set
from repoforge.intel.reporter import atomic_write_text
from repoforge.reference import ReferenceEdit
from repoforge.reference import ReferenceInput
from repoforge.reference import apply_reference
from repoforge.workspace import provision_workspace
from repoforge.workspace import safe_relative_path


class FixtureTaskBundle(BaseModel):
    """Generic per-issue offline fixture paths loaded from an explicit fixtures directory."""

    model_config = ConfigDict(extra="forbid")

    issue_dir: Path
    contract_path: Path | None = None
    spec_response_path: Path | None = None
    tests_response_path: Path | None = None
    reference_response_path: Path | None = None
    verification_plan_path: Path | None = None


def _pick_existing(directory: Path, names: Sequence[str]) -> Path | None:
    for name in names:
        candidate = directory / name
        if candidate.is_file():
            return candidate
    return None


def discover_fixture_bundle(fixtures_dir: Path | None, issue_number: int) -> FixtureTaskBundle | None:
    """Discover offline fixture files under `<fixtures_dir>/<issue_number>/` without hardcoding issue IDs."""
    if fixtures_dir is None:
        return None
    issue_dir = fixtures_dir / str(issue_number)
    if not issue_dir.is_dir():
        return None
    return FixtureTaskBundle(
        issue_dir=issue_dir,
        contract_path=_pick_existing(issue_dir, ("contract.json",)),
        spec_response_path=_pick_existing(issue_dir, ("spec_response_v2.json", "spec_response.json")),
        tests_response_path=_pick_existing(issue_dir, ("tests_v2.json", "tests.json")),
        reference_response_path=_pick_existing(issue_dir, ("reference.json",)),
        verification_plan_path=_pick_existing(issue_dir, ("verification_plan_v2.json", "verification_plan.json")),
    )


def check_provider_readiness(
    *,
    provider_id: str,
    model_id: str,
    execution_mode: ExecutionMode,
    allow_live: bool,
    env: Mapping[str, str] | None = None,
) -> ProviderReadinessReport:
    """Evaluate AI provider readiness without exposing or logging secret values."""
    source_env = os.environ if env is None else env
    normalized_provider = provider_id.strip().lower()
    if execution_mode in {"offline_fixture", "replay"}:
        if normalized_provider == "gemini" and not allow_live:
            return ProviderReadinessReport(
                provider_id=normalized_provider,
                model_id=model_id,
                execution_mode=execution_mode,
                ready=False,
                requires_network=False,
                credential_env_var="GEMINI_API_KEY",
                credential_present=bool(source_env.get("GEMINI_API_KEY", "").strip()),
                blocking_reason="Gemini live provider requires --provider gemini with explicit --allow-live authorization; use --provider mock for offline execution.",
            )
        return ProviderReadinessReport(
            provider_id=normalized_provider,
            model_id=model_id,
            execution_mode=execution_mode,
            ready=True,
            requires_network=False,
            credential_env_var="GEMINI_API_KEY" if normalized_provider == "gemini" else None,
            credential_present=bool(source_env.get("GEMINI_API_KEY", "").strip()),
            blocking_reason=None,
        )

    if normalized_provider != "gemini":
        return ProviderReadinessReport(
            provider_id=normalized_provider,
            model_id=model_id,
            execution_mode=execution_mode,
            ready=False,
            requires_network=True,
            blocking_reason=f"Unsupported live provider '{normalized_provider}'.",
        )
    has_key = bool(source_env.get("GEMINI_API_KEY", "").strip())
    if not allow_live:
        return ProviderReadinessReport(
            provider_id=normalized_provider,
            model_id=model_id,
            execution_mode=execution_mode,
            ready=False,
            requires_network=True,
            credential_env_var="GEMINI_API_KEY",
            credential_present=has_key,
            blocking_reason="Live Gemini execution requires explicit --allow-live authorization.",
        )
    if not model_id.strip():
        return ProviderReadinessReport(
            provider_id=normalized_provider,
            model_id=model_id,
            execution_mode=execution_mode,
            ready=False,
            requires_network=True,
            credential_env_var="GEMINI_API_KEY",
            credential_present=has_key,
            blocking_reason="Live Gemini execution requires an explicit --model identifier.",
        )
    if not has_key:
        return ProviderReadinessReport(
            provider_id=normalized_provider,
            model_id=model_id,
            execution_mode=execution_mode,
            ready=False,
            requires_network=True,
            credential_env_var="GEMINI_API_KEY",
            credential_present=False,
            blocking_reason="Environment variable GEMINI_API_KEY is missing or empty.",
        )
    return ProviderReadinessReport(
        provider_id=normalized_provider,
        model_id=model_id,
        execution_mode=execution_mode,
        ready=True,
        requires_network=True,
        credential_env_var="GEMINI_API_KEY",
        credential_present=True,
        blocking_reason=None,
    )


def build_stage_provider(
    *,
    provider_id: str,
    model_id: str,
    execution_mode: ExecutionMode,
    allow_live: bool,
    fixture_response_path: Path | None = None,
    replay_payload_provider: AIProvider | None = None,
    stage_label: str,
) -> AIProvider:
    """Create a validated AIProvider for specification, test, or reference generation."""
    if execution_mode == "live":
        readiness = check_provider_readiness(
            provider_id=provider_id,
            model_id=model_id,
            execution_mode=execution_mode,
            allow_live=allow_live,
        )
        if not readiness.ready:
            raise ProviderError(readiness.blocking_reason or f"Live provider not ready for {stage_label}.")
        return GeminiHTTPProvider(model_id=model_id)

    if execution_mode == "replay":
        if replay_payload_provider is not None:
            return replay_payload_provider
        raise RepoForgeError(f"Replay mode requires recorded replay artifacts for {stage_label}.")

    if fixture_response_path is None or not fixture_response_path.is_file():
        raise RepoForgeError(
            f"Missing offline fixture response for stage '{stage_label}': expected '{fixture_response_path}'."
        )
    return MockProvider(
        raw_response=fixture_response_path.read_text(encoding="utf-8"),
        model_id=model_id,
    )


def generate_scoped_reference_input(
    *,
    repo_root: Path,
    baseline,
    modes: Mapping[str, str],
    specification: TaskSpecification,
    repo_index: RepoIndex,
    provider: AIProvider,
    out_path: Path,
    workspace_root: Path,
    protected_input_paths: Sequence[Path],
    allow_custom_output_dir: bool,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    max_output_tokens: int = DEFAULT_MAX_OUTPUT_TOKENS,
    max_output_bytes: int = DEFAULT_MAX_OUTPUT_BYTES,
) -> tuple[ReferenceInput, Path, str]:
    """Generate/validate a scoped ReferenceInput via AIProvider and verify patch application cleanly."""
    enforce_clean_baseline(baseline, specification.baseline_head_sha)
    roots = {safe_relative_path(path) for path in repo_index.config.test_paths}
    indexed_sources = {module.relative_path for module in repo_index.modules}
    allowed_scope = {
        (ref.file_path, ref.symbol_name)
        for ref in specification.relevant_files_and_symbols
        if ref.file_path in indexed_sources
        and ref.symbol_name
        and not roots.intersection(safe_relative_path(ref.file_path).parents)
    }
    authorized_flag_scopes = {
        entry
        for clause in specification.approved_contract_clauses
        for entry in clause.authorized_scope
    }
    target_excerpts: dict[str, str] = {}
    for file_path in sorted({path for path, _ in allowed_scope}):
        rel = safe_relative_path(file_path)
        src_file = repo_root.joinpath(*rel.parts)
        if src_file.is_file():
            target_excerpts[file_path] = src_file.read_text(encoding="utf-8", errors="replace")[:20_000]

    context_digest = hashlib.sha256(
        json.dumps(
            {
                "task_id": specification.task_id,
                "generation_id": specification.generation_id,
                "baseline_head_sha": specification.baseline_head_sha,
                "scope": sorted(f"{p}::{s}" for p, s in allowed_scope),
            },
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()

    response = provider.generate(
        GenerationRequest(
            provider_id=provider.provider_id,
            model_id=provider.model_id,
            prompt_version="reference-author-v1",
            context_fingerprint=context_digest,
            system_prompt=(
                "Generate minimal whole-line replacement edits matching ReferenceInput JSON schema. "
                "Modify only symbols inside approved_scope and respect authorized constructor flag scopes."
            ),
            user_prompt=json.dumps(
                {
                    "task_id": specification.task_id,
                    "baseline_head_sha": specification.baseline_head_sha,
                    "requirements": [r.model_dump(mode="json") for r in specification.functional_requirements],
                    "approved_contract_clauses": [
                        c.model_dump(mode="json") for c in specification.approved_contract_clauses
                    ],
                    "approved_scope": sorted(f"{p}::{s}" for p, s in allowed_scope),
                    "target_files": target_excerpts,
                }
            ),
            response_schema=ReferenceInput.model_json_schema(),
            timeout_seconds=timeout_seconds,
            max_output_tokens=max_output_tokens,
            max_output_bytes=max_output_bytes,
        )
    )
    try:
        authored = ReferenceInput.model_validate(response.parsed_payload)
    except ValidationError as exc:
        raise ProviderError(f"Generated reference payload failed ReferenceInput schema: {exc}") from exc

    with provision_workspace(
        repo_root,
        baseline,
        dict(modes),
        workspace_root=workspace_root,
        additions={},
        test_roots=roots,
    ) as checkout:
        patch = apply_reference(
            checkout,
            [ReferenceEdit.model_validate(e) for e in authored.edits],
            allowed_scope,
            authorized_flag_scopes=authorized_flag_scopes,
        )
    ref_sha = hashlib.sha256(patch.encode("utf-8")).hexdigest()

    resolved_out = validate_output_path_set(
        [OutputDestinationSpec(path=out_path, kind="json", label="reference.json")],
        repo_root=repo_root,
        workspace_root=workspace_root,
        allow_custom_output_dir=allow_custom_output_dir,
        protected_input_paths=list(protected_input_paths),
    )[0]
    resolved_out.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(resolved_out, authored.model_dump_json(indent=2) + "\n")
    return authored, resolved_out, ref_sha
