"""Deterministic quality gate owning final Phase 4 task generation dispositions."""

from __future__ import annotations

from repoforge.generate.models import GeneratedTaskDraft
from repoforge.generate.models import GenerationContextBundle
from repoforge.generate.models import GenerationDisposition
from repoforge.generate.models import ProposedDesignDecision
from repoforge.generate.models import StableContractClause
from repoforge.generate.models import TaskValidationReport
from repoforge.generate.provenance import VerifiedGenerationInputs
from repoforge.generate.validator import _collect_refs


def apply_quality_gate(
    draft: GeneratedTaskDraft | None,
    validation: TaskValidationReport,
    *,
    verified: VerifiedGenerationInputs,
    context: GenerationContextBundle,
) -> tuple[GenerationDisposition, list[str]]:
    """Assign generation_status strictly via deterministic checks (never delegated to AI)."""
    if (
        draft is None
        or not validation.structural_valid
        or not validation.reference_valid
        or not validation.excerpt_integrity_valid
        or not validation.scope_valid
        or not validation.structural_traceability_valid
        or not validation.human_authorization_valid
        or validation.errors
    ):
        reasons = [f"rejected:{err}" for err in validation.errors[:4]] or [
            "rejected:failed_deterministic_validation"
        ]
        validation.final_disposition = "rejected"
        validation.disposition_reasons = reasons
        return "rejected", reasons

    blocking_reasons: list[str] = []
    clause_by_ref: dict[str, StableContractClause] = {}
    for cl in context.stable_contract_clauses:
        clause_by_ref[cl.clause_id] = cl
        clause_by_ref[cl.decision_id] = cl

    if verified.decision.outcome == "review_required" and not context.stable_contract_clauses:
        blocking_reasons.append(
            "upstream_phase3_review_required_without_human_resolution"
        )

    if context.has_critical_omissions:
        blocking_reasons.append("critical_baseline_context_omitted_or_truncated")

    if not validation.planned_verification_valid:
        blocking_reasons.append("planned_verification_coverage_incomplete")

    if validation.unconnected_evidence_ids:
        blocking_reasons.append(
            f"unconnected_evidence_ids:{validation.unconnected_evidence_ids[:6]}"
        )

    for warn in validation.semantic_support_warnings:
        blocking_reasons.append(f"semantic_uncertainty:{warn}")

    # Enforce that AI proposals cannot self-approve human status unless bound to verified contract clauses
    normalized_decisions: list[ProposedDesignDecision] = []
    for dd in draft.proposed_design_decisions:
        dd_refs = _collect_refs(dd.human_decision_id, dd.human_decision_ids)
        resolved_clauses = [clause_by_ref[r] for r in dd_refs if r in clause_by_ref]
        all_found = bool(dd_refs) and len(resolved_clauses) == len(dd_refs)
        legacy_ok = all(
            (not cl.is_legacy_positional)
            or (
                bool(dd.affected_requirements)
                and set(dd.affected_requirements).issubset(set(cl.applies_to_requirement_ids))
            )
            for cl in resolved_clauses
        )
        is_verified_human = (
            all_found
            and legacy_ok
            and verified.human_decision_fingerprint is not None
        )
        normalized_decisions.append(
            dd.model_copy(
                update={
                    "approved_by_human": is_verified_human,
                    "source_kind": (
                        "human_approved_decision" if is_verified_human else "inferred_design_suggestion"
                    ),
                }
            )
        )
        if not is_verified_human:
            blocking_reasons.append(
                f"unapproved_design_decision:{dd.decision_id}:{dd.statement[:80]}"
            )
    draft.proposed_design_decisions = normalized_decisions

    for req in draft.functional_requirements:
        req_refs = _collect_refs(req.human_decision_id, req.human_decision_ids)
        resolved_clauses = [clause_by_ref[r] for r in req_refs if r in clause_by_ref]
        all_found = bool(req_refs) and len(resolved_clauses) == len(req_refs)
        legacy_ok = all(
            (not cl.is_legacy_positional) or (req.req_id in cl.applies_to_requirement_ids)
            for cl in resolved_clauses
        )
        req_human_bound = (
            all_found
            and legacy_ok
            and verified.human_decision_fingerprint is not None
        )
        if req.source_kind == "inferred_design_suggestion" and not req_human_bound:
            blocking_reasons.append(f"unapproved_inferred_requirement:{req.req_id}")
        elif req.is_blocking and not req_human_bound:
            blocking_reasons.append(f"blocking_requirement_unconfirmed:{req.req_id}")

    for cov in validation.contract_coverage_matrix:
        if cov.coverage_status != "covered":
            blocking_reasons.append(
                f"contract_clause_{cov.coverage_status}:{cov.clause_id}:{'; '.join(cov.missing_links or cov.conflict_warnings)[:80]}"
            )

    for q in draft.unresolved_questions:
        if q.is_blocking:
            blocking_reasons.append(f"blocking_unresolved_question:{q.question_id}:{q.question[:80]}")

    for a in draft.explicit_assumptions:
        if a.requires_human_confirmation:
            blocking_reasons.append(
                f"assumption_requires_human_confirmation:{a.assumption_id}"
            )

    dedup_blocking = list(dict.fromkeys(blocking_reasons))
    validation.blocking_reasons = dedup_blocking

    if dedup_blocking:
        validation.final_disposition = "review_required"
        validation.disposition_reasons = [
            f"review_required:{r}" for r in dedup_blocking[:10]
        ]
        return "review_required", validation.disposition_reasons

    approved_reason = ["approved:verified_provenance_grounded_traceable_and_unambiguous"]
    validation.final_disposition = "approved_for_test_generation"
    validation.disposition_reasons = approved_reason
    return "approved_for_test_generation", approved_reason
