"""Command-line interface for RepoForge AI."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Literal

import click
from rich.console import Console
from rich.table import Table

from repoforge.assess.engine import run_assessment
from repoforge.assess.models import ASSESSMENT_VERSION
from repoforge.assess.reporter import ASSESS_MANIFEST_ENGINE
from repoforge.assess.reporter import ASSESS_REPORT_PREFIX
from repoforge.assess.reporter import write_assessment_json_manifests
from repoforge.assess.reporter import write_assessment_markdown_report
from repoforge.demand.engine import discover_demand
from repoforge.demand.models import CollectionMode
from repoforge.demand.reporter import DEMAND_MANIFEST_ENGINE
from repoforge.demand.reporter import DEMAND_REPORT_PREFIX
from repoforge.demand.reporter import DEMAND_SNAPSHOT_ENGINE
from repoforge.demand.reporter import write_candidates_json
from repoforge.demand.reporter import write_demand_markdown_report
from repoforge.demand.reporter import write_rejected_json
from repoforge.demand.reporter import write_review_required_json
from repoforge.demand.reporter import write_snapshot_json
from repoforge.intel.engine import analyze_repository
from repoforge.intel.engine import verify_post_write_integrity
from repoforge.intel.errors import RepoForgeError
from repoforge.intel.git_inspector import capture_git_snapshot
from repoforge.intel.git_inspector import validate_repo_directory
from repoforge.intel.output_guard import OutputDestinationSpec
from repoforge.intel.output_guard import validate_output_destinations
from repoforge.intel.output_guard import validate_output_path_set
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


@main.command("discover")
@click.option(
    "--repo",
    "repo_path",
    required=True,
    type=click.Path(path_type=Path),
    help="Path to the target Git repository root.",
)
@click.option(
    "--expected-head",
    default=None,
    type=str,
    help="Optional 40-char expected Git HEAD commit SHA.",
)
@click.option(
    "--remote",
    "remote_name",
    default="origin",
    show_default=True,
    type=str,
    help="Git remote name used to resolve GitHub owner/repo.",
)
@click.option(
    "--github-repo",
    default=None,
    type=str,
    help="Optional explicit GitHub 'owner/repo' override.",
)
@click.option(
    "--collection-mode",
    default="issues",
    show_default=True,
    type=click.Choice(["issues", "search"], case_sensitive=False),
    help="GitHub collection endpoint ('issues' default or 'search' with is:issue).",
)
@click.option(
    "--state",
    default="open",
    show_default=True,
    type=click.Choice(["open", "closed", "all"], case_sensitive=False),
    help="GitHub issue state filter for live collection.",
)
@click.option(
    "--max-issues",
    default=100,
    show_default=True,
    type=int,
    help="Maximum non-PR issues to collect.",
)
@click.option(
    "--max-pages",
    default=5,
    show_default=True,
    type=int,
    help="Maximum GitHub REST API pages to fetch.",
)
@click.option(
    "--from-snapshot",
    default=None,
    type=click.Path(path_type=Path),
    help="Replay demand discovery offline from a saved github_snapshot.json.",
)
@click.option(
    "--snapshot-out",
    default=Path("artifacts/demand/github_snapshot.json"),
    show_default=True,
    type=click.Path(path_type=Path),
    help="Output path for raw GitHub snapshot JSON (live collection mode).",
)
@click.option(
    "--candidates-out",
    default=Path("artifacts/demand/candidates.json"),
    show_default=True,
    type=click.Path(path_type=Path),
    help="Output path for accepted feature candidates JSON.",
)
@click.option(
    "--review-out",
    default=Path("artifacts/demand/review_required.json"),
    show_default=True,
    type=click.Path(path_type=Path),
    help="Output path for review-required requirements JSON.",
)
@click.option(
    "--rejected-out",
    default=Path("artifacts/demand/rejected.json"),
    show_default=True,
    type=click.Path(path_type=Path),
    help="Output path for rejected/excluded requirements JSON.",
)
@click.option(
    "--report",
    "report_path",
    default=Path("reports/demand_report.md"),
    show_default=True,
    type=click.Path(path_type=Path),
    help="Output path for the Markdown demand report.",
)
@click.option(
    "--allow-custom-output-dir",
    is_flag=True,
    default=False,
    help="Allow writing outputs outside 'artifacts/' and 'reports/' (safety guards remain active).",
)
def discover_command(
    repo_path: Path,
    expected_head: str | None,
    remote_name: str,
    github_repo: str | None,
    collection_mode: str,
    state: str,
    max_issues: int,
    max_pages: int,
    from_snapshot: Path | None,
    snapshot_out: Path,
    candidates_out: Path,
    review_out: Path,
    rejected_out: Path,
    report_path: Path,
    allow_custom_output_dir: bool,
) -> None:
    """Discover developer feature demand from GitHub issues or offline snapshots."""
    normalized_state: Literal["open", "closed", "all"] = (
        "closed"
        if state.lower() == "closed"
        else ("all" if state.lower() == "all" else "open")
    )
    normalized_mode: CollectionMode = (
        "search" if collection_mode.lower() == "search" else "issues"
    )
    try:
        resolved_repo = validate_repo_directory(repo_path)
        before_snapshot, _ = capture_git_snapshot(resolved_repo)

        output_specs = [
            OutputDestinationSpec(
                path=candidates_out,
                label="candidates JSON",
                kind="json",
                expected_engines=(DEMAND_MANIFEST_ENGINE,),
            ),
            OutputDestinationSpec(
                path=review_out,
                label="review-required JSON",
                kind="json",
                expected_engines=(DEMAND_MANIFEST_ENGINE,),
            ),
            OutputDestinationSpec(
                path=rejected_out,
                label="rejected JSON",
                kind="json",
                expected_engines=(DEMAND_MANIFEST_ENGINE,),
            ),
            OutputDestinationSpec(
                path=report_path,
                label="demand Markdown report",
                kind="markdown",
                expected_md_prefixes=(DEMAND_REPORT_PREFIX,),
            ),
        ]
        protected_inputs: list[Path] = []
        if from_snapshot is None:
            output_specs.insert(
                0,
                OutputDestinationSpec(
                    path=snapshot_out,
                    label="GitHub snapshot JSON",
                    kind="json",
                    expected_engines=(DEMAND_SNAPSHOT_ENGINE,),
                ),
            )
        else:
            protected_inputs.append(from_snapshot)

        resolved_outputs = validate_output_path_set(
            output_specs,
            repo_root=resolved_repo,
            workspace_root=Path.cwd(),
            allow_custom_output_dir=allow_custom_output_dir,
            protected_input_paths=protected_inputs,
        )

        result = discover_demand(
            resolved_repo,
            expected_head=expected_head,
            remote_name=remote_name,
            github_repo=github_repo,
            collection_mode=normalized_mode,
            state=normalized_state,
            max_issues=max_issues,
            max_pages=max_pages,
            from_snapshot=from_snapshot,
        )

        if from_snapshot is None:
            res_snap, res_cand, res_rev, res_rej, res_rep = resolved_outputs
            assert result.snapshot is not None
            write_snapshot_json(result.snapshot, res_snap)
        else:
            res_snap = from_snapshot.resolve()
            res_cand, res_rev, res_rej, res_rep = resolved_outputs

        write_candidates_json(result.candidate_manifest, res_cand)
        write_review_required_json(result.review_required_manifest, res_rev)
        write_rejected_json(result.rejected_manifest, res_rej)
        write_demand_markdown_report(
            result.candidate_manifest,
            result.rejected_manifest,
            res_rep,
            review_manifest=result.review_required_manifest,
        )

        post_integrity = verify_post_write_integrity(
            resolved_repo,
            before_snapshot,
            expected_head=expected_head,
        )
    except RepoForgeError as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)
    except OSError as exc:
        click.echo(f"Error: Filesystem failure during demand discovery: {exc}", err=True)
        sys.exit(1)

    s = result.candidate_manifest.summary
    table = Table(
        title=f"RepoForge Demand v1 — {result.candidate_manifest.owner}/{result.candidate_manifest.repo}"
    )
    table.add_column("Metric", style="cyan")
    table.add_column("Value", style="green")
    table.add_row("Baseline HEAD", post_integrity.after.head_sha)
    table.add_row("Integrity Verified", str(post_integrity.verified))
    table.add_row("Issues Processed", str(s.total_issues_processed))
    table.add_row("PRs Excluded", str(s.pull_requests_excluded))
    table.add_row("Candidates Accepted", str(s.candidates_accepted))
    table.add_row("Review Required", str(s.requirements_review_required))
    table.add_row("Requirements Rejected", str(s.requirements_rejected))
    table.add_row("Near-Duplicate Links", str(s.near_duplicate_links))
    table.add_row("Snapshot JSON", str(res_snap))
    table.add_row("Candidates JSON", str(res_cand))
    table.add_row("Review-Required JSON", str(res_rev))
    table.add_row("Rejected JSON", str(res_rej))
    table.add_row("Demand Report", str(res_rep))
    console.print(table)


def _collect_protected_demand_evidence(workspace_root: Path) -> list[Path]:
    """Collect canonical Intel, Demand, and prior-version Assessment evidence that assess must never overwrite."""
    protected: list[Path] = []
    repo_idx = workspace_root / "artifacts" / "repo_index.json"
    if repo_idx.exists():
        protected.append(repo_idx)
    artifacts_dir = workspace_root / "artifacts"
    if artifacts_dir.is_dir():
        for child in sorted(artifacts_dir.iterdir()):
            if child.is_dir() and child.name.startswith("demand"):
                for item in sorted(child.glob("*.json")):
                    protected.append(item)
            elif child.is_dir() and child.name in {"assessment", "assessment_accepted"}:
                for item in sorted(child.glob("*.json")):
                    try:
                        data = json.loads(item.read_text(encoding="utf-8"))
                        meta_ver = str(data.get("metadata", {}).get("assessment_version", ""))
                        if meta_ver and meta_ver != ASSESSMENT_VERSION:
                            protected.append(item)
                    except (OSError, json.JSONDecodeError, AttributeError):
                        protected.append(item)
    reports_dir = workspace_root / "reports"
    if reports_dir.is_dir():
        for item in sorted(reports_dir.glob("demand*.md")):
            protected.append(item)
        for name in ("novelty_feasibility_report.md", "novelty_feasibility_accepted.md"):
            cand = reports_dir / name
            if cand.exists():
                try:
                    head_txt = cand.read_text(encoding="utf-8", errors="replace")[:1200]
                    if f"**Assessment Engine**: `{ASSESSMENT_VERSION}`" not in head_txt:
                        protected.append(cand)
                except OSError:
                    protected.append(cand)
    return protected


@main.command("assess")
@click.option(
    "--repo",
    "repo_path",
    required=True,
    type=click.Path(path_type=Path),
    help="Path to the target Git repository root.",
)
@click.option(
    "--expected-head",
    default=None,
    type=str,
    help="Optional 40-char expected Git HEAD commit SHA.",
)
@click.option(
    "--repo-index",
    "repo_index_path",
    default=None,
    type=click.Path(path_type=Path),
    help="Optional path to an existing RepoIndex JSON artifact.",
)
@click.option(
    "--snapshot",
    "snapshot_paths",
    multiple=True,
    type=click.Path(path_type=Path),
    help="Repeatable path to a verified GitHub snapshot JSON.",
)
@click.option(
    "--candidates",
    "candidate_paths",
    multiple=True,
    type=click.Path(path_type=Path),
    help="Repeatable path to a candidates.json manifest.",
)
@click.option(
    "--review-required",
    "review_paths",
    multiple=True,
    type=click.Path(path_type=Path),
    help="Repeatable path to a demand review_required.json manifest.",
)
@click.option(
    "--include-review-required",
    is_flag=True,
    default=False,
    help="Also evaluate requirements from --review-required manifests.",
)
@click.option(
    "--novelty-out",
    default=Path("artifacts/assessment/novelty_assessments.json"),
    show_default=True,
    type=click.Path(path_type=Path),
    help="Output path for novelty_assessments.json.",
)
@click.option(
    "--feasibility-out",
    default=Path("artifacts/assessment/feasibility_assessments.json"),
    show_default=True,
    type=click.Path(path_type=Path),
    help="Output path for feasibility_assessments.json.",
)
@click.option(
    "--impact-out",
    default=Path("artifacts/assessment/impact_analysis.json"),
    show_default=True,
    type=click.Path(path_type=Path),
    help="Output path for impact_analysis.json.",
)
@click.option(
    "--eligible-out",
    default=Path("artifacts/assessment/eligible_candidates.json"),
    show_default=True,
    type=click.Path(path_type=Path),
    help="Output path for eligible_candidates.json.",
)
@click.option(
    "--review-out",
    default=Path("artifacts/assessment/review_required.json"),
    show_default=True,
    type=click.Path(path_type=Path),
    help="Output path for assessment review_required.json.",
)
@click.option(
    "--excluded-out",
    default=Path("artifacts/assessment/excluded_candidates.json"),
    show_default=True,
    type=click.Path(path_type=Path),
    help="Output path for excluded_candidates.json.",
)
@click.option(
    "--report",
    "report_path",
    default=Path("reports/novelty_feasibility_report.md"),
    show_default=True,
    type=click.Path(path_type=Path),
    help="Output path for novelty_feasibility_report.md.",
)
@click.option(
    "--allow-custom-output-dir",
    is_flag=True,
    default=False,
    help="Allow writing outputs outside 'artifacts/' and 'reports/' (safety guards remain active).",
)
def assess_command(
    repo_path: Path,
    expected_head: str | None,
    repo_index_path: Path | None,
    snapshot_paths: tuple[Path, ...],
    candidate_paths: tuple[Path, ...],
    review_paths: tuple[Path, ...],
    include_review_required: bool,
    novelty_out: Path,
    feasibility_out: Path,
    impact_out: Path,
    eligible_out: Path,
    review_out: Path,
    excluded_out: Path,
    report_path: Path,
    allow_custom_output_dir: bool,
) -> None:
    """Assess candidate novelty, static feasibility, diversity, and eligibility."""
    try:
        resolved_repo = validate_repo_directory(repo_path)
        before_snapshot, _ = capture_git_snapshot(resolved_repo)

        output_specs = [
            OutputDestinationSpec(
                path=novelty_out,
                label="novelty assessments JSON",
                kind="json",
                expected_engines=(ASSESS_MANIFEST_ENGINE,),
            ),
            OutputDestinationSpec(
                path=feasibility_out,
                label="feasibility assessments JSON",
                kind="json",
                expected_engines=(ASSESS_MANIFEST_ENGINE,),
            ),
            OutputDestinationSpec(
                path=impact_out,
                label="impact analysis JSON",
                kind="json",
                expected_engines=(ASSESS_MANIFEST_ENGINE,),
            ),
            OutputDestinationSpec(
                path=eligible_out,
                label="eligible candidates JSON",
                kind="json",
                expected_engines=(ASSESS_MANIFEST_ENGINE,),
            ),
            OutputDestinationSpec(
                path=review_out,
                label="assessment review-required JSON",
                kind="json",
                expected_engines=(ASSESS_MANIFEST_ENGINE,),
            ),
            OutputDestinationSpec(
                path=excluded_out,
                label="excluded candidates JSON",
                kind="json",
                expected_engines=(ASSESS_MANIFEST_ENGINE,),
            ),
            OutputDestinationSpec(
                path=report_path,
                label="novelty & feasibility Markdown report",
                kind="markdown",
                expected_md_prefixes=(ASSESS_REPORT_PREFIX,),
            ),
        ]

        protected_inputs = [
            *_collect_protected_demand_evidence(Path.cwd()),
            *([repo_index_path] if repo_index_path is not None else []),
            *snapshot_paths,
            *candidate_paths,
            *review_paths,
        ]
        resolved_outputs = validate_output_path_set(
            output_specs,
            repo_root=resolved_repo,
            workspace_root=Path.cwd(),
            allow_custom_output_dir=allow_custom_output_dir,
            protected_input_paths=protected_inputs,
        )

        result = run_assessment(
            resolved_repo,
            expected_head=expected_head,
            repo_index_path=repo_index_path,
            snapshot_paths=snapshot_paths,
            candidate_manifest_paths=candidate_paths,
            review_manifest_paths=review_paths,
            include_review_required=include_review_required,
        )

        (
            res_nov,
            res_feas,
            res_imp,
            res_elig,
            res_rev,
            res_excl,
            res_rep,
        ) = resolved_outputs

        write_assessment_json_manifests(
            result,
            novelty_out=res_nov,
            feasibility_out=res_feas,
            impact_out=res_imp,
            eligible_out=res_elig,
            review_out=res_rev,
            excluded_out=res_excl,
        )
        write_assessment_markdown_report(result, res_rep)

        post_integrity = verify_post_write_integrity(
            resolved_repo,
            before_snapshot,
            expected_head=expected_head,
        )
    except RepoForgeError as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)
    except OSError as exc:
        click.echo(f"Error: Filesystem failure during assessment: {exc}", err=True)
        sys.exit(1)

    m = result.eligible_manifest.metadata
    s = result.eligible_manifest.summary
    table = Table(title=f"RepoForge Assess v1 — {m.owner}/{m.repo}")
    table.add_column("Metric", style="cyan")
    table.add_column("Value", style="green")
    table.add_row("Baseline HEAD", post_integrity.after.head_sha)
    table.add_row("Integrity Verified", str(post_integrity.verified))
    table.add_row("Unique Candidates", str(s.total_unique_candidates))
    table.add_row("Cross-Snapshot Merged", str(s.cross_snapshot_duplicates_merged))
    table.add_row("Eligible", str(s.eligible_count))
    table.add_row("Review Required", str(s.review_required_count))
    table.add_row("Excluded", str(s.excluded_count))
    table.add_row("Novelty Report", str(res_rep))
    console.print(table)
