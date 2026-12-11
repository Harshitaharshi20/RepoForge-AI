"""Adaptive deterministic multi-signal classifier and 3-way disposition router."""

from __future__ import annotations

from collections import defaultdict
import hashlib
import json
import re

from repoforge.demand.models import DemandCategory
from repoforge.demand.models import DemandClassification
from repoforge.demand.models import DemandDisposition
from repoforge.demand.models import LabelAnalysis
from repoforge.demand.models import NormalizedIssue

CLASSIFIER_VERSION = "2.1.0"
CLASSIFICATION_STRATEGY = "deterministic-multi-signal-v2.1"
ACCEPTED_FEATURE_CATEGORIES = frozenset({"feature_request", "enhancement"})
DEFAULT_MIN_ACCEPT_CONFIDENCE = 0.60

_INTENT_LABEL_RULES: dict[DemandCategory, frozenset[str]] = {
    "feature_request": frozenset(
        {"feature", "feature request", "feature-request", "new feature", "proposal"}
    ),
    "enhancement": frozenset({"enhancement", "improvement", "usability"}),
    "bug_fix": frozenset({"bug", "defect", "regression", "crash", "fix"}),
    "documentation": frozenset({"docs", "documentation"}),
    "question": frozenset({"question", "support", "discussion", "usage"}),
    "maintenance": frozenset(
        {"maintenance", "chore", "ci", "dependencies", "refactor", "cleanup", "build"}
    ),
}

_REJECTION_LABELS = frozenset(
    {"rejected ai", "rejected-ai", "spam", "wontfix", "won't fix", "off-topic", "off topic"}
)

_UNCERTAIN_TRIAGE_LABELS = frozenset(
    {
        "invalid",
        "duplicate",
        "stale",
        "needs-triage",
        "needs triage",
        "needs-info",
        "needs info",
        "waiting-for-response",
        "more-info-needed",
        "help wanted",
        "good first issue",
    }
)

# Generic subsystem/platform/context terms (never imply developer intent alone).
_COMPONENT_LABEL_TERMS = frozenset(
    {
        "api",
        "async",
        "cli",
        "exceptions",
        "formatting",
        "help output",
        "linux",
        "macos",
        "parsing",
        "posix",
        "prompt",
        "shell completion",
        "termui",
        "test runner",
        "testing",
        "tests",
        "type-checking",
        "types",
        "typing",
        "ui",
        "windows",
    }
)

_DEFINITIVE_REJECTION_TITLE_RE = re.compile(
    r"^(?:\[rejected\s+ai\]\s*|ai\s+junk$)",
    re.I,
)

