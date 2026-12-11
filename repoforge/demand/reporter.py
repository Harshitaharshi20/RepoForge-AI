"""Deterministic atomic JSON and Markdown report writers for Demand Mining Engine v1."""

from __future__ import annotations

from pathlib import Path

from repoforge.demand.models import CandidateManifest
from repoforge.demand.models import GitHubSnapshot
from repoforge.demand.models import RejectedManifest
from repoforge.demand.models import ReviewRequiredManifest
from repoforge.intel.reporter import atomic_write_text

DEMAND_SNAPSHOT_ENGINE = "repoforge-demand-snapshot-v1"
DEMAND_MANIFEST_ENGINE = "repoforge-demand-v1"
DEMAND_REPORT_PREFIX = "# Developer Demand Mining Report v1"


def _escape_md_cell(text: str, max_len: int = 120) -> str:
    """Escape untrusted issue text safely for single-line Markdown table cells."""
    flattened = " ".join(text.splitlines()).strip()
    escaped = flattened.replace("|", "\\|").replace("`", "'")
    if len(escaped) > max_len:
        escaped = escaped[: max_len - 3].rstrip() + "..."
    return escaped


def write_snapshot_json(snapshot: GitHubSnapshot, output_path: Path) -> Path:
    """Serialize GitHubSnapshot deterministically and atomically to JSON."""
    payload = snapshot.model_dump_json(indent=2) + "\n"
    return atomic_write_text(output_path, payload)


def write_candidates_json(manifest: CandidateManifest, output_path: Path) -> Path:
    """Serialize CandidateManifest deterministically and atomically to JSON."""
    payload = manifest.model_dump_json(indent=2) + "\n"
    return atomic_write_text(output_path, payload)


def write_review_required_json(
    manifest: ReviewRequiredManifest, output_path: Path
) -> Path:
    """Serialize ReviewRequiredManifest deterministically and atomically to JSON."""
    payload = manifest.model_dump_json(indent=2) + "\n"
    return atomic_write_text(output_path, payload)


def write_rejected_json(manifest: RejectedManifest, output_path: Path) -> Path:
    """Serialize RejectedManifest deterministically and atomically to JSON."""
    payload = manifest.model_dump_json(indent=2) + "\n"
    return atomic_write_text(output_path, payload)


