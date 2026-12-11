"""Adversarial and safety-hardening regression tests for RepoForge Intel v1."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Callable

import pytest

from repoforge.intel import engine
from repoforge.intel.errors import GitCommandError
from repoforge.intel.errors import IntegrityViolationError
from repoforge.intel.errors import UnsafeOutputPathError
from repoforge.intel.git_inspector import capture_git_snapshot
from repoforge.intel.output_guard import validate_output_destinations


def _run_cli(
    args: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "repoforge", *args],
        cwd=str(cwd) if cwd else None,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def _git(repo: Path, *args: str) -> str:
    res = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=True,
    )
    return res.stdout.strip()


def test_reject_output_inside_target_repository(
    make_git_repo: Callable[[str, dict[str, str]], Path],
    tmp_path: Path,
) -> None:
    repo = make_git_repo(
        "target_repo",
        {"src/pkg/__init__.py": "X = 1\n"},
    )
    with pytest.raises(UnsafeOutputPathError, match="inside target repository"):
        validate_output_destinations(
            out_path=repo / "artifacts" / "out.json",
            report_path=tmp_path / "reports" / "rep.md",
            repo_root=repo,
            workspace_root=tmp_path,
            allow_custom_output_dir=True,
        )

    proc = _run_cli(
        [
            "analyze",
            "--repo",
            str(repo),
            "--out",
            str(repo / "bad.json"),
            "--report",
            str(tmp_path / "ok.md"),
            "--allow-custom-output-dir",
        ]
    )
    assert proc.returncode != 0
    assert not (repo / "bad.json").exists()
    assert not (tmp_path / "ok.md").exists()


def test_reject_protected_workspace_files_and_dirs(
    make_git_repo: Callable[[str, dict[str, str]], Path],
    tmp_path: Path,
) -> None:
    repo = make_git_repo("clean_pkg", {"src/pkg/__init__.py": ""})
    ws = tmp_path / "ws"
    for rel_file in (
        "reports/baseline.txt",
        "baseline.txt",
        ".gitignore",
        "AGENTS.md",
        "README.md",
        "pyproject.toml",
    ):
        target = ws / rel_file
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("protected\n", encoding="utf-8")

    for rel_dir in ("target", "repoforge", "tests", ".git", ".venv"):
        (ws / rel_dir).mkdir(parents=True, exist_ok=True)

    for rel_file in (
        "reports/baseline.txt",
        "baseline.txt",
        ".gitignore",
        "AGENTS.md",
        "README.md",
        "pyproject.toml",
    ):
        with pytest.raises(UnsafeOutputPathError, match="protected"):
            validate_output_destinations(
                out_path=ws / "artifacts" / "ok.json",
                report_path=ws / rel_file,
                repo_root=repo,
                workspace_root=ws,
            )

    for rel_dir in ("target", "repoforge", "tests", ".git", ".venv"):
        with pytest.raises(UnsafeOutputPathError, match="protected workspace directory"):
            validate_output_destinations(
                out_path=ws / rel_dir / "leak.json",
                report_path=ws / "reports" / "ok.md",
                repo_root=repo,
                workspace_root=ws,
            )


def test_reject_unapproved_output_dir_unrelated_overwrite_and_identical_paths(
    make_git_repo: Callable[[str, dict[str, str]], Path],
    tmp_path: Path,
) -> None:
    repo = make_git_repo("guard_repo", {"src/pkg/__init__.py": ""})
    ws = tmp_path / "ws"
    (ws / "artifacts").mkdir(parents=True)
    (ws / "reports").mkdir(parents=True)

    # Default disallows writing outside artifacts/ and reports/.
    with pytest.raises(UnsafeOutputPathError, match="approved workspace directories"):
        validate_output_destinations(
            out_path=ws / "custom" / "index.json",
            report_path=ws / "reports" / "rep.md",
            repo_root=repo,
            workspace_root=ws,
        )

    # Identical destinations rejected.
    same = ws / "artifacts" / "same.json"
    with pytest.raises(UnsafeOutputPathError, match="identical"):
        validate_output_destinations(
            out_path=same,
            report_path=same,
            repo_root=repo,
            workspace_root=ws,
        )

    # Unrelated existing files protected from accidental overwrite.
    unrelated_json = ws / "artifacts" / "other.json"
    unrelated_json.write_text('{"custom": true}\n', encoding="utf-8")
    with pytest.raises(UnsafeOutputPathError, match="unrelated existing file"):
        validate_output_destinations(
            out_path=unrelated_json,
            report_path=ws / "reports" / "rep.md",
            repo_root=repo,
            workspace_root=ws,
        )

    unrelated_md = ws / "reports" / "notes.md"
    unrelated_md.write_text("# Personal Notes\n", encoding="utf-8")
    with pytest.raises(UnsafeOutputPathError, match="unrelated existing file"):
        validate_output_destinations(
            out_path=ws / "artifacts" / "index.json",
            report_path=unrelated_md,
            repo_root=repo,
            workspace_root=ws,
        )


def test_reject_output_via_junction_or_symlink(
    make_git_repo: Callable[[str, dict[str, str]], Path],
    tmp_path: Path,
) -> None:
    repo = make_git_repo("link_target_repo", {"src/pkg/__init__.py": ""})
    ws = tmp_path / "ws"
    (ws / "artifacts").mkdir(parents=True)
    (ws / "reports").mkdir(parents=True)

    link_dir = ws / "artifacts" / "escape_link"
    if sys.platform == "win32":
        res = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link_dir), str(repo)],
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode != 0:
            pytest.skip(f"Windows junction creation failed: {res.stderr.strip()}")
    else:
        try:
            link_dir.symlink_to(repo, target_is_directory=True)
        except OSError as exc:
            pytest.skip(f"Symlink creation unavailable: {exc}")

    with pytest.raises(UnsafeOutputPathError, match="symlink/junction"):
        validate_output_destinations(
            out_path=link_dir / "leak.json",
            report_path=ws / "reports" / "rep.md",
            repo_root=repo,
            workspace_root=ws,
        )


def test_reject_output_via_mocked_junction_or_symlink(
    make_git_repo: Callable[[str, dict[str, str]], Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Always exercise symlink/junction output rejection even when OS denies link creation."""
    from repoforge.intel import output_guard

    repo = make_git_repo("mock_link_repo", {"src/pkg/__init__.py": ""})
    ws = tmp_path / "ws"
    (ws / "artifacts" / "sub").mkdir(parents=True)
    (ws / "reports").mkdir(parents=True)

    link_parent = (ws / "artifacts" / "sub").resolve()
    orig_is_link = output_guard.is_reparse_or_symlink
    orig_realpath = os.path.realpath

    monkeypatch.setattr(
        output_guard,
        "is_reparse_or_symlink",
        lambda p: (
            True if Path(os.path.abspath(p)) == link_parent else orig_is_link(p)
        ),
    )
    monkeypatch.setattr(
        output_guard.os.path,
        "realpath",
        lambda p, **kwargs: (
            str(repo) if Path(p) == link_parent else orig_realpath(p, **kwargs)
        ),
    )

    with pytest.raises(UnsafeOutputPathError, match="symlink/junction"):
        validate_output_destinations(
            out_path=ws / "artifacts" / "sub" / "leak.json",
            report_path=ws / "reports" / "rep.md",
            repo_root=repo,
            workspace_root=ws,
        )


