"""Deterministic JSON and Markdown report writers for Repository Intelligence Engine v1."""

from __future__ import annotations

from collections import Counter
import os
from pathlib import Path
import tempfile

from repoforge.intel.models import RepoIndex


def _atomic_write_text(dest: Path, content: str) -> Path:
    """Write UTF-8 text atomically via a same-directory temp file and os.replace."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=dest.parent,
            prefix=f".{dest.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            tmp_path = Path(handle.name)
            handle.write(content)
            handle.flush()
            try:
                os.fsync(handle.fileno())
            except OSError:
                pass
        os.replace(tmp_path, dest)
        return dest
    except Exception:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise


def write_repo_index_json(index: RepoIndex, output_path: Path) -> Path:
    """Serialize RepoIndex deterministically and atomically to JSON."""
    payload = index.model_dump_json(indent=2) + "\n"
    return _atomic_write_text(output_path, payload)


def render_markdown_report(index: RepoIndex) -> str:
    """Render a human-readable Markdown report from a RepoIndex."""
    lines: list[str] = []

    lines.append(f"# Repository Intelligence Report v1 — `{index.repo_name}`")
    lines.append("")
    lines.append(f"> [!IMPORTANT]")
    lines.append(f"> {index.coverage_disclaimer}")
    lines.append("")

    # 1. Integrity & Provenance
    integ = index.integrity
    lines.append("## 1. Repository Provenance & Integrity Verification")
    lines.append("")
    lines.append(f"- **Repository Root**: `{index.repo_root}`")
    lines.append(f"- **HEAD Commit**: `{integ.before.head_sha}` (`{integ.before.branch}`)")
    lines.append(f"- **Working Tree Dirty (Before)**: `{integ.before.is_dirty}`")
    lines.append(f"- **Tracked Files Hashed (SHA-256)**: `{integ.before.tracked_file_count}`")
    lines.append(f"- **Integrity Verified**: `{integ.verified}`")
    lines.append(f"- **Verification Detail**: {integ.note}")
    lines.append("")

    # 2. High-Level Summary
    s = index.summary
    lines.append("## 2. Summary Metrics")
    lines.append("")
    lines.append("| Metric | Value |")
    lines.append("| --- | ---: |")
    lines.append(f"| Discovered Packages | {len(index.packages)} |")
    lines.append(f"| Source Modules | {s.total_source_files} |")
    lines.append(f"| Source Lines | {s.total_source_lines} |")
    lines.append(f"| Indexed Symbols | {s.total_symbols} |")
    lines.append(f"| Internal Import Edges | {s.total_internal_import_edges} |")
    lines.append(f"| Test Directory `.py` Files | {s.total_test_files} |")
    lines.append(f"| Pytest Test Files | {s.total_pytest_files} |")
    lines.append(f"| Static Typing Check Files | {s.total_typing_files} |")
    lines.append(f"| Indexed Test Cases (`def test_*`) | {s.total_test_cases} |")
    lines.append(f"| Heuristic Test-to-Module Mappings | {s.total_mappings} |")
    lines.append(f"| Parse/Read Errors | {s.parse_error_count} |")
    lines.append("")

    # 3. Project Configuration
    cfg = index.config
    lines.append("## 3. Project Configuration")
    lines.append("")
    lines.append(f"- **Config Found**: `{cfg.config_found}` ({cfg.config_file or 'none'})")
    lines.append(f"- **Version**: `{cfg.version or 'unspecified'}`")
    lines.append(f"- **Requires Python**: `{cfg.requires_python or 'unspecified'}`")
    lines.append(f"- **Build Backend**: `{cfg.build_backend or 'unspecified'}`")
    lines.append(f"- **Detected Layout**: `{cfg.layout}`")
    lines.append(f"- **Source Roots**: `{', '.join(cfg.source_roots) or 'none'}`")
    lines.append(f"- **Test Paths**: `{', '.join(cfg.test_paths) or 'none'}`")
    lines.append(f"- **Typing Check Paths**: `{', '.join(cfg.typing_paths) or 'none'}`")
    lines.append(
        f"- **Runtime Dependencies**: `{', '.join(cfg.runtime_dependencies) or 'none'}`"
    )
    if cfg.pytest_addopts:
        lines.append(f"- **Pytest `addopts`**: `{cfg.pytest_addopts}`")
    if cfg.dependency_groups:
        lines.append("- **Dependency Groups**:")
        for grp in cfg.dependency_groups:
            deps = ", ".join(grp.dependencies) if grp.dependencies else "none"
            lines.append(f"  - `{grp.name}`: {deps}")
    lines.append("")

    # 4. Source Modules
    lines.append("## 4. Source Module Inventory")
    lines.append("")
    if index.modules:
        lines.append(
            "| Module | Path | Lines | Symbols | Internal Imports | External Roots |"
        )
        lines.append("| --- | --- | ---: | ---: | ---: | ---: |")
        for mod in index.modules:
            lines.append(
                f"| `{mod.module_name}` | `{mod.relative_path}` | {mod.line_count} | "
                f"{len(mod.symbols)} | {len(mod.imports_internal)} | {len(mod.imports_external)} |"
            )
    else:
        lines.append("_No Python source modules discovered._")
    lines.append("")

    # 5. Internal Dependency Fan-In
    fan_in = Counter(edge.target_module for edge in index.import_graph)
    lines.append("## 5. Internal Import Graph Hotspots (Fan-In)")
    lines.append("")
    if fan_in:
        lines.append("| Target Module | Incoming Internal Import Edges |")
        lines.append("| --- | ---: |")
        for mod_name, count in sorted(fan_in.items(), key=lambda kv: (-kv[1], kv[0]))[:15]:
            lines.append(f"| `{mod_name}` | {count} |")
    else:
        lines.append("_No internal import edges recorded._")
    lines.append("")

    # 6. Test Inventory & Heuristic Mappings
    lines.append("## 6. Test Suite & Heuristic Mapping Summary")
    lines.append("")
    lines.append(
        "_Note: The mappings below are inferred statically from imports, re-exports, "
        "symbol references, and naming conventions. They do not represent runtime coverage._"
    )
    lines.append("")

    by_category = Counter(t.category for t in index.tests)
    if by_category:
        lines.append("- **Test File Categories**: " + ", ".join(
            f"`{cat}`: {by_category[cat]}" for cat in sorted(by_category)
        ))

    by_method = Counter(m.mapping_method for m in index.test_mappings)
    if by_method:
        lines.append("- **Mapping Methods**: " + ", ".join(
            f"`{meth}`: {by_method[meth]}" for meth in sorted(by_method)
        ))

    by_tier = Counter(m.confidence_level for m in index.test_mappings)
    if by_tier:
        lines.append("- **Confidence Tiers**: " + ", ".join(
            f"`{tier}`: {by_tier[tier]}" for tier in ("high", "medium", "low") if by_tier[tier]
        ))

    if s.unmapped_source_modules:
        lines.append(
            "- **Unmapped Non-Init Source Modules**: "
            + ", ".join(f"`{m}`" for m in s.unmapped_source_modules)
        )
    else:
        lines.append("- **Unmapped Non-Init Source Modules**: none")
    lines.append("")

    if index.test_mappings:
        lines.append(
            "| Test File | Target Module | Method | Confidence | Evidence Summary |"
        )
        lines.append("| --- | --- | --- | --- | --- |")
        for mapping in index.test_mappings:
            evidence_preview = "; ".join(mapping.supporting_evidence[:2])
            if len(mapping.supporting_evidence) > 2:
                evidence_preview += f" (+{len(mapping.supporting_evidence) - 2} more)"
            evidence_preview = evidence_preview.replace("|", "\\|")
            lines.append(
                f"| `{mapping.test_file}` | `{mapping.target_module}` | "
                f"`{mapping.mapping_method}` | {mapping.confidence:.2f} ({mapping.confidence_level}) | "
                f"{evidence_preview} |"
            )
        lines.append("")

    # 7. Parse Errors & Warnings
    if index.parse_errors or index.warnings:
        lines.append("## 7. Warnings & Parse Errors")
        lines.append("")
        for warn in index.warnings:
            lines.append(f"- **Warning**: {warn}")
        for err in index.parse_errors:
            loc = f":{err.lineno}" if err.lineno else ""
            lines.append(
                f"- **Parse Error** (`{err.category}`): `{err.relative_path}{loc}` — {err.message}"
            )
        lines.append("")

    return "\n".join(lines)


def write_markdown_report(index: RepoIndex, report_path: Path) -> Path:
    """Render and write Markdown report deterministically and atomically."""
    content = render_markdown_report(index)
    return _atomic_write_text(report_path, content)
