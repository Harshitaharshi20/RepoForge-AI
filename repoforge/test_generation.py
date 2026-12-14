"""Bind independently authored pytest additions to an approved task package."""

import ast
import json
import os
import re
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

from pydantic import BaseModel, ConfigDict, Field

from repoforge.assess.provenance import load_and_verify_repo_index
from repoforge.generate.models import PackageCompletionMarker
from repoforge.generate.prompt_builder import _strip_schema_titles
from repoforge.generate.providers import (
    DEFAULT_MAX_OUTPUT_BYTES,
    DEFAULT_MAX_OUTPUT_TOKENS,
    DEFAULT_MAX_REQUEST_BYTES,
    DEFAULT_MAX_RETRIES,
    DEFAULT_TIMEOUT_SECONDS,
    AIProvider,
    GenerationRequest,
)
from repoforge.generate.repair import load_and_verify_source_package
from repoforge.intel.errors import RepoForgeError
from repoforge.intel.git_inspector import capture_git_snapshot, enforce_clean_baseline
from repoforge.intel.output_guard import validate_single_output_path
from repoforge.intel.reporter import atomic_write_text
from repoforge.workspace import provision_workspace, safe_relative_path


class AuthoredTestFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str
    source: str
    scenarios_by_test: dict[str, list[str]]


class AuthoredTestSuite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    authored_by: str = Field(min_length=1)
    files: list[AuthoredTestFile] = Field(min_length=1)


def _bind_inventory(suite, specification):
    scenarios = {scenario.scenario_id: scenario for scenario in specification.test_scenarios}
    required = {
        scenario_id for scenario_id, scenario in scenarios.items()
        if scenario.verification_method in {"cli_test", "unit_test"}
    }
    inventory = {}
    covered = set()
    for file in suite.files:
        source = file.source
        if file.path in inventory or "\r" in source or not source.endswith("\n"):
            raise RepoForgeError("Test paths must be unique and sources must use LF with a final newline.")
        tree = compile(source, file.path, "exec", flags=ast.PyCF_ONLY_AST)
        compile(tree, file.path, "exec")
        tests = [
            node.name for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
        ]
        if (
            not tests or len(tests) != len(set(tests))
            or set(tests) != file.scenarios_by_test.keys()
        ):
            raise RepoForgeError(f"Every top-level pytest function needs exactly one inventory entry: {file.path}")
        bindings = {}
        for name, ids in sorted(file.scenarios_by_test.items()):
            if not ids or set(ids) - required:
                raise RepoForgeError(f"Invalid executable scenario binding for {file.path}::{name}")
            covered.update(ids)
            bindings[name] = {
                "scenario_ids": sorted(set(ids)),
                "acceptance_criterion_ids": sorted({
                    ac for i in ids for ac in scenarios[i].acceptance_criterion_ids
                }),
                "clause_ids": sorted(
                    row.clause_id for row in specification.contract_coverage_matrix
                    if set(ids).intersection(row.referenced_test_scenarios)
                ),
            }
        inventory[file.path] = {
            "sha256": sha256(source.encode("utf-8")).hexdigest(),
            "tests": bindings,
        }
    if required != covered or not covered:
        raise RepoForgeError(f"Missing executable scenarios: {sorted(required - covered)}")
    return inventory


def _render_additions(additions):
    sections = []
    for name, data in sorted(additions.items()):
        lines = data.decode("utf-8").split("\n")[:-1]
        sections.append(
            f"diff --git a/{name} b/{name}\n"
            f"new file mode 100644\n--- /dev/null\n+++ b/{name}\n"
            f"@@ -0,0 +1,{len(lines)} @@\n"
            + "".join(f"+{line}\n" for line in lines)
        )
    return "".join(sections)


