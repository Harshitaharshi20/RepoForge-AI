"""Verify a reviewed reference and independent tests against the pinned baseline."""

import json
import platform
import re
from collections import Counter
from hashlib import sha256
from importlib.metadata import distributions
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from repoforge.assess.provenance import load_and_verify_repo_index
from repoforge.generate.provenance import _load_human_decisions
from repoforge.generate.repair import load_and_verify_source_package
from repoforge.intel.errors import RepoForgeError
from repoforge.intel.git_inspector import capture_git_snapshot, compare_git_snapshots, enforce_clean_baseline
from repoforge.intel.output_guard import validate_single_output_path
from repoforge.intel.reporter import atomic_write_text
from repoforge.reference import ReferenceEdit, ReferenceInput, apply_reference
from repoforge.test_generation import _render_additions, _run_baseline
from repoforge.workspace import provision_workspace, safe_relative_path


class Mutation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    expected_test: str = Field(pattern=r"^test_[A-Za-z0-9_]+$")
    edit: ReferenceEdit


class VerificationPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reviewed_reference_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    reviewed_by: str = Field(min_length=1)
    review: str = Field(min_length=1)
    mutations: list[Mutation] = Field(min_length=1)


def read_test_additions(patch: str, file_hashes: dict[str, str]) -> dict[str, bytes]:
    """Accept the exact add-only patch format emitted by independent test generation."""
    pattern = re.compile(
        r"^diff --git a/([^\n ]+) b/\1\nnew file mode 100644\n--- /dev/null\n"
        r"\+\+\+ b/\1\n@@ -0,0 \+1,\d+ @@\n((?:\+[^\n]*\n)+)", re.MULTILINE
    )
    files = {}
    for match in pattern.finditer(patch):
        name, body = match.groups()
        safe_relative_path(name)
        if name in files:
            raise RepoForgeError("Independent patch contains a duplicate file.")
        files[name] = "".join(line[1:] + "\n" for line in body.split("\n")[:-1]).encode()
    actual_hashes = {name: sha256(data).hexdigest() for name, data in files.items()}
    if not files or actual_hashes != file_hashes or _render_additions(files) != patch:
        raise RepoForgeError("Independent patch differs from its canonical additions or file hashes.")
    return files


def case_inventory(result):
    return Counter((case["node"], case["outcome"]) for case in result.get("cases", []))


def nop_passed(result, expected):
    outcomes = {outcome for _, outcome in expected}
    return (
        result["status"] == "assertion_failures_observed"
        and "assertion_failure" in outcomes
        and outcomes <= {"passed", "assertion_failure"}
        and case_inventory(result) == expected
    )


def oracle_passed(result, expected):
    required = Counter()
    for (node, _), count in expected.items():
        required[node, "passed"] += count
    return (
        result["status"] == "passed_on_baseline"
        and bool(required)
        and case_inventory(result) == required
    )


def regression_passed(baseline, reference):
    return (
        all(result.get("exit_code") == 0 and result.get("pytest_summary")
            and result["counts"]["passed"] > 0 and not result["counts"]["xpassed"]
            for result in (baseline, reference))
        and baseline["counts"] == reference["counts"]
        and case_inventory(baseline) == case_inventory(reference)
    )


def mutation_killed(result, oracle, expected, expected_test):
    cases = result.get("cases", [])
    return (
        oracle_passed(oracle, expected)
        and result["status"] == "assertion_failures_observed"
        and Counter(case["node"] for case in cases) == Counter(case["node"] for case in oracle["cases"])
        and all(case["outcome"] in {"passed", "assertion_failure"} for case in cases)
        and any(
            case["outcome"] == "assertion_failure"
            and case["node"].rsplit("::", 1)[-1].split("[", 1)[0] == expected_test
            for case in cases
        )
    )


