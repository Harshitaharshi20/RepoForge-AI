"""Deterministic staged package writers and instruction.md renderer for Phase 4."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import tempfile

from repoforge.generate.models import GenerationResult
from repoforge.generate.models import PackageCompletionMarker
from repoforge.generate.models import ProviderFailureDiagnostic
from repoforge.intel.output_guard import OutputDestinationSpec
from repoforge.intel.output_guard import validate_output_path_set
from repoforge.intel.reporter import atomic_write_text

GENERATE_ENGINE_MARKER = "repoforge-generate-v1"
INSTRUCTION_MD_PREFIX = "# Task Specification:"


def render_instruction_markdown(result: GenerationResult) -> str:
    """Render sanitized developer-facing task instruction Markdown with exactly one trailing newline."""
    spec = result.task_spec
    meta = result.metadata
    val = result.validation_report

    origin_label = "MOCK OUTPUT" if meta.provider_id == "mock" else f"PROVIDER `{meta.provider_id}`"
    lines: list[str] = [
        f"{INSTRUCTION_MD_PREFIX} {spec.task_title}",
        "",
        "> [!IMPORTANT]",
        f"> Generated via **{origin_label}** (`model={meta.model_id}`, `prompt={meta.prompt_version}`). "
        "`runtime_verified=false` (static grounding & structural validation only; no solution patch generated).",
        "",
        "## Provenance & Status",
        "",
        f"- **Task ID**: `{spec.task_id}` (`generation_id={spec.generation_id}`, revision `{spec.specification_revision}`)",
        f"- **Candidate ID**: `{spec.candidate_id}` ([#{spec.issue_provenance.issue_number}]({spec.issue_provenance.url}))",
        f"- **Target Repository**: `{spec.owner}/{spec.repo}` @ `{spec.baseline_head_sha}`",
        f"- **Quality Gate Disposition**: `{spec.generation_status}`",
        f"- **Reasons**: `{spec.status_reasons}`",
        f"- **Validation**: `structural={val.structural_valid}`, `reference={val.reference_valid}`, `excerpt_integrity={val.excerpt_integrity_valid}`, `scope={val.scope_valid}`, `traceability={val.structural_traceability_valid}`, `human_auth={val.human_authorization_valid}`, `verification_plan={val.planned_verification_valid}`",
        "",
        "## Problem Statement",
        "",
        spec.problem_statement.strip(),
        "",
        "## Functional Requirements",
        "",
    ]

    for req in spec.functional_requirements:
        hd_suffix = (
            f" (decisions: `{', '.join(req.human_decision_ids)}`)"
            if req.human_decision_ids
            else ""
        )
        lines.append(
            f"- **`{req.req_id}`** [`{req.source_kind}`] **{req.title}**: {req.description}{hd_suffix}"
        )
        if req.source_issue_excerpt:
            lines.append(f"  - *Issue Excerpt*: \"{req.source_issue_excerpt}\"")
        if req.source_evidence_ids:
            lines.append(f"  - *Evidence*: `{', '.join(req.source_evidence_ids)}`")

    lines.extend(["", "## Acceptance Criteria", ""])
    for ac in spec.acceptance_criteria:
        lines.append(
            f"- **`{ac.ac_id}`** (`{ac.verification_type}`, covers `{', '.join(ac.requirement_ids)}`): "
            f"{ac.criterion} — *Observable*: {ac.observable_outcome}"
        )

    lines.extend(["", "## Implementation Constraints & Compatibility", ""])
    for item in spec.implementation_constraints:
        lines.append(f"- {item}")
    for comp in spec.compatibility_requirements:
        lines.append(f"- **Compatibility**: {comp}")
    for cb in spec.approved_constraint_bindings:
        lines.append(
            f"- **`{cb.constraint_id}`** (`{cb.category}`, `{cb.verification_method}`, clauses: `{', '.join(cb.clause_ids)}`): {cb.statement}"
        )
    if spec.constraint_verification_plans:
        lines.extend(["", "## Non-Test Constraint Verification Plans", ""])
        for plan in spec.constraint_verification_plans:
            lines.append(
                f"- **`{plan.plan_id}`** (`{plan.verification_method}`, clauses: `{', '.join(plan.clause_ids)}`, constraints: `{', '.join(plan.constraint_ids)}`): "
                f"{plan.inspection_target} — *Pass Condition*: {plan.pass_condition}"
            )

    if spec.approved_contract_clauses:
        lines.extend(["", "## Approved Stable Contract Clauses", ""])
        for clause in spec.approved_contract_clauses:
            lines.append(
                f"- **`{clause.clause_id}`** (`{clause.decision_id}`, category=`{clause.decision_category}`, "
                f"verify=`{clause.required_verification_method}`): {clause.statement}"
            )

    if spec.contract_coverage_matrix:
        lines.extend(["", "## Contract Coverage Matrix", ""])
        for entry in spec.contract_coverage_matrix:
            refs = (
                entry.referenced_requirements
                + entry.referenced_constraints
                + entry.referenced_verification_plans
            )
            lines.append(
                f"- **`{entry.decision_id}`** (`{entry.clause_id}`): status=`{entry.coverage_status}`, "
                f"refs=`{', '.join(refs) or 'none'}`, acs=`{', '.join(entry.referenced_acceptance_criteria) or 'none'}`, "
                f"scenarios=`{', '.join(entry.referenced_test_scenarios) or 'none'}`"
            )
            if entry.missing_links:
                lines.append(f"  - *Missing*: {', '.join(entry.missing_links)}")
            if entry.conflict_warnings:
                lines.append(f"  - *Warnings*: {', '.join(entry.conflict_warnings)}")

    lines.extend(["", "## Non-Goals", ""])
    for ng in spec.non_goals:
        lines.append(f"- {ng}")

    lines.extend(["", "## Relevant Files & Symbols", ""])
    for rfs in spec.relevant_files_and_symbols:
        sym = f"`{rfs.symbol_name}`" if rfs.symbol_name else "-"
        lines.append(
            f"- `{rfs.file_path}` (L{rfs.line_start}–{rfs.line_end}, {sym}, `{rfs.evidence_id}`): {rfs.role}"
        )
    if result.context.unresolved_calls:
        lines.append(
            f"- **Unresolved Dynamic/Receiver Calls Recorded**: `{len(result.context.unresolved_calls)}` (see `evidence.json`; not expanded across unrelated classes)"
        )

    lines.extend(["", "## Proposed Design Decisions & Unresolved Questions", ""])
    if spec.proposed_design_decisions:
        for dd in spec.proposed_design_decisions:
            lines.append(
                f"- **`{dd.decision_id}`** (`{dd.source_kind}`, `approved_by_human={dd.approved_by_human}`): "
                f"{dd.statement} — *{dd.rationale}*"
            )
    if spec.unresolved_questions:
        for q in spec.unresolved_questions:
            lines.append(
                f"- **`{q.question_id}`** (`is_blocking={q.is_blocking}`): {q.question} ({q.why_it_matters})"
            )

    # Guarantee exactly one trailing newline at EOF (never extra blank lines).
    return "\n".join(lines).rstrip("\n") + "\n"


def get_task_package_files(package_dir: Path) -> dict[str, Path]:
    """Canonical file layout inside artifacts/tasks/<task-id>/<generation-id>/."""
    return {
        "task_spec": package_dir / "task_spec.json",
        "instruction": package_dir / "instruction.md",
        "acceptance_criteria": package_dir / "acceptance_criteria.json",
        "test_plan": package_dir / "test_plan.json",
        "evidence": package_dir / "evidence.json",
        "generation_metadata": package_dir / "generation_metadata.json",
        "validation": package_dir / "validation.json",
        "complete": package_dir / "COMPLETE.json",
    }


def validate_task_package_paths(
    package_dir: Path,
    *,
    repo_root: Path,
    workspace_root: Path,
    allow_custom_output_dir: bool,
    protected_input_paths: list[Path],
) -> dict[str, Path]:
    """Validate every task-package destination path before invoking an AI provider."""
    from repoforge.intel.errors import UnsafeOutputPathError
    from repoforge.intel.output_guard import resolve_path_safely

    resolved_pkg_dir = resolve_path_safely(package_dir, base_dir=workspace_root)
    artifacts_dir = (workspace_root / "artifacts").resolve()
    try:
        rel_art = resolved_pkg_dir.relative_to(artifacts_dir)
        top_part = rel_art.parts[0].lower() if rel_art.parts else ""
        if top_part.startswith(("demand", "assessment")) or resolved_pkg_dir == artifacts_dir:
            raise UnsafeOutputPathError(
                f"Cannot write task package inside protected Phase 2/3 evidence directory '{package_dir}'."
            )
    except ValueError:
        pass

    files = get_task_package_files(package_dir)
    if package_dir.exists() and any(p.exists() for p in files.values()):
        raise UnsafeOutputPathError(
            f"Refusing to overwrite existing task generation package '{package_dir}'. "
            "Use a separate --output-root or preserve prior generation attempts."
        )

    specs = [
        OutputDestinationSpec(
            path=files["task_spec"],
            label="task_spec.json",
            kind="json",
            expected_engines=(GENERATE_ENGINE_MARKER,),
        ),
        OutputDestinationSpec(
            path=files["instruction"],
            label="instruction.md",
            kind="markdown",
            expected_md_prefixes=(INSTRUCTION_MD_PREFIX,),
        ),
        OutputDestinationSpec(
            path=files["acceptance_criteria"],
            label="acceptance_criteria.json",
            kind="json",
            expected_engines=(GENERATE_ENGINE_MARKER,),
        ),
        OutputDestinationSpec(
            path=files["test_plan"],
            label="test_plan.json",
            kind="json",
            expected_engines=(GENERATE_ENGINE_MARKER,),
        ),
        OutputDestinationSpec(
            path=files["evidence"],
            label="evidence.json",
            kind="json",
            expected_engines=(GENERATE_ENGINE_MARKER,),
        ),
        OutputDestinationSpec(
            path=files["generation_metadata"],
            label="generation_metadata.json",
            kind="json",
            expected_engines=(GENERATE_ENGINE_MARKER,),
        ),
        OutputDestinationSpec(
            path=files["validation"],
            label="validation.json",
            kind="json",
            expected_engines=(GENERATE_ENGINE_MARKER,),
        ),
        OutputDestinationSpec(
            path=files["complete"],
            label="COMPLETE.json",
            kind="json",
            expected_engines=(GENERATE_ENGINE_MARKER,),
        ),
    ]
    resolved = validate_output_path_set(
        specs,
        repo_root=repo_root,
        workspace_root=workspace_root,
        allow_custom_output_dir=allow_custom_output_dir,
        protected_input_paths=protected_input_paths,
    )
    keys = list(files.keys())
    return {k: path for k, path in zip(keys, resolved)}


def write_task_package_staged(
    result: GenerationResult,
    *,
    resolved_files: dict[str, Path],
) -> dict[str, Path]:
    """Write all package files into a staging folder and publish atomically with COMPLETE.json last."""
    target_dir = resolved_files["task_spec"].parent
    target_dir.parent.mkdir(parents=True, exist_ok=True)
    staging_dir = Path(
        tempfile.mkdtemp(
            dir=target_dir.parent,
            prefix=f".staging-{target_dir.name}-",
        )
    )
    try:
        file_contents = {
            "task_spec.json": result.task_spec.model_dump_json(indent=2) + "\n",
            "instruction.md": result.instruction_markdown,
            "acceptance_criteria.json": result.acceptance_artifact.model_dump_json(indent=2) + "\n",
            "test_plan.json": result.test_plan_artifact.model_dump_json(indent=2) + "\n",
            "evidence.json": result.evidence_artifact.model_dump_json(indent=2) + "\n",
            "generation_metadata.json": result.metadata.model_dump_json(indent=2) + "\n",
            "validation.json": result.validation_report.model_dump_json(indent=2) + "\n",
        }
        written_names: list[str] = []
        for fname, content in file_contents.items():
            atomic_write_text(staging_dir / fname, content)
            written_names.append(fname)

        marker = PackageCompletionMarker(
            task_id=result.task_spec.task_id,
            generation_id=result.task_spec.generation_id,
            final_disposition=result.task_spec.generation_status,
            completed_files=sorted(written_names),
        )
        atomic_write_text(staging_dir / "COMPLETE.json", marker.model_dump_json(indent=2) + "\n")

        if target_dir.exists():
            target_dir.rmdir()  # Only succeeds if empty
        os.replace(staging_dir, target_dir)
        return resolved_files
    except Exception:
        if staging_dir.exists():
            shutil.rmtree(staging_dir, ignore_errors=True)
        raise


def write_failed_generation_diagnostic(
    diagnostic: ProviderFailureDiagnostic,
    *,
    output_root: Path,
    task_id: str,
    generation_id: str,
    repo_root: Path,
    workspace_root: Path,
    allow_custom_output_dir: bool,
    protected_input_paths: list[Path],
) -> Path:
    """Persist bounded sanitized provider failure diagnostics separately from completed task packages."""
    diag_path = output_root / "_failed_diagnostics" / task_id / f"{generation_id}.failure.json"
    specs = [
        OutputDestinationSpec(
            path=diag_path,
            label="failure_diagnostic.json",
            kind="json",
            expected_engines=(GENERATE_ENGINE_MARKER,),
        )
    ]
    resolved = validate_output_path_set(
        specs,
        repo_root=repo_root,
        workspace_root=workspace_root,
        allow_custom_output_dir=allow_custom_output_dir,
        protected_input_paths=protected_input_paths,
    )
    target = resolved[0]
    target.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(target, diagnostic.model_dump_json(indent=2) + "\n")
    return target
