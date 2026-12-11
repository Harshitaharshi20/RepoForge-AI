"""Deterministic exact, normalized-title, and text-similarity duplicate detection."""

from __future__ import annotations

from collections import defaultdict
from difflib import SequenceMatcher
import hashlib
import re

from repoforge.demand.models import DuplicateLink
from repoforge.demand.models import NormalizedIssue

_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "in",
        "is",
        "it",
        "of",
        "on",
        "or",
        "that",
        "the",
        "this",
        "to",
        "with",
    }
)
_WORD_RE = re.compile(r"[a-z0-9_]+")

EXACT_DUPLICATE_THRESHOLD = 1.0
NEAR_TITLE_THRESHOLD = 0.85
SIMILAR_TEXT_THRESHOLD = 0.70


def _normalize_text(text: str) -> str:
    tokens = [tok for tok in _WORD_RE.findall(text.lower()) if tok]
    return " ".join(tokens)


def _content_tokens(text: str) -> set[str]:
    return {
        tok
        for tok in _WORD_RE.findall(text.lower())
        if len(tok) > 1 and tok not in _STOPWORDS
    }


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _char_trigrams(text: str) -> set[str]:
    norm = _normalize_text(text)
    if len(norm) < 3:
        return {norm} if norm else set()
    return {norm[i : i + 3] for i in range(len(norm) - 2)}


def _candidate_id(owner: str, repo: str, issue_number: int) -> str:
    return f"cand-{owner.lower()}-{repo.lower()}-{issue_number}"


def detect_duplicates(
    issues: list[NormalizedIssue],
    *,
    owner: str,
    repo: str,
) -> tuple[dict[int, str], dict[int, list[DuplicateLink]]]:
    """Detect exact duplicates and preserve near-duplicate links deterministically.

    Returns:
        exact_canonical_by_issue: Mapping of exact duplicate issue_number -> canonical candidate_id.
        links_by_issue: Bidirectional DuplicateLink lists per issue_number.
    """
    ordered = sorted(issues, key=lambda item: item.issue_number)
    exact_canonical_by_issue: dict[int, str] = {}
    links_by_issue: dict[int, list[DuplicateLink]] = defaultdict(list)

    hashes: dict[int, str] = {}
    norm_titles: dict[int, str] = {}
    title_tokens: dict[int, set[str]] = {}
    text_tokens: dict[int, set[str]] = {}
    text_trigrams: dict[int, set[str]] = {}

    for issue in ordered:
        num = issue.issue_number
        norm_title = _normalize_text(issue.title)
        norm_body = _normalize_text(issue.body)
        hashes[num] = hashlib.sha256(
            f"{norm_title}\n{norm_body}".encode("utf-8")
        ).hexdigest()
        norm_titles[num] = norm_title
        title_tokens[num] = _content_tokens(issue.title)
        combined = f"{issue.title}\n{issue.body}"
        text_tokens[num] = _content_tokens(combined)
        text_trigrams[num] = _char_trigrams(combined)

    for idx_i in range(len(ordered)):
        issue_a = ordered[idx_i]
        num_a = issue_a.issue_number
        cid_a = _candidate_id(owner, repo, num_a)

        for idx_j in range(idx_i + 1, len(ordered)):
            issue_b = ordered[idx_j]
            num_b = issue_b.issue_number
            cid_b = _candidate_id(owner, repo, num_b)

            if hashes[num_a] == hashes[num_b]:
                # Exact duplicate: link both and record canonical (lowest issue number).
                canonical_cid = exact_canonical_by_issue.get(num_a, cid_a)
                if num_b not in exact_canonical_by_issue:
                    exact_canonical_by_issue[num_b] = canonical_cid
                ev = [f"identical normalized title and description SHA-256 ({hashes[num_a][:12]})"]
                links_by_issue[num_a].append(
                    DuplicateLink(
                        related_issue_number=num_b,
                        related_candidate_id=cid_b,
                        relationship="exact_duplicate",
                        similarity_score=1.0,
                        evidence=ev,
                    )
                )
                links_by_issue[num_b].append(
                    DuplicateLink(
                        related_issue_number=num_a,
                        related_candidate_id=cid_a,
                        relationship="exact_duplicate",
                        similarity_score=1.0,
                        evidence=ev,
                    )
                )
                continue

            # Normalized title similarity (preserve both without discarding).
            seq_ratio = SequenceMatcher(None, norm_titles[num_a], norm_titles[num_b]).ratio()
            tok_jaccard = _jaccard(title_tokens[num_a], title_tokens[num_b])
            title_sim = round(max(seq_ratio, tok_jaccard), 2)

            if title_sim >= NEAR_TITLE_THRESHOLD:
                ev = [
                    f"normalized title similarity {title_sim:.2f} "
                    f"(sequence={seq_ratio:.2f}, token_jaccard={tok_jaccard:.2f})"
                ]
                links_by_issue[num_a].append(
                    DuplicateLink(
                        related_issue_number=num_b,
                        related_candidate_id=cid_b,
                        relationship="near_duplicate_title",
                        similarity_score=title_sim,
                        evidence=ev,
                    )
                )
                links_by_issue[num_b].append(
                    DuplicateLink(
                        related_issue_number=num_a,
                        related_candidate_id=cid_a,
                        relationship="near_duplicate_title",
                        similarity_score=title_sim,
                        evidence=ev,
                    )
                )
                continue

            # Combined deterministic text similarity (preserve both without discarding).
            body_tok_sim = _jaccard(text_tokens[num_a], text_tokens[num_b])
            trigram_sim = _jaccard(text_trigrams[num_a], text_trigrams[num_b])
            text_sim = round((0.6 * body_tok_sim) + (0.4 * trigram_sim), 2)

            if text_sim >= SIMILAR_TEXT_THRESHOLD:
                ev = [
                    f"combined text similarity {text_sim:.2f} "
                    f"(token_jaccard={body_tok_sim:.2f}, trigram_jaccard={trigram_sim:.2f})"
                ]
                links_by_issue[num_a].append(
                    DuplicateLink(
                        related_issue_number=num_b,
                        related_candidate_id=cid_b,
                        relationship="similar_text",
                        similarity_score=text_sim,
                        evidence=ev,
                    )
                )
                links_by_issue[num_b].append(
                    DuplicateLink(
                        related_issue_number=num_a,
                        related_candidate_id=cid_a,
                        relationship="similar_text",
                        similarity_score=text_sim,
                        evidence=ev,
                    )
                )

    for num in links_by_issue:
        links_by_issue[num].sort(key=lambda item: (item.related_issue_number, item.relationship))

    return exact_canonical_by_issue, dict(links_by_issue)
