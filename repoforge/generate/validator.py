"""Deterministic validation of AI-generated task drafts against baseline, provenance, and Stable Behavioral Contracts."""

from __future__ import annotations

import hashlib
from pathlib import Path
import re
from typing import Any

from pydantic import ValidationError

from repoforge.generate.coverage import check_clause_diagnostic_alignment
from repoforge.generate.coverage import detect_assumption_overlap_or_conflict
from repoforge.generate.coverage import evaluate_contract_coverage
from repoforge.generate.models import SPEC_REVISION
from repoforge.generate.models import GeneratedTaskDraft
from repoforge.generate.models import GenerationContextBundle
from repoforge.generate.models import StableContractClause
from repoforge.generate.models import TaskValidationReport
from repoforge.generate.models import ValidationCheckItem
from repoforge.generate.provenance import VerifiedGenerationInputs

_BUG_SCOPE_RE = re.compile(
    r"^\s*(?:fix|bug|crash|regression|repair)\b",
    re.I,
)
_DIFF_PATCH_RE = re.compile(
    r"(?:^|\n)(?:---\s+a/|\+\+\+\s+b/|@@\s+-\d+,\d+\s+\+\d+,\d+\s+@@|```diff\b)",
)
_CODE_BLOCK_RE = re.compile(r"```(?:python)?\s*(.*?)```", re.S | re.I)
_IMPL_BLOCK_RE = re.compile(
    r"\b(?:def\s+[A-Za-z_][A-Za-z0-9_]*\s*\(|class\s+[A-Za-z_][A-Za-z0-9_]*\s*[:(])"
)
_NON_PRESCRIPTION_RE = re.compile(
    r"\b(?:without\s+prescrib(?:ing|e)|do\s+not\s+prescrib(?:ing|e)|not\s+prescrib(?:ing|e)|without\s+mandating)\b"
    r"[^.\n]{0,80}\b(?:internal|implementation|location|solution)\b",
    re.I,
)
_INDIRECT_CALLER_EXCLUDE_RE = re.compile(
    r"do\s+not\s+introduce\s+[^.\n]{0,80}\bchanges\s+to\s+indirect\s+callers\s*(?:\(([^)]+)\))?",
    re.I,
)


def _norm_ws(text: str) -> str:
    return " ".join(text.split()).lower()


def _has_patch_or_solution_leak(text: str) -> bool:
    if _DIFF_PATCH_RE.search(text):
        return True
    for block in _CODE_BLOCK_RE.findall(text):
        lines = [ln for ln in block.splitlines() if ln.strip()]
        if len(lines) > 6 and _IMPL_BLOCK_RE.search(block):
            return True
        if any(ln.lstrip().startswith(("diff --git", "+++ ", "--- ")) for ln in lines):
            return True
    return False


def _collect_refs(single_id: str | None, multi_ids: list[str]) -> list[str]:
    out: list[str] = []
    if single_id and single_id not in out:
        out.append(single_id)
    for item in multi_ids:
        if item and item not in out:
            out.append(item)
    return out


