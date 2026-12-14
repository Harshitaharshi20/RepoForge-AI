"""Export a verified Python task in Harbor's single-step Docker layout."""

import io
import json
import re
import tarfile
from collections import Counter
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from repoforge.assess.provenance import load_and_verify_repo_index
from repoforge.generate.models import PackageCompletionMarker
from repoforge.generate.provenance import _load_human_decisions
from repoforge.generate.repair import load_and_verify_source_package
from repoforge.intel.errors import RepoForgeError
from repoforge.intel.git_inspector import (
    _run_git, capture_git_snapshot, compare_git_snapshots, enforce_clean_baseline, enforce_integrity,
)
from repoforge.intel.models import IntegrityVerification
from repoforge.intel.output_guard import validate_single_output_path
from repoforge.verification import (
    case_inventory, mutation_killed, nop_passed, oracle_passed, read_test_additions, regression_passed,
)
from repoforge.workspace import safe_relative_path


SCHEMA = "1.4"
GATES = {"nop", "oracle", "regression", "implementation_constraints", "mutations", "integrity"}
CONFIG_SOURCE = "https://github.com/harbor-framework/harbor/blob/main/docs-mintlify/tasks/configuration.mdx"
LAYOUT_SOURCE = "https://github.com/harbor-framework/docs/blob/main/cli/tasks.mdx"


def digest(data):
    return sha256(data).hexdigest()


def json_bytes(data):
    return (json.dumps(data, indent=2, sort_keys=True) + "\n").encode()


def require(condition, message):
    if not condition:
        raise RepoForgeError(message)


def check_runtime(report, test_manifest):
    """Recompute executable gates from recorded case outcomes."""
    require(
        report.get("runtime_verified") is True and set(report["gates"]) == GATES
        and all(value is True for value in report["gates"].values()),
        "Complete passing runtime gates are required.",
    )
    expected = case_inventory(test_manifest["baseline_check"])
    regression = report["regression"]
    require(
        nop_passed(report["nop"], expected) and oracle_passed(report["oracle"], expected)
        and regression_passed(regression["baseline"], regression["reference"])
        and regression["new_failure_ids"] == [],
        "Recorded NOP, Oracle, or regression evidence is inconsistent.",
    )
    require(
        bool(report["mutations"]) and all(
            item["killed"] is True
            and mutation_killed(item["result"], report["oracle"], expected, item["expected_test"])
            for item in report["mutations"].values()
        ),
        "Mutation evidence is missing or inconsistent.",
    )
    require(
        report["expected_nop_failure_ids"] ==
        sorted(node for node, outcome in expected if outcome == "assertion_failure"),
        "Expected NOP failure identities differ from the independent test manifest.",
    )
    return expected


def baseline_archive(repo, snapshot, modes):
    archive = _run_git(repo, ["-c", "tar.umask=0022", "archive", "--format=tar", snapshot.head_sha])
    files = set()
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as tar:
        require(tar.pax_headers.get("comment") == snapshot.head_sha, "Archive commit identity mismatch.")
        for member in tar:
            path = safe_relative_path(member.name)
            if member.isdir():
                continue
            require(member.isfile() and member.name not in files, f"Unsafe archive member: {member.name}")
            require(modes.get(member.name) in {"100644", "100755"}, f"Untracked archive file: {member.name}")
            expected_mode = 0o755 if modes[member.name] == "100755" else 0o644
            require(member.mode == expected_mode, f"Archive mode mismatch: {member.name}")
            data = tar.extractfile(member).read()
            expected = snapshot.file_hashes[member.name]
            require(
                digest(data) == expected or digest(data.replace(b"\n", b"\r\n")) == expected,
                f"Archive bytes differ from the verified checkout: {path}",
            )
            files.add(member.name)
    require(files == set(snapshot.file_hashes), "Archive is missing tracked baseline files.")
    return archive


