"""Deterministic atomic JSON and Markdown report writers for Phase 3 Assessment."""

from __future__ import annotations

from pathlib import Path

from repoforge.assess.models import ASSESS_ENGINE_MARKER
from repoforge.assess.models import AssessmentResult
from repoforge.assess.models import EligibilityDecision
from repoforge.intel.reporter import atomic_write_text

ASSESS_REPORT_PREFIX = "# Novelty & Feasibility Assessment Report v1"
ASSESS_MANIFEST_ENGINE = ASSESS_ENGINE_MARKER


def _escape_md_cell(text: str, max_len: int = 110) -> str:
    flattened = " ".join(text.splitlines()).strip()
    escaped = flattened.replace("|", "\\|").replace("`", "'")
    if len(escaped) > max_len:
        escaped = escaped[: max_len - 3].rstrip() + "..."
    return escaped


def write_assessment_json_manifests(
    result: AssessmentResult,
    *,
    novelty_out: Path,
    feasibility_out: Path,
    impact_out: Path,
    eligible_out: Path,
    review_out: Path,
    excluded_out: Path,
) -> tuple[Path, Path, Path, Path, Path, Path]:
    """Serialize all six Phase 3 manifests deterministically and atomically."""
    written_novelty = atomic_write_text(
        novelty_out, result.novelty_manifest.model_dump_json(indent=2) + "\n"
    )
    written_feasibility = atomic_write_text(
        feasibility_out, result.feasibility_manifest.model_dump_json(indent=2) + "\n"
    )
    written_impact = atomic_write_text(
        impact_out, result.impact_manifest.model_dump_json(indent=2) + "\n"
    )
    written_eligible = atomic_write_text(
        eligible_out, result.eligible_manifest.model_dump_json(indent=2) + "\n"
    )
    written_review = atomic_write_text(
        review_out, result.review_manifest.model_dump_json(indent=2) + "\n"
    )
    written_excluded = atomic_write_text(
        excluded_out, result.excluded_manifest.model_dump_json(indent=2) + "\n"
    )
    return (
        written_novelty,
        written_feasibility,
        written_impact,
        written_eligible,
        written_review,
        written_excluded,
    )


