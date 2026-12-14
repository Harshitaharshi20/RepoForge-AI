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
from repoforge.factory.orchestrator import FactoryConfig
from repoforge.factory.orchestrator import run_factory
from repoforge.generate.context_builder import DEFAULT_MAX_CONTEXT_CHARS
from repoforge.generate.context_builder import DEFAULT_MAX_PROMPT_CHARS
from repoforge.generate.context_builder import DEFAULT_MAX_REQUEST_BYTES
from repoforge.generate.engine import compute_generation_id
from repoforge.generate.engine import generate_task_specification
from repoforge.generate.engine import prepare_generation_context
from repoforge.generate.errors import GenerationInputError
from repoforge.generate.errors import ProviderError
from repoforge.generate.providers import DEFAULT_MAX_OUTPUT_TOKENS
from repoforge.generate.providers import DEFAULT_TIMEOUT_SECONDS
from repoforge.generate.providers import GeminiHTTPProvider
from repoforge.generate.providers import MAX_ALLOWED_OUTPUT_TOKENS
from repoforge.generate.providers import MockProvider
from repoforge.generate.providers import ReplayProvider
from repoforge.generate.providers import validate_max_output_tokens
from repoforge.generate.repair import prepare_repair_request
from repoforge.generate.repair import run_repair_generation
from repoforge.generate.repair import write_repair_request_artifact
from repoforge.generate.reporter import validate_task_package_paths
from repoforge.generate.reporter import write_failed_generation_diagnostic
from repoforge.generate.reporter import write_task_package_staged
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


def _collect_protected_phase1_to_3_evidence(workspace_root: Path) -> list[Path]:
    """Collect all Phase 1-3 artifacts and reports that generate must never overwrite."""
    protected = list(_collect_protected_demand_evidence(workspace_root))
    artifacts_dir = workspace_root / "artifacts"
    if artifacts_dir.is_dir():
        for child in sorted(artifacts_dir.iterdir()):
            if child.is_dir() and child.name.startswith("assessment"):
                for item in sorted(child.glob("*.json")):
                    if item not in protected:
                        protected.append(item)
    reports_dir = workspace_root / "reports"
    if reports_dir.is_dir():
        for item in sorted(reports_dir.glob("*")):
            if item.is_file() and item not in protected:
                protected.append(item)
    return protected