def render_demand_markdown_report(
    candidate_manifest: CandidateManifest,
    rejected_manifest: RejectedManifest,
    review_manifest: ReviewRequiredManifest | None = None,
) -> str:
    """Render a deterministic Markdown report without embedding retrieval wall-clock times."""
    s = candidate_manifest.summary
    cm = candidate_manifest.classifier_metadata
    lines: list[str] = []

    lines.append(
        f"{DEMAND_REPORT_PREFIX} — `{candidate_manifest.owner}/{candidate_manifest.repo}`"
    )
    lines.append("")
    lines.append("> [!IMPORTANT]")
    lines.append(
        "> Classification and scoring are deterministic heuristics (heuristic confidence "
        "is not a calibrated probability); novelty and feasibility statuses remain `pending` "
        "until Engine 03 verification. Community reactions/comments do not imply technical validity."
    )
    lines.append("")

    lines.append("## 1. Provenance, Baseline & Classifier Versioning")
    lines.append("")
    lines.append(
        f"- **GitHub Repository**: `{candidate_manifest.owner}/{candidate_manifest.repo}`"
    )
    lines.append(f"- **Local Repository Name**: `{candidate_manifest.repo_name}`")
    lines.append(f"- **Pinned Baseline HEAD**: `{candidate_manifest.baseline_head_sha}`")
    lines.append(
        f"- **Snapshot Fingerprint (SHA-256)**: `{candidate_manifest.snapshot_fingerprint}`"
    )
    lines.append(
        f"- **Classifier**: `{cm.classifier_version}` (`{cm.classification_strategy}`, "
        f"threshold={cm.acceptance_threshold:.2f}, config=`{cm.config_fingerprint[:12]}...`)"
    )
    lines.append("")

    lines.append("## 2. Collection, Intent & Disposition Summary")
    lines.append("")
    lines.append("| Metric | Value |")
    lines.append("| --- | ---: |")
    lines.append(f"| Non-PR Issues Processed | {s.total_issues_processed} |")
    lines.append(f"| Pull Requests Excluded | {s.pull_requests_excluded} |")
    lines.append(f"| Accepted Candidates (`accepted`) | {s.candidates_accepted} |")
    lines.append(f"| Review Required (`review_required`) | {s.requirements_review_required} |")
    lines.append(f"| Rejected Requirements (`rejected`) | {s.requirements_rejected} |")
    lines.append(f"| Near-Duplicate Relationships Preserved | {s.near_duplicate_links} |")
    lines.append(f"| Exact Duplicates Rejected | {s.exact_duplicates_rejected} |")
    lines.append("")

    if s.category_counts:
        lines.append("### Intent Category Breakdown")
        lines.append("")
        for cat in sorted(s.category_counts):
            lines.append(f"- `{cat}`: {s.category_counts[cat]}")
        lines.append("")

    if s.disposition_counts:
        lines.append("### 3-Way Disposition Breakdown")
        lines.append("")
        for disp in ("accepted", "review_required", "rejected"):
            if disp in s.disposition_counts:
                lines.append(f"- `{disp}`: {s.disposition_counts[disp]}")
        lines.append("")

    lines.append("## 3. Ranked Feature Candidates (`accepted`, `novelty=pending`, `feasibility=pending`)")
    lines.append("")
    if candidate_manifest.candidates:
        lines.append(
            "| Candidate ID | Issue | Intent | Score | Near-Dup Links | Title |"
        )
        lines.append("| --- | ---: | --- | ---: | ---: | --- |")
        for cand in candidate_manifest.candidates:
            title_cell = _escape_md_cell(cand.provenance.original_title)
            lines.append(
                f"| `{cand.candidate_id}` | #{cand.provenance.issue_number} | "
                f"`{cand.classification.category}` ({cand.classification.confidence:.2f}) | "
                f"{cand.score.total_score:.2f} | {len(cand.duplicate_links)} | {title_cell} |"
            )
    else:
        lines.append("_No feature or enhancement candidates accepted._")
    lines.append("")

    lines.append("## 4. Review-Required Requirements (`review_required`)")
    lines.append("")
    if review_manifest is not None and review_manifest.review_required:
        lines.append(
            "| Issue | Intent | Score | Disposition Reason | Title |"
        )
        lines.append("| ---: | --- | ---: | --- | --- |")
        for item in review_manifest.review_required:
            title_cell = _escape_md_cell(item.provenance.original_title)
            lines.append(
                f"| #{item.provenance.issue_number} | `{item.classification.category}` "
                f"({item.classification.confidence:.2f}) | {item.score.total_score:.2f} | "
                f"`{item.disposition_reason}` | {title_cell} |"
            )
    else:
        lines.append("_No review-required items._")
    lines.append("")

    lines.append("## 5. Rejected / Excluded Requirements (`rejected`)")
    lines.append("")
    if rejected_manifest.rejected:
        lines.append("| Issue | Intent | Rejection Reason | Title |")
        lines.append("| ---: | --- | --- | --- |")
        for rej in rejected_manifest.rejected:
            title_cell = _escape_md_cell(rej.provenance.original_title)
            lines.append(
                f"| #{rej.provenance.issue_number} | `{rej.classification.category}` | "
                f"`{rej.rejection_reason}` | {title_cell} |"
            )
    else:
        lines.append("_No rejected requirements._")
    lines.append("")

    return "\n".join(lines)


def write_demand_markdown_report(
    candidate_manifest: CandidateManifest,
    rejected_manifest: RejectedManifest,
    report_path: Path,
    review_manifest: ReviewRequiredManifest | None = None,
) -> Path:
    """Render and write Demand Mining Markdown report deterministically and atomically."""
    content = render_demand_markdown_report(
        candidate_manifest, rejected_manifest, review_manifest=review_manifest
    )
    return atomic_write_text(report_path, content)
