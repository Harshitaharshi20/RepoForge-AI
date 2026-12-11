"""Command-line interface for RepoForge AI."""

from __future__ import annotations

import sys
from pathlib import Path

import click
from rich.console import Console
from rich.table import Table

from repoforge.intel.engine import analyze_repository
from repoforge.intel.engine import verify_post_write_integrity
from repoforge.intel.errors import RepoForgeError
from repoforge.intel.git_inspector import validate_repo_directory
from repoforge.intel.output_guard import validate_output_destinations
from repoforge.intel.reporter import write_markdown_report
from repoforge.intel.reporter import write_repo_index_json

console = Console()


@click.group(help="RepoForge AI — Repository-grounded coding task factory.")
def main() -> None:
    """Root CLI group."""


@main.command("analyze")
@click.option(
    "--repo",
    "repo_path",
    required=True,
    type=click.Path(path_type=Path),
    help="Path to the target Git repository root to analyze (read-only).",
)
@click.option(
    "--out",
    "out_path",
    default=Path("artifacts/repo_index.json"),
    show_default=True,
    type=click.Path(path_type=Path),
    help="Output path for the structured JSON repository index.",
)
@click.option(
    "--report",
    "report_path",
    default=Path("reports/repo_intel_v1.md"),
    show_default=True,
    type=click.Path(path_type=Path),
    help="Output path for the Markdown intelligence report.",
)
@click.option(
    "--expected-head",
    default=None,
    type=str,
    help="Optional 40-char expected Git HEAD commit SHA to enforce before analysis.",
)
@click.option(
    "--strict-syntax",
    is_flag=True,
    default=False,
    help="Fail with non-zero exit status if any Python file has a syntax/read error.",
)
@click.option(
    "--allow-custom-output-dir",
    is_flag=True,
    default=False,
    help="Allow writing outputs outside 'artifacts/' and 'reports/' (still enforces target and protected-file guards).",
)
def analyze_command(
    repo_path: Path,
    out_path: Path,
    report_path: Path,
    expected_head: str | None,
    strict_syntax: bool,
    allow_custom_output_dir: bool,
) -> None:
    """Run read-only static repository intelligence analysis."""
    try:
        resolved_repo = validate_repo_directory(repo_path)
        resolved_out, resolved_report = validate_output_destinations(
            out_path=out_path,
            report_path=report_path,
            repo_root=resolved_repo,
            workspace_root=Path.cwd(),
            allow_custom_output_dir=allow_custom_output_dir,
        )
        index = analyze_repository(
            resolved_repo,
            expected_head=expected_head,
            strict_syntax=strict_syntax,
        )
        json_written = write_repo_index_json(index, resolved_out)
        md_written = write_markdown_report(index, resolved_report)
        post_integrity = verify_post_write_integrity(
            resolved_repo,
            index.integrity.before,
            expected_head=expected_head,
        )
    except RepoForgeError as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)
    except OSError as exc:
        click.echo(f"Error: Filesystem failure during analysis: {exc}", err=True)
        sys.exit(1)

    table = Table(title=f"RepoForge Intel v1 — {index.repo_name}")
    table.add_column("Metric", style="cyan")
    table.add_column("Value", style="green")
    table.add_row("HEAD Commit", post_integrity.after.head_sha)
    table.add_row("Integrity Verified", str(post_integrity.verified))
    table.add_row("Tracked Files Hashed", str(post_integrity.after.tracked_file_count))
    table.add_row("Source Modules", str(index.summary.total_source_files))
    table.add_row("Indexed Symbols", str(index.summary.total_symbols))
    table.add_row("Test Files", str(index.summary.total_test_files))
    table.add_row("Heuristic Mappings", str(index.summary.total_mappings))
    table.add_row("Parse Errors", str(index.summary.parse_error_count))
    table.add_row("JSON Index", str(json_written))
    table.add_row("Markdown Report", str(md_written))
    console.print(table)