@main.command("generate")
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
    "--candidate-id",
    default=None,
    type=str,
    help="Canonical candidate_id (e.g. cand-pallets-click-3022). Required for live generation.",
)
@click.option(
    "--repo-index",
    "repo_index_path",
    default=Path("artifacts/repo_index.json"),
    show_default=True,
    type=click.Path(path_type=Path),
    help="Path to verified RepoIndex JSON artifact.",
)
@click.option(
    "--snapshot",
    "snapshot_paths",
    multiple=True,
    required=True,
    type=click.Path(path_type=Path),
    help="Repeatable path to a verified GitHubSnapshot JSON.",
)
@click.option(
    "--eligible",
    "eligible_path",
    default=Path("artifacts/assessment_v1_1/eligible_candidates.json"),
    show_default=True,
    type=click.Path(path_type=Path),
    help="Path to Phase 3 eligible_candidates.json.",
)
@click.option(
    "--novelty",
    "novelty_path",
    default=Path("artifacts/assessment_v1_1/novelty_assessments.json"),
    show_default=True,
    type=click.Path(path_type=Path),
    help="Path to Phase 3 novelty_assessments.json.",
)
@click.option(
    "--feasibility",
    "feasibility_path",
    default=Path("artifacts/assessment_v1_1/feasibility_assessments.json"),
    show_default=True,
    type=click.Path(path_type=Path),
    help="Path to Phase 3 feasibility_assessments.json.",
)
@click.option(
    "--impact",
    "impact_path",
    default=Path("artifacts/assessment_v1_1/impact_analysis.json"),
    show_default=True,
    type=click.Path(path_type=Path),
    help="Path to Phase 3 impact_analysis.json.",
)
@click.option(
    "--review-required",
    "review_required_path",
    default=None,
    type=click.Path(path_type=Path),
    help="Optional path to Phase 3 review_required.json.",
)
@click.option(
    "--include-review-required",
    is_flag=True,
    default=False,
    help="Allow selecting a candidate from --review-required (remains review_required unless resolved by --design-decisions).",
)
@click.option(
    "--demand-manifest",
    "demand_manifest_paths",
    multiple=True,
    type=click.Path(path_type=Path),
    help="Repeatable original Phase 2 demand manifest(s) for additional cross-verification.",
)
@click.option(
    "--design-decisions",
    "human_decisions_path",
    default=None,
    type=click.Path(path_type=Path),
    help="Optional versioned HumanDesignDecisionsFile JSON binding explicit human approvals.",
)
@click.option(
    "--provider",
    "provider_name",
    type=click.Choice(["mock", "replay", "gemini"], case_sensitive=False),
    default=None,
    help="AI provider backend (explicit choice required; never defaults to live API).",
)
@click.option(
    "--model",
    "model_id",
    default=None,
    type=str,
    help="Model identifier (required for --provider gemini).",
)
@click.option(
    "--replay-from",
    "replay_from_path",
    default=None,
    type=click.Path(path_type=Path),
    help="Path to recorded generation_metadata.json for deterministic offline replay.",
)
@click.option(
    "--mock-response",
    "mock_response_path",
    default=None,
    type=click.Path(path_type=Path),
    help="Path to a JSON fixture returned verbatim by MockProvider (for offline mock runs).",
)
@click.option(
    "--allow-live",
    is_flag=True,
    default=False,
    help="Explicit authorization required before performing a live network API request.",
)
@click.option(
    "--output-root",
    "output_root",
    default=Path("artifacts/tasks"),
    show_default=True,
    type=click.Path(path_type=Path),
    help="Root directory for generated artifacts/tasks/<task-id>/<generation-id>/ packages.",
)
@click.option(
    "--max-chars",
    "max_chars",
    default=DEFAULT_MAX_CONTEXT_CHARS,
    show_default=True,
    type=int,
    help="Maximum characters allocated to evidence excerpts inside context.",
)
@click.option(
    "--max-prompt-chars",
    "max_prompt_chars",
    default=DEFAULT_MAX_PROMPT_CHARS,
    show_default=True,
    type=int,
    help="Maximum serialized user prompt characters.",
)
@click.option(
    "--max-request-bytes",
    "max_request_bytes",
    default=DEFAULT_MAX_REQUEST_BYTES,
    show_default=True,
    type=int,
    help="Maximum UTF-8 JSON HTTP request payload size in bytes.",
)
@click.option(
    "--max-output-tokens",
    "max_output_tokens",
    default=DEFAULT_MAX_OUTPUT_TOKENS,
    show_default=True,
    type=int,
    help=f"Maximum output tokens requested from the model (1..{MAX_ALLOWED_OUTPUT_TOKENS}).",
)
@click.option(
    "--timeout",
    "timeout_seconds",
    default=DEFAULT_TIMEOUT_SECONDS,
    show_default=True,
    type=float,
    help="Request timeout in seconds.",
)
@click.option(
    "--allow-custom-output-dir",
    is_flag=True,
    default=False,
    help="Allow writing task packages outside 'artifacts/' and 'reports/' (safety guards remain active).",
)
def generate_command(
    repo_path: Path,
    expected_head: str | None,
    candidate_id: str | None,
    repo_index_path: Path,
    snapshot_paths: tuple[Path, ...],
    eligible_path: Path,
    novelty_path: Path,
    feasibility_path: Path,
    impact_path: Path,
    review_required_path: Path | None,
    include_review_required: bool,
    demand_manifest_paths: tuple[Path, ...],
    human_decisions_path: Path | None,
    provider_name: Literal["mock", "replay", "gemini"] | None,
    model_id: str | None,
    replay_from_path: Path | None,
    mock_response_path: Path | None,
    allow_live: bool,
    output_root: Path,
    max_chars: int,
    max_prompt_chars: int,
    max_request_bytes: int,
    max_output_tokens: int,
    timeout_seconds: float,
    allow_custom_output_dir: bool,
) -> None:
    """Generate a validated Phase 4 task specification package from verified Phase 3 evidence."""
    resolved_repo: Path | None = None
    context = None
    generation_id: str | None = None
    protected_inputs: list[Path] = []
    try:
        validate_max_output_tokens(max_output_tokens)
        resolved_mode = provider_name.lower() if provider_name else None
        if resolved_mode is None:
            if replay_from_path is not None:
                resolved_mode = "replay"
            elif mock_response_path is not None:
                resolved_mode = "mock"
            else:
                raise GenerationInputError(
                    "Specify --provider [mock|replay|gemini] explicitly (Phase 4 never defaults to a live network provider)."
                )

        if not candidate_id or not candidate_id.strip():
            raise GenerationInputError("Explicit --candidate-id is required.")

        if resolved_mode == "replay":
            if replay_from_path is None:
                raise GenerationInputError("--replay-from is required when --provider replay is used.")
            provider = ReplayProvider(replay_from_path)
        elif resolved_mode == "mock":
            if mock_response_path is None or not mock_response_path.is_file():
                raise GenerationInputError(
                    "Existing --mock-response JSON file is required when --provider mock is used via CLI."
                )
            raw_mock_text = mock_response_path.read_text(encoding="utf-8")
            provider = MockProvider(
                raw_response=raw_mock_text,
                model_id=model_id or "mock-task-spec-v1",
            )
        elif resolved_mode == "gemini":
            if not allow_live:
                raise GenerationInputError(
                    "Refusing live Gemini API request without explicit --allow-live authorization."
                )
            if not model_id or not model_id.strip():
                raise GenerationInputError("--model is required when using --provider gemini.")
            provider = GeminiHTTPProvider(model_id=model_id)
        else:
            raise GenerationInputError(f"Unsupported provider '{resolved_mode}'.")

        prepared = prepare_generation_context(
            repo_path,
            expected_head=expected_head,
            candidate_id=candidate_id.strip(),
            repo_index_path=repo_index_path,
            snapshot_paths=snapshot_paths,
            eligible_path=eligible_path,
            novelty_path=novelty_path,
            feasibility_path=feasibility_path,
            impact_path=impact_path,
            review_required_path=review_required_path,
            include_review_required=include_review_required,
            demand_manifest_paths=demand_manifest_paths,
            human_decisions_path=human_decisions_path,
            max_chars=max_chars,
            max_prompt_chars=max_prompt_chars,
            max_request_bytes=max_request_bytes,
        )
        resolved_repo, before_snapshot, verified, context = prepared

        generation_id = compute_generation_id(
            task_id=context.task_id,
            baseline_head_sha=verified.baseline_head_sha,
            input_artifact_fingerprints=verified.input_artifact_fingerprints,
            prompt_version=context.prompt_version,
            provider_id=provider.provider_id,
            model_id=provider.model_id,
            max_output_tokens=max_output_tokens,
        )
        package_dir = output_root / context.task_id / generation_id
        protected_inputs = [
            *_collect_protected_phase1_to_3_evidence(Path.cwd()),
            repo_index_path,
            *snapshot_paths,
            eligible_path,
            novelty_path,
            feasibility_path,
            impact_path,
            *([review_required_path] if review_required_path is not None else []),
            *demand_manifest_paths,
            *([human_decisions_path] if human_decisions_path is not None else []),
            *([replay_from_path] if replay_from_path is not None else []),
            *([mock_response_path] if mock_response_path is not None else []),
        ]
        resolved_files = validate_task_package_paths(
            package_dir,
            repo_root=resolved_repo,
            workspace_root=Path.cwd(),
            allow_custom_output_dir=allow_custom_output_dir,
            protected_input_paths=protected_inputs,
        )

        result = generate_task_specification(
            resolved_repo,
            expected_head=expected_head,
            candidate_id=candidate_id.strip(),
            provider=provider,
            repo_index_path=repo_index_path,
            snapshot_paths=snapshot_paths,
            eligible_path=eligible_path,
            novelty_path=novelty_path,
            feasibility_path=feasibility_path,
            impact_path=impact_path,
            review_required_path=review_required_path,
            include_review_required=include_review_required,
            demand_manifest_paths=demand_manifest_paths,
            human_decisions_path=human_decisions_path,
            max_chars=max_chars,
            max_prompt_chars=max_prompt_chars,
            max_request_bytes=max_request_bytes,
            max_output_tokens=max_output_tokens,
            timeout_seconds=timeout_seconds,
            prepared=prepared,
        )
        write_task_package_staged(result, resolved_files=resolved_files)

        post_integrity = verify_post_write_integrity(
            resolved_repo,
            before_snapshot,
            expected_head=expected_head,
        )
    except ProviderError as exc:
        if (
            exc.diagnostic is not None
            and resolved_repo is not None
            and context is not None
            and generation_id is not None
        ):
            try:
                diag_path = write_failed_generation_diagnostic(
                    exc.diagnostic,
                    output_root=output_root,
                    task_id=context.task_id,
                    generation_id=generation_id,
                    repo_root=resolved_repo,
                    workspace_root=Path.cwd(),
                    allow_custom_output_dir=allow_custom_output_dir,
                    protected_input_paths=protected_inputs,
                )
                click.echo(f"Failure diagnostic written to: {diag_path}", err=True)
            except RepoForgeError:
                pass
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)
    except RepoForgeError as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)
    except OSError as exc:
        click.echo(f"Error: Filesystem failure during task generation: {exc}", err=True)
        sys.exit(1)

    spec = result.task_spec
    meta = result.metadata
    table = Table(title=f"RepoForge Generate {spec.schema_version} — {spec.task_id}")
    table.add_column("Metric", style="cyan")
    table.add_column("Value", style="green")
    table.add_row("Baseline HEAD", post_integrity.after.head_sha)
    table.add_row("Integrity Verified", str(post_integrity.verified))
    table.add_row("Generation ID", spec.generation_id)
    table.add_row("Schema / Prompt", f"{spec.schema_version} / {meta.prompt_version}")
    table.add_row("Prompt Chars / Request Bytes", f"{meta.serialized_prompt_chars} / {meta.serialized_request_bytes}")
    table.add_row("Mode", meta.execution_metadata.mode_label.upper())
    table.add_row("Provider / Model", f"{meta.provider_id} / {meta.model_id}")
    table.add_row("Disposition", spec.generation_status)
    table.add_row("Package Directory", str(resolved_files["task_spec"].parent))
    console.print(table)


