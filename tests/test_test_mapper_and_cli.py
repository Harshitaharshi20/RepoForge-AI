"""Unit tests for heuristic test mapping evidence and CLI execution."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Callable

from repoforge.intel.engine import analyze_repository


def test_heuristic_mapping_methods_and_evidence(
    make_git_repo: Callable[[str, dict[str, str]], Path],
) -> None:
    repo = make_git_repo(
        "mapping_repo",
        {
            "pyproject.toml": (
                "[project]\n"
                "name = 'alpha_pkg'\n"
                "version = '0.2.0'\n"
                "[tool.mypy]\n"
                "files = ['src', 'tests/typing']\n"
            ),
            "src/alpha_pkg/__init__.py": "from .parser import parse_line as parse_line\n",
            "src/alpha_pkg/parser.py": "def parse_line(text: str) -> str:\n    return text.strip()\n",
            "src/alpha_pkg/engine.py": "class Runner:\n    pass\n",
            "tests/conftest.py": "import pytest\n@pytest.fixture\ndef sample():\n    return 'x'\n",
            "tests/test_parser.py": (
                "import pytest\n"
                "from alpha_pkg import parse_line\n"
                "@pytest.mark.parametrize('v', ['a', 'b'])\n"
                "def test_parse(sample, v):\n"
                "    assert parse_line(v) == v\n"
            ),
            "tests/test_runner.py": (
                "from alpha_pkg.engine import Runner\n"
                "def test_runner_init():\n"
                "    assert Runner()\n"
            ),
            "tests/typing/typing_parser.py": "from alpha_pkg.parser import parse_line\n",
        },
    )

    index = analyze_repository(repo)
    typing_files = [t for t in index.tests if t.category == "typing_check"]
    assert [t.relative_path for t in typing_files] == ["tests/typing/typing_parser.py"]

    parser_map = next(
        m
        for m in index.test_mappings
        if m.test_file == "tests/test_parser.py" and m.target_module == "alpha_pkg.parser"
    )
    assert parser_map.mapping_method == "reexport_resolution"
    assert parser_map.is_runtime_coverage is False
    assert "re-export" in " ".join(parser_map.supporting_evidence)
    assert parser_map.confidence >= 0.85

    runner_map = next(
        m
        for m in index.test_mappings
        if m.test_file == "tests/test_runner.py" and m.target_module == "alpha_pkg.engine"
    )
    assert runner_map.mapping_method == "symbol_import"
    assert runner_map.target_symbols == ["Runner"]
    assert runner_map.is_runtime_coverage is False


def test_cli_analyze_end_to_end_and_error_exit(
    make_git_repo: Callable[[str, dict[str, str]], Path],
    tmp_path: Path,
) -> None:
    repo = make_git_repo(
        "cli_repo",
        {
            "pyproject.toml": "[project]\nname = 'clipkg'\nversion = '0.1.0'\n",
            "src/clipkg/__init__.py": "def ping() -> str:\n    return 'pong'\n",
            "tests/test_init.py": "import clipkg\ndef test_ping():\n    assert clipkg.ping() == 'pong'\n",
        },
    )
    out_json = tmp_path / "out" / "index.json"
    out_md = tmp_path / "out" / "report.md"

    ok_proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "repoforge",
            "analyze",
            "--repo",
            str(repo),
            "--out",
            str(out_json),
            "--report",
            str(out_md),
            "--allow-custom-output-dir",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert ok_proc.returncode == 0, ok_proc.stderr
    assert out_json.is_file()
    assert out_md.is_file()

    data = json.loads(out_json.read_text(encoding="utf-8"))
    assert data["repo_name"] == "clipkg"
    assert data["integrity"]["verified"] is True
    assert data["summary"]["total_mappings"] == 1
    assert data["test_mappings"][0]["target_module"] == "clipkg"
    assert data["test_mappings"][0]["is_runtime_coverage"] is False
    report_text = out_md.read_text(encoding="utf-8")
    assert "do NOT represent runtime code coverage" in report_text

    bad_proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "repoforge",
            "analyze",
            "--repo",
            str(tmp_path / "missing_repo"),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert bad_proc.returncode != 0
    assert "does not exist" in bad_proc.stderr
