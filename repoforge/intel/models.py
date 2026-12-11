"""Pydantic v2 data schemas for Repository Intelligence Engine v1."""

from __future__ import annotations

from typing import Any
from typing import Literal

from pydantic import BaseModel
from pydantic import Field


class SymlinkMetadata(BaseModel):
    """Metadata for a tracked symlink or OS symlink/junction without reading external targets."""

    relative_path: str
    git_mode: str
    os_is_symlink: bool
    target: str | None = None
    is_broken: bool = False


class GitStateSnapshot(BaseModel):
    """Read-only snapshot of Git repository state and tracked file SHA-256 hashes."""

    head_sha: str
    branch: str
    is_dirty: bool
    status_lines: list[str] = Field(default_factory=list)
    tracked_file_count: int
    file_hashes: dict[str, str] = Field(default_factory=dict)
    tracked_symlinks: list[SymlinkMetadata] = Field(default_factory=list)


class IntegrityDiff(BaseModel):
    """Comparison between pre-analysis and post-analysis Git snapshots."""

    head_changed: bool = False
    status_changed: bool = False
    added_tracked: list[str] = Field(default_factory=list)
    removed_tracked: list[str] = Field(default_factory=list)
    modified_files: list[str] = Field(default_factory=list)


class IntegrityVerification(BaseModel):
    """Repository integrity verification record."""

    verified: bool
    expected_head: str | None = None
    expected_head_matched: bool | None = None
    before: GitStateSnapshot
    after: GitStateSnapshot
    diff: IntegrityDiff
    note: str


class DependencyGroup(BaseModel):
    """Named dependency group from project configuration."""

    name: str
    dependencies: list[str] = Field(default_factory=list)


class ProjectConfig(BaseModel):
    """Parsed repository packaging, layout, and tooling configuration."""

    config_found: bool
    config_file: str | None = None
    name: str | None = None
    version: str | None = None
    description: str | None = None
    requires_python: str | None = None
    build_backend: str | None = None
    layout: Literal["src", "flat", "unknown"] = "unknown"
    source_roots: list[str] = Field(default_factory=list)
    test_paths: list[str] = Field(default_factory=list)
    typing_paths: list[str] = Field(default_factory=list)
    runtime_dependencies: list[str] = Field(default_factory=list)
    dependency_groups: list[DependencyGroup] = Field(default_factory=list)
    pytest_addopts: str | None = None
    pytest_markers: list[str] = Field(default_factory=list)
    mypy_config: dict[str, Any] = Field(default_factory=dict)
    ruff_config: dict[str, Any] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)


class SymbolInfo(BaseModel):
    """Indexed Python symbol within a module."""

    name: str
    qualname: str
    kind: Literal[
        "class",
        "function",
        "async_function",
        "method",
        "async_method",
        "reexport",
    ]
    lineno: int
    end_lineno: int
    signature: str | None = None
    decorators: list[str] = Field(default_factory=list)
    bases: list[str] = Field(default_factory=list)
    docstring_first_line: str | None = None
    is_public: bool = True
    reexport_target: str | None = None


class ImportEdge(BaseModel):
    """Directed internal import relationship between two repository modules."""

    source_module: str
    target_module: str
    imported_names: list[str] = Field(default_factory=list)
    is_relative: bool = False
    is_type_checking: bool = False
    lineno: int


class ModuleNode(BaseModel):
    """Indexed Python source module."""

    module_name: str
    relative_path: str
    package_name: str
    is_package_init: bool = False
    line_count: int
    byte_size: int
    has_all: bool = False
    all_exports: list[str] = Field(default_factory=list)
    has_dynamic_getattr: bool = False
    imports_internal: list[str] = Field(default_factory=list)
    imports_external: list[str] = Field(default_factory=list)
    symbols: list[SymbolInfo] = Field(default_factory=list)


class ParseErrorInfo(BaseModel):
    """Recorded syntax or file read error encountered during AST inspection."""

    relative_path: str
    category: Literal["syntax_error", "read_error"]
    lineno: int | None = None
    offset: int | None = None
    message: str


class TestCaseInfo(BaseModel):
    """Indexed test function or test method inside a test file."""

    name: str
    qualname: str
    lineno: int
    end_lineno: int
    markers: list[str] = Field(default_factory=list)
    fixtures: list[str] = Field(default_factory=list)
    is_parametrized: bool = False


class TestFileInfo(BaseModel):
    """Indexed file under discovered test directories."""

    relative_path: str
    category: Literal["pytest", "conftest", "typing_check", "helper"]
    line_count: int
    fixtures_defined: list[str] = Field(default_factory=list)
    markers_used: list[str] = Field(default_factory=list)
    internal_imports: list[str] = Field(default_factory=list)
    test_cases: list[TestCaseInfo] = Field(default_factory=list)


MappingMethod = Literal[
    "direct_module_import",
    "symbol_import",
    "reexport_resolution",
    "naming_convention",
    "symbol_reference",
]


class MappingEvidence(BaseModel):
    """Individual heuristic signal linking a test file to a source module."""

    mapping_method: MappingMethod
    supporting_evidence: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)


class TestTargetMapping(BaseModel):
    """Heuristic static mapping from a test file to a source module."""

    test_file: str
    target_module: str
    target_symbols: list[str] = Field(default_factory=list)
    mapping_method: MappingMethod
    confidence: float = Field(ge=0.0, le=1.0)
    confidence_level: Literal["high", "medium", "low"]
    supporting_evidence: list[str] = Field(default_factory=list)
    evidence_details: list[MappingEvidence] = Field(default_factory=list)
    is_runtime_coverage: Literal[False] = False
    disclaimer: str = (
        "Static heuristic inference only; does not represent runtime test coverage."
    )


class IndexSummary(BaseModel):
    """High-level deterministic metrics for the indexed repository."""

    total_source_files: int
    total_source_lines: int
    total_symbols: int
    total_internal_import_edges: int
    total_test_files: int
    total_pytest_files: int
    total_typing_files: int
    total_test_cases: int
    total_mappings: int
    unmapped_source_modules: list[str] = Field(default_factory=list)
    parse_error_count: int = 0


class RepoIndex(BaseModel):
    """Top-level Repository Intelligence Engine v1 artifact schema."""

    schema_version: str = "1.0.0"
    engine: str = "repoforge-intel-v1"
    repo_name: str
    repo_root: str
    coverage_disclaimer: str = (
        "Test-to-source mappings are inferred via static AST and naming heuristics "
        "and do NOT represent runtime code coverage."
    )
    integrity: IntegrityVerification
    config: ProjectConfig
    packages: list[str] = Field(default_factory=list)
    modules: list[ModuleNode] = Field(default_factory=list)
    import_graph: list[ImportEdge] = Field(default_factory=list)
    tests: list[TestFileInfo] = Field(default_factory=list)
    test_mappings: list[TestTargetMapping] = Field(default_factory=list)
    parse_errors: list[ParseErrorInfo] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    summary: IndexSummary
