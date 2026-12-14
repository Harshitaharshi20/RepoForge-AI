"""Machine-readable and human-readable consolidated factory reports."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any
from typing import Sequence

from repoforge.factory.models import CandidateTaskState
from repoforge.factory.models import FACTORY_ENGINE_MARKER
from repoforge.factory.models import FACTORY_SCHEMA_VERSION
from repoforge.factory.models import FACTORY_VERSION
from repoforge.factory.models import FactoryRunReport
from repoforge.factory.models import FactoryState
from repoforge.factory.models import FactorySummaryReport
from repoforge.factory.models import ProviderReadinessReport
from repoforge.intel.output_guard import OutputDestinationSpec
from repoforge.intel.output_guard import validate_output_path_set
from repoforge.intel.reporter import atomic_write_text


def build_factory_reports(
    state: FactoryState,
    *,
    github_url: str,
    integrity_status: dict[str, Any],
    readiness: ProviderReadinessReport,
) -> tuple[FactoryRunReport, FactorySummaryReport, str]:
    """Build deterministic factory_run.json, factory_summary.json, and Markdown report."""
    counts = Counter(task.state for task in state.tasks)
    state_counts = {
        label: counts.get(label, 0)
        for label in (
            "pending",
            "running",
            "awaiting_approval",
            "passed",
            "failed",
            "blocked",
            "packaged",
        )
    }
    state_counts["total"] = len(state.tasks)

    repo_block = {
        "owner": state.owner,
        "repo": state.repo,
        "url": github_url,
    }
    run_report = FactoryRunReport(
        schema_version=FACTORY_SCHEMA_VERSION,
        factory_version=FACTORY_VERSION,
        run_id=state.run_id,
        repository=repo_block,
        baseline_commit=state.baseline_head_sha,
        provider_and_mode=readiness,
        integrity_status=integrity_status,
        counts=state_counts,
        tasks=state.tasks,
        remaining_blockers=list(state.remaining_blockers),
    )

    packaged = [
        {
            "candidate_id": t.candidate_id,
            "issue_number": t.issue_number,
            "generation_id": t.generation_id,
            "harbor_package_dir": t.harbor_package_dir,
            "harbor_package_sha256": t.harbor_package_sha256,
            "verification_metrics": t.verification_metrics.model_dump(mode="json") if t.verification_metrics else None,
        }
        for t in state.tasks
        if t.state == "packaged"
    ]
    rejected = [
        {
            "candidate_id": t.candidate_id,
            "issue_number": t.issue_number,
            "state": t.state,
            "rejection_reasons": t.rejection_reasons,
        }
        for t in state.tasks
        if t.rejection_reasons
    ]
    awaiting = [
        {
            "candidate_id": t.candidate_id,
            "issue_number": t.issue_number,
            "approval_status": t.approval_status,
            "blockers": t.blockers,
        }
        for t in state.tasks
        if t.state == "awaiting_approval"
    ]
    failed = [
        {
            "candidate_id": t.candidate_id,
            "issue_number": t.issue_number,
            "rejection_reasons": t.rejection_reasons,
            "blockers": t.blockers,
        }
        for t in state.tasks
        if t.state == "failed"
    ]
    blocked = [
        {
            "candidate_id": t.candidate_id,
            "issue_number": t.issue_number,
            "blockers": t.blockers,
        }
        for t in state.tasks
        if t.state == "blocked"
    ]

    summary_report = FactorySummaryReport(
        schema_version=FACTORY_SCHEMA_VERSION,
        factory_version=FACTORY_VERSION,
        run_id=state.run_id,
        repository=repo_block,
        baseline_commit=state.baseline_head_sha,
        provider_id=state.provider_id,
        model_id=state.model_id,
        execution_mode=state.execution_mode,
        integrity_verified=state.integrity_verified,
        requested_count=state.requested_count,
        state_counts=state_counts,
        packaged_packages=packaged,
        rejected_candidates=rejected,
        awaiting_approval_candidates=awaiting,
        failed_tasks=failed,
        blocked_tasks=blocked,
        remaining_blockers=list(state.remaining_blockers),
    )

    lines = [
        f"# RepoForge Unified Task Factory Report — `{state.owner}/{state.repo}`",
        "",
        f"- **Run ID**: `{state.run_id}`",
        f"- **Pinned Baseline Commit**: `{state.baseline_head_sha}`",
        f"- **Provider / Mode**: `{state.provider_id}` (`{state.model_id}`, mode=`{state.execution_mode}`)",
        f"- **Target Integrity Verified**: `{state.integrity_verified}`",
        f"- **Task Counts**: `total={state_counts['total']}`, `packaged={state_counts['packaged']}`, "
        f"`awaiting_approval={state_counts['awaiting_approval']}`, `failed={state_counts['failed']}`, `blocked={state_counts['blocked']}`",
        "",
        "## Task Results",
        "",
        "| Issue | Candidate | State | Approval | Specification | Tests | Runtime Verified | Harbor SHA-256 |",
        "| ---: | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for task in state.tasks:
        sha_short = (task.harbor_package_sha256 or "—")[:12]
        rt = str(task.verification_metrics.runtime_verified) if task.verification_metrics else "False"
        tests_str = str(task.test_function_count) if task.test_function_count is not None else "—"
        lines.append(
            f"| #{task.issue_number} | `{task.candidate_id}` | `{task.state}` | `{task.approval_status}` | "
            f"`{task.generation_id or '—'}` | {tests_str} | `{rt}` | `{sha_short}` |"
        )
    ai_stage_rows: list[str] = []
    for task in state.tasks:
        for stage_key in (
            "specification_generation",
            "independent_test_generation",
            "reference_generation",
        ):
            st = task.stages.get(stage_key)
            if st is None or not st.metrics:
                continue
            usage = st.metrics.get("token_usage") or {}
            total_tok = usage.get("totalTokenCount", "—")
            ai_stage_rows.append(
                f"| #{task.issue_number} | `{stage_key}` | `{st.metrics.get('provider_id') or '—'}` | "
                f"`{st.metrics.get('model_id') or '—'}` | `{st.metrics.get('mode_label') or '—'}` | "
                f"`{st.metrics.get('finish_reason') or '—'}` | {total_tok} | "
                f"`{(st.metrics.get('response_fingerprint') or '—')[:12]}` |"
            )
    if ai_stage_rows:
        lines.extend(
            [
                "",
                "## AI Stage Provenance & Token Usage",
                "",
                "| Issue | Stage | Provider | Model | Mode | Finish Reason | Total Tokens | Response SHA-256 |",
                "| ---: | --- | --- | --- | --- | --- | ---: | --- |",
                *ai_stage_rows,
            ]
        )
    if state.remaining_blockers:
        lines.extend(["", "## Remaining Blockers", ""])
        for item in state.remaining_blockers:
            lines.append(f"- {item}")

    return run_report, summary_report, "\n".join(lines) + "\n"


def write_factory_reports(
    run_report: FactoryRunReport,
    summary_report: FactorySummaryReport,
    markdown_report: str,
    *,
    output_dir: Path,
    repo_root: Path,
    workspace_root: Path,
    protected_input_paths: Sequence[Path],
    allow_custom_output_dir: bool,
) -> dict[str, Path]:
    """Validate and atomically write factory_run.json, factory_summary.json, and factory_report.md."""
    run_path = output_dir / "factory_run.json"
    summary_path = output_dir / "factory_summary.json"
    md_path = output_dir / "factory_report.md"

    resolved = validate_output_path_set(
        [
            OutputDestinationSpec(
                path=run_path,
                kind="json",
                label="factory_run.json",
                expected_engines=(FACTORY_ENGINE_MARKER,),
            ),
            OutputDestinationSpec(
                path=summary_path,
                kind="json",
                label="factory_summary.json",
                expected_engines=(FACTORY_ENGINE_MARKER,),
            ),
            OutputDestinationSpec(
                path=md_path,
                kind="markdown",
                label="factory_report.md",
                expected_md_prefixes=("# RepoForge Unified Task Factory Report",),
            ),
        ],
        repo_root=repo_root,
        workspace_root=workspace_root,
        allow_custom_output_dir=allow_custom_output_dir,
        protected_input_paths=list(protected_input_paths),
    )
    resolved[0].parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(resolved[0], run_report.model_dump_json(indent=2) + "\n")
    atomic_write_text(resolved[1], summary_report.model_dump_json(indent=2) + "\n")
    atomic_write_text(resolved[2], markdown_report)
    return {
        "factory_run": resolved[0],
        "factory_summary": resolved[1],
        "factory_report": resolved[2],
    }