def _read_requirements(path, dependencies):
    requirements = {}
    recorded = {key.lower(): value for key, value in dependencies.items()}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = re.fullmatch(r"([A-Za-z0-9][A-Za-z0-9_.-]*)==([A-Za-z0-9][A-Za-z0-9_.+-]*)", line)
        require(match is not None, "Requirements must be plain name==version pins.")
        name, version = match.groups()
        name = name.lower()
        require(name not in requirements and recorded.get(name) == version,
                f"Dependency pin disagrees with the verified environment: {name}")
        requirements[name] = version
    require("pytest" in requirements, "The packaging profile must pin pytest.")
    return requirements


def _instructions(spec):
    behavior = "\n".join(f"- {item.description}" for item in spec.functional_requirements)
    outcomes = "\n".join(f"- {item.observable_outcome}" for item in spec.acceptance_criteria)
    constraints = "\n".join(f"- {item}" for item in spec.implementation_constraints)
    return (
        f"# {spec.task_title}\n\nWork in the repository at `/workspace`.\n\n"
        f"{spec.problem_statement}\n\n## Required behavior\n\n{behavior}\n\n"
        f"## Expected outcomes\n\n{outcomes}\n\n## Constraints\n\n{constraints}\n"
    )


def adapt_patch_to_archive(patch_bytes: bytes, archive_bytes: bytes) -> bytes:
    """Match unified-diff hunk body line endings to each file's archived baseline EOL."""
    archive_crlf: dict[str, bool] = {}
    with tarfile.open(fileobj=io.BytesIO(archive_bytes), mode="r:") as tar:
        for member in tar:
            if not member.isfile():
                continue
            handle = tar.extractfile(member)
            if handle is None:
                continue
            raw = handle.read()
            archive_crlf[member.name] = bool(
                b"\r\n" in raw and b"\r" not in raw.replace(b"\r\n", b"")
            )

    adapted: list[bytes] = []
    use_crlf = False
    in_hunk = False
    for line in patch_bytes.splitlines(keepends=True):
        if line.startswith(b"diff --git "):
            decoded = line.rstrip(b"\r\n").decode("utf-8", errors="replace")
            match = re.fullmatch(r"diff --git a/([^ ]+) b/\1", decoded)
            path = match[1] if match else ""
            use_crlf = archive_crlf.get(path, False)
            in_hunk = False
            adapted.append(line)
            continue
        if line.startswith((b"--- ", b"+++ ")):
            in_hunk = False
            adapted.append(line)
            continue
        if line.startswith(b"@@ "):
            in_hunk = True
            adapted.append(line)
            continue
        if in_hunk and not line.startswith(b"\\ "):
            if (
                use_crlf
                and line.endswith(b"\n")
                and not line.endswith(b"\r\n")
                and (line.startswith((b" ", b"-", b"+")) or line == b"\n")
            ):
                adapted.append(line[:-1] + b"\r\n")
                continue
        adapted.append(line)
    return b"".join(adapted)


def _check_reference_paths(patch, changed_functions, modes):
    allowed = {item[0] for item in changed_functions}
    seen = set()
    for line in patch.decode("utf-8").splitlines():
        if line.startswith("diff --git "):
            match = re.fullmatch(r"diff --git a/([^ ]+) b/\1", line)
            require(match is not None, "Unsupported reference patch path.")
            path = match[1]
            safe_relative_path(path)
            require(path in allowed and path not in seen and modes.get(path) in {"100644", "100755"},
                    f"Unexpected reference patch file: {path}")
            seen.add(path)
        elif line.startswith(("--- ", "+++ ")):
            require(line[6:] in seen and line[4:6] == ("a/" if line.startswith("---") else "b/"),
                    "Unexpected reference patch file header.")
        elif line.startswith(("rename ", "copy ", "new file", "deleted file", "old mode", "new mode", "Binary files")):
            raise RepoForgeError("Reference patch contains unsupported file operations.")
    require(seen and seen == allowed, "Reference patch does not match the reviewed changed-file inventory.")