# Tuple: (category, compiled_regex, scope ['title'|'body'|'both'], weight, evidence_text)
_TEXT_PATTERNS: tuple[tuple[DemandCategory, re.Pattern[str], str, float, str], ...] = (
    # Feature request & enhancement signals
    (
        "feature_request",
        re.compile(r"^(?:\[?feature\]?:|feat(?:\([^)]+\))?:)", re.I),
        "title",
        0.55,
        "title uses feature-request prefix",
    ),
    (
        "feature_request",
        re.compile(r"is your feature request related to a problem|describe the solution you'd like", re.I),
        "body",
        0.55,
        "body matches feature-request template cues",
    ),
    (
        "feature_request",
        re.compile(r"\b(?:native\s+[a-z0-9_-]+|built-?in\s+[a-z0-9_-]+)\b", re.I),
        "title",
        0.35,
        "title proposes native or built-in capability",
    ),
    (
        "feature_request",
        re.compile(
            r"\b(add support for|adding native support|native support|first-party integration|"
            r"design suggestion|new option|new command|new flag|feature request|propose adding|"
            r"possibility to override|reconsider adding)\b",
            re.I,
        ),
        "body",
        0.45,
        "description requests a new capability or integration",
    ),
    (
        "enhancement",
        re.compile(r"^(?:\[?enhancement\]?:)", re.I),
        "title",
        0.50,
        "title uses enhancement prefix",
    ),
    (
        "enhancement",
        re.compile(r"^(?:support|add(?:\s+support\s+for)?|allow|enable|introduce|implement)\b", re.I),
        "title",
        0.45,
        "title proposes supporting or adding new behavior",
    ),
    (
        "enhancement",
        re.compile(r"\b(?:should be generic|use\s+.+\s+to\s+perform)\b", re.I),
        "title",
        0.35,
        "title proposes extending API behavior",
    ),
    (
        "enhancement",
        re.compile(
            r"\b(should work the same way|perhaps add to|make .* configurable|extend .* support|"
            r"allow .* to|would hope that .* would honor|should also support|support this by|"
            r"would be more appreciated)\b",
            re.I,
        ),
        "body",
        0.35,
        "description proposes an API or behavioral enhancement",
    ),
    # Bug fix signals
    (
        "bug_fix",
        re.compile(r"^(?:\[?bug\]?:|fix(?:\([^)]+\))?:)", re.I),
        "title",
        0.60,
        "title uses bug/fix prefix",
    ),
    (
        "bug_fix",
        re.compile(
            r"\b(crash(?:es)?|broken|leak(?:s)?|fails?\b|doesn't show|does not|won't|"
            r"not thread safe|returns?\s+none|breaks?\b|regression|injection|mangles|drops?\b|mis-detects)\b",
            re.I,
        ),
        "title",
        0.50,
        "title describes defective or crashing behavior",
    ),
    (
        "bug_fix",
        re.compile(
            r"(steps to reproduce|minimal reproduction|traceback \(most recent call last\)|"
            r"verified on .* commit)",
            re.I,
        ),
        "body",
        0.55,
        "body contains bug reproduction or traceback markers",
    ),
    (
        "bug_fix",
        re.compile(
            r"\b(crashes when|fails with|unexpectedly raises|stack trace|segfault|loops forever|"
            r"throws\b|corrupt(?:s|ed)?|short-circuited|still present in|wrong)\b",
            re.I,
        ),
        "body",
        0.40,
        "body describes runtime failure or incorrect behavior",
    ),
    # Documentation signals (precision-hardened against incidental body mentions)
    (
        "documentation",
        re.compile(r"^(?:\[?docs?\]?:|document\b|update docs\b|fix docs\b)", re.I),
        "title",
        0.60,
        "title requests documentation changes",
    ),
    (
        "documentation",
        re.compile(
            r"\b(typo in docs|update docs|broken link in docs|missing documentation|"
            r"add documentation|unable to view documentation|increasing .* documentation|"
            r"docstrings? need|docs/[\w./-]+\s+describes|advanced patterns example uses)\b",
            re.I,
        ),
        "body",
        0.50,
        "description specifically targets documentation updates",
    ),
    # Question signals
    (
        "question",
        re.compile(r"^(?:\[?question\]?:|how do i\b|how can i\b|is it possible to\b|why does\b)", re.I),
        "title",
        0.55,
        "title asks a usage question",
    ),
    (
        "question",
        re.compile(r"\b(how do i|how can i|how to use|anyone know)\b", re.I),
        "body",
        0.45,
        "body asks a usage question",
    ),
    # Maintenance / release / deprecation signals
    (
        "maintenance",
        re.compile(r"^(?:chore|ci|build|refactor)(?:\([^)]+\))?:", re.I),
        "title",
        0.60,
        "title uses maintenance/chore prefix",
    ),
    (
        "maintenance",
        re.compile(r"^(?:release\s+v?\d+\.\d+|cleanups?\b|deprecate\b|remove\s+.*\butilities\b)", re.I),
        "title",
        0.65,
        "title describes release, cleanup, or deprecation maintenance",
    ),
    (
        "maintenance",
        re.compile(r"\b(nightly\b.*\bjobs?\b|relies on\s+`?-werror`?|separate package)\b", re.I),
        "both",
        0.55,
        "text describes CI, test-suite, or packaging maintenance",
    ),
    (
        "maintenance",
        re.compile(
            r"\b(pallets release steps|bump version|upgrade dependency|drop python 3\.|"
            r"github actions|pre-commit config|private utilities that need to be marked|"
            r"does not run in ci)\b",
            re.I,
        ),
        "body",
        0.45,
        "body describes release or CI/maintenance tasks",
    ),
)

_TOKEN_RE = re.compile(r"[a-z0-9_]+")


