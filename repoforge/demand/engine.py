"""Orchestrator for Developer Demand Mining Engine v1 (Phase 2.1)."""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
from typing import Any
from typing import Literal

from pydantic import ValidationError

from repoforge.demand.classifier import CLASSIFICATION_STRATEGY
from repoforge.demand.classifier import CLASSIFIER_VERSION
from repoforge.demand.classifier import DEFAULT_MIN_ACCEPT_CONFIDENCE
from repoforge.demand.classifier import classify_issue
from repoforge.demand.classifier import compute_classifier_config_fingerprint
from repoforge.demand.classifier import determine_disposition
from repoforge.demand.deduplicator import detect_duplicates
from repoforge.demand.errors import SnapshotValidationError
from repoforge.demand.github_client import DEFAULT_GITHUB_API_BASE
from repoforge.demand.github_client import fetch_github_issues_snapshot
from repoforge.demand.models import CandidateManifest
from repoforge.demand.models import ClassifierMetadata
from repoforge.demand.models import CollectionMode
from repoforge.demand.models import DemandClassification
from repoforge.demand.models import DemandDiscoveryResult
from repoforge.demand.models import DemandSummary
from repoforge.demand.models import FeatureCandidate
from repoforge.demand.models import GitHubSnapshot
from repoforge.demand.models import IssueProvenance
from repoforge.demand.models import NormalizedIssue
from repoforge.demand.models import RejectedManifest
from repoforge.demand.models import RejectedRequirement
from repoforge.demand.models import RepoContextProvenance
from repoforge.demand.models import ReviewRequiredManifest
from repoforge.demand.models import ReviewRequiredRequirement
from repoforge.demand.models import compute_snapshot_fingerprint
from repoforge.demand.models import sanitize_untrusted_text
from repoforge.demand.remote import resolve_github_target
from repoforge.demand.scorer import compute_module_hints
from repoforge.demand.scorer import extract_repo_vocabulary
from repoforge.demand.scorer import score_candidate
from repoforge.intel.engine import analyze_repository
from repoforge.intel.models import RepoIndex


def load_and_verify_snapshot(
    snapshot_path: Path,
    *,
    expected_owner: str,
    expected_repo: str,
) -> GitHubSnapshot:
    """Load an offline GitHubSnapshot and verify repo binding and SHA-256 fingerprint."""
    if not snapshot_path.is_file():
        raise SnapshotValidationError(
            f"Offline snapshot file does not exist: '{snapshot_path}'."
        )
    try:
        raw_text = snapshot_path.read_text(encoding="utf-8")
        payload = json.loads(raw_text)
        snapshot = GitHubSnapshot.model_validate(payload)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValidationError) as exc:
        raise SnapshotValidationError(
            f"Failed to parse offline snapshot '{snapshot_path}': {exc}"
        ) from exc

    if (
        snapshot.owner.strip().lower() != expected_owner.strip().lower()
        or snapshot.repo.strip().lower() != expected_repo.strip().lower()
    ):
        raise SnapshotValidationError(
            f"Snapshot repository '{snapshot.owner}/{snapshot.repo}' does not match "
            f"target repository '{expected_owner}/{expected_repo}'."
        )

    expected_fp = compute_snapshot_fingerprint(
        snapshot.owner, snapshot.repo, snapshot.raw_issues
    )
    if snapshot.snapshot_fingerprint != expected_fp:
        raise SnapshotValidationError(
            f"Snapshot fingerprint mismatch in '{snapshot_path}': expected "
            f"'{expected_fp}', found '{snapshot.snapshot_fingerprint}'."
        )
    return snapshot


