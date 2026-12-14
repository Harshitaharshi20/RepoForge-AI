import io
import json
import subprocess
import tarfile
import tomllib
from collections import Counter
from types import SimpleNamespace

import pytest

from repoforge.harbor_packaging import (
    GATES,
    _EVALUATE,
    _check_reference_paths,
    adapt_patch_to_archive,
    check_runtime,
    digest,
    render_package,
)
from repoforge.intel.errors import RepoForgeError


def _cases(status, outcome, exit_code):
    return {
        "status": status, "exit_code": exit_code,
        "cases": [{"node": "tests.test_feature::test_feature", "outcome": outcome}],
        "pytest_summary": "1 passed", "counts": {"passed": 1, "xpassed": 0},
    }


def test_runtime_evidence_cannot_pass_on_gate_flags_alone():
    nop = _cases("assertion_failures_observed", "assertion_failure", 1)
    oracle = _cases("passed_on_baseline", "passed", 0)
    report = {
        "runtime_verified": True, "gates": dict.fromkeys(GATES, True), "nop": nop, "oracle": oracle,
        "expected_nop_failure_ids": ["tests.test_feature::test_feature"],
        "regression": {"baseline": oracle, "reference": oracle, "new_failure_ids": []},
        "mutations": {"missing": {"killed": True, "expected_test": "test_feature", "result": nop}},
    }
    manifest = {"baseline_check": nop}
    assert check_runtime(report, manifest) == Counter({("tests.test_feature::test_feature", "assertion_failure"): 1})
    with pytest.raises(RepoForgeError, match="inconsistent"):
        check_runtime({**report, "oracle": nop}, manifest)
    with pytest.raises(RepoForgeError, match="required"):
        check_runtime({**report, "gates": {"nop": True}}, manifest)


def test_render_separates_reference_and_tests_from_build_context():
    spec = SimpleNamespace(
        task_title="A feature", problem_statement="Add behavior.", functional_requirements=[],
        acceptance_criteria=[], implementation_constraints=[], baseline_head_sha="a" * 40,
    )
    arguments = (
        spec, b"PRIVATE_SOLUTION", digest(b"PRIVATE_SOLUTION"), b"PRIVATE_TEST", digest(b"PRIVATE_TEST"),
        b"baseline", digest(b"baseline"), "3.13.1", {"pytest": "9.2.0"}, "/workspace/src",
        ["tests/test_feature.py"], Counter({("tests.test_feature::test_feature", "assertion_failure"): 1}),
    )
    files = render_package(*arguments)
    assert files == render_package(*arguments)
    assert tomllib.loads(files["task/task.toml"].decode())["schema_version"] == "1.4"
    for name, contents in files.items():
        if name.startswith("task/environment/") or name == "task/instruction.md":
            assert b"PRIVATE_SOLUTION" not in contents and b"PRIVATE_TEST" not in contents
    assert files["task/solution/reference.patch"] == b"PRIVATE_SOLUTION"


def test_reference_rejects_unreviewed_paths():
    patch = b"diff --git a/src/tool.py b/src/tool.py\n--- a/src/tool.py\n+++ b/src/tool.py\n"
    _check_reference_paths(patch, [["src/tool.py", "main"]], {"src/tool.py": "100644"})
    with pytest.raises(RepoForgeError, match="Unexpected reference"):
        _check_reference_paths(patch, [["src/other.py", "main"]], {"src/tool.py": "100644"})


@pytest.mark.parametrize(("returncode", "failure", "reward", "status"), [
    (0, "", 1, "all_cases_passed"),
    (1, '<failure message="assert result"/>', 0, "expected_nop_failures"),
    (1, '<failure message="ImportError"/>', 0, "unexpected_test_result"),
    (0, '<skipped message="unexpected"/>', 0, "unexpected_test_result"),
])
def test_packaged_evaluator_reward_contract(tmp_path, monkeypatch, returncode, failure, reward, status):
    path = tmp_path / "cases.json"
    node = "tests.test_feature::test_feature"
    path.write_text(json.dumps({"paths": ["tests/test_feature.py"], "required": {node: 1},
                                "nop_failures": {node: 1}}), encoding="utf-8")

    def write_xml(*args, **kwargs):
        (tmp_path / "pytest.xml").write_text(
            f'<testsuite><testcase classname="tests.test_feature" name="test_feature">{failure}'
            '</testcase></testsuite>', encoding="utf-8",
        )
        return SimpleNamespace(returncode=returncode)

    monkeypatch.setattr(subprocess, "run", write_xml)
    source = _EVALUATE.replace('"/logs/verifier"', json.dumps(str(tmp_path))).replace(
        '"/tests/cases.json"', json.dumps(str(path))
    )
    exec(compile(source, "evaluate.py", "exec"), {})
    assert (tmp_path / "reward.txt").read_text() == f"{reward}\n"
    result = json.loads((tmp_path / "evaluation.json").read_bytes())
    assert result["status"] == status
    assert result["pytest_exit_code"] == returncode


def test_adapt_patch_to_archive_matches_crlf_and_lf_files():
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:") as tar:
        for name, data in [
            ("src/crlf_mod.py", b"line1\r\nline2\r\n"),
            ("src/lf_mod.py", b"line1\nline2\n"),
        ]:
            info = tarfile.TarInfo(name=name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    archive_bytes = buf.getvalue()

    lf_patch = (
        b"diff --git a/src/crlf_mod.py b/src/crlf_mod.py\n"
        b"--- a/src/crlf_mod.py\n"
        b"+++ b/src/crlf_mod.py\n"
        b"@@ -1,2 +1,2 @@\n"
        b" line1\n"
        b"-line2\n"
        b"+line2_new\n"
        b"diff --git a/src/lf_mod.py b/src/lf_mod.py\n"
        b"--- a/src/lf_mod.py\n"
        b"+++ b/src/lf_mod.py\n"
        b"@@ -1,2 +1,2 @@\n"
        b" line1\n"
        b"-line2\n"
        b"+line2_new\n"
    )
    adapted = adapt_patch_to_archive(lf_patch, archive_bytes)
    assert adapted == (
        b"diff --git a/src/crlf_mod.py b/src/crlf_mod.py\n"
        b"--- a/src/crlf_mod.py\n"
        b"+++ b/src/crlf_mod.py\n"
        b"@@ -1,2 +1,2 @@\n"
        b" line1\r\n"
        b"-line2\r\n"
        b"+line2_new\r\n"
        b"diff --git a/src/lf_mod.py b/src/lf_mod.py\n"
        b"--- a/src/lf_mod.py\n"
        b"+++ b/src/lf_mod.py\n"
        b"@@ -1,2 +1,2 @@\n"
        b" line1\n"
        b"-line2\n"
        b"+line2_new\n"
    )
    assert adapt_patch_to_archive(lf_patch, buf.getvalue()).endswith(b"+line2_new\n")