_EVALUATE = """import json
import subprocess
import sys
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree

logs = Path("/logs/verifier")
config = json.loads(Path("/tests/cases.json").read_bytes())
xml = logs / "pytest.xml"
xml.unlink(missing_ok=True)
command = [sys.executable, "-B", "-m", "pytest", "-p", "no:cacheprovider",
           "--capture=no", "--junitxml", str(xml), *config["paths"]]
exit_code = None
counts = Counter()
failed = Counter()
status = "execution_error"
reward = 0
try:
    with (logs / "pytest.log").open("w", encoding="utf-8") as log:
        exit_code = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, timeout=150).returncode
    cases = Counter()
    for case in ElementTree.parse(xml).iter("testcase"):
        node = case.get("classname") + "::" + case.get("name")
        cases[node] += 1
        failure = case.find("failure")
        if case.find("error") is not None:
            counts["error"] += 1
        elif case.find("skipped") is not None:
            counts["skipped"] += 1
        elif failure is not None:
            counts["failed"] += 1
            if failure.get("message", "").startswith(("assert ", "AssertionError")):
                failed[node] += 1
        else:
            counts["passed"] += 1
    if cases == config["required"] and exit_code == 0 and counts == {"passed": sum(cases.values())}:
        status, reward = "all_cases_passed", 1
    elif (cases == config["required"] and exit_code == 1 and failed == config["nop_failures"]
          and counts["failed"] == sum(failed.values()) and not (counts["error"] or counts["skipped"])):
        status = "expected_nop_failures"
    else:
        status = "unexpected_test_result"
except subprocess.TimeoutExpired:
    status = "timeout"
except (OSError, ElementTree.ParseError):
    pass
(logs / "evaluation.json").write_text(json.dumps({
    "command": command, "pytest_exit_code": exit_code, "status": status,
    "counts": counts, "assertion_failure_ids": sorted(failed.elements()), "reward": reward
}, indent=2) + "\\n", encoding="utf-8")
(logs / "reward.txt").write_text(f"{reward}\\n", encoding="utf-8")
"""


def render_package(
    spec, reference, reference_sha, test_patch, test_sha, archive, archive_sha,
    python_version, requirements, pythonpath, test_paths, expected,
):
    required = Counter()
    nop_failures = Counter()
    for (node, outcome), count in expected.items():
        required[node] += count
        if outcome == "assertion_failure":
            nop_failures[node] += count
    config = (
        f'schema_version = "{SCHEMA}"\n\n[verifier]\ntimeout_sec = 180.0\n\n'
        '[agent]\ntimeout_sec = 900.0\n\n[environment]\n'
        'build_timeout_sec = 600.0\nnetwork_mode = "no-network"\n'
    )
    dockerfile = (
        f"FROM python:{python_version}-bookworm\n"
        f"LABEL org.opencontainers.image.revision={spec.baseline_head_sha}\n"
        "ENV PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1\n"
        "COPY requirements.txt /tmp/repoforge-requirements.txt\n"
        "RUN command -v git && python -m pip --isolated --disable-pip-version-check "
        "install --no-deps --only-binary=:all: -r /tmp/repoforge-requirements.txt && python -m pip check\n"
        "WORKDIR /workspace\n"
        "COPY baseline.tar /tmp/repoforge-baseline.tar\n"
        f"RUN echo '{archive_sha}  /tmp/repoforge-baseline.tar' | sha256sum -c - "
        "&& tar -xf /tmp/repoforge-baseline.tar -C /workspace && rm /tmp/repoforge-baseline.tar\n"
    )
    solve = (
        "#!/bin/bash\nset -eu\ncd /workspace\n"
        f"echo '{reference_sha}  /solution/reference.patch' | sha256sum -c -\n"
        "git apply --no-index --check /solution/reference.patch\n"
        "git apply --no-index /solution/reference.patch\n"
    )
    verify = (
        "#!/bin/bash\nset -eu\nmkdir -p /logs/verifier\n"
        "echo 0 > /logs/verifier/reward.txt\ncd /workspace\n"
        f"echo '{test_sha}  /tests/test.patch' | sha256sum -c -\n"
        "git apply --no-index --check /tests/test.patch\n"
        "git apply --no-index /tests/test.patch\n"
        f"export PYTHONPATH='{pythonpath}'\n"
        "python -B /tests/evaluate.py\n"
    )
    return {
        "task/task.toml": config.encode(), "task/instruction.md": _instructions(spec).encode(),
        "task/environment/Dockerfile": dockerfile.encode(), "task/environment/baseline.tar": archive,
        "task/environment/requirements.txt": "".join(
            f"{name}=={version}\n" for name, version in sorted(requirements.items())
        ).encode(),
        "task/solution/solve.sh": solve.encode(), "task/solution/reference.patch": reference,
        "task/tests/test.sh": verify.encode(), "task/tests/test.patch": test_patch,
        "task/tests/evaluate.py": _EVALUATE.encode(),
        "task/tests/cases.json": json_bytes({"required": required, "nop_failures": nop_failures, "paths": test_paths}),
    }