def normalize_raw_issue(raw: dict[str, Any]) -> NormalizedIssue:
    """Validate and normalize a raw non-PR GitHub issue dict without mutating it."""
    raw_number = raw.get("number")
    if not isinstance(raw_number, int) or isinstance(raw_number, bool) or raw_number < 1:
        raise SnapshotValidationError(
            "Malformed raw GitHub issue record: missing or invalid integer 'number'."
        )

    raw_title = raw.get("title")
    if not isinstance(raw_title, str) or not raw_title.strip():
        raise SnapshotValidationError(
            f"Malformed raw GitHub issue #{raw_number}: missing or empty 'title'."
        )

    raw_url = raw.get("html_url") or raw.get("url")
    if not isinstance(raw_url, str) or not raw_url.strip():
        raise SnapshotValidationError(
            f"Malformed raw GitHub issue #{raw_number}: missing 'html_url'."
        )

    raw_state = str(raw.get("state") or "open").strip().lower()
    state: Literal["open", "closed"] = "closed" if raw_state == "closed" else "open"

    raw_body = raw.get("body")
    body_text = (
        sanitize_untrusted_text(raw_body) if isinstance(raw_body, str) else ""
    )

    labels_list: list[str] = []
    raw_labels = raw.get("labels")
    if isinstance(raw_labels, list):
        for item in raw_labels:
            if isinstance(item, dict) and isinstance(item.get("name"), str):
                name = sanitize_untrusted_text(item["name"]).strip()
                if name:
                    labels_list.append(name)
            elif isinstance(item, str) and item.strip():
                labels_list.append(sanitize_untrusted_text(item).strip())

    raw_reactions = raw.get("reactions")
    reactions_total = 0
    reactions_plus_one = 0
    if isinstance(raw_reactions, dict):
        total_val = raw_reactions.get("total_count", 0)
        plus_val = raw_reactions.get("+1", 0)
        if isinstance(total_val, int) and not isinstance(total_val, bool):
            reactions_total = max(0, total_val)
        if isinstance(plus_val, int) and not isinstance(plus_val, bool):
            reactions_plus_one = max(0, plus_val)

    comments_val = raw.get("comments", 0)
    comments_count = (
        max(0, comments_val)
        if isinstance(comments_val, int) and not isinstance(comments_val, bool)
        else 0
    )

    assoc = raw.get("author_association")
    assoc_str = str(assoc) if isinstance(assoc, str) and assoc else None

    created_at = str(raw.get("created_at") or "")
    updated_at = str(raw.get("updated_at") or created_at)
    closed_at = str(raw["closed_at"]) if isinstance(raw.get("closed_at"), str) else None

    return NormalizedIssue(
        issue_number=raw_number,
        url=raw_url.strip(),
        state=state,
        title=sanitize_untrusted_text(raw_title).strip(),
        body=body_text,
        labels=sorted(set(labels_list)),
        author_association=assoc_str,
        comments_count=comments_count,
        reactions_total=reactions_total,
        reactions_plus_one=reactions_plus_one,
        created_at=created_at,
        updated_at=updated_at,
        closed_at=closed_at,
    )


def _candidate_id(owner: str, repo: str, issue_number: int) -> str:
    return f"cand-{owner.lower()}-{repo.lower()}-{issue_number}"


