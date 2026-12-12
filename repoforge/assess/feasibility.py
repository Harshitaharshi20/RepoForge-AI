"""Source impact, feature-scope, compatibility, testability, and static feasibility assessment."""

from __future__ import annotations

import re
import sys
from typing import Literal

from repoforge.assess.baseline_reader import BaselineFacts
from repoforge.assess.models import CompatibilityRisk
from repoforge.assess.models import DiversityProfile
from repoforge.assess.models import EligibilityDecision
from repoforge.assess.models import EligibilityOutcome
from repoforge.assess.models import FeasibilityAssessment
from repoforge.assess.models import FeasibilityStatus
from repoforge.assess.models import FeatureScope
from repoforge.assess.models import NoveltyAssessment
from repoforge.assess.models import RequirementAnalysis
from repoforge.assess.models import SourceImpactAssessment
from repoforge.assess.models import TestabilityAssessment
from repoforge.assess.provenance import VerifiedCandidateBundle
from repoforge.intel.models import RepoIndex

_EXTERNAL_BINARY_RE = re.compile(
    r"\b(?:man\s+(?:page|\.\.\.)|call\s+`?man|xdg-open|subprocess|external\s+binary|shell\s+command)\b",
    re.I,
)
_EXTERNAL_PKG_CUES = (
    re.compile(r"\b(?:pip\s+install|uv\s+add|poetry\s+add)\s+([a-zA-Z_][a-zA-Z0-9_-]{1,40})", re.I),
    re.compile(r"(?:^|\n)\s*(?:import|from)\s+([a-zA-Z_][a-zA-Z0-9_]{1,40})\b"),
    re.compile(
        r"\b(?:depend\s+on|dependency\s+on|third-party\s+(?:library|package)|external\s+(?:library|package))\s+`?([a-zA-Z_][a-zA-Z0-9_-]{2,40})`?",
        re.I,
    ),
    re.compile(r"\b(?:with|via)\s+`([a-z][a-z0-9_-]{3,35})`(?:\s+(?:library|package))?\b"),
)
_STOP_PKG_WORDS = frozenset(
    {
        "python",
        "pypi",
        "package",
        "packages",
        "library",
        "libraries",
        "module",
        "modules",
        "dependency",
        "dependencies",
        "standard",
        "stdlib",
        "pip",
        "pytest",
        "typing",
        "none",
        "true",
        "false",
        "this",
        "that",
        "some",
        "other",
    }
)
_PY_VERSION_RE = re.compile(r"\bPython\s+(3\.\d+)\b", re.I)
_PY_VERSION_FEATURE_CUE_RE = re.compile(
    r"\b(?:added\s+in|new\s+in|since|requires?|only\s+in|introduced\s+in|sentinel|pep\s+\d+|future|feature|support(?:ed)?\s+in)\b",
    re.I,
)
_PY_VERSION_ENV_HEADER_RE = re.compile(
    r"\b(?:environment|python\s+version|tested\s+on|running|os\s*:|platform\s*:)\s*$",
    re.I,
)
_DEFECT_BORDERLINE_RE = re.compile(
    r"\b(will\s+always\s+go\s+wrong|does\s+not\s+work|currently\s+fails|incorrectly|broken|raises\s+\w*Error|fails\s+with)\b",
    re.I,
)
_BROAD_DESIGN_RE = re.compile(
    r"\b(?:palette|theming|sensible\s+defaults|plug-?in\s+architecture|custom\s+formatter|pipeline\s+rewrite|low[- ]level\s+api)\b",
    re.I,
)
_MAINT_TITLE_PATTERNS = (
    re.compile(r"\b(?:e2e|end[- ]to[- ]end)\s+(?:\w+\s+){0,2}testing\b", re.I),
    re.compile(r"\b(?:ci|github\s+actions?)\s+workflow\b|\bscreenshot\s+workflow\b", re.I),
    re.compile(r"\b(?:cleanup|cleanups|refactor(?:ing)?|migrate\s+\w*sentinels?|internal\s+only)\b", re.I),
)
_MIN_PY_RE = re.compile(r">=?\s*(3\.\d+)")


