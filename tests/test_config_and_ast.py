"""Unit tests for configuration parsing, AST indexing, errors, and determinism."""

from __future__ import annotations

from pathlib import Path
from typing import Callable

import pytest

from repoforge.intel.engine import analyze_repository
from repoforge.intel.errors import ConfigParseError
from repoforge.intel.errors import SyntaxInspectionError


def test_missing_config_and_flat_layout_fallback(
    make_git_repo: Callable[[str, dict[str, str]], Path],
) -> None:
    repo = make_git_repo(
        "flat_repo",
        {
            "widget/__init__.py": "from .ops import add as add\n",
            "widget/ops.py": (
                "from typing import TYPE_CHECKING\n"
                "if TYPE_CHECKING:\n"
                "    from .models import Item\n"
                "\n"
                "def add(a: int, b: int) -> int:\n"
                '    """Add two integers."""\n'
                "    return a + b\n"
            ),
            "widget/models.py": (
                "class Item:\n"
                '    """Domain item."""\n'
                "    async def fetch(self) -> str:\n"
                "        return 'ok'\n"
            ),
            "tests/test_ops.py": (
                "from widget.ops import add\n"
                "def test_add():\n"
                "    assert add(1, 2) == 3\n"
            ),
        },
    )

    index = analyze_repository(repo)
    assert index.config.config_found is False
    assert index.config.layout == "flat"
    assert index.config.source_roots == ["."]
    assert index.config.test_paths == ["tests"]
    assert index.packages == ["widget"]
    assert any("No tracked pyproject.toml found" in w for w in index.warnings)

    mod_names = [m.module_name for m in index.modules]
    assert mod_names == ["widget", "widget.models", "widget.ops"]

    ops_mod = next(m for m in index.modules if m.module_name == "widget.ops")
    assert any(s.name == "add" and s.docstring_first_line == "Add two integers." for s in ops_mod.symbols)
    assert any(
        e.source_module == "widget.ops"
        and e.target_module == "widget.models"
        and e.is_type_checking is True
        for e in index.import_graph
    )


def test_malformed_pyproject_raises_clear_error(
    make_git_repo: Callable[[str, dict[str, str]], Path],
) -> None:
    repo = make_git_repo(
        "bad_toml",
        {
            "pyproject.toml": "[project\nname = 'broken'\n",
            "pkg/__init__.py": "",
        },
    )
    with pytest.raises(ConfigParseError, match="Failed to parse"):
        analyze_repository(repo)


def test_syntax_error_recorded_and_strict_mode_fails(
    make_git_repo: Callable[[str, dict[str, str]], Path],
) -> None:
    repo = make_git_repo(
        "syntax_repo",
        {
            "pyproject.toml": "[project]\nname = 'synpkg'\nversion = '0.1.0'\n",
            "src/synpkg/__init__.py": "",
            "src/synpkg/broken.py": "def bad(:\n    pass\n",
            "src/synpkg/good.py": "def ok() -> int:\n    return 1\n",
        },
    )

    index = analyze_repository(repo, strict_syntax=False)
    assert index.summary.parse_error_count == 1
    assert index.parse_errors[0].relative_path == "src/synpkg/broken.py"
    assert index.parse_errors[0].category == "syntax_error"
    assert index.parse_errors[0].lineno == 1
    assert [m.module_name for m in index.modules] == ["synpkg", "synpkg.good"]

    with pytest.raises(SyntaxInspectionError, match="src/synpkg/broken.py:1"):
        analyze_repository(repo, strict_syntax=True)


def test_deterministic_serialization(
    make_git_repo: Callable[[str, dict[str, str]], Path],
) -> None:
    repo = make_git_repo(
        "det_repo",
        {
            "pyproject.toml": "[project]\nname = 'detpkg'\nversion = '1.2.3'\n",
            "src/detpkg/__init__.py": "from .b import Beta as Beta\nfrom .a import Alpha as Alpha\n",
            "src/detpkg/b.py": "class Beta:\n    def z(self): pass\n    def a(self): pass\n",
            "src/detpkg/a.py": "from .b import Beta\nclass Alpha(Beta):\n    pass\n",
            "tests/test_b.py": "from detpkg.b import Beta\ndef test_b(): pass\n",
            "tests/test_a.py": "from detpkg import Alpha\ndef test_a(): pass\n",
        },
    )

    first = analyze_repository(repo).model_dump_json(indent=2)
    second = analyze_repository(repo).model_dump_json(indent=2)
    assert first == second