@main.command("generate-tests")
@click.option("--repo", type=click.Path(path_type=Path, file_okay=False, exists=True), required=True)
@click.option("--spec-package", type=click.Path(path_type=Path, file_okay=False, exists=True), required=True)
@click.option("--repo-index", type=click.Path(path_type=Path, dir_okay=False, exists=True),
              default="artifacts/repo_index.json", show_default=True)
@click.option("--mock-response", type=click.Path(path_type=Path, dir_okay=False, exists=True), required=True)
@click.option("--output", type=click.Path(path_type=Path, file_okay=False), required=True)
@click.option("--baseline-timeout", type=click.FloatRange(min=0, min_open=True),
              help="Run the authored tests in a disposable baseline copy with this timeout in seconds.")
def generate_tests_command(repo, spec_package, repo_index, mock_response, output, baseline_timeout):
    """Generate an independent test patch from an approved package and offline fixture."""
    from pydantic import ValidationError

    from repoforge.generate.providers import MockProvider
    from repoforge.test_generation import generate_tests

    try:
        result = generate_tests(
            repo=repo, package=spec_package, repo_index_path=repo_index,
            provider=MockProvider(raw_response=mock_response.read_text(encoding="utf-8"),
                                  model_id="offline-pytest-fixture"),
            output=output, workspace_root=Path.cwd(), baseline_timeout=baseline_timeout,
        )
    except (RepoForgeError, ValidationError, OSError, SyntaxError, UnicodeError) as exc:
        raise click.ClickException(str(exc)) from exc
    status = result["baseline_check"]["status"]
    click.echo(f"Generated {result['test_function_count']} test functions in {output} (baseline: {status}).")
    if baseline_timeout is not None and status != "assertion_failures_observed":
        raise click.ClickException(f"Fail-before evidence unavailable: {status}. See baseline.log.")