def _render_decision_rows(decisions: list[EligibilityDecision]) -> list[str]:
    lines = [
        "| Issue | Candidate | Novelty | Feasibility | Scope | Domain | Reason | Title |",
        "| ---: | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for d in decisions:
        reason = ", ".join(d.decision_reasons)
        lines.append(
            f"| #{d.issue_number} | `{d.candidate_id}` | `{d.novelty_status}` | "
            f"`{d.feasibility_status}` | `{d.feature_scope}` | "
            f"`{d.diversity_profile.functional_domain}` | `{reason}` | "
            f"{_escape_md_cell(d.original_title, 90)} |"
        )
    return lines


def render_assessment_markdown_report(result: AssessmentResult) -> str:
    """Render a deterministic Markdown report with zero wall-clock or machine-path leakage."""
    m = result.eligible_manifest.metadata
    s = result.eligible_manifest.summary
    lines: list[str] = []

    lines.append(f"{ASSESS_REPORT_PREFIX} — `{m.owner}/{m.repo}`")
    lines.append("")
    lines.append("> [!IMPORTANT]")
    lines.append(
        "> All novelty and feasibility assessments are deterministic static estimates "
        "(`runtime_verified=false`). Assessment scores are uncalibrated rule balances, "
        "not statistical probabilities. Issue state does not establish novelty."
    )
    lines.append("")

    lines.append("## 1. Provenance & Reproducibility")
    lines.append("")
    lines.append(f"- **GitHub Repository**: `{m.owner}/{m.repo}`")
    lines.append(f"- **Local Repository Name**: `{m.repo_name}`")
    lines.append(f"- **Pinned Baseline HEAD**: `{m.baseline_head_sha}`")
    lines.append(
        f"- **Assessment Engine**: `{m.assessment_version}` (`{m.assessment_strategy}`, "
        f"config=`{m.config_fingerprint[:12]}...`)"
    )
    lines.append(
        f"- **Review-Required Inputs Included**: `{m.included_review_required_inputs}`"
    )
    lines.append("- **Verified Source Snapshot Fingerprints**:")
    for fp in m.source_snapshot_fingerprints:
        lines.append(f"  - `{fp}`")
    if m.incomplete_inspection_warnings:
        lines.append(
            f"- **Incomplete Inspection Warnings**: {len(m.incomplete_inspection_warnings)} skipped item(s)"
        )
        for warn in m.incomplete_inspection_warnings[:10]:
            lines.append(f"  - `{warn}`")
    lines.append("")

    lines.append("## 2. Reconciled Assessment Summary")
    lines.append("")
    lines.append("| Metric | Count |")
    lines.append("| --- | ---: |")
    lines.append(f"| Raw Candidate Records Loaded | {s.total_raw_records_loaded} |")
    lines.append(f"| Unique Canonical Candidates | {s.total_unique_candidates} |")
    lines.append(
        f"| Cross-Snapshot Duplicates Merged | {s.cross_snapshot_duplicates_merged} |"
    )
    lines.append(
        f"| Conflicting Snapshot Descriptions | {s.conflicting_snapshot_candidates} |"
    )
    lines.append(f"| Eligible (`eligible`) | {s.eligible_count} |")
    lines.append(f"| Review Required (`review_required`) | {s.review_required_count} |")
    lines.append(f"| Excluded (`excluded`) | {s.excluded_count} |")
    lines.append("")

    lines.append("### Breakdown Distributions")
    lines.append("")
    lines.append(f"- **Novelty**: `{s.novelty_counts}`")
    lines.append(f"- **Feasibility**: `{s.feasibility_counts}`")
    lines.append(f"- **Feature Scope**: `{s.feature_scope_counts}`")
    lines.append(f"- **Eligibility Outcome**: `{s.outcome_counts}`")
    lines.append("")

    lines.append("## 3. Eligible Candidates (Ranked by Diversity Dispersion)")
    lines.append("")
    if result.eligible_manifest.decisions:
        lines.append(
            "| Rank | Issue | Domain | API Surface | Modules | Tests | Title |"
        )
        lines.append("| ---: | ---: | --- | --- | --- | ---: | --- |")
        for d in result.eligible_manifest.decisions:
            mods = ", ".join(d.diversity_profile.affected_modules[:3]) or "-"
            lines.append(
                f"| {d.diversity_rank or '-'} | [#{d.issue_number}]({d.url}) | "
                f"`{d.diversity_profile.functional_domain}` | "
                f"`{_escape_md_cell(d.diversity_profile.public_api_surface, 40)}` | "
                f"`{_escape_md_cell(mods, 45)}` | {len(d.relevant_tests)} | "
                f"{_escape_md_cell(d.original_title, 85)} |"
            )
    else:
        lines.append("No candidates met all eligibility criteria cleanly.")
    lines.append("")

    lines.append("## 4. Review-Required Candidates")
    lines.append("")
    if result.review_manifest.decisions:
        lines.extend(_render_decision_rows(result.review_manifest.decisions))
    else:
        lines.append("No candidates routed to review.")
    lines.append("")

    lines.append("## 5. Excluded Candidates")
    lines.append("")
    if result.excluded_manifest.decisions:
        lines.extend(_render_decision_rows(result.excluded_manifest.decisions))
    else:
        lines.append("No candidates excluded.")
    lines.append("")

    lines.append("## 6. Diversity Overlap Summary")
    lines.append("")
    if result.impact_manifest.diversity_relationships:
        lines.append(
            "| Candidate A | Candidate B | Relationship | Similarity | Shared Modules |"
        )
        lines.append("| --- | --- | --- | ---: | --- |")
        for rel in result.impact_manifest.diversity_relationships[:40]:
            mods = ", ".join(rel.shared_modules) or "-"
            lines.append(
                f"| `{rel.candidate_a}` | `{rel.candidate_b}` | `{rel.relationship_type}` | "
                f"{rel.similarity_score:.2f} | `{_escape_md_cell(mods, 45)}` |"
            )
    else:
        lines.append("No pairwise module/domain relationships detected.")
    lines.append("")
    return "\n".join(lines) + "\n"


def write_assessment_markdown_report(
    result: AssessmentResult,
    output_path: Path,
) -> Path:
    """Render and atomically write the Phase 3 Markdown assessment report."""
    content = render_assessment_markdown_report(result)
    return atomic_write_text(output_path, content)