def _parse_minor_version(ver_text: str | None) -> tuple[int, int] | None:
    if not ver_text:
        return None
    m = _MIN_PY_RE.search(ver_text) or re.match(r"^(3\.\d+)$", ver_text.strip())
    if not m:
        return None
    parts = m.group(1).split(".")
    return int(parts[0]), int(parts[1])


def _normalize_pkg_name(name: str) -> str:
    return re.split(r"[<>=!~;\[\s]", name.strip(), maxsplit=1)[0].lower().replace("-", "_")


def _detect_unregistered_external_packages(
    req: RequirementAnalysis,
    repo_index: RepoIndex,
) -> list[str]:
    """Detect non-stdlib, non-repo third-party package dependencies generically."""
    combined = f"{req.original_title}\n{req.original_description}"
    known = set(sys.stdlib_module_names)
    known.update(p.lower().replace("-", "_") for p in repo_index.packages)
    known.add(req.repo.lower().replace("-", "_"))
    for dep in repo_index.config.runtime_dependencies:
        known.add(_normalize_pkg_name(dep))
    for grp in repo_index.config.dependency_groups:
        for dep in grp.dependencies:
            known.add(_normalize_pkg_name(dep))

    detected: set[str] = set()
    for pat in _EXTERNAL_PKG_CUES:
        for match in pat.finditer(combined):
            raw = match.group(1).strip()
            norm = raw.lower().replace("-", "_")
            if (
                not norm
                or len(norm) < 3
                or norm in _STOP_PKG_WORDS
                or norm in known
            ):
                continue
            # Filter obvious file extensions / test-only helpers like pytest/unittest
            if norm in {"pytest", "unittest", "mypy", "pyright", "ruff"}:
                continue
            # If matched via generic "via `foo`" ensure context actually refers to library/integration
            if pat is _EXTERNAL_PKG_CUES[3]:
                window = combined[max(0, match.start() - 35) : min(len(combined), match.end() + 35)]
                if not re.search(r"\b(library|package|module|pathlib|import|support|integration)\b", window, re.I):
                    continue
            detected.add(raw.lower())
    return sorted(detected)


def assess_impact(
    req: RequirementAnalysis,
    bundle: VerifiedCandidateBundle,
    repo_index: RepoIndex,
    novelty: NoveltyAssessment,
) -> SourceImpactAssessment:
    """Estimate impacted modules, files, symbols, and related tests from static artifacts."""
    mod_by_path = {m.relative_path: m.module_name for m in repo_index.modules}
    affected_files_set: set[str] = set()
    affected_modules_set: set[str] = set(bundle.module_hints)
    affected_symbols_set: set[str] = set()

    for ev in novelty.evidence:
        if ev.evidence_type in {"changelog_issue_ref", "doc_reference", "test_assertion", "typing_assertion"}:
            continue
        if ev.file_path in mod_by_path:
            affected_files_set.add(ev.file_path)
            affected_modules_set.add(mod_by_path[ev.file_path])
        if ev.symbol_name:
            affected_symbols_set.add(ev.symbol_name)

    for m in repo_index.modules:
        if m.module_name in affected_modules_set:
            affected_files_set.add(m.relative_path)

    related_tests: set[str] = set()
    typing_tests: set[str] = set()
    for mapping in repo_index.test_mappings:
        if mapping.target_module in affected_modules_set:
            if "typing" in mapping.test_file:
                typing_tests.add(mapping.test_file)
            else:
                related_tests.add(mapping.test_file)

    for ev in novelty.evidence:
        if ev.evidence_type == "test_assertion":
            related_tests.add(ev.file_path)
        elif ev.evidence_type == "typing_assertion":
            typing_tests.add(ev.file_path)

    mod_count = len(affected_modules_set)
    if mod_count <= 2 and len(req.behaviors) <= 4:
        scope: Literal["small", "medium", "large"] = "small"
    elif mod_count <= 4:
        scope = "medium"
    else:
        scope = "large"

    combined = f"{req.original_title}\n{req.original_description}"
    unregistered_ext = _detect_unregistered_external_packages(req, repo_index)
    if _EXTERNAL_BINARY_RE.search(combined):
        dep_impact: Literal["none", "internal_only", "new_package_risk", "external_binary"] = "external_binary"
    elif unregistered_ext:
        dep_impact = "new_package_risk"
    elif affected_modules_set:
        dep_impact = "internal_only"
    else:
        dep_impact = "none"

    return SourceImpactAssessment(
        candidate_id=req.candidate_id,
        issue_number=req.issue_number,
        affected_modules=sorted(affected_modules_set),
        affected_files=sorted(affected_files_set),
        affected_symbols=sorted(affected_symbols_set),
        existing_related_tests=sorted(related_tests),
        existing_typing_tests=sorted(typing_tests),
        estimated_scope=scope,
        dependency_impact=dep_impact,
        independent_baseline_implementable=(dep_impact != "new_package_risk"),
    )


