"""Transparent deterministic demand scoring using collected signals only."""

from __future__ import annotations

import math
import re

from repoforge.demand.models import DemandClassification
from repoforge.demand.models import DemandScoreBreakdown
from repoforge.demand.models import NormalizedIssue
from repoforge.intel.models import RepoIndex

SCORE_WEIGHTS: dict[str, float] = {
    "clarity": 0.25,
    "actionability": 0.25,
    "feature_relevance": 0.20,
    "classification_confidence": 0.20,
    "demand_signal": 0.10,
}

_STRUCTURE_RE = re.compile(r"(^#+\s|^-\s|^\*\s|```)", re.M)
_CLARITY_CUES_RE = re.compile(
    r"\b(problem|motivation|use case|currently|proposed|expected|would allow|instead of)\b",
    re.I,
)
_ACTIONABILITY_CUES_RE = re.compile(
    r"(--[a-z0-9-]+|`[^`]+`|\b(parameter|option|argument|callback|decorator|api|flag|return|raise)\b)",
    re.I,
)
_WORD_RE = re.compile(r"[a-zA-Z_][a-zA-Z0-9_]{2,}")


def extract_repo_vocabulary(repo_index: RepoIndex) -> tuple[set[str], dict[str, str]]:
    """Build lowercase repository vocabulary and symbol-to-module hint lookup from RepoIndex."""
    vocab: set[str] = set()
    token_to_module: dict[str, str] = {}

    for pkg in repo_index.packages:
        vocab.add(pkg.lower())

    for mod in repo_index.modules:
        leaf = mod.module_name.rsplit(".", 1)[-1].lower()
        if not mod.is_package_init and len(leaf) >= 3:
            vocab.add(leaf)
            token_to_module.setdefault(leaf, mod.module_name)
        for sym in mod.symbols:
            if (
                sym.is_public
                and sym.kind != "reexport"
                and "." not in sym.qualname
                and len(sym.name) >= 3
            ):
                low = sym.name.lower()
                vocab.add(low)
                token_to_module.setdefault(low, mod.module_name)

    return vocab, token_to_module


def compute_module_hints(
    issue: NormalizedIssue,
    token_to_module: dict[str, str],
) -> list[str]:
    """Find static lexical overlaps between issue text and indexed repository modules/symbols."""
    tokens = {tok.lower() for tok in _WORD_RE.findall(f"{issue.title}\n{issue.body}")}
    matched_modules = {
        token_to_module[tok]
        for tok in tokens
        if tok in token_to_module
    }
    return sorted(matched_modules)


def score_candidate(
    issue: NormalizedIssue,
    classification: DemandClassification,
    repo_vocab: set[str],
    module_hints: list[str],
) -> DemandScoreBreakdown:
    """Compute a deterministic weighted score from 0.0 to 100.0."""
    body = issue.body.strip()
    combined = f"{issue.title.strip()}\n{body}".strip()

    # 1. Clarity (0..1)
    clarity = 0.20 if len(issue.title.strip()) >= 12 else 0.10
    if len(body) >= 80:
        clarity += 0.35
    elif len(body) >= 25:
        clarity += 0.20
    if _STRUCTURE_RE.search(body):
        clarity += 0.20
    if _CLARITY_CUES_RE.search(combined):
        clarity += 0.25
    clarity = round(min(1.0, clarity), 2)

    # 2. Actionability (0..1)
    action_matches = _ACTIONABILITY_CUES_RE.findall(combined)
    actionability = 0.15 if len(body) >= 30 else 0.05
    actionability += min(0.55, 0.18 * len(action_matches))
    if "```" in body:
        actionability += 0.30
    actionability = round(min(1.0, actionability), 2)

    # 3. Feature relevance (0..1) via static lexical overlap with RepoIndex vocabulary
    issue_tokens = {tok.lower() for tok in _WORD_RE.findall(combined)}
    vocab_hits = len(issue_tokens & repo_vocab)
    relevance = 0.20 if vocab_hits == 0 else min(1.0, 0.35 + (0.15 * vocab_hits) + (0.10 * len(module_hints)))
    relevance = round(relevance, 2)

    # 4. Classification confidence (0..1)
    conf_score = round(classification.confidence, 2)

    # 5. Bounded demand signal (0..1) from collected reactions + total comments only
    raw_interest = max(0, issue.reactions_total) + max(0, issue.reactions_plus_one) + (0.5 * max(0, issue.comments_count))
    demand_signal = round(min(1.0, math.log1p(raw_interest) / math.log1p(25.0)), 2)

    weighted_0_1 = (
        SCORE_WEIGHTS["clarity"] * clarity
        + SCORE_WEIGHTS["actionability"] * actionability
        + SCORE_WEIGHTS["feature_relevance"] * relevance
        + SCORE_WEIGHTS["classification_confidence"] * conf_score
        + SCORE_WEIGHTS["demand_signal"] * demand_signal
    )
    total_score = round(weighted_0_1 * 100.0, 2)

    return DemandScoreBreakdown(
        clarity=clarity,
        actionability=actionability,
        feature_relevance=relevance,
        classification_confidence=conf_score,
        demand_signal=demand_signal,
        total_score=total_score,
        weights=dict(SCORE_WEIGHTS),
    )
