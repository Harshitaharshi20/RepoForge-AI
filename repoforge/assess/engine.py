"""Orchestrator for Phase 3 Novelty & Feasibility Verification Engine."""

from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
from typing import Sequence

from repoforge.assess.baseline_reader import MAX_INSPECT_FILE_BYTES
from repoforge.assess.baseline_reader import MAX_INSPECT_FILES
from repoforge.assess.baseline_reader import collect_baseline_facts
from repoforge.assess.diversity import analyze_diversity_relationships
from repoforge.assess.diversity import build_diversity_profile
from repoforge.assess.diversity import rank_eligible_for_diversity
from repoforge.assess.feasibility import assess_feasibility
from repoforge.assess.feasibility import assess_impact
from repoforge.assess.feasibility import decide_eligibility
from repoforge.assess.models import ASSESSMENT_STRATEGY
from repoforge.assess.models import ASSESSMENT_VERSION
from repoforge.assess.models import SCHEMA_VERSION
from repoforge.assess.models import AssessmentMetadata
from repoforge.assess.models import AssessmentResult
from repoforge.assess.models import AssessmentSummary
from repoforge.assess.models import EligibilityDecision
from repoforge.assess.models import EligibleCandidatesManifest
from repoforge.assess.models import ExcludedCandidatesManifest
from repoforge.assess.models import FeasibilityAssessment
from repoforge.assess.models import FeasibilityAssessmentsManifest
from repoforge.assess.models import ImpactAnalysisManifest
from repoforge.assess.models import NoveltyAssessment
from repoforge.assess.models import NoveltyAssessmentsManifest
from repoforge.assess.models import RequirementAnalysis
from repoforge.assess.models import ReviewRequiredAssessmentManifest
from repoforge.assess.models import SourceImpactAssessment
from repoforge.assess.novelty import assess_novelty
from repoforge.assess.novelty import extract_requirement_analysis
from repoforge.assess.provenance import load_and_merge_candidates
from repoforge.assess.provenance import load_and_verify_repo_index
from repoforge.intel.engine import analyze_repository
from repoforge.intel.git_inspector import capture_git_snapshot
from repoforge.intel.git_inspector import compare_git_snapshots
from repoforge.intel.git_inspector import enforce_clean_baseline
from repoforge.intel.git_inspector import enforce_integrity
from repoforge.intel.git_inspector import validate_repo_directory