@main.command("package-harbor")
@click.option("--repo", type=click.Path(path_type=Path, file_okay=False, exists=True), required=True)
@click.option("--repo-index", "index_file", type=click.Path(path_type=Path, dir_okay=False, exists=True),
              default="artifacts/repo_index.json", show_default=True)
@click.option("--spec-package", "package", type=click.Path(path_type=Path, file_okay=False, exists=True),
              required=True)
@click.option("--contract", type=click.Path(path_type=Path, dir_okay=False, exists=True), required=True)
@click.option("--test-bundle", type=click.Path(path_type=Path, file_okay=False, exists=True), required=True)
@click.option("--evidence", type=click.Path(path_type=Path, file_okay=False, exists=True), required=True)
@click.option("--verification-sha256", required=True, help="Reviewed verification.json SHA-256.")
@click.option("--requirements", "requirements_path", type=click.Path(path_type=Path, dir_okay=False, exists=True),
              required=True)
@click.option("--output", type=click.Path(path_type=Path, file_okay=False), required=True)
def package_harbor_command(**options):
    """Export a runtime-verified Python task in the Harbor Docker layout."""
    from pydantic import ValidationError

    from repoforge.harbor_packaging import package_task

    try:
        manifest = package_task(**options, workspace_root=Path.cwd())
    except (RepoForgeError, ValidationError, OSError, SyntaxError, ValueError, KeyError, TypeError) as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(f"Package SHA-256: {manifest['package_sha256']}")
    click.echo(f"Task directory: {options['output'] / 'task'}")
    click.echo("Harbor runtime verification: not run")


@main.command("verify-task")
@click.option("--repo", type=click.Path(path_type=Path, file_okay=False, exists=True), required=True)
@click.option("--repo-index", "index_path", type=click.Path(path_type=Path, dir_okay=False, exists=True),
              default="artifacts/repo_index.json", show_default=True)
@click.option("--spec-package", "package", type=click.Path(path_type=Path, file_okay=False, exists=True),
              required=True)
@click.option("--contract", type=click.Path(path_type=Path, dir_okay=False, exists=True), required=True)
@click.option("--test-bundle", type=click.Path(path_type=Path, file_okay=False, exists=True), required=True)
@click.option("--authored-reference", type=click.Path(path_type=Path, dir_okay=False, exists=True), required=True)
@click.option("--plan", "plan_path", type=click.Path(path_type=Path, dir_okay=False, exists=True), required=True)
@click.option("--output", type=click.Path(path_type=Path, file_okay=False), required=True)
@click.option("--timeout", type=click.FloatRange(min=0, min_open=True), default=180, show_default=True)
def verify_task_command(**options):
    """Verify a reviewed offline reference and an independent test bundle."""
    from pydantic import ValidationError

    from repoforge.verification import verify_task

    try:
        report = verify_task(**options, workspace_root=Path.cwd())
    except (RepoForgeError, ValidationError, OSError, SyntaxError, ValueError, KeyError) as exc:
        raise click.ClickException(str(exc)) from exc
    for gate, passed in report["gates"].items():
        click.echo(f"{gate}: {'passed' if passed else 'failed'}")
    click.echo(f"Evidence: {options['output'] / 'verification.json'}")
    if not report["runtime_verified"]:
        raise click.ClickException("Runtime verification did not pass all required gates.")