def _run_baseline(checkout, source_roots, paths, timeout, *, pytest_args=()):
    env = {
        key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR", "PATH", "COMSPEC", "PATHEXT")
        if key in os.environ
    }
    approved_roots = [checkout.joinpath(*safe_relative_path(root).parts) for root in source_roots]
    env.update({
        "PYTHONPATH": os.pathsep.join(map(str, approved_roots)),
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        "TEMP": str(checkout),
        "TMP": str(checkout),
        "TMPDIR": str(checkout),
    })
    args = [sys.executable, "-B", "-m", "pytest", "-p", "no:cacheprovider", "-rA",
            "--junitxml=baseline.xml", *pytest_args, *sorted(paths)]
    try:
        run = subprocess.run(args, cwd=checkout, env=env, capture_output=True,
                             encoding="utf-8", errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        log = (exc.stdout or b"") + (exc.stderr or b"")
        return {"status": "timeout", "timeout_seconds": timeout, "command": args}, log.decode(
            "utf-8", errors="replace")

    cases = []
    xml_path = checkout / "baseline.xml"
    if xml_path.is_file():
        for case in ElementTree.parse(xml_path).iter("testcase"):
            error, failure, skip = (case.find(tag) for tag in ("error", "failure", "skipped"))
            detail = ""
            if error is not None:
                kind, detail = "error", error.get("message", "")
            elif failure is not None:
                detail = failure.get("message", "")
                kind = "assertion_failure" if detail.startswith(("assert ", "AssertionError")) else "other_failure"
            elif skip is not None:
                kind = "xfailed" if skip.get("type") == "pytest.xfail" else "skipped"
            else:
                kind = "passed"
            cases.append({"node": f"{case.get('classname')}::{case.get('name')}",
                          "outcome": kind, "detail": detail})
    outcomes = {case["outcome"] for case in cases}
    if run.returncode == 0 and "passed" in outcomes:
        status = "passed_on_baseline"
    elif run.returncode == 1 and "assertion_failure" in outcomes and not (
        {"error", "other_failure"} & outcomes
    ):
        status = "assertion_failures_observed"
    else:
        status = "execution_or_collection_failure"
    summaries = re.findall(r"^=+\s+(.+? in [\d.]+s)\s+=+\s*$", run.stdout, re.MULTILINE)
    counts = dict.fromkeys(("passed", "failed", "skipped", "deselected", "xfailed", "xpassed", "errors"), 0)
    if summaries:
        for count, outcome in re.findall(r"\b(\d+) (passed|failed|skipped|deselected|xfailed|xpassed|errors?)\b",
                                         summaries[-1]):
            counts["errors" if outcome == "error" else outcome] = int(count)
    return {
        "status": status, "exit_code": run.returncode, "cases": cases, "command": args,
        "pytest_summary": summaries[-1] if summaries else None, "counts": counts,
    }, run.stdout + run.stderr


def generate_tests(
    *, repo: Path, repo_index_path: Path, package: Path, provider: AIProvider,
    output: Path, workspace_root: Path, baseline_timeout: float | None = None,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    max_output_tokens: int = DEFAULT_MAX_OUTPUT_TOKENS,
    max_output_bytes: int = DEFAULT_MAX_OUTPUT_BYTES,
    max_request_bytes: int = DEFAULT_MAX_REQUEST_BYTES,
    max_retries: int = DEFAULT_MAX_RETRIES,
) -> dict:
    """Publish a patch and provenance manifest after validating a disposable copy."""
    metadata, spec, validation, _, _ = load_and_verify_source_package(
        package, workspace_root=workspace_root
    )
    marker = PackageCompletionMarker.model_validate_json((package / "COMPLETE.json").read_bytes())
    identity = (spec.task_id, spec.generation_id, spec.candidate_id, spec.baseline_head_sha)
    if (
        marker.final_disposition != "approved_for_test_generation"
        or spec.generation_status != marker.final_disposition
        or validation.final_disposition != marker.final_disposition
        or spec.contract_coverage_matrix != validation.contract_coverage_matrix
        or {row.clause_id for row in spec.contract_coverage_matrix}
        != {clause.clause_id for clause in spec.approved_contract_clauses}
        or any(row.coverage_status != "covered" for row in spec.contract_coverage_matrix)
        or not validation.planned_verification_valid
        or any(
            (item.task_id, item.generation_id, item.candidate_id, item.baseline_head_sha) != identity
            for item in (metadata, validation)
        )
    ):
        raise RepoForgeError("Independent test generation requires a consistent approved task package.")

    repo = repo.resolve(strict=True)
    baseline, modes = capture_git_snapshot(repo)
    enforce_clean_baseline(baseline, spec.baseline_head_sha)
    index = load_and_verify_repo_index(
        repo_index_path, expected_head_sha=spec.baseline_head_sha, live_snapshot=baseline
    )
    manifest_path = validate_single_output_path(
        output / "test_manifest.json", kind="json", repo_root=repo, workspace_root=workspace_root
    )
    destination = manifest_path.parent
    if destination.exists() or destination.is_relative_to(package.resolve()):
        raise RepoForgeError("Choose a fresh output directory outside the specification package.")
    test_roots = {safe_relative_path(path) for path in index.config.test_paths}
    fixture_files = [item.model_dump() for item in index.tests if item.category == "conftest"]
    spec_digest = sha256((package / "task_spec.json").read_bytes()).hexdigest()
    index_digest = sha256(repo_index_path.read_bytes()).hexdigest()
    compact_spec = spec.model_dump(
        mode="json",
        exclude={"evidence_references"},
    )
    suite_schema = _strip_schema_titles(AuthoredTestSuite.model_json_schema())
    response = provider.generate(GenerationRequest(
        provider_id=provider.provider_id, model_id=provider.model_id,
        prompt_version="independent-pytest-v1",
        context_fingerprint=sha256(f"{spec_digest}:{index_digest}".encode()).hexdigest(),
        system_prompt=(
            "Generate independent pytest additions from the approved behavior and test conventions.\n"
            "STRICT RULES:\n"
            "1. Create NEW pytest file path(s) strictly under test_roots; do NOT modify existing files.\n"
            "2. Cover EVERY scenario_id in test_scenarios whose verification_method is 'cli_test' or 'unit_test'.\n"
            "3. Map every exact pytest test_<name> function in 'source' to its covered scenario IDs in 'scenarios_by_test'.\n"
            "4. Derive assertions solely from the approved contract, requirements, acceptance criteria, and public signatures.\n"
            "5. Return ONLY valid JSON matching output_schema (AuthoredTestSuite: authored_by, files[{path, source, scenarios_by_test}])."
        ),
        user_prompt=json.dumps({
            "specification": compact_spec,
            "test_roots": sorted(map(str, test_roots)),
            "fixtures": fixture_files,
            "output_schema": suite_schema,
        }, ensure_ascii=False, separators=(",", ":")),
        response_schema=suite_schema,
        timeout_seconds=timeout_seconds,
        max_output_tokens=max_output_tokens,
        max_output_bytes=max_output_bytes,
        max_request_bytes=max_request_bytes,
        max_retries=max_retries,
    ))
    suite = AuthoredTestSuite.model_validate(response.parsed_payload)
    inventory = _bind_inventory(suite, spec)
    additions = {file.path: file.source.encode("utf-8") for file in suite.files}
    check = {"status": "not_run"}
    baseline_log = ""
    with provision_workspace(repo, baseline, modes, workspace_root=workspace_root,
                             additions=additions, test_roots=test_roots) as checkout:
        if baseline_timeout is not None:
            check, baseline_log = _run_baseline(
                checkout, index.config.source_roots, additions, baseline_timeout
            )
    patch = _render_additions(additions)
    result = {
        "engine": "repoforge-test-generation",
        "task_id": spec.task_id,
        "generation_id": spec.generation_id,
        "baseline_head_sha": baseline.head_sha,
        "task_spec_sha256": spec_digest,
        "repo_index_sha256": index_digest,
        "provider": response.provider_id,
        "model": response.model_id,
        "mode": response.mode_label,
        "authored_by": suite.authored_by,
        "response_sha256": response.response_fingerprint,
        "token_usage": dict(response.token_usage),
        "finish_reason": response.finish_reason,
        "response_incomplete": response.response_incomplete,
        "attempts": response.attempts,
        "latency_ms": response.latency_ms,
        "test_patch_sha256": sha256(patch.encode("utf-8")).hexdigest(),
        "test_function_count": sum(len(file["tests"]) for file in inventory.values()),
        "test_files": inventory,
        "deferred_constraint_checks": [
            plan.model_dump(mode="json") for plan in spec.constraint_verification_plans
        ],
        "workspace": {
            "kind": "disposable_tracked_file_copy",
            "tracked_file_sha256": baseline.file_hashes,
            "tracked_file_modes": modes,
            "original_integrity_verified": True,
            "os_sandbox_verified": False,
            "cleaned_up": True,
        },
        "baseline_check": check,
        "runtime_verified": False,
    }
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".test-stage-", dir=destination.parent) as staging:
        staged = Path(staging)
        atomic_write_text(staged / "test.patch", patch)
        if baseline_timeout is not None:
            atomic_write_text(staged / "baseline.log", baseline_log)
        atomic_write_text(staged / "test_manifest.json", json.dumps(result, indent=2, sort_keys=True) + "\n")
        destination.mkdir()
        for name in ("test.patch", "baseline.log", "test_manifest.json"):
            if (staged / name).is_file():
                (staged / name).rename(destination / name)
    return result