def determine_feature_scope(
    req: RequirementAnalysis,
    bundle: VerifiedCandidateBundle,
) -> tuple[FeatureScope, list[str]]:
    """Evaluate feature-development eligibility separately from technical feasibility."""
    notes: list[str] = []
    lower_labels = {lbl.strip().lower() for lbl in req.labels}
    combined = f"{req.original_title}\n{req.original_description}"
    low_title = req.original_title.lower()

    if lower_labels & {"bug", "defect", "regression", "crash"}:
        return "bug_fix", ["Issue carries defect/bug label."]

    if lower_labels & {"docs", "documentation"} and not (
        req.requested_envvars or req.requested_parameters or req.requested_placeholders
    ):
        return "documentation", ["Issue carries documentation label without runtime API extension signals."]
    if any(w in low_title for w in ("glossary", "reference docs", "documentation")) and not req.requested_parameters:
        return "documentation", ["Title describes documentation update."]

    if (lower_labels & {"maintenance", "chore", "ci", "cleanup", "refactor"}) or any(
        pat.search(low_title) for pat in _MAINT_TITLE_PATTERNS
    ):
        return "maintenance", ["Request targets test harness, CI workflow, or internal refactoring."]

    primary_orig = bundle.source_provenances[0].original_category if bundle.source_provenances else "ambiguous"
    if _DEFECT_BORDERLINE_RE.search(combined):
        notes.append(
            "Issue text mixes enhancement phrasing with defective-behavior phrasing (bug-vs-feature borderline)."
        )
        return "uncertain", notes

    if primary_orig == "feature_request":
        return "new_feature", notes
    if primary_orig == "enhancement":
        return "enhancement", notes

    if req.requested_parameters or req.requested_envvars or req.requested_apis or req.requested_placeholders:
        if any(w in low_title for w in ("allow", "add", "support", "hide", "hiding", "substitut", "format", "include")):
            notes.append("Extracted concrete API extension from review-required demand input.")
            return "enhancement", notes

    notes.append("Insufficient unambiguous feature-development intent signals.")
    return "uncertain", notes