@main.command("repair")
@click.option(
    "--repo",
    "repo_path",
    required=True,
    type=click.Path(path_type=Path),
    help="Path to the target Git repository root.",
)
@click.option(
    "--source-package",
    "source_package_dir",
    required=True,
    type=click.Path(path_type=Path),
    help="Existing completed generation package directory to repair (preserved read-only).",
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
    default=Path("artifacts/repo_index.json"),
    show_default=True,
    type=click.Path(path_type=Path),
)
@click.option(
    "--snapshot",
    "snapshot_paths",
    multiple=True,
    required=True,
    type=click.Path(path_type=Path),
)
@click.option(
    "--eligible",
    "eligible_path",
    default=Path("artifacts/assessment_v1_1/eligible_candidates.json"),
    show_default=True,
    type=click.Path(path_type=Path),
)
@click.option(
    "--novelty",
    "novelty_path",
    default=Path("artifacts/assessment_v1_1/novelty_assessments.json"),
    show_default=True,
    type=click.Path(path_type=Path),
)
@click.option(
    "--feasibility",
    "feasibility_path",
    default=Path("artifacts/assessment_v1_1/feasibility_assessments.json"),
    show_default=True,
    type=click.Path(path_type=Path),
)
@click.option(
    "--impact",
    "impact_path",
    default=Path("artifacts/assessment_v1_1/impact_analysis.json"),
    show_default=True,
    type=click.Path(path_type=Path),
)
@click.option(
    "--review-required",
    "review_required_path",
    default=None,
    type=click.Path(path_type=Path),
)
@click.option(
    "--include-review-required",
    is_flag=True,
    default=False,
)
@click.option(
    "--demand-manifest",
    "demand_manifest_paths",
    multiple=True,
    type=click.Path(path_type=Path),
)
@click.option(
    "--design-decisions",
    "human_decisions_path",
    required=True,
    type=click.Path(path_type=Path),
    help="Active human-approved v1.2.0 HumanDesignDecisionsFile JSON.",
)
@click.option(
    "--review-findings",
    "human_findings_path",
    default=None,
    type=click.Path(path_type=Path),
    help="Optional HumanReviewFindingsFile JSON supplying explicit semantic review findings.",
)
@click.option(
    "--provider",
    "provider_name",
    type=click.Choice(["mock", "replay", "gemini"], case_sensitive=False),
    default=None,
)
@click.option(
    "--model",
    "model_id",
    default=None,
    type=str,
)
@click.option(
    "--replay-from",
    "replay_from_path",
    default=None,
    type=click.Path(path_type=Path),
)
@click.option(
    "--mock-response",
    "mock_response_path",
    default=None,
    type=click.Path(path_type=Path),
)
@click.option(
    "--prepare-only",
    is_flag=True,
    default=False,
    help="Prepare and write bounded RepairRequestArtifact JSON offline without invoking a provider.",
)
@click.option(
    "--repair-request-out",
    "repair_request_out",
    default=None,
    type=click.Path(path_type=Path),
    help="Optional JSON output path when using --prepare-only.",
)
@click.option(
    "--allow-live",
    is_flag=True,
    default=False,
)
@click.option(
    "--output-root",
    "output_root",
    default=Path("artifacts/tasks"),
    show_default=True,
    type=click.Path(path_type=Path),
)
@click.option(
    "--max-chars",
    "max_chars",
    default=DEFAULT_MAX_CONTEXT_CHARS,
    show_default=True,
    type=int,
)
@click.option(
    "--max-prompt-chars",
    "max_prompt_chars",
    default=DEFAULT_MAX_PROMPT_CHARS,
    show_default=True,
    type=int,
)
@click.option(
    "--max-request-bytes",
    "max_request_bytes",
    default=DEFAULT_MAX_REQUEST_BYTES,
    show_default=True,
    type=int,
)
@click.option(
    "--max-output-tokens",
    "max_output_tokens",
    default=8192,
    show_default=True,
    type=int,
)
@click.option(
    "--timeout",
    "timeout_seconds",
    default=60.0,
    show_default=True,
    type=float,
)
@click.option(
    "--allow-custom-output-dir",
    is_flag=True,
    default=False,
)
def repair_command(
    repo_path: Path,
    source_package_dir: Path,
    expected_head: str | None,
    repo_index_path: Path,
    snapshot_paths: tuple[Path, ...],
    eligible_path: Path,
    novelty_path: Path,
    feasibility_path: Path,
    impact_path: Path,
    review_required_path: Path | None,
    include_review_required: bool,
    demand_manifest_paths: tuple[Path, ...],
    human_decisions_path: Path,
    human_findings_path: Path | None,
    provider_name: Literal["mock", "replay", "gemini"] | None,
    model_id: str | None,
    replay_from_path: Path | None,
    mock_response_path: Path | None,
    prepare_only: bool,
    repair_request_out: Path | None,
    allow_live: bool,
    output_root: Path,
    max_chars: int,
    max_prompt_chars: int,
    max_request_bytes: int,
    max_output_tokens: int,
    timeout_seconds: float,
    allow_custom_output_dir: bool,
) -> None:
    """Validation-guided specification repair preserving source packages and approved contracts."""
    resolved_repo: Path | None = None
    context = None
    revision_id: str | None = None
    protected_inputs: list[Path] = []
    try:
        validate_max_output_tokens(max_output_tokens)
        resolved_mode = provider_name.lower() if provider_name else None
        if prepare_only:
            target_provider_id = resolved_mode or "gemini"
            target_model_id = (model_id or "gemini-3.5-flash-lite").strip()
            provider = None
        else:
            if resolved_mode is None:
                if replay_from_path is not None:
                    resolved_mode = "replay"
                elif mock_response_path is not None:
                    resolved_mode = "mock"
                else:
                    raise GenerationInputError(
                        "Specify --prepare-only or --provider [mock|replay|gemini] explicitly."
                    )
            if resolved_mode == "replay":
                if replay_from_path is None:
                    raise GenerationInputError("--replay-from is required when --provider replay is used.")
                provider = ReplayProvider(replay_from_path)
            elif resolved_mode == "mock":
                if mock_response_path is None or not mock_response_path.is_file():
                    raise GenerationInputError("Existing --mock-response JSON file is required for mock repair.")
                provider = MockProvider(
                    raw_response=mock_response_path.read_text(encoding="utf-8"),
                    model_id=model_id or "mock-task-spec-v1",
                )
            elif resolved_mode == "gemini":
                if not allow_live:
                    raise GenerationInputError(
                        "Refusing live Gemini API repair request without explicit --allow-live authorization."
                    )
                if not model_id or not model_id.strip():
                    raise GenerationInputError("--model is required when using --provider gemini.")
                provider = GeminiHTTPProvider(model_id=model_id)
            else:
                raise GenerationInputError(f"Unsupported provider '{resolved_mode}'.")
            target_provider_id = provider.provider_id
            target_model_id = provider.model_id

        prep = prepare_repair_request(
            repo_path,
            source_package_dir=source_package_dir,
            expected_head=expected_head,
            repo_index_path=repo_index_path,
            snapshot_paths=snapshot_paths,
            eligible_path=eligible_path,
            novelty_path=novelty_path,
            feasibility_path=feasibility_path,
            impact_path=impact_path,
            review_required_path=review_required_path,
            include_review_required=include_review_required,
            demand_manifest_paths=demand_manifest_paths,
            human_decisions_path=human_decisions_path,
            human_findings_path=human_findings_path,
            provider_id=target_provider_id,
            model_id=target_model_id,
            max_chars=max_chars,
            max_prompt_chars=max_prompt_chars,
            max_request_bytes=max_request_bytes,
            max_output_tokens=max_output_tokens,
            timeout_seconds=timeout_seconds,
        )
        (
            resolved_repo,
            before_snapshot,
            verified,
            context,
            _,
            _,
            _,
            repair_artifact,
            source_protected_files,
        ) = prep
        revision_id = repair_artifact.provenance.proposed_revision_id
        protected_inputs = [
            *_collect_protected_phase1_to_3_evidence(Path.cwd()),
            *source_protected_files,
            repo_index_path,
            *snapshot_paths,
            eligible_path,
            novelty_path,
            feasibility_path,
            impact_path,
            *([review_required_path] if review_required_path is not None else []),
            *demand_manifest_paths,
            human_decisions_path,
            *([human_findings_path] if human_findings_path is not None else []),
            *([replay_from_path] if replay_from_path is not None else []),
            *([mock_response_path] if mock_response_path is not None else []),
        ]

        if prepare_only:
            out_json = repair_request_out or (
                output_root / "_repair_requests" / context.task_id / f"{revision_id}.repair_request.json"
            )
            written_req = write_repair_request_artifact(
                repair_artifact,
                out_path=out_json,
                repo_root=resolved_repo,
                workspace_root=Path.cwd(),
                allow_custom_output_dir=allow_custom_output_dir,
                protected_input_paths=protected_inputs,
            )
            console.print(
                f"Prepared offline repair request '{revision_id}' -> {written_req} "
                f"(prompt_chars={repair_artifact.serialized_prompt_chars}, request_bytes={repair_artifact.serialized_request_bytes})"
            )
            return

        package_dir = output_root / context.task_id / revision_id
        resolved_files = validate_task_package_paths(
            package_dir,
            repo_root=resolved_repo,
            workspace_root=Path.cwd(),
            allow_custom_output_dir=allow_custom_output_dir,
            protected_input_paths=protected_inputs,
        )
        assert provider is not None
        result = run_repair_generation(
            resolved_repo=resolved_repo,
            before_snapshot=before_snapshot,
            verified=verified,
            context=context,
            repair_artifact=repair_artifact,
            provider=provider,
            timeout_seconds=timeout_seconds,
        )
        write_task_package_staged(result, resolved_files=resolved_files)
        console.print(
            f"Repaired package '{revision_id}' written -> {resolved_files['task_spec'].parent} "
            f"(disposition={result.task_spec.generation_status})"
        )
    except ProviderError as exc:
        if (
            exc.diagnostic is not None
            and resolved_repo is not None
            and context is not None
            and revision_id is not None
        ):
            try:
                diag_path = write_failed_generation_diagnostic(
                    exc.diagnostic,
                    output_root=output_root,
                    task_id=context.task_id,
                    generation_id=revision_id,
                    repo_root=resolved_repo,
                    workspace_root=Path.cwd(),
                    allow_custom_output_dir=allow_custom_output_dir,
                    protected_input_paths=protected_inputs,
                )
                click.echo(f"Failure diagnostic written to: {diag_path}", err=True)
            except RepoForgeError:
                pass
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)
    except RepoForgeError as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)
    except OSError as exc:
        click.echo(f"Error: Filesystem failure during task repair: {exc}", err=True)
        sys.exit(1)


