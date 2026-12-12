"""Run a packaged task directly in fresh Docker containers without networking."""

import argparse
import json
import re
import shlex
import subprocess
import tarfile
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree

from repoforge.harbor_packaging import digest, json_bytes, require
from repoforge.intel.errors import RepoForgeError
from repoforge.intel.git_inspector import (
    capture_git_snapshot, compare_git_snapshots, enforce_clean_baseline, enforce_integrity,
)
from repoforge.intel.output_guard import validate_single_output_path
from repoforge.workspace import safe_relative_path


def verify_outputs(logs, cases, oracle):
    reward = int((logs / "reward.txt").read_text(encoding="utf-8").strip())
    evaluation = json.loads((logs / "evaluation.json").read_bytes())
    seen, counts, failures = Counter(), Counter(), Counter()
    for case in ElementTree.parse(logs / "pytest.xml").iter("testcase"):
        node = f"{case.get('classname')}::{case.get('name')}"
        seen[node] += 1
        failure = case.find("failure")
        if case.find("error") is not None:
            counts["error"] += 1
        elif case.find("skipped") is not None:
            counts["skipped"] += 1
        elif failure is not None:
            require(failure.get("message", "").startswith(("assert ", "AssertionError")),
                    f"Non-assertion failure: {node}")
            counts["failed"] += 1
            failures[node] += 1
        else:
            counts["passed"] += 1
    expected_failures = Counter() if oracle else Counter(cases["nop_failures"])
    require(seen == cases["required"] and failures == expected_failures
            and not (counts["error"] or counts["skipped"]), "Unexpected pytest case outcomes.")
    require(
        reward == evaluation["reward"] == int(oracle)
        and evaluation["status"] == ("all_cases_passed" if oracle else "expected_nop_failures")
        and evaluation["pytest_exit_code"] == (0 if oracle else 1)
        and Counter(evaluation["counts"]) == counts
        and Counter(evaluation["assertion_failure_ids"]) == failures,
        "Reward, evaluator JSON, and pytest XML disagree.",
    )
    return {"reward": reward, "counts": dict(counts), "assertion_failure_ids": sorted(failures.elements())}