def test_configuration_path_traversal_rejected_with_warnings(
    make_git_repo: Callable[[str, dict[str, str]], Path],
    tmp_path: Path,
) -> None:
    external_dir = tmp_path / "external_code"
    external_dir.mkdir()
    (external_dir / "secret.py").write_text("SECRET = 42\n", encoding="utf-8")

    repo = make_git_repo(
        "trav_repo",
        {
            "pyproject.toml": (
                "[project]\n"
                "name = 'travpkg'\n"
                "version = '0.1.0'\n"
                "[tool.ruff]\n"
                "src = ['../external_code', 'src']\n"
                "[tool.pytest.ini_options]\n"
                "testpaths = ['../external_code', 'tests']\n"
                "[tool.mypy]\n"
                "files = ['../external_code', 'tests/typing']\n"
            ),
            "src/travpkg/__init__.py": "OK = True\n",
            "tests/test_ok.py": "def test_ok():\n    assert True\n",
            "tests/typing/typing_ok.py": "x: int = 1\n",
        },
    )

    index = engine.analyze_repository(repo)
    assert index.config.source_roots == ["src"]
    assert index.config.test_paths == ["tests"]
    assert index.config.typing_paths == ["tests/typing"]
    assert any("Rejected configuration path" in w for w in index.warnings)
    assert all("external_code" not in m.relative_path for m in index.modules)


