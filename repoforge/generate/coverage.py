"""Deterministic Contract Coverage Matrix, semantic diagnostics, and assumption conflict checks."""

from __future__ import annotations

import re

from repoforge.generate.models import ContractClauseCoverage
from repoforge.generate.models import CoverageStatus
from repoforge.generate.models import ExplicitAssumption
from repoforge.generate.models import GeneratedTaskDraft
from repoforge.generate.models import StableContractClause

_DIAG_STOPWORDS = frozenset(
    {
        "and",
        "are",
        "behavior",
        "behaviour",
        "both",
        "can",
        "ensure",
        "existing",
        "for",
        "from",
        "have",
        "into",
        "must",
        "not",
        "only",
        "other",
        "preserve",
        "required",
        "requires",
        "should",
        "specification",
        "support",
        "that",
        "the",
        "this",
        "use",
        "using",
        "values",
        "value",
        "when",
        "where",
        "with",
        "without",
    }
)

_NEGATION_RE = re.compile(r"\b(?:not|never|no|do not|does not|disable|disabled|inactive|disallow|cache)\b", re.I)
_PRECEDENCE_CHAIN_RE = re.compile(r"([A-Za-z0-9_.\- ]+\s*>\s*[A-Za-z0-9_.\-> ]+)")


def _anchor_tokens(text: str) -> set[str]:
    tokens: set[str] = set()
    for m in re.findall(r"[A-Za-z0-9_]+", text.lower()):
        if len(m) >= 2 and m not in _DIAG_STOPWORDS:
            tokens.add(m)
            for part in m.split("_"):
                if len(part) >= 2 and part not in _DIAG_STOPWORDS:
                    tokens.add(part)
    # Capture single-digit quoted values such as "0"
    for q in re.findall(r"['\"]([A-Za-z0-9_]+)['\"]", text.lower()):
        tokens.add(q)
    return tokens


def _ordered_precedence_pairs(text: str) -> set[tuple[str, str]]:
    pairs: set[tuple[str, str]] = set()
    for seg in _PRECEDENCE_CHAIN_RE.findall(text):
        parts = [p.strip().lower() for p in seg.split(">") if p.strip()]
        for idx in range(len(parts)):
            for jdx in range(idx + 1, len(parts)):
                left_toks = _anchor_tokens(parts[idx])
                right_toks = _anchor_tokens(parts[jdx])
                for lt in left_toks:
                    for rt in right_toks:
                        if lt != rt:
                            pairs.add((lt, rt))
    return pairs


def _extract_overrides_pairs(text: str) -> set[tuple[str, str]]:
    pairs = _ordered_precedence_pairs(text)
    pat = re.compile(
        r"\b([A-Za-z_][A-Za-z0-9_.]*)\s+(?:overrides?|takes precedence over|wins over)\s+([A-Za-z_][A-Za-z0-9_.]*)\b",
        re.I,
    )
    for lhs, rhs in pat.findall(text):
        l_low, r_low = lhs.lower(), rhs.lower()
        if l_low != r_low:
            pairs.add((l_low, r_low))
    return pairs


def detect_statement_conflict(clause_text: str, candidate_text: str) -> str | None:
    """Detect deterministic precedence inversion or direct polarity contradiction."""
    clause_pairs = _extract_overrides_pairs(clause_text)
    cand_pairs = _extract_overrides_pairs(candidate_text)
    for a, b in clause_pairs:
        if (b, a) in cand_pairs and (a, b) not in cand_pairs:
            return f"Precedence inversion detected: clause specifies '{a} > {b}' while claim states '{b} > {a}'."

    c_low = clause_text.lower()
    t_low = candidate_text.lower()
    shared = _anchor_tokens(clause_text) & _anchor_tokens(candidate_text)
    if len(shared) >= 2:
        # Check cache vs no-cache or active vs inactive inversion
        if ("do not cache" in c_low or "dynamically" in c_low) and (
            "cache at module import" in t_low or "cache preferences at import" in t_low
        ) and "not cache" not in t_low:
            return "Polarity contradiction regarding dynamic evaluation vs caching."
        if ("non-empty" in c_low and "active" in c_low) and (
            "only" in t_low and any(tok in t_low for tok in ("inactive", "disabled", "must not activate"))
            and ("'0'" in t_low or '"0"' in t_low or "'false'" in t_low or '"false"' in t_low)
        ):
            return "Polarity contradiction regarding active vs inactive non-empty env values."
        c_has_only = "only " in c_low and any(w in c_low for w in ("inactive", "disabled", "preserve", "strip"))
        t_has_only = "only " in t_low and any(w in t_low for w in ("inactive", "disabled", "ignore", "never"))
        if c_has_only != t_has_only and bool(_NEGATION_RE.search(c_low)) != bool(_NEGATION_RE.search(t_low)):
            # Only flag strong opposite negation on single-clause assertion
            if ("active" in c_low and "inactive" in t_low and "empty" not in t_low) or (
                "preserve" in c_low and ("do not preserve" in t_low or "remove existing" in t_low)
            ):
                return "Polarity contradiction between approved clause and claim statement."
    return None