def verify_package(bundle, image_id, repo, output, workspace_root, oracle_lf_path=()):
    manifest_bytes = (bundle / "manifest.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    require(digest(json_bytes(manifest["files"])) == manifest["package_sha256"], "Manifest digest mismatch.")

    def check_package():
        require((bundle / "manifest.json").read_bytes() == manifest_bytes, "Package manifest changed.")
        for rel, sha in manifest["files"].items():
            require(digest((bundle / safe_relative_path(rel)).read_bytes()) == sha,
                    f"Packaged file hash mismatch: {rel}")

    check_package()
    task = bundle.resolve() / "task"
    cases = json.loads((task / "tests" / "cases.json").read_bytes())
    before, modes = capture_git_snapshot(repo)
    enforce_clean_baseline(before, manifest["baseline_head_sha"])
    verification = json.loads((bundle / "evidence" / "verification.json").read_bytes())
    trusted = verification["integrity"]["after"]
    require(before.file_hashes == trusted["file_hashes"], "Target differs from the verified baseline.")
    report_path = validate_single_output_path(
        output / "report.json", kind="json", repo_root=repo, workspace_root=workspace_root
    )
    dest = report_path.parent
    require(not dest.is_relative_to(bundle.resolve()), "Choose an output outside the packaged input.")
    dest.mkdir(parents=True)
    require(re.fullmatch(r"sha256:[0-9a-f]{64}", image_id) is not None, "Use an immutable built image ID.")
    trace = dest / "docker-commands.jsonl"
    report = {"disposition": "DIRECT_DOCKER_FAILED", "harbor_runtime_verified": False,
              "baseline_head_sha": before.head_sha, "package_sha256": manifest["package_sha256"], "trials": {}}
    normalize = {}
    if oracle_lf_path:
        reviewed = {name for name, _ in verification["implementation_constraints"]["changed_functions"]}
        with tarfile.open(task / "environment" / "baseline.tar") as archive:
            for name in oracle_lf_path:
                safe_relative_path(name)
                require(name in reviewed, f"Line ending normalization outside reviewed reference scope: {name}")
                member = archive.getmember(name)
                require(member.isfile(), f"Expected a regular archived source file: {name}")
                source = archive.extractfile(member).read()
                require(b"\r\n" in source and b"\r" not in source.replace(b"\r\n", b""),
                        f"Expected CRLF source: {name}")
                normalize[name] = digest(source)
    report["oracle_crlf_normalized_files"] = normalize

    def docker(*args, timeout=45, check=True):
        command = ["docker", *args]
        with trace.open("a", encoding="utf-8") as log:
            log.write(json.dumps({"command": command}) + "\n")
        result = subprocess.run(command, capture_output=True, encoding="utf-8", errors="replace", timeout=timeout)
        with trace.open("a", encoding="utf-8") as log:
            log.write(json.dumps({"returncode": result.returncode, "stdout": result.stdout,
                                  "stderr": result.stderr}) + "\n")
        if check:
            require(result.returncode == 0, f"Docker {args[0]} failed. See {trace.name}.")
        return result.stdout

    def mount(source, destination, readonly=False):
        require("," not in str(source), "Docker mount source cannot contain a comma.")
        return f"type=bind,src={source},dst={destination}" + (",readonly" if readonly else "")

    try:
        metadata = json.loads(docker("image", "inspect", image_id))[0]
        require(metadata["Id"] == image_id and metadata["Os"] == "linux" and metadata["Architecture"] == "amd64"
                and metadata["Config"]["Labels"]["org.opencontainers.image.revision"] == before.head_sha,
                "Built image identity, platform, or revision mismatch.")
        report["image"] = {key: metadata.get(key) for key in ("Id", "RepoTags", "RepoDigests", "Os", "Architecture")}
        for name in ("nop", "oracle"):
            oracle = name == "oracle"
            folder = dest / name
            logs = folder / "verifier"
            logs.mkdir(parents=True)
            mounts = ["--mount", mount(task / "tests", "/tests", True),
                      "--mount", mount(logs, "/logs/verifier")]
            command = "bash /tests/test.sh"
            if oracle:
                mounts.extend(["--mount", mount(task / "solution", "/solution", True)])
                command = "bash /solution/solve.sh && bash /tests/test.sh"
                if normalize:
                    script = (
                        "from pathlib import Path\nfrom hashlib import sha256\n"
                        f"for name, expected in {normalize!r}.items():\n"
                        "    path = Path('/workspace') / name\n"
                        "    raw = path.read_bytes()\n"
                        "    if sha256(raw).hexdigest() != expected: raise SystemExit('Archive hash mismatch')\n"
                        "    path.write_bytes(raw.replace(b'\\r\\n', b'\\n'))\n"
                        "    print(f'Normalized CRLF in {path} after verifying {expected}', flush=True)\n"
                    )
                    command = f"python -B -c {shlex.quote(script)} && {command}"
            container = docker("create", "--pull=never", "--platform", "linux/amd64", "--network", "none",
                               *mounts, image_id, "bash", "-c", command).strip()
            require(re.fullmatch(r"[0-9a-f]{64}", container) is not None, "Unexpected container ID.")
            try:
                state = json.loads(docker("container", "inspect", container))[0]
                require(state["Image"] == image_id and state["HostConfig"]["NetworkMode"] == "none",
                        "Container differs from the pinned image or network configuration.")
                expected_mounts = {"/tests": False, "/logs/verifier": True}
                if oracle:
                    expected_mounts["/solution"] = False
                require({item["Destination"]: item["RW"] for item in state["Mounts"]} == expected_mounts,
                        "Unexpected container mounts.")
                (folder / "container.json").write_bytes(json_bytes({
                    "id": container, "image": image_id, "network_mode": "none", "mounts": state["Mounts"]
                }))
                docker("start", "--attach", container, timeout=210, check=False)
                exit_code = docker("container", "inspect", "--format", "{{.State.ExitCode}}", container).strip()
                require(exit_code == "0", f"{name} entry point exited {exit_code}.")
                report["trials"][name] = verify_outputs(logs, cases, oracle)
            finally:
                docker("rm", "-f", container)
        check_package()
        report["disposition"] = "DIRECT_DOCKER_VERIFIED"
    finally:
        after, after_modes = capture_git_snapshot(repo)
        integrity = compare_git_snapshots(before, after, manifest["baseline_head_sha"])
        report["repository_integrity"] = integrity.model_dump(mode="json")
        report["tracked_modes_unchanged"] = after_modes == modes
        if not integrity.verified or modes != after_modes:
            report["disposition"] = "DIRECT_DOCKER_FAILED"
        report_path.write_bytes(json_bytes(report))
        enforce_integrity(integrity)
        require(modes == after_modes, "Target Git modes changed.")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--image-id", required=True)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--oracle-lf-path", action="append", default=[],
                        help="Normalize a reviewed source file's CRLF in the disposable Oracle container.")
    try:
        report = verify_package(**vars(parser.parse_args()), workspace_root=Path.cwd())
    except (RepoForgeError, OSError, ValueError, ElementTree.ParseError, subprocess.TimeoutExpired) as exc:
        parser.exit(1, f"Direct Docker verification failed: {exc}\n")
    print(report["disposition"])


if __name__ == "__main__":
    main()