def test_initially_dirty_repositories_rejected(
    make_git_repo: Callable[[str, dict[str, str]], Path],
) -> None:
    # 1. Unstaged tracked modification
    repo_unstaged = make_git_repo("dirty_unstaged", {"src/pkg/__init__.py": "A = 1\n"})
    (repo_unstaged / "src/pkg/__init__.py").write_text("A = 2\n", encoding="utf-8")
    with pytest.raises(IntegrityViolationError, match="Clean baseline required"):
        engine.analyze_repository(repo_unstaged)

    # 2. Staged modification
    repo_staged = make_git_repo("dirty_staged", {"src/pkg/__init__.py": "A = 1\n"})
    (repo_staged / "src/pkg/__init__.py").write_text("A = 2\n", encoding="utf-8")
    _git(repo_staged, "add", "src/pkg/__init__.py")
    with pytest.raises(IntegrityViolationError, match="Clean baseline required"):
        engine.analyze_repository(repo_staged)

    # 3. Non-ignored untracked file
    repo_untracked = make_git_repo("dirty_untracked", {"src/pkg/__init__.py": "A = 1\n"})
    (repo_untracked / "scratch.py").write_text("X = 1\n", encoding="utf-8")
    with pytest.raises(IntegrityViolationError, match="Clean baseline required"):
        engine.analyze_repository(repo_untracked)


def test_untracked_and_ignored_python_files_excluded(
    make_git_repo: Callable[[str, dict[str, str]], Path],
) -> None:
    repo = make_git_repo(
        "ignored_repo",
        {
            ".gitignore": "src/pkg/ignored_mod.py\ntests/ignored_test.py\nignored_pkg/\n",
            "pyproject.toml": "[project]\nname = 'pkg'\nversion = '0.1.0'\n",
            "src/pkg/__init__.py": "OK = 1\n",
            "tests/test_pkg.py": "import pkg\ndef test_ok():\n    assert pkg.OK == 1\n",
        },
    )

    # Create gitignored .py files inside package, test dir, and a separate ignored package.
    (repo / "src/pkg/ignored_mod.py").write_text("def hidden(): pass\n", encoding="utf-8")
    (repo / "tests/ignored_test.py").write_text("def test_hidden(): pass\n", encoding="utf-8")
    (repo / "ignored_pkg").mkdir()
    (repo / "ignored_pkg/__init__.py").write_text("SECRET = 1\n", encoding="utf-8")

    index = engine.analyze_repository(repo)
    assert index.integrity.before.is_dirty is False
    assert [m.module_name for m in index.modules] == ["pkg"]
    assert [t.relative_path for t in index.tests] == ["tests/test_pkg.py"]


