"""Input loading and strict cross-verification across Phases 1-3 artifacts."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
from typing import Any
from typing import Sequence

from repoforge.assess.models import EligibilityDecision
from repoforge.assess.models import EligibleCandidatesManifest
from repoforge.assess.models import FeasibilityAssessment
from repoforge.assess.models import FeasibilityAssessmentsManifest
from repoforge.assess.models import ImpactAnalysisManifest
from repoforge.assess.models import NoveltyAssessment
from repoforge.assess.models import NoveltyAssessmentsManifest
from repoforge.assess.models import RequirementAnalysis
from repoforge.assess.models import ReviewRequiredAssessmentManifest
from repoforge.assess.models import SourceImpactAssessment
from repoforge.assess.provenance import SUPPORTED_DEMAND_SCHEMA_VERSIONS
from repoforge.assess.provenance import _read_json_model
from repoforge.assess.provenance import load_and_verify_repo_index
from repoforge.assess.provenance import load_and_verify_snapshots
from repoforge.demand.models import CandidateManifest
from repoforge.demand.models import GitHubSnapshot
from repoforge.demand.models import ReviewRequiredManifest
from repoforge.demand.models import sanitize_untrusted_text
from repoforge.generate.errors import GenerationInputError
from repoforge.generate.errors import GenerationProvenanceError
from repoforge.generate.models import SPEC_REVISION
from repoforge.generate.models import HumanDesignDecision
from repoforge.generate.models import HumanDesignDecisionsFile
from repoforge.generate.models import StableContractClause
from repoforge.generate.models import _legacy_decision_dump
from repoforge.generate.models import compute_clause_provenance_fingerprint
from repoforge.generate.models import compute_human_decision_fingerprint
from repoforge.intel.models import GitStateSnapshot
from repoforge.intel.models import RepoIndex

SUPPORTED_ASSESSMENT_SCHEMA_VERSIONS = frozenset({"1.0.0", "1.1.0"})


@dataclass(frozen=True)
class VerifiedGenerationInputs:
    """Fully cross-verified upstream Phase 1-3 bundle for a single selected candidate."""

    repo_root: Path
    baseline_head_sha: str
    repo_index: RepoIndex
    candidate_id: str
    decision: EligibilityDecision
    requirement: RequirementAnalysis
    novelty: NoveltyAssessment
    feasibility: FeasibilityAssessment
    impact: SourceImpactAssessment
    raw_issue: dict[str, Any]
    source_assessment_version: str
    input_artifact_fingerprints: dict[str, str]
    human_decisions: list[HumanDesignDecision]
    stable_contract_clauses: list[StableContractClause]
    human_decision_fingerprint: str | None
    human_decision_schema_version: str | None


def sha256_file(path: Path) -> str:
    """Return lowercase SHA-256 hex digest of file bytes."""
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError as exc:
        raise GenerationInputError(f"Unable to hash input file '{path}': {exc}") from exc


def _load_human_decisions(
    path: Path | None,
    *,
    candidate_id: str,
    baseline_head_sha: str,
) -> tuple[list[HumanDesignDecision], list[StableContractClause], str | None, str | None, str | None]:
    if path is None:
        return [], [], None, None, None
    file_obj: HumanDesignDecisionsFile = _read_json_model(
        path, HumanDesignDecisionsFile, "HumanDesignDecisionsFile"
    )
    if file_obj.candidate_id != candidate_id:
        raise GenerationProvenanceError(
            f"Human decisions candidate_id '{file_obj.candidate_id}' mismatches '{candidate_id}'."
        )
    if file_obj.baseline_head_sha.strip().lower() != baseline_head_sha.strip().lower():
        raise GenerationProvenanceError(
            f"Human decisions baseline_head_sha '{file_obj.baseline_head_sha}' mismatches '{baseline_head_sha}'."
        )

    is_v12 = file_obj.schema_version == "1.2.0"
    if is_v12:
        spec_rev = (file_obj.specification_revision or "").strip()
        if not spec_rev:
            raise GenerationProvenanceError(
                f"Human decisions v1.2.0 file '{path}' must declare specification_revision."
            )
        if spec_rev != SPEC_REVISION:
            raise GenerationProvenanceError(
                f"Human decisions specification_revision '{spec_rev}' mismatches '{SPEC_REVISION}'."
            )
        expected_fp = compute_human_decision_fingerprint(
            file_obj.candidate_id,
            file_obj.baseline_head_sha,
            [d.model_dump(mode="json") for d in file_obj.decisions],
            schema_version="1.2.0",
            specification_revision=spec_rev,
        )
        if file_obj.decision_set_fingerprint != expected_fp:
            raise GenerationProvenanceError(
                f"Human decisions fingerprint mismatch in '{path}': expected '{expected_fp}', "
                f"found '{file_obj.decision_set_fingerprint}'."
            )
    else:
        expected_legacy_fp = compute_human_decision_fingerprint(
            file_obj.candidate_id,
            file_obj.baseline_head_sha,
            [_legacy_decision_dump(d) for d in file_obj.decisions],
            schema_version=file_obj.schema_version,
        )
        expected_full_fp = compute_human_decision_fingerprint(
            file_obj.candidate_id,
            file_obj.baseline_head_sha,
            [d.model_dump(mode="json") for d in file_obj.decisions],
            schema_version=file_obj.schema_version,
        )
        if file_obj.decision_set_fingerprint not in {expected_legacy_fp, expected_full_fp}:
            raise GenerationProvenanceError(
                f"Human decisions fingerprint mismatch in '{path}': expected '{expected_legacy_fp}', "
                f"found '{file_obj.decision_set_fingerprint}'."
            )

    seen_ids: set[str] = set()
    seen_clauses: set[str] = set()
    clauses: list[StableContractClause] = []
    for dec in file_obj.decisions:
        did = dec.decision_id.strip()
        if not did or did in seen_ids:
            raise GenerationProvenanceError(
                f"Invalid or duplicate HumanDesignDecision decision_id '{dec.decision_id}' in '{path}'."
            )
        seen_ids.add(did)
        if not dec.statement.strip():
            raise GenerationProvenanceError(
                f"HumanDesignDecision '{did}' in '{path}' must have a non-empty statement."
            )
        if is_v12:
            cid_clause = (dec.clause_id or "").strip()
            if not cid_clause or cid_clause in seen_clauses:
                raise GenerationProvenanceError(
                    f"HumanDesignDecision '{did}' in v1.2.0 file '{path}' must have a unique non-empty clause_id."
                )
            seen_clauses.add(cid_clause)
            if not dec.authorized_scope:
                raise GenerationProvenanceError(
                    f"HumanDesignDecision '{did}' in v1.2.0 file '{path}' must declare non-empty authorized_scope."
                )
            clause_spec_rev = (dec.specification_revision or file_obj.specification_revision or SPEC_REVISION).strip()
            if clause_spec_rev != SPEC_REVISION:
                raise GenerationProvenanceError(
                    f"Clause '{cid_clause}' specification_revision '{clause_spec_rev}' mismatches '{SPEC_REVISION}'."
                )
            clauses.append(
                StableContractClause(
                    clause_id=cid_clause,
                    decision_id=did,
                    statement=dec.statement.strip(),
                    decision_category=dec.decision_category,
                    authorized_scope=list(dec.authorized_scope),
                    behavioral_dimensions=list(dec.behavioral_dimensions),
                    required_verification_method=dec.required_verification_method,
                    specification_revision=clause_spec_rev,
                    applies_to_requirement_ids=list(dec.applies_to_requirement_ids),
                    applies_to_question_ids=list(dec.applies_to_question_ids),
                    applies_to_assumption_topics=list(dec.applies_to_assumption_topics),
                    provenance_fingerprint=compute_clause_provenance_fingerprint(
                        candidate_id=file_obj.candidate_id,
                        baseline_head_sha=file_obj.baseline_head_sha,
                        clause_id=cid_clause,
                        decision_id=did,
                        statement=dec.statement.strip(),
                        decision_category=dec.decision_category,
                        authorized_scope=list(dec.authorized_scope),
                        behavioral_dimensions=list(dec.behavioral_dimensions),
                        required_verification_method=dec.required_verification_method,
                        specification_revision=clause_spec_rev,
                        decision_set_fingerprint=file_obj.decision_set_fingerprint,
                    ),
                    is_legacy_positional=False,
                    approved_by=dec.approved_by,
                )
            )
        else:
            if not dec.applies_to_requirement_ids:
                raise GenerationProvenanceError(
                    f"HumanDesignDecision '{did}' in '{path}' must declare non-empty applies_to_requirement_ids."
                )
            clauses.append(
                StableContractClause(
                    clause_id=did,
                    decision_id=did,
                    statement=dec.statement.strip(),
                    decision_category=dec.decision_category,
                    authorized_scope=list(dec.applies_to_requirement_ids),
                    behavioral_dimensions=list(dec.behavioral_dimensions),
                    required_verification_method=dec.required_verification_method,
                    specification_revision=SPEC_REVISION,
                    applies_to_requirement_ids=list(dec.applies_to_requirement_ids),
                    applies_to_question_ids=list(dec.applies_to_question_ids),
                    applies_to_assumption_topics=list(dec.applies_to_assumption_topics),
                    provenance_fingerprint=compute_clause_provenance_fingerprint(
                        candidate_id=file_obj.candidate_id,
                        baseline_head_sha=file_obj.baseline_head_sha,
                        clause_id=did,
                        decision_id=did,
                        statement=dec.statement.strip(),
                        decision_category=dec.decision_category,
                        authorized_scope=list(dec.applies_to_requirement_ids),
                        behavioral_dimensions=list(dec.behavioral_dimensions),
                        required_verification_method=dec.required_verification_method,
                        specification_revision=SPEC_REVISION,
                        decision_set_fingerprint=file_obj.decision_set_fingerprint,
                    ),
                    is_legacy_positional=True,
                    approved_by=dec.approved_by,
                )
            )
    return (
        list(file_obj.decisions),
        clauses,
        file_obj.decision_set_fingerprint,
        file_obj.schema_version,
        sha256_file(path),
    )


def load_and_verify_generation_inputs(
    *,
    repo_root: Path,
    expected_head_sha: str,
    live_snapshot: GitStateSnapshot,
    candidate_id: str,
    repo_index_path: Path,
    snapshot_paths: Sequence[Path],
    eligible_path: Path,
    novelty_path: Path,
    feasibility_path: Path,
    impact_path: Path,
    review_required_path: Path | None = None,
    include_review_required: bool = False,
    demand_manifest_paths: Sequence[Path] = (),
    human_decisions_path: Path | None = None,
) -> VerifiedGenerationInputs:
    """Load and cross-verify Phase 1 RepoIndex, Phase 2 snapshots/manifests, and Phase 3 assessments."""
    if not candidate_id or not candidate_id.strip():
        raise GenerationInputError("A non-empty --candidate-id is required for task generation.")
    target_cid = candidate_id.strip()

    try:
        repo_index = load_and_verify_repo_index(
            repo_index_path,
            expected_head_sha=expected_head_sha,
            live_snapshot=live_snapshot,
        )
        snapshots_by_fp = load_and_verify_snapshots(snapshot_paths)
    except Exception as exc:
        if exc.__class__.__name__ in {"InputManifestError", "ProvenanceValidationError"}:
            raise GenerationProvenanceError(str(exc)) from exc
        raise

    elig_manifest: EligibleCandidatesManifest = _read_json_model(
        eligible_path, EligibleCandidatesManifest, "EligibleCandidatesManifest"
    )
    nov_manifest: NoveltyAssessmentsManifest = _read_json_model(
        novelty_path, NoveltyAssessmentsManifest, "NoveltyAssessmentsManifest"
    )
    feas_manifest: FeasibilityAssessmentsManifest = _read_json_model(
        feasibility_path, FeasibilityAssessmentsManifest, "FeasibilityAssessmentsManifest"
    )
    imp_manifest: ImpactAnalysisManifest = _read_json_model(
        impact_path, ImpactAnalysisManifest, "ImpactAnalysisManifest"
    )
    rev_manifest: ReviewRequiredAssessmentManifest | None = None
    if review_required_path is not None and review_required_path.exists():
        rev_manifest = _read_json_model(
            review_required_path,
            ReviewRequiredAssessmentManifest,
            "ReviewRequiredAssessmentManifest",
        )

    manifests: list[tuple[str, Any]] = [
        ("eligible", elig_manifest),
        ("novelty", nov_manifest),
        ("feasibility", feas_manifest),
        ("impact", imp_manifest),
    ]
    if rev_manifest is not None:
        manifests.append(("review_required", rev_manifest))

    ref_meta = elig_manifest.metadata
    if elig_manifest.schema_version not in SUPPORTED_ASSESSMENT_SCHEMA_VERSIONS:
        raise GenerationProvenanceError(
            f"Unsupported assessment schema_version '{elig_manifest.schema_version}'."
        )
    if ref_meta.baseline_head_sha.strip().lower() != expected_head_sha.strip().lower():
        raise GenerationProvenanceError(
            f"Assessment baseline_head_sha '{ref_meta.baseline_head_sha}' mismatches repository HEAD '{expected_head_sha}'."
        )
    if ref_meta.repo_name.strip().lower() != repo_index.repo_name.strip().lower():
        raise GenerationProvenanceError(
            f"Assessment repo_name '{ref_meta.repo_name}' mismatches RepoIndex '{repo_index.repo_name}'."
        )

    for label, mf in manifests:
        m = mf.metadata
        if mf.schema_version != elig_manifest.schema_version:
            raise GenerationProvenanceError(
                f"Mismatched schema_version in '{label}' manifest ({mf.schema_version} vs {elig_manifest.schema_version})."
            )
        if (
            m.assessment_version != ref_meta.assessment_version
            or m.config_fingerprint != ref_meta.config_fingerprint
            or m.baseline_head_sha.lower() != ref_meta.baseline_head_sha.lower()
            or (m.owner.lower(), m.repo.lower()) != (ref_meta.owner.lower(), ref_meta.repo.lower())
        ):
            raise GenerationProvenanceError(
                f"Inconsistent metadata across assessment manifests ('{label}' vs 'eligible')."
            )
        if m.source_snapshot_fingerprints != ref_meta.source_snapshot_fingerprints:
            raise GenerationProvenanceError(
                f"Source snapshot fingerprints in '{label}' manifest do not match 'eligible' manifest."
            )

    # Locate candidate eligibility decision without bypassing Phase 3 gating.
    elig_by_id = {d.candidate_id: d for d in elig_manifest.decisions}
    rev_by_id = {d.candidate_id: d for d in (rev_manifest.decisions if rev_manifest else ())}

    decision: EligibilityDecision | None = elig_by_id.get(target_cid)
    if decision is None:
        if include_review_required and target_cid in rev_by_id:
            decision = rev_by_id[target_cid]
        elif target_cid in rev_by_id:
            raise GenerationProvenanceError(
                f"Candidate '{target_cid}' is 'review_required' in Phase 3 assessment. "
                "Phase 4 cannot silently promote it without --include-review-required."
            )
        else:
            raise GenerationProvenanceError(
                f"Candidate '{target_cid}' was not found in '{eligible_path}' (only verified eligible "
                "candidates—or explicitly included review_required items—may enter Phase 4)."
            )

    if decision.baseline_head_sha.strip().lower() != expected_head_sha.strip().lower():
        raise GenerationProvenanceError(
            f"Decision baseline_head_sha '{decision.baseline_head_sha}' mismatches '{expected_head_sha}'."
        )

    req = next((r for r in nov_manifest.requirements if r.candidate_id == target_cid), None)
    nov = next((n for n in nov_manifest.assessments if n.candidate_id == target_cid), None)
    feas = next((f for f in feas_manifest.assessments if f.candidate_id == target_cid), None)
    imp = next((i for i in imp_manifest.impacts if i.candidate_id == target_cid), None)
    if req is None or nov is None or feas is None or imp is None:
        raise GenerationProvenanceError(
            f"Incomplete Phase 3 records for '{target_cid}' across novelty/feasibility/impact manifests."
        )

    if nov.novelty_status == "already_implemented" or feas.feature_scope in {
        "bug_fix",
        "documentation",
        "maintenance",
    }:
        raise GenerationProvenanceError(
            f"Candidate '{target_cid}' is ineligible for feature task generation "
            f"(novelty={nov.novelty_status}, scope={feas.feature_scope})."
        )
    if feas.runtime_verified is not False:
        raise GenerationProvenanceError("Feasibility runtime_verified flag must remain False.")

    # Cross-verify raw issue record in verified GitHubSnapshot
    if not decision.source_provenances:
        raise GenerationProvenanceError(f"Candidate '{target_cid}' has empty source_provenances.")
    primary_prov = decision.source_provenances[0]
    if primary_prov.snapshot_fingerprint not in snapshots_by_fp:
        raise GenerationProvenanceError(
            f"Missing raw --snapshot for fingerprint '{primary_prov.snapshot_fingerprint}'."
        )
    snap, raw_by_num = snapshots_by_fp[primary_prov.snapshot_fingerprint]
    raw_issue = raw_by_num.get(req.issue_number)
    if raw_issue is None:
        raise GenerationProvenanceError(
            f"Issue #{req.issue_number} missing from snapshot '{primary_prov.snapshot_fingerprint}'."
        )
    if (snap.owner.lower(), snap.repo.lower()) != (req.owner.lower(), req.repo.lower()):
        raise GenerationProvenanceError(
            f"Snapshot identity '{snap.owner}/{snap.repo}' mismatches candidate '{req.owner}/{req.repo}'."
        )

    raw_title = sanitize_untrusted_text(raw_issue.get("title")).strip()
    raw_body = sanitize_untrusted_text(raw_issue.get("body"))
    if raw_title != req.original_title or raw_body != req.original_description:
        raise GenerationProvenanceError(
            f"Requirement text for '{target_cid}' does not match authentic raw snapshot #{req.issue_number}."
        )
    if decision.original_title != raw_title:
        raise GenerationProvenanceError(
            f"EligibilityDecision title for '{target_cid}' mismatches raw snapshot #{req.issue_number}."
        )

    # Optionally cross-check supplied Phase 2 demand manifests
    input_fps: dict[str, str] = {
        "repo_index": sha256_file(repo_index_path),
        "eligible": sha256_file(eligible_path),
        "novelty": sha256_file(novelty_path),
        "feasibility": sha256_file(feasibility_path),
        "impact": sha256_file(impact_path),
    }
    if rev_manifest is not None and review_required_path is not None:
        input_fps["review_required"] = sha256_file(review_required_path)
    for idx, s_path in enumerate(snapshot_paths):
        input_fps[f"snapshot_{idx}"] = sha256_file(s_path)

    for idx, d_path in enumerate(demand_manifest_paths):
        try:
            d_raw = json.loads(d_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise GenerationInputError(f"Unable to parse demand manifest '{d_path}': {exc}") from exc
        if d_raw.get("schema_version") not in SUPPORTED_DEMAND_SCHEMA_VERSIONS:
            raise GenerationProvenanceError(
                f"Unsupported demand manifest schema_version in '{d_path}'."
            )
        if "candidates" in d_raw:
            dm: CandidateManifest | ReviewRequiredManifest = _read_json_model(
                d_path, CandidateManifest, "CandidateManifest"
            )
            recs = dm.candidates
        else:
            dm = _read_json_model(d_path, ReviewRequiredManifest, "ReviewRequiredManifest")
            recs = dm.review_required
        if dm.baseline_head_sha.lower() != expected_head_sha.lower():
            raise GenerationProvenanceError(
                f"Demand manifest '{d_path}' baseline_head_sha mismatches '{expected_head_sha}'."
            )
        if dm.snapshot_fingerprint not in snapshots_by_fp:
            raise GenerationProvenanceError(
                f"Demand manifest '{d_path}' snapshot_fingerprint not present in loaded snapshots."
            )
        for rec in recs:
            if rec.candidate_id == target_cid:
                if (
                    rec.provenance.original_title != raw_title
                    or rec.provenance.original_description != raw_body
                ):
                    raise GenerationProvenanceError(
                        f"Demand manifest '{d_path}' issue payload tampered for '{target_cid}'."
                    )
        input_fps[f"demand_{idx}"] = sha256_file(d_path)

    human_decisions, stable_clauses, human_fp, human_ver, human_file_hash = _load_human_decisions(
        human_decisions_path,
        candidate_id=target_cid,
        baseline_head_sha=expected_head_sha,
    )
    if human_file_hash:
        input_fps["human_decisions"] = human_file_hash

    return VerifiedGenerationInputs(
        repo_root=repo_root,
        baseline_head_sha=expected_head_sha,
        repo_index=repo_index,
        candidate_id=target_cid,
        decision=decision,
        requirement=req,
        novelty=nov,
        feasibility=feas,
        impact=imp,
        raw_issue=raw_issue,
        source_assessment_version=ref_meta.assessment_version,
        input_artifact_fingerprints=dict(sorted(input_fps.items())),
        human_decisions=human_decisions,
        stable_contract_clauses=stable_clauses,
        human_decision_fingerprint=human_decision_fingerprint_norm(human_fp),
        human_decision_schema_version=human_ver,
    )


def human_decision_fingerprint_norm(fp: str | None) -> str | None:
    return fp.strip().lower() if fp else None
