"""State persistence and compatibility validation for resumable factory runs."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Sequence

from pydantic import ValidationError

from repoforge.factory.models import ExecutionMode
from repoforge.factory.models import FACTORY_ENGINE_MARKER
from repoforge.factory.models import FACTORY_SCHEMA_VERSION
from repoforge.factory.models import FactoryState
from repoforge.generate.models import PackageCompletionMarker
from repoforge.generate.models import TaskSpecification
from repoforge.intel.errors import RepoForgeError
from repoforge.intel.output_guard import OutputDestinationSpec
from repoforge.intel.output_guard import validate_output_path_set
from repoforge.intel.reporter import atomic_write_text


def compute_run_id(
    *,
    owner: str,
    repo: str,
    baseline_head_sha: str,
    provider_id: str,
    execution_mode: ExecutionMode,
) -> str:
    """Compute a deterministic run identifier bound to repo, baseline, provider, and mode."""
    payload = json.dumps(
        {
            "owner": owner,
            "repo": repo,
            "baseline_head_sha": baseline_head_sha,
            "provider_id": provider_id,
            "execution_mode": execution_mode,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]


def load_factory_state(path: Path) -> FactoryState:
    """Load and schema-validate a persisted factory state JSON file."""
    if not path.is_file():
        raise RepoForgeError(f"Factory state file not found for resume: '{path}'.")
    try:
        raw = path.read_text(encoding="utf-8")
        return FactoryState.model_validate_json(raw)
    except (OSError, UnicodeDecodeError, ValidationError, json.JSONDecodeError) as exc:
        raise RepoForgeError(f"Invalid persisted factory state '{path}': {exc}") from exc


def save_factory_state(
    state: FactoryState,
    path: Path,
    *,
    repo_root: Path,
    workspace_root: Path,
    protected_input_paths: Sequence[Path],
    allow_custom_output_dir: bool,
) -> Path:
    """Persist factory state atomically after output-guard validation."""
    resolved = validate_output_path_set(
        [
            OutputDestinationSpec(
                path=path,
                kind="json",
                label="factory_state.json",
                expected_engines=(FACTORY_ENGINE_MARKER,),
            )
        ],
        repo_root=repo_root,
        workspace_root=workspace_root,
        allow_custom_output_dir=allow_custom_output_dir,
        protected_input_paths=list(protected_input_paths),
    )[0]
    resolved.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(resolved, state.model_dump_json(indent=2) + "\n")
    return resolved


def verify_resume_compatibility(
    state: FactoryState,
    *,
    owner: str,
    repo: str,
    baseline_head_sha: str,
    execution_mode: ExecutionMode,
    provider_id: str,
) -> None:
    """Refuse to resume a state created for another repo, baseline, schema, or provider mode."""
    if state.schema_version != FACTORY_SCHEMA_VERSION:
        raise RepoForgeError(
            f"Incompatible factory state schema '{state.schema_version}'; expected '{FACTORY_SCHEMA_VERSION}'."
        )
    if state.owner != owner or state.repo != repo:
        raise RepoForgeError(
            f"Incompatible factory state repository '{state.owner}/{state.repo}'; expected '{owner}/{repo}'."
        )
    if state.baseline_head_sha != baseline_head_sha:
        raise RepoForgeError(
            f"Incompatible baseline commit in factory state '{state.baseline_head_sha}'; expected '{baseline_head_sha}'."
        )
    if state.execution_mode != execution_mode or state.provider_id != provider_id:
        raise RepoForgeError(
            f"Incompatible provider/mode in factory state ({state.provider_id}/{state.execution_mode}); "
            f"requested ({provider_id}/{execution_mode})."
        )


def is_compatible_spec_package(
    spec_dir: Path,
    *,
    candidate_id: str,
    baseline_head_sha: str,
    expected_contract_fp: str | None = None,
) -> bool:
    """Return True only if a completed spec directory matches candidate, baseline, and contract."""
    marker_path = spec_dir / "COMPLETE.json"
    spec_path = spec_dir / "task_spec.json"
    if not marker_path.is_file() or not spec_path.is_file():
        return False
    try:
        marker = PackageCompletionMarker.model_validate_json(marker_path.read_text(encoding="utf-8"))
        spec = TaskSpecification.model_validate_json(spec_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValidationError, json.JSONDecodeError):
        return False
    if (
        spec.candidate_id != candidate_id
        or spec.baseline_head_sha != baseline_head_sha
        or marker.generation_id != spec.generation_id
    ):
        return False
    if expected_contract_fp and spec.human_decision_fingerprint != expected_contract_fp:
        return False
    return True


def is_compatible_test_bundle(
    test_dir: Path,
    *,
    spec_dir: Path,
    baseline_head_sha: str,
) -> bool:
    """Return True only if existing test_manifest/test.patch match current specification SHA."""
    manifest_path = test_dir / "test_manifest.json"
    patch_path = test_dir / "test.patch"
    spec_path = spec_dir / "task_spec.json"
    if not manifest_path.is_file() or not patch_path.is_file() or not spec_path.is_file():
        return False
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        spec_sha = hashlib.sha256(spec_path.read_bytes()).hexdigest()
        patch_sha = hashlib.sha256(patch_path.read_bytes()).hexdigest()
    except (OSError, json.JSONDecodeError):
        return False
    return (
        manifest.get("baseline_head_sha") == baseline_head_sha
        and manifest.get("task_spec_sha256") == spec_sha
        and manifest.get("test_patch_sha256") == patch_sha
    )


def is_compatible_verification(
    ver_dir: Path,
    *,
    spec_dir: Path,
    test_dir: Path,
    baseline_head_sha: str,
) -> bool:
    """Return True only if verification.json matches spec and test bundle hashes and passed runtime."""
    vj = ver_dir / "verification.json"
    spec_path = spec_dir / "task_spec.json"
    manifest_path = test_dir / "test_manifest.json"
    if not vj.is_file() or not spec_path.is_file() or not manifest_path.is_file():
        return False
    try:
        data = json.loads(vj.read_text(encoding="utf-8"))
        spec_sha = hashlib.sha256(spec_path.read_bytes()).hexdigest()
        tm_sha = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    except (OSError, json.JSONDecodeError):
        return False
    return (
        data.get("baseline_head_sha") == baseline_head_sha
        and data.get("specification_sha256") == spec_sha
        and data.get("test_manifest_sha256") == tm_sha
        and data.get("runtime_verified") is True
    )


def is_compatible_harbor_package(
    harbor_dir: Path,
    *,
    ver_dir: Path,
    baseline_head_sha: str,
) -> tuple[bool, str | None]:
    """Return (True, package_sha256) if Harbor manifest matches verification.json SHA-256."""
    manifest_path = harbor_dir / "manifest.json"
    vj = ver_dir / "verification.json"
    if not manifest_path.is_file() or not vj.is_file():
        return False, None
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        vj_sha = hashlib.sha256(vj.read_bytes()).hexdigest()
    except (OSError, json.JSONDecodeError):
        return False, None
    ok = (
        manifest.get("baseline_head_sha") == baseline_head_sha
        and manifest.get("runtime_verification_sha256") == vj_sha
    )
    return ok, manifest.get("package_sha256") if ok else None