def assess_feasibility(
    req: RequirementAnalysis,
    bundle: VerifiedCandidateBundle,
    repo_index: RepoIndex,
    facts: BaselineFacts,
    novelty: NoveltyAssessment,
    impact: SourceImpactAssessment,
    *,
    baseline_head_sha: str,
) -> FeasibilityAssessment:
    """Assess static feasibility, compatibility risks, dependencies, and testability."""
    combined = f"{req.original_title}\n{req.original_description}"
    risks: list[CompatibilityRisk] = []
    platform_constraints: list[str] = []
    uncertainties = list(novelty.uncertainties)

    feature_scope, scope_notes = determine_feature_scope(req, bundle)
    uncertainties.extend(scope_notes)

    # 1. Structured invariant, docstring constraint, & breaking API contract checks
    for ev in novelty.evidence:
        if ev.evidence_type == "test_assertion":
            risks.append(
                CompatibilityRisk(
                    risk_category="existing_test_invariant",
                    severity="high",
                    file_path=ev.file_path,
                    line_number=ev.line_start,
                    affected_symbol_or_test=ev.file_path,
                    description=f"Requested behavior touches existing asserted invariant: {ev.snippet_summary}",
                )
            )
        elif ev.is_docstring_constraint:
            risks.append(
                CompatibilityRisk(
                    risk_category="public_api_contract",
                    severity="high",
                    file_path=ev.file_path,
                    line_number=ev.line_start,
                    affected_symbol_or_test=ev.constraint_subject or ev.symbol_name or ev.file_path,
                    description=ev.observed_behavior or ev.snippet_summary,
                )
            )
        elif ev.relationship_to_request == "contradicts_request":
            risks.append(
                CompatibilityRisk(
                    risk_category="public_api_contract",
                    severity="high",
                    file_path=ev.file_path,
                    line_number=ev.line_start,
                    affected_symbol_or_test=ev.symbol_name or ev.file_path,
                    description=(
                        f"Proposed parameter/API change modifies or replaces existing contract: {ev.snippet_summary}"
                    ),
                )
            )

    # 2. Scope ambiguity, unresolved design choices, & broad design risk
    if feature_scope == "uncertain" and _DEFECT_BORDERLINE_RE.search(combined):
        risks.append(
            CompatibilityRisk(
                risk_category="scope_ambiguity",
                severity="medium",
                affected_symbol_or_test=req.requested_apis[0] if req.requested_apis else "target_api",
                description="Ambiguous defect-vs-enhancement framing requires maintainer scope confirmation.",
            )
        )

    if req.unresolved_design_choices:
        risks.append(
            CompatibilityRisk(
                risk_category="scope_ambiguity",
                severity="medium",
                affected_symbol_or_test=req.requested_apis[0] if req.requested_apis else "target_api",
                description=(
                    f"Unresolved API placement or naming alternatives remain open: {req.unresolved_design_choices[0]}"
                ),
            )
        )

    if _BROAD_DESIGN_RE.search(combined) and len(req.behaviors) > 0:
        risks.append(
            CompatibilityRisk(
                risk_category="behavioral_default_change",
                severity="high",
                affected_symbol_or_test="output/formatting",
                description=(
                    "Proposes broad theming, palette, or default behavioral changes whose exact public API "
                    "and default-output compatibility with snapshot tests are not yet fixed."
                ),
            )
        )

    # 3. External binary & platform constraints
    requires_binary = bool(_EXTERNAL_BINARY_RE.search(combined))
    if requires_binary:
        platform_constraints.append(
            "Depends on external CLI tool / OS binary behavior that varies across POSIX and Windows."
        )
        risks.append(
            CompatibilityRisk(
                risk_category="platform_portability",
                severity="high",
                affected_symbol_or_test="external_binary",
                description="Invoking an external OS binary may not be portable on Windows or minimal containers.",
            )
        )

    # 4. Generic external Python package & baseline Python version checks
    unregistered_ext = _detect_unregistered_external_packages(req, repo_index)
    if unregistered_ext:
        uncertainties.append(
            f"References third-party package(s) {unregistered_ext} not in baseline dependencies; "
            "solution must avoid undeclared dependencies or use standard protocols."
        )
        risks.append(
            CompatibilityRisk(
                risk_category="dependency_or_python_version",
                severity="medium",
                affected_symbol_or_test=", ".join(unregistered_ext),
                description=f"Proposes/references unregistered package(s): {unregistered_ext}.",
            )
        )

    baseline_min_py = _parse_minor_version(repo_index.config.requires_python)
    if baseline_min_py is not None:
        for py_match in _PY_VERSION_RE.finditer(combined):
            req_py = _parse_minor_version(py_match.group(1))
            if not req_py or req_py <= baseline_min_py:
                continue
            prefix_ctx = combined[max(0, py_match.start() - 40) : py_match.start()]
            window = combined[max(0, py_match.start() - 60) : min(len(combined), py_match.end() + 60)]
            if _PY_VERSION_ENV_HEADER_RE.search(prefix_ctx):
                continue
            if _PY_VERSION_FEATURE_CUE_RE.search(window):
                risks.append(
                    CompatibilityRisk(
                        risk_category="dependency_or_python_version",
                        severity="medium",
                        affected_symbol_or_test="requires-python",
                        description=(
                            f"References Python {py_match.group(1)} feature/behavior while baseline declares requires-python '{repo_index.config.requires_python}'."
                        ),
                    )
                )

    if any(lbl in {"windows", "macos", "posix"} for lbl in {l.lower() for l in req.labels}):
        platform_constraints.append(f"Platform-scoped issue labels present: {req.labels}.")

    # 5. Requirement clarity & testability (recognized APIs NEVER cancel ambiguity/uncertainty penalties)
    clarity = 0.20
    if len(req.original_title.strip()) >= 12:
        clarity += 0.20
    if len(req.original_description.strip()) >= 80:
        clarity += 0.20
    if (
        req.requested_apis
        or req.requested_parameters
        or req.requested_envvars
        or req.requested_placeholders
    ):
        clarity += 0.20
    if req.explicit_constraints or req.behaviors:
        clarity += 0.10
    if req.ambiguous_requirements or req.unresolved_design_choices:
        clarity -= 0.20
    elif req.uncertainties:
        clarity -= 0.10
    clarity = round(max(0.0, min(1.0, clarity)), 2)

    if req.original_title.upper().startswith("WIP") or not req.original_description.strip():
        clarity = min(clarity, 0.45)

    is_offline_testable = bool(
        (
            req.requested_apis
            or req.requested_parameters
            or req.requested_envvars
            or req.requested_placeholders
        )
        and not unregistered_ext
    )
    testability = TestabilityAssessment(
        is_offline_testable=is_offline_testable,
        requires_external_binary=requires_binary,
        requires_platform_specific_guards=bool(platform_constraints),
        external_dependencies_detected=unregistered_ext,
        related_test_files=impact.existing_related_tests[:10],
        notes=[
            "Static testability estimate based on standard unit/CLI runner isolation without live network calls."
        ],
    )

    # 6. Derive static FeasibilityStatus conservatively
    high_risks = [r for r in risks if r.severity == "high"]
    if novelty.novelty_status == "uncertain" or clarity < 0.50:
        feasibility_status: FeasibilityStatus = "uncertain"
        score = 0.35
        rationale = (
            "Static feasibility is uncertain due to limited baseline evidence clarity, "
            "WIP status, or unresolved requirement contract."
        )
    elif impact.dependency_impact == "external_binary" and high_risks:
        feasibility_status = "conditional"
        score = 0.45
        rationale = (
            "Conditionally feasible only if decoupled from external OS binaries and specified cleanly for cross-platform tests."
        )
    elif high_risks or risks or feature_scope == "uncertain":
        feasibility_status = "conditional"
        score = 0.55 if high_risks else 0.65
        rationale = (
            "Potentially implementable at baseline, conditional on resolving identified compatibility, "
            "test-invariant, or design-ambiguity risks."
        )
    elif is_offline_testable and clarity >= 0.70 and not high_risks:
        feasibility_status = "feasible"
        score = 0.85
        rationale = (
            "Self-contained within indexed baseline modules with clear public API hook, zero new dependencies, "
            "and direct offline testability."
        )
    else:
        feasibility_status = "uncertain"
        score = 0.45
        rationale = "Insufficient static evidence to confirm clean baseline feasibility."

    return FeasibilityAssessment(
        candidate_id=req.candidate_id,
        issue_number=req.issue_number,
        baseline_head_sha=baseline_head_sha,
        feasibility_status=feasibility_status,
        feature_scope=feature_scope,
        requirement_clarity=clarity,
        assessment_score=score,
        platform_constraints=platform_constraints,
        compatibility_risks=risks,
        testability=testability,
        uncertainties=list(dict.fromkeys(uncertainties)),
        rationale=rationale,
    )