def validate_generated_draft(
    raw_payload: dict[str, Any],
    *,
    verified: VerifiedGenerationInputs,
    context: GenerationContextBundle,
    task_id: str,
    generation_id: str,
) -> tuple[GeneratedTaskDraft | None, TaskValidationReport]:
    """Validate schema, traceability, evidence connectivity, provenance, and contract coverage."""
    checks: list[ValidationCheckItem] = []
    errors: list[str] = []
    warnings: list[str] = []

    # 1. Strict schema validation (extra="forbid" prevents self-injected status/approval fields)
    try:
        draft = GeneratedTaskDraft.model_validate(raw_payload)
        checks.append(
            ValidationCheckItem(
                check_name="strict_schema_validation",
                passed=True,
                severity="info",
                detail="Payload matches GeneratedTaskDraft schema with no forbidden extra fields.",
            )
        )
    except ValidationError as exc:
        err_msg = f"Generated draft failed strict schema validation: {exc}"
        errors.append(err_msg)
        checks.append(
            ValidationCheckItem(
                check_name="strict_schema_validation",
                passed=False,
                severity="error",
                detail=err_msg,
            )
        )
        report = TaskValidationReport(
            task_id=task_id,
            generation_id=generation_id,
            candidate_id=verified.candidate_id,
            baseline_head_sha=verified.baseline_head_sha,
            structural_valid=False,
            reference_valid=False,
            excerpt_integrity_valid=False,
            scope_valid=False,
            structural_traceability_valid=False,
            human_authorization_valid=False,
            planned_verification_valid=False,
            errors=errors,
            checks=checks,
            final_disposition="rejected",
            disposition_reasons=["rejected:invalid_draft_schema"],
        )
        return None, report

    # 2. Structural ID uniqueness & Requirement -> AcceptanceCriterion -> TestScenario / VerificationPlan traceability
    structural_ok = True
    traceability_ok = True
    planned_verification_ok = True

    if not draft.functional_requirements:
        structural_ok = False
        traceability_ok = False
        errors.append("functional_requirements must be non-empty.")
    if not draft.acceptance_criteria:
        structural_ok = False
        traceability_ok = False
        errors.append("acceptance_criteria must be non-empty.")
    if not draft.non_goals:
        structural_ok = False
        errors.append("non_goals must be non-empty.")

    req_ids = [r.req_id for r in draft.functional_requirements]
    if len(req_ids) != len(set(req_ids)):
        structural_ok = False
        traceability_ok = False
        errors.append("Duplicate req_id detected in functional_requirements.")
    req_id_set = set(req_ids)

    ac_ids = [ac.ac_id for ac in draft.acceptance_criteria]
    if len(ac_ids) != len(set(ac_ids)):
        structural_ok = False
        traceability_ok = False
        errors.append("Duplicate ac_id detected in acceptance_criteria.")
    ac_by_id = {ac.ac_id: ac for ac in draft.acceptance_criteria}

    con_ids = [c.constraint_id for c in draft.approved_constraint_bindings]
    if len(con_ids) != len(set(con_ids)):
        structural_ok = False
        errors.append("Duplicate constraint_id detected in approved_constraint_bindings.")
    con_id_set = set(con_ids)

    vp_ids = [vp.plan_id for vp in draft.constraint_verification_plans]
    if len(vp_ids) != len(set(vp_ids)):
        structural_ok = False
        errors.append("Duplicate plan_id detected in constraint_verification_plans.")

    covered_reqs: set[str] = set()
    for ac in draft.acceptance_criteria:
        if not ac.requirement_ids:
            structural_ok = False
            traceability_ok = False
            errors.append(f"Acceptance criterion '{ac.ac_id}' has empty requirement_ids.")
        for rid in ac.requirement_ids:
            if rid not in req_id_set:
                structural_ok = False
                traceability_ok = False
                errors.append(
                    f"Orphan requirement reference '{rid}' in acceptance criterion '{ac.ac_id}'."
                )
            else:
                covered_reqs.add(rid)

    uncovered = sorted(req_id_set - covered_reqs)
    if uncovered:
        structural_ok = False
        traceability_ok = False
        errors.append(
            f"Functional requirements missing acceptance-criteria coverage: {uncovered}."
        )

    scen_ids = [sc.scenario_id for sc in draft.test_scenarios]
    if len(scen_ids) != len(set(scen_ids)):
        structural_ok = False
        traceability_ok = False
        errors.append("Duplicate scenario_id detected in test_scenarios.")

    covered_acs_by_scenarios: set[str] = set()
    for sc in draft.test_scenarios:
        if not sc.requirement_ids or not sc.acceptance_criterion_ids:
            traceability_ok = False
            errors.append(
                f"TestScenarioPlan '{sc.scenario_id}' must link non-empty requirement_ids and acceptance_criterion_ids."
            )
        for rid in sc.requirement_ids:
            if rid not in req_id_set:
                structural_ok = False
                traceability_ok = False
                errors.append(f"Scenario '{sc.scenario_id}' references unknown req_id '{rid}'.")
        for aid in sc.acceptance_criterion_ids:
            if aid not in ac_by_id:
                structural_ok = False
                traceability_ok = False
                errors.append(f"Scenario '{sc.scenario_id}' references unknown ac_id '{aid}'.")
            else:
                covered_acs_by_scenarios.add(aid)

        # Verify scenario <-> AC requirement consistency
        if sc.acceptance_criterion_ids and all(aid in ac_by_id for aid in sc.acceptance_criterion_ids):
            union_ac_reqs = {
                rid
                for aid in sc.acceptance_criterion_ids
                for rid in ac_by_id[aid].requirement_ids
            }
            if not set(sc.requirement_ids).issubset(union_ac_reqs):
                structural_ok = False
                traceability_ok = False
                errors.append(
                    f"Scenario '{sc.scenario_id}' requirement_ids {sc.requirement_ids} are inconsistent with linked "
                    f"acceptance criterion requirements {sorted(union_ac_reqs)}."
                )
            # Flag verification method incompatibility on behavioral ACs
            ac_methods = {ac_by_id[aid].verification_type for aid in sc.acceptance_criterion_ids}
            if sc.verification_method in {"static_check", "diff_inspection"} and ac_methods & {"unit_test", "cli_test"}:
                planned_verification_ok = False
                warnings.append(
                    f"Scenario '{sc.scenario_id}' uses '{sc.verification_method}' for test-backed ACs {sorted(ac_methods)}."
                )

    for vp in draft.constraint_verification_plans:
        for cid in vp.constraint_ids:
            if cid not in con_id_set:
                structural_ok = False
                traceability_ok = False
                errors.append(
                    f"ConstraintVerificationPlan '{vp.plan_id}' references unknown constraint_id '{cid}'."
                )

    testable_acs = [
        ac.ac_id for ac in draft.acceptance_criteria if ac.verification_type in {"unit_test", "cli_test"}
    ]
    uncovered_testable_acs = sorted(set(testable_acs) - covered_acs_by_scenarios)
    if uncovered_testable_acs:
        planned_verification_ok = False
        warnings.append(
            f"Testable acceptance criteria lack TestScenarioPlan coverage: {uncovered_testable_acs}."
        )
    if testable_acs and not draft.test_scenarios:
        planned_verification_ok = False
        warnings.append(
            "Empty test_scenarios list cannot receive automatic approval when behavioral testing is required."
        )

    checks.append(
        ValidationCheckItem(
            check_name="requirement_criteria_traceability",
            passed=structural_ok and traceability_ok,
            severity="info" if (structural_ok and traceability_ok) else "error",
            detail=(
                "Unique IDs and Requirement -> AC -> Scenario structural traceability verified."
                if (structural_ok and traceability_ok)
                else "; ".join(errors)
            ),
        )
    )

    # 3. Evidence reference integrity, connectivity, tracked paths, line bounds, symbols, & excerpt hashes
    reference_ok = True
    excerpt_ok = True
    ev_by_id = {e.evidence_id: e for e in context.evidence_items}
    modules_by_path = {m.relative_path: m for m in verified.repo_index.modules}
    tests_by_path = {t.relative_path: t for t in verified.repo_index.tests}

    connected_evidence_ids: set[str] = set()
    for eid in draft.evidence_ids_used:
        if eid not in ev_by_id:
            reference_ok = False
            errors.append(f"Fabricated evidence ID '{eid}' in evidence_ids_used.")
    for req in draft.functional_requirements:
        for eid in req.source_evidence_ids:
            if eid not in ev_by_id:
                reference_ok = False
                errors.append(f"Fabricated evidence ID '{eid}' in requirement '{req.req_id}'.")
            else:
                connected_evidence_ids.add(eid)
    for ac in draft.acceptance_criteria:
        for eid in ac.evidence_ids:
            if eid not in ev_by_id:
                reference_ok = False
                errors.append(f"Fabricated evidence ID '{eid}' in acceptance criterion '{ac.ac_id}'.")
            else:
                connected_evidence_ids.add(eid)
    for con in draft.approved_constraint_bindings:
        for eid in con.evidence_ids:
            if eid not in ev_by_id:
                reference_ok = False
                errors.append(f"Fabricated evidence ID '{eid}' in constraint '{con.constraint_id}'.")
            else:
                connected_evidence_ids.add(eid)

    for ev in context.evidence_items:
        if ev.excerpt_fingerprint is not None:
            recomputed = hashlib.sha256(ev.excerpt.encode("utf-8")).hexdigest()
            if recomputed != ev.excerpt_fingerprint:
                excerpt_ok = False
                errors.append(
                    f"Excerpt fingerprint mismatch for '{ev.evidence_id}' ({ev.file_path})."
                )
        else:
            excerpt_ok = False
            errors.append(f"Missing excerpt_fingerprint for '{ev.evidence_id}'.")

    for rfs in draft.relevant_files_and_symbols:
        if rfs.evidence_id not in ev_by_id:
            reference_ok = False
            errors.append(
                f"RelevantFileSymbol '{rfs.file_path}' cites unknown evidence_id '{rfs.evidence_id}'."
            )
        else:
            connected_evidence_ids.add(rfs.evidence_id)
        p = rfs.file_path.replace("\\", "/")
        if p.startswith("/") or ".." in p.split("/"):
            reference_ok = False
            errors.append(f"Unsafe non-relative file path cited: '{rfs.file_path}'.")
            continue
        if p in modules_by_path:
            mod = modules_by_path[p]
            if rfs.line_start < 1 or rfs.line_end < rfs.line_start or rfs.line_end > mod.line_count:
                reference_ok = False
                errors.append(
                    f"Out-of-range line span {rfs.line_start}..{rfs.line_end} for '{p}' (lines={mod.line_count})."
                )
            if rfs.symbol_name:
                known_syms = {s.name for s in mod.symbols} | {s.qualname for s in mod.symbols}
                short_sym = rfs.symbol_name.split(".")[-1]
                if (
                    rfs.symbol_name not in known_syms
                    and short_sym not in {s.name for s in mod.symbols}
                ):
                    reference_ok = False
                    errors.append(
                        f"Fabricated symbol '{rfs.symbol_name}' cited for module '{p}'."
                    )
        elif p in tests_by_path:
            if rfs.line_start < 1 or rfs.line_end < rfs.line_start:
                reference_ok = False
                errors.append(f"Invalid line span {rfs.line_start}..{rfs.line_end} for test '{p}'.")
        else:
            reference_ok = False
            errors.append(
                f"Cited file '{rfs.file_path}' is not an indexed tracked source or test file."
            )
        if rfs.evidence_id in ev_by_id and ev_by_id[rfs.evidence_id].file_path != p:
            reference_ok = False
            errors.append(
                f"RelevantFileSymbol '{p}' does not match file path of evidence '{rfs.evidence_id}'."
            )

    declared_evidence_ids = set(draft.evidence_ids_used)
    unconnected_evidence = sorted(declared_evidence_ids - connected_evidence_ids)
    if unconnected_evidence:
        warnings.append(
            f"evidence_ids_used contains unconnected declarations not linked to any claim: {unconnected_evidence}."
        )
    missing_declared = sorted(connected_evidence_ids - declared_evidence_ids)
    if declared_evidence_ids and missing_declared:
        warnings.append(
            f"evidence_ids_used omits claim-connected evidence IDs: {missing_declared}."
        )

    checks.append(
        ValidationCheckItem(
            check_name="reference_and_path_grounding",
            passed=reference_ok,
            severity="info" if reference_ok else "error",
            detail=(
                "All cited evidence IDs, paths, line bounds, and symbols verified."
                if reference_ok
                else "Fabricated or unsafe references detected."
            ),
        )
    )
    checks.append(
        ValidationCheckItem(
            check_name="evidence_connectivity",
            passed=not bool(unconnected_evidence),
            severity="info" if not unconnected_evidence else "warning",
            detail=(
                "All declared evidence_ids_used connect to claims."
                if not unconnected_evidence
                else f"Unconnected evidence_ids_used entries: {unconnected_evidence}"
            ),
        )
    )
    checks.append(
        ValidationCheckItem(
            check_name="excerpt_content_integrity",
            passed=excerpt_ok,
            severity="info" if excerpt_ok else "error",
            detail="All evidence excerpt SHA-256 fingerprints match." if excerpt_ok else "Excerpt integrity failure.",
        )
    )

    # 4. Provenance, Human Approval Binding (v1.2.0 clause-based & legacy positional), and Semantic Review
    issue_norm = _norm_ws(f"{context.original_issue_title}\n{context.original_issue_body}")
    clause_by_ref: dict[str, StableContractClause] = {}
    for cl in context.stable_contract_clauses:
        clause_by_ref[cl.clause_id] = cl
        clause_by_ref[cl.decision_id] = cl

    known_repo_idents: set[str] = set()
    internal_location_idents: set[str] = set()
    for mod in verified.repo_index.modules:
        mod_low = mod.module_name.lower()
        stem_low = Path(mod.relative_path).stem.lower()
        known_repo_idents.add(mod_low)
        if stem_low and stem_low != "__init__":
            known_repo_idents.add(stem_low)
            internal_location_idents.add(stem_low)
        for seg in mod_low.split("."):
            if seg and seg != "__init__" and len(seg) > 2:
                internal_location_idents.add(seg)
        internal_location_idents.add(mod_low)
        for sym in mod.symbols:
            known_repo_idents.add(sym.name.lower())
            known_repo_idents.add(sym.qualname.lower())
            if len(sym.name) > 3:
                internal_location_idents.add(sym.name.lower())
            internal_location_idents.add(sym.qualname.lower())
    for ev in context.evidence_items:
        if ev.symbol_name:
            known_repo_idents.add(ev.symbol_name.lower())
            known_repo_idents.add(ev.symbol_name.split(".")[-1].lower())
        ev_stem = Path(ev.file_path).stem.lower()
        if ev_stem and ev_stem != "__init__":
            internal_location_idents.add(ev_stem)

    human_auth_ok = True

    def _validate_clause_refs_for_item(
        *,
        item_label: str,
        ref_ids: list[str],
        legacy_req_targets: list[str],
        require_non_empty_for_human_claim: bool,
        claim_text: str,
        allow_scope_guard: bool,
        check_implementation_claims: bool = False,
    ) -> None:
        nonlocal reference_ok, human_auth_ok
        if require_non_empty_for_human_claim and not ref_ids:
            reference_ok = False
            human_auth_ok = False
            errors.append(
                f"{item_label} claims human approval without matching verified contract clause reference."
            )
            return
        resolved_clauses: list[StableContractClause] = []
        for ref_id in ref_ids:
            clause = clause_by_ref.get(ref_id)
            if clause is None:
                reference_ok = False
                human_auth_ok = False
                errors.append(
                    f"{item_label} references unknown human_decision/clause ID '{ref_id}'."
                )
                continue
            if clause.specification_revision != SPEC_REVISION:
                reference_ok = False
                human_auth_ok = False
                errors.append(
                    f"Clause '{clause.clause_id}' specification_revision '{clause.specification_revision}' mismatches '{SPEC_REVISION}'."
                )
                continue
            resolved_clauses.append(clause)
            if clause.is_legacy_positional:
                # Strict legacy positional authorization (never broadened under v1.2.0)
                if not legacy_req_targets or not set(legacy_req_targets).issubset(
                    set(clause.applies_to_requirement_ids)
                ):
                    reference_ok = False
                    human_auth_ok = False
                    errors.append(
                        f"{item_label} cannot claim human approval '{ref_id}' outside applies_to_requirement_ids."
                    )
                    continue
            else:
                if clause.decision_category == "scope_guard" and not allow_scope_guard:
                    warnings.append(
                        f"{item_label} binds scope_guard clause '{clause.clause_id}' on a FunctionalRequirement rather than constraint/scope guard."
                    )
                ok_align, diag = check_clause_diagnostic_alignment(clause, claim_text)
                if not ok_align and diag:
                    warnings.append(f"{item_label} ({clause.clause_id}): {diag}")

        if check_implementation_claims and require_non_empty_for_human_claim and resolved_clauses:
            combined_clause_text = " ".join(
                tok
                for cl in resolved_clauses
                for tok in (cl.statement, *cl.authorized_scope, *cl.behavioral_dimensions)
            ).lower()
            claim_tokens = {
                tok.lower()
                for tok in re.findall(r"\b[A-Za-z_][A-Za-z0-9_.]*\b", claim_text)
            }
            unapproved_locs = sorted(
                loc
                for loc in (claim_tokens & internal_location_idents)
                if not re.search(
                    rf"(?<![A-Za-z0-9_.]){re.escape(loc)}(?![A-Za-z0-9_])(?!\.[A-Za-z_])",
                    combined_clause_text,
                )
            )
            has_non_prescription_guard = bool(_NON_PRESCRIPTION_RE.search(combined_clause_text))
            if unapproved_locs:
                if has_non_prescription_guard:
                    human_auth_ok = False
                    errors.append(
                        f"{item_label} claims human approval for unapproved internal implementation location(s) "
                        f"{unapproved_locs} despite non-prescription contract guard."
                    )
                else:
                    warnings.append(
                        f"{item_label} claims human approval referencing repository implementation location(s) "
                        f"{unapproved_locs} absent from bound clause scope (retain review_required unless explicitly approved)."
                    )
            for excl_match in _INDIRECT_CALLER_EXCLUDE_RE.finditer(combined_clause_text):
                raw_cats = excl_match.group(1) or ""
                excluded_terms = [
                    w.strip().rstrip("s")
                    for w in re.split(r"[,;/]|\band\b", raw_cats)
                    if len(w.strip()) > 3
                ]
                for term in excluded_terms:
                    if re.search(rf"\b{re.escape(term)}s?\b", claim_text.lower()) and not re.search(
                        rf"\b(?:preserve|without changing|no changes? to)\b[^.\n]{{0,40}}\b{re.escape(term)}s?\b",
                        claim_text.lower(),
                    ):
                        human_auth_ok = False
                        errors.append(
                            f"{item_label} claims human approval involving indirect caller '{term}' excluded by bound clause scope."
                        )

    for req in draft.functional_requirements:
        req_refs = _collect_refs(req.human_decision_id, req.human_decision_ids)
        if req_refs or req.source_kind == "human_approved_decision":
            _validate_clause_refs_for_item(
                item_label=f"Requirement '{req.req_id}'",
                ref_ids=req_refs,
                legacy_req_targets=[req.req_id],
                require_non_empty_for_human_claim=(req.source_kind == "human_approved_decision"),
                claim_text=f"{req.title} {req.description}",
                allow_scope_guard=False,
            )

        if req.source_kind == "directly_stated":
            if not req.source_issue_excerpt or not req.source_issue_excerpt.strip():
                warnings.append(
                    f"Directly stated requirement '{req.req_id}' lacks verbatim source_issue_excerpt."
                )
            elif _norm_ws(req.source_issue_excerpt) not in issue_norm:
                warnings.append(
                    f"Requirement '{req.req_id}' source_issue_excerpt does not match original issue text verbatim."
                )
            req_text = f"{req.title} {req.description}"
            cited_code_tokens = [
                m.group(1) or m.group(2)
                for m in re.finditer(
                    r"`([A-Za-z_][A-Za-z0-9_.()]*)`|\b([A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*)\b",
                    req_text,
                )
            ]
            for raw_tok in cited_code_tokens:
                clean_tok = raw_tok.split("(", 1)[0].strip()
                if not clean_tok:
                    continue
                low_tok = clean_tok.lower()
                head_tok = low_tok.split(".", 1)[0]
                is_dotted_repo = "." in low_tok and (
                    head_tok in known_repo_idents or low_tok in known_repo_idents
                )
                is_known_symbol = low_tok in known_repo_idents
                if (is_dotted_repo or is_known_symbol) and _norm_ws(clean_tok) not in issue_norm:
                    warnings.append(
                        f"Requirement '{req.req_id}' is labeled 'directly_stated' but introduces repository symbol "
                        f"'{clean_tok}' absent from the original issue text (use 'repository_derived' or 'inferred_design_suggestion')."
                    )
        elif req.source_kind == "repository_derived":
            if not req.source_evidence_ids:
                reference_ok = False
                errors.append(
                    f"Repository-derived requirement '{req.req_id}' must reference at least one verified repository evidence ID in source_evidence_ids."
                )
            if req.source_issue_excerpt and req.source_issue_excerpt.strip():
                if _norm_ws(req.source_issue_excerpt) not in issue_norm:
                    warnings.append(
                        f"Repository-derived requirement '{req.req_id}' cites a non-matching source_issue_excerpt."
                    )
        elif req.source_kind == "inferred_design_suggestion":
            warnings.append(
                f"Requirement '{req.req_id}' is AI-inferred ('inferred_design_suggestion') and lacks human confirmation."
            )

    for dd in draft.proposed_design_decisions:
        dd_refs = _collect_refs(dd.human_decision_id, dd.human_decision_ids)
        if dd.approved_by_human or dd.source_kind == "human_approved_decision" or dd_refs:
            _validate_clause_refs_for_item(
                item_label=f"Design decision '{dd.decision_id}'",
                ref_ids=dd_refs,
                legacy_req_targets=list(dd.affected_requirements),
                require_non_empty_for_human_claim=(dd.approved_by_human or dd.source_kind == "human_approved_decision"),
                claim_text=f"{dd.statement} {dd.rationale}",
                allow_scope_guard=True,
                check_implementation_claims=True,
            )

    for con in draft.approved_constraint_bindings:
        if con.clause_ids:
            _validate_clause_refs_for_item(
                item_label=f"Constraint '{con.constraint_id}'",
                ref_ids=con.clause_ids,
                legacy_req_targets=[],
                require_non_empty_for_human_claim=False,
                claim_text=con.statement,
                allow_scope_guard=True,
            )

    for vp in draft.constraint_verification_plans:
        for ref_id in vp.clause_ids:
            if ref_id not in clause_by_ref:
                reference_ok = False
                human_auth_ok = False
                errors.append(
                    f"ConstraintVerificationPlan '{vp.plan_id}' references unknown clause '{ref_id}'."
                )

    for a in draft.explicit_assumptions:
        kind, msg = detect_assumption_overlap_or_conflict(a, context.stable_contract_clauses)
        if kind == "unknown_clause" and msg:
            reference_ok = False
            human_auth_ok = False
            errors.append(msg)
        elif kind is not None and msg:
            warnings.append(msg)

    for q in draft.unresolved_questions:
        for ref_id in q.resolved_by_decision_ids:
            if ref_id not in clause_by_ref:
                reference_ok = False
                human_auth_ok = False
                errors.append(
                    f"UnresolvedQuestion '{q.question_id}' cites unknown resolved decision '{ref_id}'."
                )

    # Build deterministic Contract Coverage Matrix
    coverage_matrix, cov_warnings, cov_conflicts = evaluate_contract_coverage(
        draft, context.stable_contract_clauses, strict_coverage=True
    )
    warnings.extend(cov_warnings)
    warnings.extend(cov_conflicts)
    for cov_entry in coverage_matrix:
        if cov_entry.coverage_status in {"partial", "missing", "conflicting"}:
            planned_verification_ok = False

    # 5. Scope & solution-patch leakage check
    scope_ok = True
    if _BUG_SCOPE_RE.search(draft.task_title) or _BUG_SCOPE_RE.search(draft.problem_statement):
        scope_ok = False
        errors.append("Task title or problem statement frames a bug fix rather than feature development.")
    for blob_label, blob_text in (
        ("problem_statement", draft.problem_statement),
        *((f"requirement:{r.req_id}", r.description) for r in draft.functional_requirements),
        *((f"criterion:{c.ac_id}", c.criterion) for c in draft.acceptance_criteria),
    ):
        if _has_patch_or_solution_leak(blob_text):
            scope_ok = False
            errors.append(f"Solution patch or full implementation block leaked inside '{blob_label}'.")

    checks.append(
        ValidationCheckItem(
            check_name="feature_scope_and_anti_leak",
            passed=scope_ok,
            severity="info" if scope_ok else "error",
            detail="Feature-development scope preserved with no leaked reference patch." if scope_ok else "Scope violation or patch leak detected.",
        )
    )
    checks.append(
        ValidationCheckItem(
            check_name="human_authorization_and_contract_coverage",
            passed=human_auth_ok and not bool(cov_warnings or cov_conflicts),
            severity="info" if (human_auth_ok and not cov_warnings and not cov_conflicts) else ("error" if not human_auth_ok else "warning"),
            detail=(
                "All contract clauses authorized and completely traced."
                if (human_auth_ok and not cov_warnings and not cov_conflicts)
                else "Unauthorized references, incomplete contract coverage, or semantic alignment warnings detected."
            ),
        )
    )

    report = TaskValidationReport(
        task_id=task_id,
        generation_id=generation_id,
        candidate_id=verified.candidate_id,
        baseline_head_sha=verified.baseline_head_sha,
        structural_valid=structural_ok,
        reference_valid=reference_ok,
        excerpt_integrity_valid=excerpt_ok,
        scope_valid=scope_ok,
        structural_traceability_valid=traceability_ok,
        human_authorization_valid=human_auth_ok,
        planned_verification_valid=planned_verification_ok,
        unconnected_evidence_ids=unconnected_evidence,
        contract_coverage_matrix=coverage_matrix,
        semantic_support_warnings=list(dict.fromkeys(warnings)),
        errors=list(dict.fromkeys(errors)),
        checks=checks,
        final_disposition="rejected",  # Assigned deterministically by gate.py
        disposition_reasons=[],
    )
    return draft, report