def compute_classifier_config_fingerprint() -> str:
    """Compute a deterministic SHA-256 fingerprint of classifier rules and thresholds."""
    payload = {
        "classifier_version": CLASSIFIER_VERSION,
        "classification_strategy": CLASSIFICATION_STRATEGY,
        "acceptance_threshold": DEFAULT_MIN_ACCEPT_CONFIDENCE,
        "intent_label_rules": {k: sorted(v) for k, v in sorted(_INTENT_LABEL_RULES.items())},
        "rejection_labels": sorted(_REJECTION_LABELS),
        "uncertain_triage_labels": sorted(_UNCERTAIN_TRIAGE_LABELS),
        "component_label_terms": sorted(_COMPONENT_LABEL_TERMS),
        "text_patterns": [
            [cat, pat.pattern, scope, weight]
            for cat, pat, scope, weight, _ in _TEXT_PATTERNS
        ],
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def analyze_issue_labels(
    labels: list[str],
    repo_vocab: set[str] | None = None,
) -> LabelAnalysis:
    """Categorize labels into intent, component, rejection, triage, and unknown roles."""
    intent_labels: list[str] = []
    component_labels: list[str] = []
    rejection_labels: list[str] = []
    triage_labels: list[str] = []
    unknown_labels: list[str] = []

    vocab = repo_vocab or set()
    all_intent_names = {name for names in _INTENT_LABEL_RULES.values() for name in names}

    for label in sorted(set(labels)):
        norm = label.strip().lower()
        if not norm:
            continue
        if norm in _REJECTION_LABELS:
            rejection_labels.append(label)
        elif norm in _UNCERTAIN_TRIAGE_LABELS:
            triage_labels.append(label)
        elif norm in all_intent_names:
            intent_labels.append(label)
        elif norm in _COMPONENT_LABEL_TERMS:
            component_labels.append(label)
        else:
            label_tokens = set(_TOKEN_RE.findall(norm))
            if vocab and (label_tokens & vocab):
                component_labels.append(label)
            else:
                unknown_labels.append(label)

    return LabelAnalysis(
        intent_labels=intent_labels,
        component_labels=component_labels,
        rejection_labels=rejection_labels,
        triage_labels=triage_labels,
        unknown_labels=unknown_labels,
    )


def classify_issue(
    issue: NormalizedIssue,
    *,
    repo_vocab: set[str] | None = None,
) -> DemandClassification:
    """Deterministically classify issue intent while keeping component/triage labels neutral."""
    label_analysis = analyze_issue_labels(issue.labels, repo_vocab=repo_vocab)
    scores: dict[DemandCategory, float] = defaultdict(float)
    evidence_by_cat: dict[DemandCategory, list[str]] = defaultdict(list)

    # 1. Explicit intent labels only (component, triage, and unknown labels do not drive intent).
    label_categories: set[DemandCategory] = set()
    for label in label_analysis.intent_labels:
        norm_label = label.strip().lower()
        for category, label_set in _INTENT_LABEL_RULES.items():
            if norm_label in label_set:
                scores[category] += 0.65
                label_categories.add(category)
                evidence_by_cat[category].append(f"intent label '{label}' matches {category}")

    if "bug_fix" in label_categories and (label_categories & ACCEPTED_FEATURE_CATEGORIES):
        conflicting_ev = sorted(
            set(
                evidence_by_cat["bug_fix"]
                + evidence_by_cat["feature_request"]
                + evidence_by_cat["enhancement"]
            )
        )
        conflicting_ev.append(
            "conflicting intent labels present (bug_fix vs feature/enhancement)"
        )
        return DemandClassification(
            category="ambiguous",
            confidence=0.45,
            evidence=conflicting_ev,
            label_analysis=label_analysis,
            has_feature_signal=True,
        )

    # 2. Title & description multi-signal matching.
    title_text = issue.title.strip()
    body_text = issue.body.strip()
    combined_text = f"{title_text}\n{body_text}".strip()

    for category, pattern, scope, weight, desc in _TEXT_PATTERNS:
        target = (
            title_text
            if scope == "title"
            else (body_text if scope == "body" else combined_text)
        )
        if target and pattern.search(target):
            scores[category] += weight
            evidence_by_cat[category].append(desc)

    if title_text.endswith("?") and "question" not in scores and not (
        scores.get("feature_request", 0.0)
        or scores.get("enhancement", 0.0)
        or scores.get("bug_fix", 0.0)
    ):
        scores["question"] += 0.35
        evidence_by_cat["question"].append("title is phrased as a question")

    feature_signal_score = max(
        scores.get("feature_request", 0.0),
        scores.get("enhancement", 0.0),
    )
    has_feature_signal = feature_signal_score >= 0.35

    if not scores:
        evidence = ["no matching intent label, title, or description classification signals"]
        if label_analysis.component_labels:
            evidence.append(
                f"component context labels only: {', '.join(label_analysis.component_labels)}"
            )
        return DemandClassification(
            category="ambiguous",
            confidence=0.25,
            evidence=evidence,
            label_analysis=label_analysis,
            has_feature_signal=False,
        )

    # Release/cleanup maintenance titles override incidental doc mentions (e.g. 'Release 8.4.0' tagged 'docs').
    if scores.get("maintenance", 0.0) >= 0.60 and "documentation" in scores:
        if any("release" in ev or "cleanup" in ev or "deprecation" in ev for ev in evidence_by_cat["maintenance"]):
            scores["maintenance"] += 0.25

    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    top_cat, top_score = ranked[0]

    # Conflicting non-compatible signals -> ambiguous (with feature signal preserved for review routing).
    if len(ranked) > 1:
        second_cat, second_score = ranked[1]
        feature_pair = {top_cat, second_cat} == {"feature_request", "enhancement"}
        if not feature_pair and second_score >= 0.45 and (top_score - second_score) <= 0.20:
            combined_evidence = sorted(
                set(evidence_by_cat[top_cat] + evidence_by_cat[second_cat])
            )
            combined_evidence.append(
                f"conflicting signals between '{top_cat}' ({top_score:.2f}) and '{second_cat}' ({second_score:.2f})"
            )
            return DemandClassification(
                category="ambiguous",
                confidence=round(min(0.49, top_score / 2.0), 2),
                evidence=combined_evidence,
                label_analysis=label_analysis,
                has_feature_signal=has_feature_signal,
            )

    confidence = round(min(0.98, top_score), 2)

    if confidence < 0.40:
        return DemandClassification(
            category="ambiguous",
            confidence=confidence,
            evidence=[
                *sorted(set(evidence_by_cat[top_cat])),
                "heuristic score below ambiguity threshold (0.40)",
            ],
            label_analysis=label_analysis,
            has_feature_signal=has_feature_signal,
        )

    evidence_list = sorted(set(evidence_by_cat[top_cat]))
    if label_analysis.component_labels:
        evidence_list.append(
            f"component context: {', '.join(label_analysis.component_labels)}"
        )

    return DemandClassification(
        category=top_cat,
        confidence=confidence,
        evidence=evidence_list,
        label_analysis=label_analysis,
        has_feature_signal=has_feature_signal,
    )


def determine_disposition(
    issue: NormalizedIssue,
    classification: DemandClassification,
    *,
    min_confidence: float = DEFAULT_MIN_ACCEPT_CONFIDENCE,
) -> tuple[DemandDisposition, str, list[str]]:
    """Separate task suitability disposition from underlying developer intent."""
    la = classification.label_analysis

    # 1. Definitive rejection signals (preserving intent while rejecting suitability).
    if la.rejection_labels:
        joined = ", ".join(la.rejection_labels)
        return (
            "rejected",
            f"definitive_rejection_label:{joined}",
            [f"definitive rejection label(s): {joined}"],
        )
    if _DEFINITIVE_REJECTION_TITLE_RE.match(issue.title.strip()):
        return (
            "rejected",
            "definitive_rejection_title_marker",
            ["title carries explicit rejection marker ([rejected AI] / AI junk)"],
        )

    # 2. Non-feature definitive intents are excluded.
    if classification.category in {"bug_fix", "documentation", "question", "maintenance"}:
        return (
            "rejected",
            f"excluded_category:{classification.category}",
            list(classification.evidence),
        )

    # 3. Feature / enhancement intent routing.
    if classification.category in ACCEPTED_FEATURE_CATEGORIES:
        blocking_triage = [
            lbl
            for lbl in la.triage_labels
            if lbl.strip().lower() not in {"help wanted", "good first issue"}
        ]
        if blocking_triage:
            joined = ", ".join(blocking_triage)
            return (
                "review_required",
                f"uncertain_triage_label:{joined}",
                [
                    *classification.evidence,
                    f"uncertain triage label(s) require review rather than auto-rejection: {joined}",
                ],
            )
        if classification.confidence < min_confidence:
            return (
                "review_required",
                f"feature_below_acceptance_threshold:{classification.confidence:.2f}",
                [
                    *classification.evidence,
                    f"heuristic confidence {classification.confidence:.2f} < {min_confidence:.2f}",
                ],
            )
        if not issue.body.strip() and classification.confidence < 0.70:
            return (
                "review_required",
                "feature_empty_body_requires_review",
                [
                    *classification.evidence,
                    "feature request has empty description body",
                ],
            )
        return (
            "accepted",
            "accepted_feature_candidate",
            list(classification.evidence),
        )

    # 4. Ambiguous intent: route positive feature cues / conflicts / triage to review_required;
    #    route zero-signal issues to rejected without labeling them as spam.
    if classification.has_feature_signal or la.triage_labels:
        return (
            "review_required",
            "ambiguous_feature_or_triage_requires_review",
            list(classification.evidence),
        )

    return (
        "rejected",
        "ambiguous_insufficient_signals",
        list(classification.evidence),
    )


def should_accept_as_candidate(
    classification: DemandClassification,
    *,
    min_confidence: float = DEFAULT_MIN_ACCEPT_CONFIDENCE,
) -> tuple[bool, str | None]:
    """Backward-compatible helper summarizing candidate acceptance."""
    dummy_issue = NormalizedIssue(
        issue_number=1,
        url="https://github.com/example/repo/issues/1",
        state="open",
        title="placeholder",
        body="placeholder body",
        created_at="",
        updated_at="",
    )
    disposition, reason, _ = determine_disposition(
        dummy_issue, classification, min_confidence=min_confidence
    )
    if disposition == "accepted":
        return True, None
    return False, reason