def decide_eligibility(
    req: RequirementAnalysis,
    novelty: NoveltyAssessment,
    feasibility: FeasibilityAssessment,
    impact: SourceImpactAssessment,
    diversity_profile: DiversityProfile,
) -> EligibilityDecision:
    """Apply strict Phase 3 eligibility rules without forcing a quota."""
    reasons: list[str] = []
    outcome: EligibilityOutcome
    refinement: str | None = None

    high_risks = [r for r in feasibility.compatibility_risks if r.severity == "high"]

    if novelty.novelty_status == "already_implemented":
        outcome = "excluded"
        reasons.append("excluded:already_implemented_at_baseline")
    elif feasibility.feasibility_status == "infeasible":
        outcome = "excluded"
        reasons.append("excluded:statically_infeasible")
    elif feasibility.feature_scope in {"bug_fix", "documentation", "maintenance"}:
        outcome = "excluded"
        reasons.append(f"excluded:non_feature_scope:{feasibility.feature_scope}")
    elif req.has_conflicting_snapshots:
        outcome = "review_required"
        reasons.append("review_required:conflicting_snapshot_records")
    elif novelty.novelty_status == "uncertain" or feasibility.feasibility_status == "uncertain":
        outcome = "review_required"
        reasons.append(
            f"review_required:uncertain_{novelty.novelty_status}_{feasibility.feasibility_status}"
        )
    elif novelty.novelty_status == "partially_implemented":
        outcome = "review_required"
        reasons.append("review_required:partially_implemented_requires_scope_isolation")
        refinement = (
            "Original requirement preserved; isolate and verify the missing sub-behavior "
            "before promoting to task generation."
        )
    elif feasibility.feasibility_status == "conditional" or high_risks:
        outcome = "review_required"
        reasons.append("review_required:conditional_or_compatibility_risks")
    elif feasibility.feature_scope not in {"new_feature", "enhancement"}:
        outcome = "review_required"
        reasons.append("review_required:ambiguous_feature_vs_defect_scope")
    elif (
        novelty.novelty_status == "novel"
        and feasibility.feasibility_status == "feasible"
        and feasibility.testability.is_offline_testable
        and feasibility.requirement_clarity >= 0.65
    ):
        outcome = "eligible"
        reasons.append("eligible:verified_provenance_novel_and_statically_feasible")
    else:
        outcome = "review_required"
        reasons.append("review_required:clarity_or_testability_gate_not_met")

    evidence_refs = [
        f"{e.file_path}:{e.line_start or '-'}:{e.evidence_type}"
        for e in novelty.evidence[:8]
    ]
    risk_strs = [
        f"{r.severity}:{r.risk_category}:{r.affected_symbol_or_test}"
        for r in feasibility.compatibility_risks
    ]

    return EligibilityDecision(
        candidate_id=req.candidate_id,
        issue_number=req.issue_number,
        url=req.url,
        original_title=req.original_title,
        baseline_head_sha=novelty.baseline_head_sha,
        outcome=outcome,
        novelty_status=novelty.novelty_status,
        feasibility_status=feasibility.feasibility_status,
        feature_scope=feasibility.feature_scope,
        proposed_scope_refinement=refinement,
        decision_reasons=reasons,
        source_evidence_refs=evidence_refs,
        relevant_tests=impact.existing_related_tests[:8],
        compatibility_risks=risk_strs,
        diversity_profile=diversity_profile,
        uncertainties=list(dict.fromkeys([*novelty.uncertainties, *feasibility.uncertainties])),
        source_provenances=req.source_provenances,
    )