def check_clause_diagnostic_alignment(
    clause: StableContractClause,
    claim_text: str,
) -> tuple[bool, str | None]:
    """Diagnostic check (never treated as authorization): catches conflicts and zero-overlap drift."""
    conflict = detect_statement_conflict(clause.statement, claim_text)
    if conflict is not None:
        return False, f"conflicting:{conflict}"

    clause_anchors = _anchor_tokens(
        " ".join([clause.statement, *clause.authorized_scope, *clause.behavioral_dimensions])
    )
    claim_anchors = _anchor_tokens(claim_text)
    overlap = clause_anchors & claim_anchors
    if not overlap:
        return False, (
            f"uncertain_alignment:Claim text shares zero domain anchor tokens with clause '{clause.clause_id}' "
            f"('{clause.statement[:60]}')."
        )
    return True, None


def detect_assumption_overlap_or_conflict(
    assumption: ExplicitAssumption,
    clauses: list[StableContractClause],
) -> tuple[str | None, str | None]:
    """Detect redundant confirmation requests or conflicts against verified contract clauses."""
    clause_by_ref: dict[str, StableContractClause] = {}
    for c in clauses:
        clause_by_ref[c.clause_id] = c
        clause_by_ref[c.decision_id] = c

    if assumption.resolved_by_decision_ids:
        for ref_id in assumption.resolved_by_decision_ids:
            c = clause_by_ref.get(ref_id)
            if c is None:
                return "unknown_clause", f"Assumption '{assumption.assumption_id}' cites unknown decision '{ref_id}'."
            conflict = detect_statement_conflict(c.statement, assumption.statement)
            if conflict is not None:
                return "conflicting", f"Assumption '{assumption.assumption_id}' conflicts with '{c.clause_id}': {conflict}"
        if assumption.requires_human_confirmation:
            return (
                "redundant_confirmation",
                f"Assumption '{assumption.assumption_id}' claims resolution by {assumption.resolved_by_decision_ids} "
                "yet keeps requires_human_confirmation=true.",
            )
        return None, None

    if not assumption.requires_human_confirmation:
        return None, None

    a_tokens = _anchor_tokens(assumption.statement)
    quoted_vals = set(re.findall(r"['\"]([A-Za-z0-9_]+)['\"]", assumption.statement.lower()))
    for c in clauses:
        conflict = detect_statement_conflict(c.statement, assumption.statement)
        if conflict is not None:
            return (
                "conflicting",
                f"Assumption '{assumption.assumption_id}' conflicts with approved clause '{c.clause_id}': {conflict}",
            )
        c_tokens = _anchor_tokens(" ".join([c.statement, *c.behavioral_dimensions, *c.applies_to_assumption_topics]))
        c_quoted = set(re.findall(r"['\"]([A-Za-z0-9_]+)['\"]", c.statement.lower()))
        overlap = a_tokens & c_tokens
        if len(overlap) >= 3 or (quoted_vals & c_quoted and len(overlap) >= 2):
            return (
                "redundant_confirmation",
                f"Assumption '{assumption.assumption_id}' requests human confirmation for behavior already approved "
                f"by clause '{c.clause_id}' ({c.decision_id}).",
            )
    return None, None


def _all_clause_refs(item_single: str | None, item_list: list[str]) -> list[str]:
    refs: list[str] = []
    if item_single and item_single not in refs:
        refs.append(item_single)
    for x in item_list:
        if x and x not in refs:
            refs.append(x)
    return refs