@main.command("factory")
@click.option("--repo", "repo_path", required=True, type=click.Path(path_type=Path))
@click.option("--expected-head", default=None, type=str)
@click.option("--count", "requested_count", default=None, type=click.IntRange(min=1))
@click.option("--candidate-id", "candidate_ids", multiple=True, type=str)
@click.option("--issue-number", "issue_numbers", multiple=True, type=int)
@click.option(
    "--provider",
    "provider_id",
    default="mock",
    show_default=True,
    type=click.Choice(["mock", "replay", "gemini"], case_sensitive=False),
)
@click.option("--model", "model_id", default="mock-factory-v1", show_default=True, type=str)
@click.option(
    "--execution-mode",
    "execution_mode",
    default=None,
    type=click.Choice(["offline_fixture", "replay", "live"], case_sensitive=False),
)
@click.option("--output", "output_dir", default=Path("artifacts/factory"), show_default=True, type=click.Path(path_type=Path))
@click.option("--repo-index", "repo_index_path", default=None, type=click.Path(path_type=Path))
@click.option("--snapshot", "snapshot_paths", multiple=True, type=click.Path(path_type=Path))
@click.option("--demand-manifest", "demand_manifest_paths", multiple=True, type=click.Path(path_type=Path))
@click.option("--review-required-demand", "review_demand_paths", multiple=True, type=click.Path(path_type=Path))
@click.option("--assessment-dir", default=None, type=click.Path(path_type=Path))
@click.option("--include-review-required", is_flag=True, default=False)
@click.option("--design-decisions", "default_design_decisions_path", default=None, type=click.Path(path_type=Path))
@click.option(
    "--issue-contract",
    "issue_contracts",
    multiple=True,
    type=str,
    help="Per-issue human contract mapping in ISSUE=PATH form.",
)
@click.option(
    "--spec-package",
    "default_spec_package_dir",
    default=None,
    type=click.Path(path_type=Path),
    help="Verified approved specification package directory (e.g. from repair-task) for factory continuation.",
)
@click.option(
    "--issue-spec-package",
    "issue_spec_packages",
    multiple=True,
    type=str,
    help="Per-issue verified specification package directory in ISSUE=PATH form.",
)
@click.option(
    "--verification-plan",
    "default_verification_plan_path",
    default=None,
    type=click.Path(path_type=Path),
    help="Default human-reviewed verification_plan.json for reference verification.",
)
@click.option(
    "--issue-verification-plan",
    "issue_verification_plans",
    multiple=True,
    type=str,
    help="Per-issue human verification plan mapping in ISSUE=PATH form.",
)
@click.option("--fixtures-dir", default=None, type=click.Path(path_type=Path))
@click.option("--replay-root", default=None, type=click.Path(path_type=Path))
@click.option("--requirements", "requirements_path", default=None, type=click.Path(path_type=Path))
@click.option("--resume", is_flag=True, default=False)
@click.option("--retry-failed", is_flag=True, default=False)
@click.option("--pause-for-approval", is_flag=True, default=False)
@click.option("--max-chars", default=DEFAULT_MAX_CONTEXT_CHARS, show_default=True, type=int)
@click.option("--max-source-files", default=8, show_default=True, type=int)
@click.option("--max-test-files", default=4, show_default=True, type=int)
@click.option("--max-prompt-chars", default=DEFAULT_MAX_PROMPT_CHARS, show_default=True, type=int)
@click.option("--max-request-bytes", default=DEFAULT_MAX_REQUEST_BYTES, show_default=True, type=int)
@click.option("--max-output-tokens", default=DEFAULT_MAX_OUTPUT_TOKENS, show_default=True, type=int)
@click.option("--verify-timeout", default=180.0, show_default=True, type=click.FloatRange(min=1.0))
@click.option("--allow-live", is_flag=True, default=False)
@click.option("--allow-custom-output-dir", is_flag=True, default=False)
def factory_command(
    repo_path: Path,
    expected_head: str | None,
    requested_count: int | None,
    candidate_ids: tuple[str, ...],
    issue_numbers: tuple[int, ...],
    provider_id: str,
    model_id: str,
    execution_mode: str | None,
    output_dir: Path,
    repo_index_path: Path | None,
    snapshot_paths: tuple[Path, ...],
    demand_manifest_paths: tuple[Path, ...],
    review_demand_paths: tuple[Path, ...],
    assessment_dir: Path | None,
    include_review_required: bool,
    default_design_decisions_path: Path | None,
    issue_contracts: tuple[str, ...],
    default_spec_package_dir: Path | None,
    issue_spec_packages: tuple[str, ...],
    default_verification_plan_path: Path | None,
    issue_verification_plans: tuple[str, ...],
    fixtures_dir: Path | None,
    replay_root: Path | None,
    requirements_path: Path | None,
    resume: bool,
    retry_failed: bool,
    pause_for_approval: bool,
    max_chars: int,
    max_source_files: int,
    max_test_files: int,
    max_prompt_chars: int,
    max_request_bytes: int,
    max_output_tokens: int,
    verify_timeout: float,
    allow_live: bool,
    allow_custom_output_dir: bool,
) -> None:
    """Execute or resume the unified automated RepoForge task factory."""
    try:
        contracts_by_issue: dict[int, Path] = {}
        for item in issue_contracts:
            if "=" not in item:
                raise RepoForgeError(f"Invalid --issue-contract '{item}': expected ISSUE=PATH.")
            raw_issue, raw_path = item.split("=", 1)
            contracts_by_issue[int(raw_issue.strip())] = Path(raw_path.strip())

        specs_by_issue: dict[int, Path] = {}
        for item in issue_spec_packages:
            if "=" not in item:
                raise RepoForgeError(f"Invalid --issue-spec-package '{item}': expected ISSUE=PATH.")
            raw_issue, raw_path = item.split("=", 1)
            specs_by_issue[int(raw_issue.strip())] = Path(raw_path.strip())

        plans_by_issue: dict[int, Path] = {}
        for item in issue_verification_plans:
            if "=" not in item:
                raise RepoForgeError(f"Invalid --issue-verification-plan '{item}': expected ISSUE=PATH.")
            raw_issue, raw_path = item.split("=", 1)
            plans_by_issue[int(raw_issue.strip())] = Path(raw_path.strip())

        norm_provider = provider_id.lower()
        resolved_mode = (
            execution_mode.lower()
            if execution_mode is not None
            else ("live" if norm_provider == "gemini" else ("replay" if norm_provider == "replay" else "offline_fixture"))
        )
        validate_max_output_tokens(max_output_tokens)
        cfg = FactoryConfig(
            repo_path=repo_path,
            expected_head=expected_head,
            requested_count=requested_count,
            candidate_ids=list(candidate_ids),
            issue_numbers=list(issue_numbers),
            provider_id=norm_provider,
            model_id=model_id,
            execution_mode=resolved_mode,  # type: ignore[arg-type]
            output_dir=output_dir,
            repo_index_path=repo_index_path,
            snapshot_paths=list(snapshot_paths),
            demand_manifest_paths=list(demand_manifest_paths),
            review_demand_paths=list(review_demand_paths),
            assessment_dir=assessment_dir,
            include_review_required=include_review_required,
            default_design_decisions_path=default_design_decisions_path,
            design_decisions_by_issue=contracts_by_issue,
            default_spec_package_dir=default_spec_package_dir,
            spec_packages_by_issue=specs_by_issue,
            default_verification_plan_path=default_verification_plan_path,
            verification_plans_by_issue=plans_by_issue,
            fixtures_dir=fixtures_dir,
            replay_root=replay_root,
            requirements_path=requirements_path,
            resume=resume,
            retry_failed=retry_failed,
            pause_for_approval=pause_for_approval,
            allow_live=allow_live,
            allow_custom_output_dir=allow_custom_output_dir,
            max_chars=max_chars,
            max_source_files=max_source_files,
            max_test_files=max_test_files,
            max_prompt_chars=max_prompt_chars,
            max_request_bytes=max_request_bytes,
            max_output_tokens=max_output_tokens,
            verify_timeout=verify_timeout,
            protected_input_paths=_collect_protected_phase1_to_3_evidence(Path.cwd()),
        )
        res = run_factory(cfg, workspace_root=Path.cwd())
        console.print(
            f"Factory run '{res.state.run_id}' complete: counts={res.summary_report.state_counts}, "
            f"integrity_verified={res.state.integrity_verified}, "
            f"factory_run={res.report_paths['factory_run']}, "
            f"factory_summary={res.report_paths['factory_summary']}"
        )
    except RepoForgeError as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)
    except OSError as exc:
        click.echo(f"Error: Filesystem failure during factory run: {exc}", err=True)
        sys.exit(1)