def verify_task(
    *, repo: Path, index_path: Path, package: Path, contract: Path, test_bundle: Path,
    authored_reference: Path, plan_path: Path, output: Path, workspace_root: Path, timeout: float,
) -> dict:
    meta, spec, validation, _, _ = load_and_verify_source_package(package, workspace_root=workspace_root)
    marker = json.loads((package / "COMPLETE.json").read_bytes())
    approved = "approved_for_test_generation"
    if (
        spec.generation_status != approved or validation.final_disposition != approved
        or marker["final_disposition"] != approved or not validation.planned_verification_valid
        or spec.generation_id != meta.generation_id
        or spec.contract_coverage_matrix != validation.contract_coverage_matrix
    ):
        raise RepoForgeError("Verification requires a consistent approved specification.")
    _, clauses, contract_fp, _, contract_hash = _load_human_decisions(
        contract, candidate_id=spec.candidate_id, baseline_head_sha=spec.baseline_head_sha
    )
    if contract_fp != spec.human_decision_fingerprint or clauses != spec.approved_contract_clauses:
        raise RepoForgeError("The provided contract differs from the approved specification.")
    spec_sha = sha256((package / "task_spec.json").read_bytes()).hexdigest()
    repo = repo.resolve(strict=True)
    baseline, modes = capture_git_snapshot(repo)
    enforce_clean_baseline(baseline, spec.baseline_head_sha)
    index = load_and_verify_repo_index(index_path, expected_head_sha=baseline.head_sha, live_snapshot=baseline)
    roots = {safe_relative_path(path) for path in index.config.test_paths}
    indexed_sources = {module.relative_path for module in index.modules}
    scope = {
        (ref.file_path, ref.symbol_name) for ref in spec.relevant_files_and_symbols
        if ref.file_path in indexed_sources and ref.symbol_name
        and not roots.intersection(safe_relative_path(ref.file_path).parents)
    }
    authorized_flag_scopes = {entry for clause in clauses for entry in clause.authorized_scope}
    report_path = validate_single_output_path(
        output / "verification.json", kind="json", repo_root=repo, workspace_root=workspace_root
    )
    destination = report_path.parent
    if destination.exists() or any(destination.is_relative_to(path.resolve()) for path in (package, test_bundle)):
        raise RepoForgeError("Choose a fresh output directory outside the input packages.")

    def workspace(additions=None):
        return provision_workspace(
            repo, baseline, modes, workspace_root=workspace_root,
            additions={} if additions is None else additions, test_roots=roots,
        )

    # The reference intake and initial application consume no evaluation-test artifacts.
    authored_data = authored_reference.read_bytes()
    authored = ReferenceInput.model_validate_json(authored_data)
    with workspace() as checkout:
        reference_patch = apply_reference(checkout, authored.edits, scope, authorized_flag_scopes=authorized_flag_scopes)
    reference_sha = sha256(reference_patch.encode()).hexdigest()
    plan_data = plan_path.read_bytes()
    plan = VerificationPlan.model_validate_json(plan_data)
    if plan.reviewed_reference_sha256 != reference_sha:
        raise RepoForgeError("The scope review does not bind to the generated reference patch.")
    if len({mutation.id for mutation in plan.mutations}) != len(plan.mutations):
        raise RepoForgeError("Mutation IDs must be unique.")
    reference_scope = {(edit.path, edit.function) for edit in authored.edits}

    manifest_data = (test_bundle / "test_manifest.json").read_bytes()
    manifest = json.loads(manifest_data)
    patch_path = test_bundle / "test.patch"
    patch_data = patch_path.read_bytes()
    patch_sha = sha256(patch_data).hexdigest()
    if (
        manifest["task_id"] != spec.task_id or manifest["generation_id"] != spec.generation_id
        or manifest["baseline_head_sha"] != baseline.head_sha or manifest["task_spec_sha256"] != spec_sha
        or manifest["test_patch_sha256"] != patch_sha
    ):
        raise RepoForgeError("Independent test bundle does not match the approved task or patch hash.")
    additions = read_test_additions(
        patch_data.decode("utf-8"), {path: file["sha256"] for path, file in manifest["test_files"].items()}
    )
    if not all(any(mutation.expected_test in item["tests"] for item in manifest["test_files"].values())
               for mutation in plan.mutations):
        raise RepoForgeError("A mutation names a test outside the independent inventory.")
    expected = case_inventory(manifest["baseline_check"])

    destination.mkdir(parents=True)
    atomic_write_text(destination / "reference.patch", reference_patch)

    def run(label, *, reference=False, feature=False, mutation=None):
        with workspace(additions if feature else None) as checkout:
            if reference:
                patch = apply_reference(checkout, authored.edits, scope, authorized_flag_scopes=authorized_flag_scopes)
                if sha256(patch.encode()).hexdigest() != reference_sha:
                    raise RepoForgeError("Reapplied reference does not match the exported patch.")
            if mutation is not None:
                patch = apply_reference(checkout, [mutation.edit], reference_scope)
                atomic_write_text(destination / f"{label}.patch", patch)
            result, log = _run_baseline(
                checkout, index.config.source_roots, additions if feature else index.config.test_paths, timeout,
                # Allow feature fixtures to replace the process streams across pytest phases.
                pytest_args=("--capture=no",) if feature else (),
            )
        atomic_write_text(destination / f"{label}.log", log)
        return result

    nop = run("nop", feature=True)
    oracle = run("oracle", reference=True, feature=True)
    before_regression = run("regression-baseline")
    after_regression = run("regression-reference", reference=True)
    mutations = {}
    for mutation in plan.mutations:
        label = f"mutation-{mutation.id}"
        try:
            result = run(label, reference=True, feature=True, mutation=mutation)
        except (RepoForgeError, SyntaxError) as exc:
            atomic_write_text(destination / f"{label}.log", f"Invalid mutation: {exc}\n")
            mutations[mutation.id] = {
                "expected_test": mutation.expected_test, "killed": False,
                "result": {"status": "invalid_mutation", "detail": str(exc)},
            }
            continue
        mutations[mutation.id] = {
            "expected_test": mutation.expected_test,
            "killed": mutation_killed(result, oracle, expected, mutation.expected_test),
            "result": result,
            "mutation_patch_sha256": sha256((destination / f"{label}.patch").read_bytes()).hexdigest(),
        }

    final, final_modes = capture_git_snapshot(repo)
    integrity = compare_git_snapshots(baseline, final, spec.baseline_head_sha)
    immutable = (
        integrity.verified and modes == final_modes and sha256(contract.read_bytes()).hexdigest() == contract_hash
        and patch_path.read_bytes() == patch_data
        and sha256((package / "task_spec.json").read_bytes()).hexdigest() == spec_sha
    )
    gates = {
        "nop": nop_passed(nop, expected),
        "oracle": oracle_passed(oracle, expected),
        "regression": regression_passed(before_regression, after_regression),
        "implementation_constraints": immutable and bool(spec.constraint_verification_plans),
        "mutations": all(item["killed"] for item in mutations.values()),
        "integrity": immutable,
    }
    report = {
        "task_id": spec.task_id, "generation_id": spec.generation_id, "baseline_head_sha": baseline.head_sha,
        "specification_sha256": spec_sha, "approved_contract_fingerprint": contract_fp,
        "approved_contract_sha256": contract_hash, "independent_test_patch_sha256": patch_sha,
        "test_manifest_sha256": sha256(manifest_data).hexdigest(),
        "reference_patch_sha256": reference_sha, "reference_input_sha256": sha256(authored_data).hexdigest(),
        "reference_author": authored.authored_by, "reference_method": authored.method,
        "independent_agent_separation": authored.independent_agent_separation,
        "verification_plan_sha256": sha256(plan_data).hexdigest(),
        "implementation_constraints": {
            "plan_ids": [item.plan_id for item in spec.constraint_verification_plans],
            "reviewed_by": plan.reviewed_by, "review": plan.review,
            "changed_functions": sorted(reference_scope),
        },
        "environment": {
            "python": platform.python_version(), "platform": platform.platform(),
            "dependencies": dict(sorted((dist.metadata["Name"], dist.version) for dist in distributions())),
            "isolation": "reviewed_local_disposable_workspace", "os_sandbox_verified": False,
            "pytest_addopts": index.config.pytest_addopts, "external_plugin_autoload": False,
            "timeout_seconds": timeout,
        },
        "nop": nop, "oracle": oracle,
        "expected_nop_failure_ids": sorted(node for node, outcome in expected if outcome == "assertion_failure"),
        "regression": {"baseline": before_regression, "reference": after_regression,
                       "new_failure_ids": sorted({
                           node for node, outcome in case_inventory(after_regression) - case_inventory(before_regression)
                           if outcome in {"assertion_failure", "other_failure", "error"}
                       })},
        "mutations": mutations, "integrity": integrity.model_dump(mode="json"), "gates": gates,
        "runtime_verified": all(gates.values()),
    }
    atomic_write_text(report_path, json.dumps(report, indent=2, sort_keys=True) + "\n")
    return report