def test_tracked_git_symlink_120000_handled_without_reading_external_target(
    make_git_repo: Callable[[str, dict[str, str]], Path],
    tmp_path: Path,
) -> None:
    external_secret = tmp_path / "external_secret.py"
    external_secret.write_text("SUPER_SECRET = 'do-not-read'\n", encoding="utf-8")

    repo = make_git_repo(
        "git_symlink_repo",
        {
            "pyproject.toml": "[project]\nname = 'sympkg'\nversion = '0.1.0'\n",
            "src/sympkg/__init__.py": "VAL = 1\n",
            "tests/test_sym.py": "import sympkg\ndef test_val():\n    assert sympkg.VAL == 1\n",
        },
    )

    # Create a Git mode-120000 symlink entry directly in the index without OS symlink privileges.
    blob_sha = subprocess.run(
        ["git", "-C", str(repo), "hash-object", "-w", "--stdin"],
        input=str(external_secret),
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    _git(
        repo,
        "update-index",
        "--add",
        "--cacheinfo",
        f"120000,{blob_sha},src/sympkg/linked.py",
    )
    _git(repo, "commit", "-m", "add tracked git symlink")
    # Materialize stub if git checkout didn't create working tree file after update-index.
    _git(repo, "checkout", "--", "src/sympkg/linked.py")

    index = engine.analyze_repository(repo)
    assert [m.module_name for m in index.modules] == ["sympkg"]
    assert len(index.integrity.before.tracked_symlinks) == 1
    meta = index.integrity.before.tracked_symlinks[0]
    assert meta.relative_path == "src/sympkg/linked.py"
    assert meta.git_mode == "120000"
    assert meta.target == str(external_secret)
    assert any("Skipped tracked symlink 'src/sympkg/linked.py'" in w for w in index.warnings)


def test_os_symlink_and_broken_symlink_handled_safely(
    make_git_repo: Callable[[str, dict[str, str]], Path],
    tmp_path: Path,
) -> None:
    external_file = tmp_path / "outside.py"
    external_file.write_text("SECRET_CONST = 99\n", encoding="utf-8")

    repo = make_git_repo(
        "os_symlink_repo",
        {
            "pyproject.toml": "[project]\nname = 'ossym'\nversion = '0.1.0'\n",
            "src/ossym/__init__.py": "VAL = 1\n",
        },
    )

    ext_link = repo / "src/ossym/ext_link.py"
    broken_link = repo / "src/ossym/broken_link.py"
    try:
        ext_link.symlink_to(external_file)
        broken_link.symlink_to(tmp_path / "missing_target.py")
    except OSError as exc:
        pytest.skip(f"OS symlink creation unavailable without elevated privilege: {exc}")

    _git(repo, "add", "src/ossym/ext_link.py", "src/ossym/broken_link.py")
    _git(repo, "commit", "-m", "add os symlinks")

    index = engine.analyze_repository(repo)
    assert [m.module_name for m in index.modules] == ["ossym"]
    by_path = {s.relative_path: s for s in index.integrity.before.tracked_symlinks}
    assert set(by_path) == {"src/ossym/broken_link.py", "src/ossym/ext_link.py"}
    assert by_path["src/ossym/broken_link.py"].is_broken is True
    assert by_path["src/ossym/ext_link.py"].is_broken is False


def test_mocked_os_symlink_and_broken_symlink_without_reading_external(
    make_git_repo: Callable[[str, dict[str, str]], Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Always verify symlink hashing and broken-symlink handling without OS link privileges."""
    from repoforge.intel import git_inspector

    external_file = tmp_path / "external_do_not_read.py"
    external_file.write_text("SECRET = 123\n", encoding="utf-8")

    repo = make_git_repo(
        "mock_sym_repo",
        {
            "src/sym/__init__.py": "OK = 1\n",
            "src/sym/ext_link.py": "placeholder\n",
            "src/sym/broken_link.py": "placeholder\n",
        },
    )
    resolved_repo = repo.resolve()
    ext_path = resolved_repo / "src/sym/ext_link.py"
    broken_path = resolved_repo / "src/sym/broken_link.py"

    orig_is_reparse = git_inspector.is_reparse_or_symlink
    orig_is_symlink = Path.is_symlink
    orig_exists = Path.exists
    orig_readlink = os.readlink

    monkeypatch.setattr(
        git_inspector,
        "is_reparse_or_symlink",
        lambda p: True if p in {ext_path, broken_path} else orig_is_reparse(p),
    )
    monkeypatch.setattr(
        Path,
        "is_symlink",
        lambda self: True if self in {ext_path, broken_path} else orig_is_symlink(self),
    )
    monkeypatch.setattr(
        Path,
        "exists",
        lambda self: False if self == broken_path else orig_exists(self),
    )
    monkeypatch.setattr(
        os,
        "readlink",
        lambda p: (
            str(external_file)
            if Path(p) == ext_path
            else (str(tmp_path / "missing.py") if Path(p) == broken_path else orig_readlink(p))
        ),
    )

    ext_digest, ext_meta = git_inspector._inspect_tracked_entry(
        resolved_repo, "src/sym/ext_link.py", "120000"
    )
    broken_digest, broken_meta = git_inspector._inspect_tracked_entry(
        resolved_repo, "src/sym/broken_link.py", "120000"
    )

    assert ext_meta is not None and ext_meta.os_is_symlink is True
    assert ext_meta.is_broken is False
    assert ext_meta.target == str(external_file)
    assert broken_meta is not None and broken_meta.is_broken is True
    assert ext_digest != broken_digest
    assert len(ext_digest) == 64 and len(broken_digest) == 64


def test_incorrect_baseline_sha_rejected_before_ast_scanning(
    make_git_repo: Callable[[str, dict[str, str]], Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = make_git_repo("sha_fail_fast", {"src/pkg/__init__.py": "A = 1\n"})

    def _boom(*args, **kwargs):
        raise AssertionError("AST scanner should not execute on expected_head mismatch")

    monkeypatch.setattr(engine, "index_source_tree", _boom)

    with pytest.raises(IntegrityViolationError, match="did not match expected"):
        engine.analyze_repository(repo, expected_head="0" * 40)


def test_inherited_git_env_vars_ignored(
    make_git_repo: Callable[[str, dict[str, str]], Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo_a = make_git_repo("repo_a", {"src/pkga/__init__.py": "A = 1\n"})
    repo_b = make_git_repo("repo_b", {"src/pkgb/__init__.py": "B = 2\n"})

    head_a, _ = capture_git_snapshot(repo_a)
    head_b, _ = capture_git_snapshot(repo_b)
    assert head_a.head_sha != head_b.head_sha

    monkeypatch.setenv("GIT_DIR", str(repo_b / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(repo_b))

    snap_a, _ = capture_git_snapshot(repo_a)
    assert snap_a.head_sha == head_a.head_sha.lower()


def test_git_subprocess_timeout_raises_clear_error(
    make_git_repo: Callable[[str, dict[str, str]], Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = make_git_repo("timeout_repo", {"src/pkg/__init__.py": ""})

    def _timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd=args[0], timeout=30.0)

    monkeypatch.setattr(subprocess, "run", _timeout)
    with pytest.raises(GitCommandError, match="timed out"):
        capture_git_snapshot(repo)


def test_repeatable_report_generation_in_approved_dirs(
    make_git_repo: Callable[[str, dict[str, str]], Path],
    tmp_path: Path,
) -> None:
    repo = make_git_repo(
        "repeat_repo",
        {
            "pyproject.toml": "[project]\nname = 'reppkg'\nversion = '0.1.0'\n",
            "src/reppkg/__init__.py": "def fn() -> int:\n    return 1\n",
            "tests/test_fn.py": "from reppkg import fn\ndef test_fn():\n    assert fn() == 1\n",
        },
    )

    ws = tmp_path / "workspace"
    (ws / "artifacts").mkdir(parents=True)
    (ws / "reports").mkdir(parents=True)

    env = dict(os.environ)
    env["PYTHONPATH"] = str(Path.cwd())

    first = _run_cli(["analyze", "--repo", str(repo)], cwd=ws, env=env)
    assert first.returncode == 0, first.stderr
    json_1 = (ws / "artifacts" / "repo_index.json").read_text(encoding="utf-8")
    md_1 = (ws / "reports" / "repo_intel_v1.md").read_text(encoding="utf-8")

    # Regenerate over existing RepoForge outputs cleanly.
    second = _run_cli(["analyze", "--repo", str(repo)], cwd=ws, env=env)
    assert second.returncode == 0, second.stderr
    json_2 = (ws / "artifacts" / "repo_index.json").read_text(encoding="utf-8")
    md_2 = (ws / "reports" / "repo_intel_v1.md").read_text(encoding="utf-8")

    assert json_1 == json_2
    assert md_1 == md_2