def compute_assessment_config_fingerprint(include_review_required: bool) -> str:
    """Compute a deterministic SHA-256 fingerprint of Phase 3 engine configuration."""
    payload = {
        "schema_version": SCHEMA_VERSION,
        "assessment_version": ASSESSMENT_VERSION,
        "assessment_strategy": ASSESSMENT_STRATEGY,
        "include_review_required": include_review_required,
        "max_inspect_file_bytes": MAX_INSPECT_FILE_BYTES,
        "max_inspect_files": MAX_INSPECT_FILES,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def run_assessment(
    repo_path: str | Path,
    *,
    expected_head: str | None = None,
    repo_index_path: str | Path | None = None,
    snapshot_paths: Sequence[str | Path] = (),
    candidate_manifest_paths: Sequence[str | Path] = (),
    review_manifest_paths: Sequence[str | Path] = (),
    include_review_required: bool = False,
) -> AssessmentResult:
    """Execute read-only Phase 3 novelty, feasibility, diversity, and eligibility analysis."""
    resolved_repo = validate_repo_directory(Path(repo_path))
    before_snapshot, tracked_modes = capture_git_snapshot(resolved_repo)
    normalized_expected = enforce_clean_baseline(
        before_snapshot, expected_head=expected_head
    )
    baseline_sha = normalized_expected or before_snapshot.head_sha

    if repo_index_path is not None:
        repo_index = load_and_verify_repo_index(
            Path(repo_index_path),
            expected_head_sha=baseline_sha,
            live_snapshot=before_snapshot,
        )
    else:
        repo_index = analyze_repository(resolved_repo, expected_head=baseline_sha)

    (
        (owner, repo),
        snapshots_by_fp,
        bundles,
        raw_loaded_count,
        duplicates_merged,
    ) = load_and_merge_candidates(
        expected_head_sha=baseline_sha,
        repo_name=repo_index.repo_name,
        snapshot_paths=[Path(p) for p in snapshot_paths],
        candidate_manifest_paths=[Path(p) for p in candidate_manifest_paths],
        review_manifest_paths=[Path(p) for p in review_manifest_paths],
        include_review_required=include_review_required,
    )

    facts = collect_baseline_facts(
        repo_root=resolved_repo,
        tracked_modes=tracked_modes,
        repo_index=repo_index,
    )

    requirements: list[RequirementAnalysis] = []
    novelty_assessments: list[NoveltyAssessment] = []
    feasibility_assessments: list[FeasibilityAssessment] = []
    impacts: list[SourceImpactAssessment] = []
    reqs_by_id: dict[str, RequirementAnalysis] = {}
    profiles_by_id = {}
    decisions: list[EligibilityDecision] = []

    for bundle in bundles:
        req = extract_requirement_analysis(bundle, repo_packages=repo_index.packages)
        nov = assess_novelty(
            req,
            repo_index,
            facts,
            baseline_head_sha=baseline_sha,
            module_hints=bundle.module_hints,
        )
        imp = assess_impact(req, bundle, repo_index, nov)
        feas = assess_feasibility(
            req,
            bundle,
            repo_index,
            facts,
            nov,
            imp,
            baseline_head_sha=baseline_sha,
        )
        prof = build_diversity_profile(req, imp, feas)
        dec = decide_eligibility(req, nov, feas, imp, prof)

        requirements.append(req)
        novelty_assessments.append(nov)
        feasibility_assessments.append(feas)
        impacts.append(imp)
        reqs_by_id[req.candidate_id] = req
        profiles_by_id[req.candidate_id] = prof
        decisions.append(dec)

    relationships = analyze_diversity_relationships(reqs_by_id, profiles_by_id)
    rank_eligible_for_diversity(decisions, relationships)

    eligible_list = sorted(
        [d for d in decisions if d.outcome == "eligible"],
        key=lambda d: (d.diversity_rank or 9999, d.issue_number),
    )
    review_list = sorted(
        [d for d in decisions if d.outcome == "review_required"],
        key=lambda d: d.issue_number,
    )
    excluded_list = sorted(
        [d for d in decisions if d.outcome == "excluded"],
        key=lambda d: d.issue_number,
    )

    after_snapshot, _ = capture_git_snapshot(resolved_repo)
    integrity = compare_git_snapshots(
        before=before_snapshot,
        after=after_snapshot,
        expected_head=baseline_sha,
    )
    enforce_integrity(integrity)

    metadata = AssessmentMetadata(
        config_fingerprint=compute_assessment_config_fingerprint(include_review_required),
        owner=owner,
        repo=repo,
        repo_name=repo_index.repo_name,
        baseline_head_sha=baseline_sha,
        source_snapshot_fingerprints=sorted(snapshots_by_fp.keys()),
        included_review_required_inputs=include_review_required,
        incomplete_inspection_warnings=facts.skipped_files[:50],
    )

    summary = AssessmentSummary(
        total_raw_records_loaded=raw_loaded_count,
        total_unique_candidates=len(bundles),
        cross_snapshot_duplicates_merged=duplicates_merged,
        conflicting_snapshot_candidates=sum(
            1 for r in requirements if r.has_conflicting_snapshots
        ),
        eligible_count=len(eligible_list),
        review_required_count=len(review_list),
        excluded_count=len(excluded_list),
        novelty_counts=dict(sorted(Counter(n.novelty_status for n in novelty_assessments).items())),
        feasibility_counts=dict(sorted(Counter(f.feasibility_status for f in feasibility_assessments).items())),
        feature_scope_counts=dict(sorted(Counter(f.feature_scope for f in feasibility_assessments).items())),
        outcome_counts=dict(sorted(Counter(d.outcome for d in decisions).items())),
    )

    return AssessmentResult(
        novelty_manifest=NoveltyAssessmentsManifest(
            metadata=metadata,
            summary=summary,
            requirements=sorted(requirements, key=lambda r: r.issue_number),
            assessments=sorted(novelty_assessments, key=lambda n: n.issue_number),
        ),
        feasibility_manifest=FeasibilityAssessmentsManifest(
            metadata=metadata,
            summary=summary,
            assessments=sorted(feasibility_assessments, key=lambda f: f.issue_number),
        ),
        impact_manifest=ImpactAnalysisManifest(
            metadata=metadata,
            summary=summary,
            impacts=sorted(impacts, key=lambda i: i.issue_number),
            diversity_profiles=sorted(profiles_by_id.values(), key=lambda p: p.candidate_id),
            diversity_relationships=relationships,
        ),
        eligible_manifest=EligibleCandidatesManifest(
            metadata=metadata,
            summary=summary,
            decisions=eligible_list,
        ),
        review_manifest=ReviewRequiredAssessmentManifest(
            metadata=metadata,
            summary=summary,
            decisions=review_list,
        ),
        excluded_manifest=ExcludedCandidatesManifest(
            metadata=metadata,
            summary=summary,
            decisions=excluded_list,
        ),
    )
