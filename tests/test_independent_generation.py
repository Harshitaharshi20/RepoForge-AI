from pathlib import Path, PurePosixPath
from types import SimpleNamespace

import pytest

from repoforge.generate.providers import MockProvider
from repoforge.intel.errors import RepoForgeError
from repoforge.intel.git_inspector import capture_git_snapshot
from repoforge.test_generation import AuthoredTestSuite, _bind_inventory, generate_tests
from repoforge.workspace import provision_workspace


def test_workspace_uses_verified_copy_and_removes_only_owned_directory(make_git_repo, tmp_path):
    repo = make_git_repo("original", {"tests/test_existing.py": "def test_original(): pass\n"})
    before, modes = capture_git_snapshot(repo)
    additions = {"tests/test_generated.py": b"def test_generated(): pass\n"}
    with provision_workspace(
        repo, before, modes, workspace_root=tmp_path, additions=additions,
        test_roots={PurePosixPath("tests")},
    ) as checkout:
        assert checkout.is_relative_to(tmp_path / "artifacts" / "workspaces")
        assert not (checkout / ".git").exists()
        assert (checkout / "tests/test_generated.py").read_bytes() == additions["tests/test_generated.py"]
        assert (checkout / "tests/test_existing.py").read_bytes() == (repo / "tests/test_existing.py").read_bytes()
        assert not (repo / "tests/test_generated.py").exists()
    assert not checkout.exists()
    assert capture_git_snapshot(repo) == (before, modes)


@pytest.mark.parametrize("path", [
    "tests/../test_escape.py", "tests\\test_escape.py", "tests/test_escape.py:stream",
    "tests/.git/test_escape.py", "tests/test_existing.py", "outside/test_new.py",
])
def test_workspace_rejects_unsafe_test_additions(make_git_repo, tmp_path, path):
    repo = make_git_repo("original", {"tests/test_existing.py": "def test_original(): pass\n"})
    before, modes = capture_git_snapshot(repo)
    with pytest.raises(RepoForgeError):
        with provision_workspace(
            repo, before, modes, workspace_root=tmp_path, additions={path: b"pass\n"},
            test_roots={PurePosixPath("tests")},
        ):
            pytest.fail("Unsafe checkout was published")
    assert not list((tmp_path / "artifacts" / "workspaces").iterdir())
    assert capture_git_snapshot(repo) == (before, modes)


def test_inventory_binds_only_executable_approved_scenarios():
    spec = SimpleNamespace(
        test_scenarios=[
            SimpleNamespace(scenario_id="TS-1", verification_method="cli_test",
                            acceptance_criterion_ids=["AC-1"]),
        ],
        contract_coverage_matrix=[
            SimpleNamespace(clause_id="CL-1", referenced_test_scenarios=["TS-1"]),
        ],
    )
    suite = AuthoredTestSuite.model_validate({
        "authored_by": "test fixture",
        "files": [{"path": "tests/test_new.py", "source": "def test_new(): assert False\n",
                   "scenarios_by_test": {"test_new": ["TS-1"]}}],
    })
    result = _bind_inventory(suite, spec)
    assert result["tests/test_new.py"]["tests"]["test_new"] == {
        "scenario_ids": ["TS-1"], "acceptance_criterion_ids": ["AC-1"], "clause_ids": ["CL-1"],
    }
    suite.files[0].scenarios_by_test["test_new"] = ["TS-unknown"]
    with pytest.raises(RepoForgeError, match="Invalid executable scenario binding"):
        _bind_inventory(suite, spec)


def test_review_required_package_is_rejected_before_provider(monkeypatch, tmp_path):
    marker = tmp_path / "COMPLETE.json"
    marker.write_text(
        '{"task_id":"task","generation_id":"revision","final_disposition":"review_required"}',
        encoding="utf-8",
    )
    spec = SimpleNamespace(task_id="task", generation_id="revision", candidate_id="candidate",
                           baseline_head_sha="0" * 40)
    monkeypatch.setattr(
        "repoforge.test_generation.load_and_verify_source_package",
        lambda *args, **kwargs: (None, spec, None, None, "."),
    )
    with pytest.raises(RepoForgeError, match="requires a consistent approved task package"):
        generate_tests(
            repo=Path("unused"), repo_index_path=Path("unused"), package=tmp_path,
            provider=MockProvider(raw_response=lambda _: pytest.fail("Provider should not run")),
            output=tmp_path / "artifacts" / "test", workspace_root=tmp_path,
        )


def test_generation_rejects_output_nested_inside_approved_package(make_git_repo, monkeypatch, tmp_path):
    repo = make_git_repo("original", {"tests/test_existing.py": "def test_original(): pass\n"})
    baseline, _ = capture_git_snapshot(repo)
    package = tmp_path / "artifacts" / "approved"
    package.mkdir(parents=True)
    (package / "COMPLETE.json").write_text(
        '{"task_id":"task","generation_id":"revision","final_disposition":"approved_for_test_generation"}',
        encoding="utf-8",
    )
    spec = SimpleNamespace(
        task_id="task", generation_id="revision", candidate_id="candidate",
        baseline_head_sha=baseline.head_sha, generation_status="approved_for_test_generation",
        contract_coverage_matrix=[], approved_contract_clauses=[],
    )
    validation = SimpleNamespace(
        **vars(spec), final_disposition="approved_for_test_generation", planned_verification_valid=True,
    )
    monkeypatch.setattr(
        "repoforge.test_generation.load_and_verify_source_package",
        lambda *args, **kwargs: (spec, spec, validation, None, "."),
    )
    monkeypatch.setattr("repoforge.test_generation.load_and_verify_repo_index", lambda *args, **kwargs: None)
    output = package / "generated"
    with pytest.raises(RepoForgeError, match="outside the specification package"):
        generate_tests(
            repo=repo, repo_index_path=Path("unused"), package=package,
            provider=MockProvider(raw_response=lambda _: pytest.fail("Provider should not run")),
            output=output, workspace_root=tmp_path,
        )
    assert not output.exists()
