"""Provenance validation, raw-snapshot verification, and multi-manifest deduplication."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any
from typing import Literal
from typing import Sequence

from pydantic import ValidationError

from repoforge.assess.errors import InputManifestError
from repoforge.assess.errors import ProvenanceValidationError
from repoforge.assess.models import SourceManifestRef
from repoforge.demand.models import CandidateManifest
from repoforge.demand.models import FeatureCandidate
from repoforge.demand.models import GitHubSnapshot
from repoforge.demand.models import IssueProvenance
from repoforge.demand.models import ReviewRequiredManifest
from repoforge.demand.models import ReviewRequiredRequirement
from repoforge.demand.models import compute_snapshot_fingerprint
from repoforge.demand.models import sanitize_untrusted_text
from repoforge.intel.models import GitStateSnapshot
from repoforge.intel.models import RepoIndex

SUPPORTED_DEMAND_SCHEMA_VERSIONS = frozenset({"1.0.0", "2.1.0"})
SUPPORTED_REPO_INDEX_SCHEMA_VERSIONS = frozenset({"1.0.0"})
SUPPORTED_SNAPSHOT_SCHEMA_VERSIONS = frozenset({"1.0.0"})


@dataclass(frozen=True)
class VerifiedCandidateBundle:
    """Validated, deduplicated candidate ready for novelty & feasibility analysis."""

    candidate_id: str
    owner: str
    repo: str
    issue_number: int
    url: str
    title: str
    description: str
    labels: list[str]
    module_hints: list[str]
    source_provenances: list[SourceManifestRef]
    has_conflicting_snapshots: bool
    conflict_notes: list[str]


def _read_json_model(path: Path, model_cls: Any, label: str) -> Any:
    if not path.is_file():
        raise InputManifestError(f"Required {label} file does not exist: '{path}'.")
    try:
        raw_text = path.read_text(encoding="utf-8")
        payload = json.loads(raw_text)
        return model_cls.model_validate(payload)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValidationError) as exc:
        raise InputManifestError(
            f"Failed to parse {label} file '{path}': {exc}"
        ) from exc


def load_and_verify_repo_index(
    repo_index_path: Path,
    *,
    expected_head_sha: str,
    live_snapshot: GitStateSnapshot | None = None,
) -> RepoIndex:
    """Load RepoIndex and verify schema version, integrity, baseline SHA, and tracked file hashes."""
    repo_index: RepoIndex = _read_json_model(
        repo_index_path, RepoIndex, "RepoIndex JSON"
    )
    if repo_index.schema_version not in SUPPORTED_REPO_INDEX_SCHEMA_VERSIONS:
        raise ProvenanceValidationError(
            f"Unsupported RepoIndex schema version '{repo_index.schema_version}' "
            f"in '{repo_index_path}'."
        )
    if not repo_index.integrity.verified:
        raise ProvenanceValidationError(
            f"RepoIndex '{repo_index_path}' does not have verified target integrity."
        )
    index_head = repo_index.integrity.after.head_sha.strip().lower()
    if index_head != expected_head_sha.strip().lower():
        raise ProvenanceValidationError(
            f"RepoIndex baseline HEAD mismatch: RepoIndex records '{index_head}', "
            f"target repository is at '{expected_head_sha}'."
        )
    if live_snapshot is not None:
        if repo_index.integrity.after.tracked_file_count != live_snapshot.tracked_file_count:
            raise ProvenanceValidationError(
                f"Stale RepoIndex '{repo_index_path}': tracked_file_count="
                f"{repo_index.integrity.after.tracked_file_count} != live "
                f"{live_snapshot.tracked_file_count}."
            )
        if repo_index.integrity.after.file_hashes != live_snapshot.file_hashes:
            raise ProvenanceValidationError(
                f"Stale or inconsistent RepoIndex '{repo_index_path}': integrity file_hashes "
                "do not match the current clean repository tracked files."
            )
    if repo_index.summary.total_source_files != len(repo_index.modules):
        raise ProvenanceValidationError(
            f"Inconsistent RepoIndex '{repo_index_path}': summary.total_source_files "
            f"({repo_index.summary.total_source_files}) != modules count ({len(repo_index.modules)})."
        )
    return repo_index


def load_and_verify_snapshots(
    snapshot_paths: Sequence[Path],
) -> dict[str, tuple[GitHubSnapshot, dict[int, dict[str, Any]]]]:
    """Load snapshots, recompute repo-bound SHA-256 fingerprints, and index raw issues."""
    if not snapshot_paths:
        raise ProvenanceValidationError(
            "At least one --snapshot file is required to verify candidate provenance "
            "against raw GitHub API records."
        )

    by_fp: dict[str, tuple[GitHubSnapshot, dict[int, dict[str, Any]]]] = {}
    repo_identity: tuple[str, str] | None = None

    for path in snapshot_paths:
        snap: GitHubSnapshot = _read_json_model(path, GitHubSnapshot, "GitHubSnapshot")
        if snap.schema_version not in SUPPORTED_SNAPSHOT_SCHEMA_VERSIONS:
            raise ProvenanceValidationError(
                f"Unsupported GitHubSnapshot schema_version '{snap.schema_version}' in '{path}'."
            )
        recomputed = compute_snapshot_fingerprint(snap.owner, snap.repo, snap.raw_issues)
        if snap.snapshot_fingerprint != recomputed:
            raise ProvenanceValidationError(
                f"Snapshot fingerprint mismatch in '{path}': expected '{recomputed}', "
                f"found '{snap.snapshot_fingerprint}'."
            )
        ident = (snap.owner.strip().lower(), snap.repo.strip().lower())
        if repo_identity is None:
            repo_identity = ident
        elif ident != repo_identity:
            raise ProvenanceValidationError(
                f"Conflicting snapshot repository identities: '{repo_identity[0]}/{repo_identity[1]}' "
                f"vs '{ident[0]}/{ident[1]}' in '{path}'."
            )

        raw_by_num: dict[int, dict[str, Any]] = {}
        for raw in snap.raw_issues:
            num = raw.get("number")
            if isinstance(num, int) and not isinstance(num, bool) and num > 0:
                if num in raw_by_num:
                    raise ProvenanceValidationError(
                        f"Duplicate raw issue #{num} inside snapshot '{path}'."
                    )
                raw_by_num[num] = raw

        by_fp[snap.snapshot_fingerprint] = (snap, raw_by_num)

    return by_fp


def _verify_candidate_against_snapshot(
    *,
    manifest_path: Path,
    item_kind: Literal["accepted", "review_required"],
    candidate_id: str,
    provenance: IssueProvenance,
    module_hints: list[str],
    manifest_owner: str,
    manifest_repo: str,
    manifest_fp: str,
    snapshots_by_fp: dict[str, tuple[GitHubSnapshot, dict[int, dict[str, Any]]]],
) -> None:
    """Cross-verify a candidate record against its authentic raw GitHub snapshot entry."""
    owner_low = provenance.owner.strip().lower()
    repo_low = provenance.repo.strip().lower()
    if owner_low != manifest_owner.strip().lower() or repo_low != manifest_repo.strip().lower():
        raise ProvenanceValidationError(
            f"Candidate '{candidate_id}' provenance repo '{provenance.owner}/{provenance.repo}' "
            f"mismatches manifest repo '{manifest_owner}/{manifest_repo}' in '{manifest_path}'."
        )

    expected_cid = f"cand-{owner_low}-{repo_low}-{provenance.issue_number}"
    if candidate_id != expected_cid:
        raise ProvenanceValidationError(
            f"Invalid candidate_id '{candidate_id}' in '{manifest_path}': "
            f"expected '{expected_cid}'."
        )

    if provenance.snapshot_fingerprint != manifest_fp:
        raise ProvenanceValidationError(
            f"Candidate '{candidate_id}' snapshot_fingerprint '{provenance.snapshot_fingerprint}' "
            f"mismatches manifest snapshot_fingerprint '{manifest_fp}' in '{manifest_path}'."
        )

    if provenance.snapshot_fingerprint not in snapshots_by_fp:
        raise ProvenanceValidationError(
            f"No loaded --snapshot matches candidate '{candidate_id}' fingerprint "
            f"'{provenance.snapshot_fingerprint}'. Pass the original snapshot file so provenance "
            "can be verified beyond self-reported fingerprints."
        )

    snap, raw_by_num = snapshots_by_fp[provenance.snapshot_fingerprint]
    if snap.owner.strip().lower() != owner_low or snap.repo.strip().lower() != repo_low:
        raise ProvenanceValidationError(
            f"Snapshot repo '{snap.owner}/{snap.repo}' mismatches candidate '{candidate_id}'."
        )

    raw = raw_by_num.get(provenance.issue_number)
    if raw is None:
        raise ProvenanceValidationError(
            f"Candidate '{candidate_id}' (#{provenance.issue_number}) is absent from "
            f"verified snapshot '{provenance.snapshot_fingerprint}'."
        )

    if "pull_request" in raw:
        raise ProvenanceValidationError(
            f"Candidate '{candidate_id}' (#{provenance.issue_number}) points to a pull request record."
        )

    raw_title = sanitize_untrusted_text(raw.get("title")).strip()
    raw_body = sanitize_untrusted_text(raw.get("body"))
    raw_url = str(raw.get("html_url") or raw.get("url") or "").strip()
    raw_state = str(raw.get("state") or "").strip().lower()
    raw_labels = sorted(
        {
            sanitize_untrusted_text(
                lbl.get("name") if isinstance(lbl, dict) else str(lbl)
            ).strip()
            for lbl in (raw.get("labels") or [])
            if sanitize_untrusted_text(
                lbl.get("name") if isinstance(lbl, dict) else str(lbl)
            ).strip()
        }
    )

    if provenance.original_title != raw_title:
        raise ProvenanceValidationError(
            f"Title mismatch for '{candidate_id}' vs raw snapshot: manifest has "
            f"{provenance.original_title!r}, snapshot has {raw_title!r}."
        )
    if provenance.original_description != raw_body:
        raise ProvenanceValidationError(
            f"Description mismatch for '{candidate_id}' vs raw snapshot '#{provenance.issue_number}'."
        )
    if raw_url and provenance.url != raw_url:
        raise ProvenanceValidationError(
            f"URL mismatch for '{candidate_id}': manifest has '{provenance.url}', "
            f"snapshot has '{raw_url}'."
        )
    if raw_state in {"open", "closed"} and provenance.state != raw_state:
        raise ProvenanceValidationError(
            f"State mismatch for '{candidate_id}': manifest has '{provenance.state}', "
            f"snapshot has '{raw_state}'."
        )
    if sorted(set(provenance.labels)) != raw_labels:
        raise ProvenanceValidationError(
            f"Labels mismatch for '{candidate_id}' vs raw snapshot: manifest has "
            f"{provenance.labels}, snapshot has {raw_labels}."
        )
    _ = (item_kind, module_hints)


def load_and_merge_candidates(
    *,
    expected_head_sha: str,
    repo_name: str,
    snapshot_paths: Sequence[Path],
    candidate_manifest_paths: Sequence[Path],
    review_manifest_paths: Sequence[Path],
    include_review_required: bool,
) -> tuple[
    tuple[str, str],
    dict[str, tuple[GitHubSnapshot, dict[int, dict[str, Any]]]],
    list[VerifiedCandidateBundle],
    int,
    int,
]:
    """Validate manifests & snapshots, verify raw provenance, and deduplicate candidates."""
    if not candidate_manifest_paths and not (include_review_required and review_manifest_paths):
        raise InputManifestError(
            "Provide at least one --candidates manifest (or --review-required with "
            "--include-review-required)."
        )

    snapshots_by_fp = load_and_verify_snapshots(snapshot_paths)

    entries: list[
        tuple[
            Path,
            Literal["candidates", "review_required"],
            CandidateManifest | ReviewRequiredManifest,
            FeatureCandidate | ReviewRequiredRequirement,
        ]
    ] = []

    for c_path in candidate_manifest_paths:
        manifest: CandidateManifest = _read_json_model(
            c_path, CandidateManifest, "CandidateManifest"
        )
        _validate_manifest_header(manifest, c_path, expected_head_sha, repo_name)
        seen_in_manifest: set[tuple[str, str, int]] = set()
        for cand in manifest.candidates:
            key = (
                cand.provenance.owner.strip().lower(),
                cand.provenance.repo.strip().lower(),
                cand.provenance.issue_number,
            )
            if key in seen_in_manifest:
                raise ProvenanceValidationError(
                    f"Duplicate candidate identity '{cand.candidate_id}' inside manifest '{c_path}'."
                )
            seen_in_manifest.add(key)
            entries.append((c_path, "candidates", manifest, cand))

    if include_review_required:
        for r_path in review_manifest_paths:
            r_manifest: ReviewRequiredManifest = _read_json_model(
                r_path, ReviewRequiredManifest, "ReviewRequiredManifest"
            )
            _validate_manifest_header(r_manifest, r_path, expected_head_sha, repo_name)
            seen_in_manifest = set()
            for req in r_manifest.review_required:
                key = (
                    req.provenance.owner.strip().lower(),
                    req.provenance.repo.strip().lower(),
                    req.provenance.issue_number,
                )
                if key in seen_in_manifest:
                    raise ProvenanceValidationError(
                        f"Duplicate candidate identity '{req.candidate_id}' inside manifest '{r_path}'."
                    )
                seen_in_manifest.add(key)
                entries.append((r_path, "review_required", r_manifest, req))

    grouped: dict[
        tuple[str, str, int],
        list[
            tuple[
                Literal["candidates", "review_required"],
                CandidateManifest | ReviewRequiredManifest,
                FeatureCandidate | ReviewRequiredRequirement,
            ]
        ],
    ] = {}

    owner_repo: tuple[str, str] | None = None
    for m_path, m_kind, manifest, record in entries:
        prov = record.provenance
        _verify_candidate_against_snapshot(
            manifest_path=m_path,
            item_kind=m_kind,
            candidate_id=record.candidate_id,
            provenance=prov,
            module_hints=record.repo_provenance.module_hints,
            manifest_owner=manifest.owner,
            manifest_repo=manifest.repo,
            manifest_fp=manifest.snapshot_fingerprint,
            snapshots_by_fp=snapshots_by_fp,
        )
        cur_owner_repo = (manifest.owner, manifest.repo)
        if owner_repo is None:
            owner_repo = cur_owner_repo
        elif (
            owner_repo[0].lower() != cur_owner_repo[0].lower()
            or owner_repo[1].lower() != cur_owner_repo[1].lower()
        ):
            raise ProvenanceValidationError(
                f"Conflicting repository identities across manifests: "
                f"'{owner_repo[0]}/{owner_repo[1]}' vs '{cur_owner_repo[0]}/{cur_owner_repo[1]}'."
            )
        canonical_key = (
            prov.owner.strip().lower(),
            prov.repo.strip().lower(),
            prov.issue_number,
        )
        grouped.setdefault(canonical_key, []).append((m_kind, manifest, record))

    if owner_repo is None:
        first_snap = next(iter(snapshots_by_fp.values()))[0]
        owner_repo = (first_snap.owner, first_snap.repo)

    bundles: list[VerifiedCandidateBundle] = []
    for canonical_key in sorted(grouped):
        recs = grouped[canonical_key]
        # Deterministic primary selection: latest updated_at, accepted over review_required,
        # then lexicographical snapshot_fingerprint.
        sorted_recs = sorted(
            recs,
            key=lambda item: (
                item[2].provenance.updated_at,
                1 if item[0] == "candidates" else 0,
                item[1].snapshot_fingerprint,
            ),
            reverse=True,
        )
        _, _, primary = sorted_recs[0]
        p_prov = primary.provenance

        # Detect materially changed title or description across contributing snapshots.
        titles = {r[2].provenance.original_title.strip() for r in recs}
        bodies = {r[2].provenance.original_description.strip() for r in recs}
        conflict_notes: list[str] = []
        if len(titles) > 1:
            conflict_notes.append(
                f"Issue #{p_prov.issue_number} title differs across {len(titles)} snapshots."
            )
        if len(bodies) > 1:
            conflict_notes.append(
                f"Issue #{p_prov.issue_number} description differs across {len(bodies)} snapshots."
            )

        provenance_refs: list[SourceManifestRef] = []
        seen_ref_keys: set[tuple[str, str, str]] = set()
        for m_kind, manifest, record in sorted_recs:
            ref_key = (
                m_kind,
                manifest.snapshot_fingerprint,
                manifest.classifier_metadata.config_fingerprint,
            )
            if ref_key in seen_ref_keys:
                continue
            seen_ref_keys.add(ref_key)
            provenance_refs.append(
                SourceManifestRef(
                    manifest_kind=m_kind,
                    snapshot_fingerprint=manifest.snapshot_fingerprint,
                    classifier_version=manifest.classifier_metadata.classifier_version,
                    classifier_config_fingerprint=manifest.classifier_metadata.config_fingerprint,
                    original_disposition=record.disposition,
                    original_category=record.classification.category,
                    original_confidence=record.classification.confidence,
                    issue_state_at_retrieval=record.provenance.state,
                    updated_at=record.provenance.updated_at,
                    demand_score=record.score.total_score,
                )
            )
        provenance_refs.sort(
            key=lambda r: (r.snapshot_fingerprint, r.manifest_kind, r.classifier_version)
        )

        merged_hints = sorted(
            {h for _, _, rec in recs for h in rec.repo_provenance.module_hints}
        )
        bundles.append(
            VerifiedCandidateBundle(
                candidate_id=primary.candidate_id,
                owner=p_prov.owner,
                repo=p_prov.repo,
                issue_number=p_prov.issue_number,
                url=p_prov.url,
                title=p_prov.original_title,
                description=p_prov.original_description,
                labels=sorted(set(p_prov.labels)),
                module_hints=merged_hints,
                source_provenances=provenance_refs,
                has_conflicting_snapshots=bool(conflict_notes),
                conflict_notes=conflict_notes,
            )
        )

    merged_duplicates = len(entries) - len(bundles)
    return owner_repo, snapshots_by_fp, bundles, len(entries), merged_duplicates


def _validate_manifest_header(
    manifest: CandidateManifest | ReviewRequiredManifest,
    manifest_path: Path,
    expected_head_sha: str,
    repo_name: str,
) -> None:
    if manifest.schema_version not in SUPPORTED_DEMAND_SCHEMA_VERSIONS:
        raise ProvenanceValidationError(
            f"Unsupported manifest schema_version '{manifest.schema_version}' in '{manifest_path}'."
        )
    if manifest.baseline_head_sha.strip().lower() != expected_head_sha.strip().lower():
        raise ProvenanceValidationError(
            f"Manifest '{manifest_path}' baseline_head_sha '{manifest.baseline_head_sha}' "
            f"mismatches repository HEAD '{expected_head_sha}'."
        )
    if manifest.classifier_metadata.baseline_head_sha.strip().lower() != expected_head_sha.strip().lower():
        raise ProvenanceValidationError(
            f"Manifest '{manifest_path}' classifier_metadata.baseline_head_sha mismatches repository HEAD."
        )
    if manifest.classifier_metadata.snapshot_fingerprint != manifest.snapshot_fingerprint:
        raise ProvenanceValidationError(
            f"Manifest '{manifest_path}' classifier_metadata.snapshot_fingerprint mismatches manifest snapshot_fingerprint."
        )
    if not manifest.classifier_metadata.classifier_version.strip():
        raise ProvenanceValidationError(
            f"Manifest '{manifest_path}' is missing classifier_version."
        )
    if not manifest.classifier_metadata.config_fingerprint.strip():
        raise ProvenanceValidationError(
            f"Manifest '{manifest_path}' is missing classifier config_fingerprint."
        )
    if manifest.repo_name.strip().lower() != repo_name.strip().lower():
        raise ProvenanceValidationError(
            f"Manifest '{manifest_path}' repo_name '{manifest.repo_name}' "
            f"mismatches target repository name '{repo_name}'."
        )