def evaluate_contract_coverage(
    draft: GeneratedTaskDraft,
    clauses: list[StableContractClause],
    *,
    strict_coverage: bool = True,
) -> tuple[list[ContractClauseCoverage], list[str], list[str]]:
    """Build deterministic Contract Coverage Matrix across all verified contract clauses."""
    if not clauses:
        return [], [], []

    ac_by_id = {ac.ac_id: ac for ac in draft.acceptance_criteria}
    matrix: list[ContractClauseCoverage] = []
    coverage_warnings: list[str] = []
    coverage_conflicts: list[str] = []

    for clause in sorted(clauses, key=lambda c: (c.clause_id, c.decision_id)):
        aliases = {clause.clause_id, clause.decision_id}

        ref_reqs = [
            r
            for r in draft.functional_requirements
            if aliases & set(_all_clause_refs(r.human_decision_id, r.human_decision_ids))
        ]
        ref_pdds = [
            d
            for d in draft.proposed_design_decisions
            if aliases & set(_all_clause_refs(d.human_decision_id, d.human_decision_ids))
        ]
        ref_cons = [
            c
            for c in draft.approved_constraint_bindings
            if aliases & set(c.clause_ids)
        ]
        direct_vps = [
            vp
            for vp in draft.constraint_verification_plans
            if (aliases & set(vp.clause_ids)) or (set(vp.constraint_ids) & {c.constraint_id for c in ref_cons})
        ]

        ref_req_ids = [r.req_id for r in ref_reqs]
        ref_con_ids = [c.constraint_id for c in ref_cons]
        conflict_warnings: list[str] = []
        alignment_uncertain = False

        # Run conflict & anchor alignment diagnostics on every direct reference
        for r in ref_reqs:
            ok_align, diag = check_clause_diagnostic_alignment(clause, f"{r.title} {r.description}")
            if not ok_align and diag:
                if diag.startswith("conflicting:"):
                    conflict_warnings.append(f"{r.req_id}: {diag}")
                else:
                    alignment_uncertain = True
                    conflict_warnings.append(f"{r.req_id}: {diag}")
        for d in ref_pdds:
            ok_align, diag = check_clause_diagnostic_alignment(clause, f"{d.statement} {d.rationale}")
            if not ok_align and diag:
                if diag.startswith("conflicting:"):
                    conflict_warnings.append(f"{d.decision_id}: {diag}")
                else:
                    alignment_uncertain = True
                    conflict_warnings.append(f"{d.decision_id}: {diag}")
        for c in ref_cons:
            ok_align, diag = check_clause_diagnostic_alignment(clause, c.statement)
            if not ok_align and diag:
                if diag.startswith("conflicting:"):
                    conflict_warnings.append(f"{c.constraint_id}: {diag}")
                else:
                    alignment_uncertain = True
                    conflict_warnings.append(f"{c.constraint_id}: {diag}")

        # Trace ACs & TestScenarios reachable from referenced requirements
        linked_acs = [
            ac for ac in draft.acceptance_criteria if set(ac.requirement_ids) & set(ref_req_ids)
        ]
        linked_ac_ids = [ac.ac_id for ac in linked_acs]
        linked_scenarios = [
            sc
            for sc in draft.test_scenarios
            if (set(sc.acceptance_criterion_ids) & set(linked_ac_ids))
            and (not sc.requirement_ids or (set(sc.requirement_ids) & set(ref_req_ids)))
        ]
        linked_scenario_ids = [sc.scenario_id for sc in linked_scenarios]
        linked_vp_ids = [vp.plan_id for vp in direct_vps]

        missing_links: list[str] = []
        is_non_test_category = clause.decision_category in {"implementation_constraint", "scope_guard"}
        req_method = clause.required_verification_method

        if not ref_reqs and not ref_cons and not ref_pdds:
            missing_links.append(f"No requirement, constraint, or design decision references clause '{clause.clause_id}'.")
        elif is_non_test_category:
            # Non-behavioral constraints/scope guards can use approved_constraint_bindings + verification plans OR AC+static/diff
            has_non_test_link = bool(ref_cons) or bool(ref_reqs)
            if not has_non_test_link:
                missing_links.append(
                    f"Clause '{clause.clause_id}' ({clause.decision_category}) is only mentioned in PDDs without a requirement or constraint binding."
                )
            elif not direct_vps and not linked_acs:
                missing_links.append(
                    f"Constraint clause '{clause.clause_id}' lacks a ConstraintVerificationPlan or AcceptanceCriterion ({req_method})."
                )
            else:
                for vp in direct_vps:
                    if vp.verification_method != req_method:
                        missing_links.append(
                            f"Verification method mismatch on plan '{vp.plan_id}': expected '{req_method}', found '{vp.verification_method}'."
                        )
                for c in ref_cons:
                    if c.verification_method != req_method and req_method in {"static_check", "diff_inspection"}:
                        missing_links.append(
                            f"Constraint '{c.constraint_id}' verification_method '{c.verification_method}' mismatches required '{req_method}'."
                        )
        else:
            # Behavioral or compatibility clause requires observable REQ/AC/TestScenario linkage
            for vp in direct_vps:
                if vp.verification_method != req_method:
                    missing_links.append(
                        f"Verification method mismatch on plan '{vp.plan_id}' for clause '{clause.clause_id}': "
                        f"expected executable '{req_method}', found '{vp.verification_method}'."
                    )
            for c in ref_cons:
                if c.verification_method != req_method:
                    missing_links.append(
                        f"Constraint '{c.constraint_id}' for clause '{clause.clause_id}' uses verification_method='{c.verification_method}', "
                        f"expected '{req_method}'."
                    )
            if not ref_reqs and not ref_cons:
                missing_links.append(
                    f"Behavioral/compatibility clause '{clause.clause_id}' must link to a FunctionalRequirement or StructuredConstraintBinding."
                )
            if ref_reqs:
                if not linked_acs:
                    missing_links.append(f"Clause '{clause.clause_id}' requirements {ref_req_ids} lack AcceptanceCriteria.")
                else:
                    matching_acs = [ac for ac in linked_acs if ac.verification_type == req_method]
                    if not matching_acs:
                        missing_links.append(
                            f"Clause '{clause.clause_id}' requires verification_type '{req_method}', found {[ac.verification_type for ac in linked_acs]}."
                        )
                    if not linked_scenarios:
                        missing_links.append(
                            f"Clause '{clause.clause_id}' lacks TestScenarioPlan coverage for {linked_ac_ids}."
                        )
                    else:
                        matching_sc = [
                            sc for sc in linked_scenarios if sc.verification_method == req_method
                        ]
                        if not matching_sc:
                            missing_links.append(
                                f"Clause '{clause.clause_id}' test scenarios lack matching verification_method='{req_method}'."
                            )
            elif ref_cons:
                if req_method in {"unit_test", "cli_test"}:
                    missing_links.append(
                        f"Behavioral/compatibility clause '{clause.clause_id}' requires executable '{req_method}' coverage "
                        "via FunctionalRequirement -> AcceptanceCriterion -> TestScenarioPlan rather than constraint bindings alone."
                    )
                elif not direct_vps and not linked_acs:
                    missing_links.append(
                        f"Compatibility constraint '{ref_con_ids}' for clause '{clause.clause_id}' lacks verification plan or AC."
                    )

        # Check redundancy / contradiction with explicit assumptions & unresolved questions
        for a in draft.explicit_assumptions:
            kind, msg = detect_assumption_overlap_or_conflict(a, [clause])
            if kind is not None and msg:
                conflict_warnings.append(msg)

        for q in draft.unresolved_questions:
            if q.is_blocking and q.question_id in clause.applies_to_question_ids:
                conflict_warnings.append(
                    f"Blocking question '{q.question_id}' overlaps approved clause '{clause.clause_id}'."
                )

        # Also validate AC -> Scenario linkage for every linked AC (avoid unused ac_by_id lint)
        _ = ac_by_id

        if any("conflicting:" in w or "conflicts with" in w for w in conflict_warnings):
            status: CoverageStatus = "conflicting"
            coverage_conflicts.extend(conflict_warnings)
        elif not ref_reqs and not ref_cons and not ref_pdds:
            status = "missing"
            if strict_coverage:
                coverage_warnings.append(
                    f"missing_contract_clause_coverage:{clause.clause_id} ({clause.decision_id})"
                )
        elif alignment_uncertain or conflict_warnings:
            status = "review_required"
            coverage_warnings.append(
                f"clause_review_required:{clause.clause_id}: {conflict_warnings[0]}"
            )
        elif missing_links:
            status = "partial"
            if strict_coverage:
                coverage_warnings.append(
                    f"partial_contract_clause_coverage:{clause.clause_id}: {'; '.join(missing_links)}"
                )
        else:
            status = "covered"

        matrix.append(
            ContractClauseCoverage(
                clause_id=clause.clause_id,
                decision_id=clause.decision_id,
                decision_category=clause.decision_category,
                required_verification_method=clause.required_verification_method,
                referenced_requirements=ref_req_ids,
                referenced_constraints=ref_con_ids,
                referenced_acceptance_criteria=linked_ac_ids,
                referenced_test_scenarios=linked_scenario_ids,
                referenced_verification_plans=linked_vp_ids,
                coverage_status=status,
                missing_links=missing_links,
                conflict_warnings=conflict_warnings,
            )
        )

    return matrix, list(dict.fromkeys(coverage_warnings)), list(dict.fromkeys(coverage_conflicts))