def discover_demand(
    repo_path: str | Path,
    *,
    expected_head: str | None = None,
    remote_name: str = "origin",
    github_repo: str | None = None,
    collection_mode: CollectionMode = "issues",
    state: Literal["open", "closed", "all"] = "open",
    max_issues: int = 100,
    max_pages: int = 5,
    from_snapshot: Path | None = None,
    token: str | None = None,
    api_base_url: str = DEFAULT_GITHUB_API_BASE,
    repo_index: RepoIndex | None = None,
) -> DemandDiscoveryResult:
    """Run deterministic demand mining with 3-way routing and Engine 01 provenance."""
    index = repo_index or analyze_repository(repo_path, expected_head=expected_head)
    repo_root = Path(index.repo_root)
    baseline_head_sha = index.integrity.after.head_sha

    owner, repo, remote_url = resolve_github_target(
        repo_root,
        remote_name=remote_name,
        github_repo_override=github_repo,
    )

    if from_snapshot is not None:
        snapshot = load_and_verify_snapshot(
            from_snapshot, expected_owner=owner, expected_repo=repo
        )
    else:
        snapshot = fetch_github_issues_snapshot(
            owner=owner,
            repo=repo,
            remote_url=remote_url,
            collection_mode=collection_mode,
            state=state,
            max_issues=max_issues,
            max_pages=max_pages,
            token=token,
            api_base_url=api_base_url,
        )

    pr_excluded = snapshot.retrieval.pull_requests_excluded
    normalized_by_num: dict[int, NormalizedIssue] = {}
    for raw_item in snapshot.raw_issues:
        if not isinstance(raw_item, dict):
            continue
        if "pull_request" in raw_item:
            pr_excluded += 1
            continue
        norm_issue = normalize_raw_issue(raw_item)
        normalized_by_num.setdefault(norm_issue.issue_number, norm_issue)

    normalized_issues = [normalized_by_num[n] for n in sorted(normalized_by_num)]

    repo_vocab, token_to_module = extract_repo_vocabulary(index)
    category_counts: Counter[str] = Counter()

    accepted_pool: list[NormalizedIssue] = []
    review_pool: list[NormalizedIssue] = []
    classifications_by_num: dict[int, DemandClassification] = {}
    dispositions_by_num: dict[int, tuple[str, str, list[str]]] = {}
    provenances_by_num: dict[int, IssueProvenance] = {}
    repo_contexts_by_num: dict[int, RepoContextProvenance] = {}
    rejected_items: list[RejectedRequirement] = []

    for issue in normalized_issues:
        classification = classify_issue(issue, repo_vocab=repo_vocab)
        category_counts[classification.category] += 1
        classifications_by_num[issue.issue_number] = classification

        provenance = IssueProvenance(
            owner=owner,
            repo=repo,
            issue_number=issue.issue_number,
            url=issue.url,
            original_title=issue.title,
            original_description=issue.body,
            labels=issue.labels,
            state=issue.state,
            created_at=issue.created_at,
            updated_at=issue.updated_at,
            snapshot_fingerprint=snapshot.snapshot_fingerprint,
        )
        provenances_by_num[issue.issue_number] = provenance

        module_hints = compute_module_hints(issue, token_to_module)
        repo_context = RepoContextProvenance(
            repo_name=index.repo_name,
            baseline_head_sha=baseline_head_sha,
            packages=list(index.packages),
            module_hints=module_hints,
        )
        repo_contexts_by_num[issue.issue_number] = repo_context

        disposition, reason, disp_evidence = determine_disposition(issue, classification)
        dispositions_by_num[issue.issue_number] = (disposition, reason, disp_evidence)

        if disposition == "rejected":
            rejected_items.append(
                RejectedRequirement(
                    candidate_id=_candidate_id(owner, repo, issue.issue_number),
                    repo_provenance=repo_context,
                    provenance=provenance,
                    classification=classification,
                    rejection_reason=reason,
                    disposition_evidence=disp_evidence,
                )
            )
        elif disposition == "review_required":
            review_pool.append(issue)
        else:
            accepted_pool.append(issue)

    # Run duplicate detection across accepted + review_required feature-like issues
    # so near-duplicate links are preserved across both buckets.
    non_rejected_pool = [*accepted_pool, *review_pool]
    exact_canonical_by_issue, links_by_issue = detect_duplicates(
        non_rejected_pool, owner=owner, repo=repo
    )
    accepted_num_set = {item.issue_number for item in accepted_pool}

    candidates: list[FeatureCandidate] = []
    review_items: list[ReviewRequiredRequirement] = []
    exact_dups_rejected = 0
    near_dup_links_count = 0

    for issue in non_rejected_pool:
        num = issue.issue_number
        cid = _candidate_id(owner, repo, num)
        links = links_by_issue.get(num, [])
        repo_ctx = repo_contexts_by_num[num]
        cls_obj = classifications_by_num[num]
        _, reason, disp_evidence = dispositions_by_num[num]

        # Exact duplicates of another accepted/review item are routed to rejected
        # with bidirectional duplicate links preserved.
        if num in exact_canonical_by_issue:
            exact_dups_rejected += 1
            canonical_cid = exact_canonical_by_issue[num]
            rejected_items.append(
                RejectedRequirement(
                    candidate_id=cid,
                    repo_provenance=repo_ctx,
                    provenance=provenances_by_num[num],
                    classification=cls_obj,
                    rejection_reason=f"duplicate_of:{canonical_cid}",
                    disposition_evidence=[
                        *disp_evidence,
                        f"exact duplicate of {canonical_cid}",
                    ],
                    duplicate_links=links,
                )
            )
            continue

        near_dup_links_count += sum(
            1 for link in links if link.relationship != "exact_duplicate"
        )
        score = score_candidate(issue, cls_obj, repo_vocab, repo_ctx.module_hints)

        if num in accepted_num_set:
            candidates.append(
                FeatureCandidate(
                    candidate_id=cid,
                    repo_provenance=repo_ctx,
                    provenance=provenances_by_num[num],
                    classification=cls_obj,
                    disposition_reason=reason,
                    disposition_evidence=disp_evidence,
                    is_duplicate=False,
                    canonical_candidate_id=None,
                    duplicate_links=links,
                    score=score,
                    novelty_status="pending",
                    feasibility_status="pending",
                )
            )
        else:
            review_items.append(
                ReviewRequiredRequirement(
                    candidate_id=cid,
                    repo_provenance=repo_ctx,
                    provenance=provenances_by_num[num],
                    classification=cls_obj,
                    disposition_reason=reason,
                    disposition_evidence=disp_evidence,
                    duplicate_links=links,
                    score=score,
                    novelty_status="pending",
                    feasibility_status="pending",
                )
            )

    candidates.sort(key=lambda c: (-c.score.total_score, c.provenance.issue_number))
    review_items.sort(key=lambda r: (-r.score.total_score, r.provenance.issue_number))
    rejected_items.sort(
        key=lambda r: (r.rejection_reason, r.provenance.issue_number)
    )

    disposition_counts = {
        "accepted": len(candidates),
        "review_required": len(review_items),
        "rejected": len(rejected_items),
    }

    summary = DemandSummary(
        total_issues_processed=len(normalized_issues),
        pull_requests_excluded=pr_excluded,
        candidates_accepted=len(candidates),
        requirements_review_required=len(review_items),
        requirements_rejected=len(rejected_items),
        near_duplicate_links=near_dup_links_count,
        exact_duplicates_rejected=exact_dups_rejected,
        category_counts={k: category_counts[k] for k in sorted(category_counts)},
        disposition_counts=disposition_counts,
    )

    classifier_meta = ClassifierMetadata(
        classifier_version=CLASSIFIER_VERSION,
        classification_strategy=CLASSIFICATION_STRATEGY,
        acceptance_threshold=DEFAULT_MIN_ACCEPT_CONFIDENCE,
        config_fingerprint=compute_classifier_config_fingerprint(),
        snapshot_fingerprint=snapshot.snapshot_fingerprint,
        baseline_head_sha=baseline_head_sha,
    )

    candidate_manifest = CandidateManifest(
        owner=owner,
        repo=repo,
        repo_name=index.repo_name,
        baseline_head_sha=baseline_head_sha,
        snapshot_fingerprint=snapshot.snapshot_fingerprint,
        classifier_metadata=classifier_meta,
        summary=summary,
        candidates=candidates,
    )
    review_manifest = ReviewRequiredManifest(
        owner=owner,
        repo=repo,
        repo_name=index.repo_name,
        baseline_head_sha=baseline_head_sha,
        snapshot_fingerprint=snapshot.snapshot_fingerprint,
        classifier_metadata=classifier_meta,
        summary=summary,
        review_required=review_items,
    )
    rejected_manifest = RejectedManifest(
        owner=owner,
        repo=repo,
        repo_name=index.repo_name,
        baseline_head_sha=baseline_head_sha,
        snapshot_fingerprint=snapshot.snapshot_fingerprint,
        classifier_metadata=classifier_meta,
        summary=summary,
        rejected=rejected_items,
    )

    warnings: list[str] = []
    if snapshot.retrieval.search_incomplete_results:
        warnings.append(
            "GitHub Search API reported incomplete_results=true; results may be partial."
        )
    if (
        snapshot.retrieval.search_total_count is not None
        and snapshot.retrieval.search_total_count > 1000
    ):
        warnings.append(
            f"GitHub Search API total_count ({snapshot.retrieval.search_total_count}) "
            "exceeds the 1,000-result Search API cap."
        )
    if not candidates:
        warnings.append("No feature/enhancement candidates passed acceptance threshold.")

    return DemandDiscoveryResult(
        snapshot=snapshot,
        candidate_manifest=candidate_manifest,
        review_required_manifest=review_manifest,
        rejected_manifest=rejected_manifest,
        warnings=sorted(warnings),
    )