def package_task(
    *, repo: Path, package: Path, contract: Path, test_bundle: Path, evidence: Path,
    verification_sha256: str, requirements_path: Path, index_file: Path,
    output: Path, workspace_root: Path,
):
    report_bytes = (evidence / "verification.json").read_bytes()
    require(digest(report_bytes) == verification_sha256, "Runtime verification evidence SHA-256 mismatch.")
    report = json.loads(report_bytes)
    meta, spec, validation, _, _ = load_and_verify_source_package(package, workspace_root=workspace_root)
    marker = PackageCompletionMarker.model_validate_json((package / "COMPLETE.json").read_bytes())
    approved = "approved_for_test_generation"
    require(
        spec.generation_status == validation.final_disposition == marker.final_disposition == approved
        and validation.planned_verification_valid
        and spec.contract_coverage_matrix == validation.contract_coverage_matrix
        and all(row.coverage_status == "covered" for row in spec.contract_coverage_matrix)
        and spec.generation_id == meta.generation_id == marker.generation_id == validation.generation_id,
        "An approved and consistent specification package is required.",
    )
    identity = {"task_id": spec.task_id, "generation_id": spec.generation_id,
                "baseline_head_sha": spec.baseline_head_sha}
    require(all(report.get(key) == value for key, value in identity.items()), "Runtime verification identity mismatch.")
    spec_bytes = (package / "task_spec.json").read_bytes()
    spec_sha = digest(spec_bytes)
    require(report["specification_sha256"] == spec_sha, "Specification SHA-256 mismatch.")
    _, clauses, fingerprint, _, contract_sha = _load_human_decisions(
        contract, candidate_id=spec.candidate_id, baseline_head_sha=spec.baseline_head_sha
    )
    require(clauses == spec.approved_contract_clauses and fingerprint == spec.human_decision_fingerprint
            == report["approved_contract_fingerprint"] and contract_sha == report["approved_contract_sha256"],
            "Approved contract differs from runtime evidence.")
    manifest_bytes = (test_bundle / "test_manifest.json").read_bytes()
    test_manifest = json.loads(manifest_bytes)
    require(digest(manifest_bytes) == report["test_manifest_sha256"]
            and all(test_manifest.get(key) == value for key, value in identity.items())
            and test_manifest["task_spec_sha256"] == spec_sha, "Independent test manifest mismatch.")
    test_patch = (test_bundle / "test.patch").read_bytes()
    reference = (evidence / "reference.patch").read_bytes()
    test_sha, reference_sha = digest(test_patch), digest(reference)
    require(test_sha == test_manifest["test_patch_sha256"] == report["independent_test_patch_sha256"]
            and reference_sha == report["reference_patch_sha256"], "Test or reference patch SHA-256 mismatch.")
    additions = read_test_additions(test_patch.decode(), {
        name: entry["sha256"] for name, entry in test_manifest["test_files"].items()
    })
    expected = check_runtime(report, test_manifest)
    require(set(report["implementation_constraints"]["plan_ids"]) ==
            {plan.plan_id for plan in spec.constraint_verification_plans}, "Constraint review plan mismatch.")

    repo = repo.resolve(strict=True)
    baseline, modes = capture_git_snapshot(repo)
    enforce_clean_baseline(baseline, spec.baseline_head_sha)
    recorded = IntegrityVerification.model_validate(report["integrity"])
    require(recorded.verified and baseline.file_hashes == recorded.before.file_hashes == recorded.after.file_hashes
            and baseline.head_sha == recorded.before.head_sha == recorded.after.head_sha
            and not recorded.before.is_dirty and not recorded.after.is_dirty, "Pinned baseline integrity mismatch.")
    _check_reference_paths(reference, report["implementation_constraints"]["changed_functions"], modes)
    destination = validate_single_output_path(
        output / "manifest.json", kind="json", repo_root=repo, workspace_root=workspace_root
    ).parent
    require(not destination.exists(), "Choose a fresh package output directory.")
    archive = baseline_archive(repo, baseline, modes)
    archive_sha = digest(archive)
    env = report["environment"]
    python_version = env["python"]
    require(re.fullmatch(r"3\.\d+\.\d+", python_version) is not None, "Unsupported Python pin.")
    requirements = _read_requirements(requirements_path, env["dependencies"])
    # The verification command is the source of truth for whether capture was disabled.
    require("--capture=no" in report["oracle"]["command"], "Expected the reviewed no-capture feature runner.")
    # Source roots come from the verified repository index supplied in the test bundle's provenance.
    require(digest(index_file.read_bytes()) == test_manifest["repo_index_sha256"], "Repository index hash mismatch.")
    index = load_and_verify_repo_index(index_file, expected_head_sha=baseline.head_sha, live_snapshot=baseline)
    roots = {safe_relative_path(name) for name in index.config.test_paths}
    require(all(roots.intersection(safe_relative_path(name).parents) and safe_relative_path(name).suffix == ".py"
                and name not in modes for name in additions), "Independent tests are outside indexed test scope.")
    pythonpath = ":".join(f"/workspace/{safe_relative_path(name)}" for name in index.config.source_roots)
    packaged_reference = adapt_patch_to_archive(reference, archive)
    packaged_reference_sha = digest(packaged_reference)
    files = render_package(
        spec, packaged_reference, packaged_reference_sha, test_patch, test_sha, archive, archive_sha, python_version,
        requirements, pythonpath, sorted(additions), expected,
    )
    files.update({
        "evidence/verification.json": report_bytes,
        "evidence/task_spec.json": spec_bytes,
        "evidence/test_manifest.json": manifest_bytes,
    })
    file_hashes = {name: digest(content) for name, content in sorted(files.items())}
    manifest = {
        **identity, "packaging_format": "repoforge-harbor-python-v1", "harbor_schema_version": SCHEMA,
        "source_issue": spec.issue_provenance.url, "repository": f"{spec.owner}/{spec.repo}",
        "specification_revision": spec.specification_revision, "specification_sha256": spec_sha,
        "approved_contract_fingerprint": fingerprint, "approved_contract_sha256": contract_sha,
        "reference_patch_sha256": packaged_reference_sha,
        "evidence_reference_patch_sha256": reference_sha,
        "reference_patch_line_endings_matched": packaged_reference != reference,
        "test_patch_sha256": test_sha,
        "runtime_verification_sha256": verification_sha256, "baseline_archive_sha256": archive_sha,
        "environment": {"base_image": f"python:{python_version}-bookworm", "dependencies": requirements,
                        "verified_input_environment": env, "harbor_execution_verified": False},
        "files": file_hashes, "package_sha256": digest(json_bytes(file_hashes)),
        "format_sources": [LAYOUT_SOURCE, CONFIG_SOURCE],
    }
    after, after_modes = capture_git_snapshot(repo)
    enforce_integrity(compare_git_snapshots(baseline, after, spec.baseline_head_sha))
    require(modes == after_modes, "Original tracked modes changed during packaging.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".harbor-stage-", dir=destination.parent) as folder:
        stage = Path(folder) / "bundle"
        for name, content in files.items():
            path = stage / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
            if path.suffix == ".sh":
                path.chmod(0o755)
        (stage / "manifest.json").write_bytes(json_bytes(manifest))
        require(not destination.exists(), "Package output directory became occupied.")
        stage.rename(destination)
    return manifest
