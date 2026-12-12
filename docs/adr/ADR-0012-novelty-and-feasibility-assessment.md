# ADR-0012: Static Evidence-Backed Novelty, Feasibility, and Diversity Assessment

- **Status**: `IMPLEMENTED`, `VERIFIED` (v1.0.0 & v1.1.0 Structural Evidence Hardening verified on synthetic fixture repos and `target/click` with byte-identical replay)

## Context
Phase 2 (`repoforge.demand`) extracts candidate developer requests grounded in real GitHub issues (`pallets/click`) with `novelty_status="pending"` and `feasibility_status="pending"`. Downstream task synthesis (Engines 04–09) requires independent verification against the pinned Click `8.5.1` (`cf19179e...`) codebase so already-implemented issues (e.g., `#3822` generic `click.Path`), non-feature scopes, conflicting snapshots, and unportable or invariant-breaking requests are filtered out without hardcoding Click outcomes.

## Decision
1. Implement `repoforge.assess` (`python -m repoforge assess`) as a strictly read-only static analyzer over `RepoIndex`, verified `GitHubSnapshot` raw issue records, `CandidateManifest`, and optional `ReviewRequiredManifest` inputs.
2. Verify every candidate record directly against its raw snapshot payload (`owner`, `repo`, `issue_number`, `title`, `body`, `labels`, `state`, `url`) rather than trusting self-reported fingerprints alone; merge cross-snapshot duplicates by canonical `(owner, repo, issue_number)` while preserving all contributing `SourceManifestRef` records and flagging snapshot conflicts for review.
3. Separate four distinct axes: behavioral novelty (`novel`, `partially_implemented`, `already_implemented`, `uncertain`), static feasibility (`feasible`, `conditional`, `infeasible`, `uncertain`, always with `runtime_verified=false`), feature-development scope (`new_feature`, `enhancement`, `bug_fix`, `documentation`, `maintenance`, `uncertain`), and 3-way eligibility (`eligible`, `review_required`, `excluded`) plus 7-axis diversity profiling.
4. Keep `novelty` conservative: absence of keywords alone, GitHub `open`/`closed` state, or uncorroborated `CHANGES.md` issue references must never establish novelty or shipped status.
5. Never import, execute, or `eval`/`exec` target code; enforce `filter_eligible_tracked_files`, symlink/junction rejection, size/file bounds, and `output_guard` protection of all preserved demand & index evidence (even when omitted from CLI args).

## Alternatives Considered
- **Accepting `candidates.json` without cross-checking raw `github_snapshot.json` records** *(Newly evaluated alternative)*: Rejected because tampered or drifted manifests could slip past a self-reported SHA-256 string.
- **Using LLM reasoning for Engine 03 v1** *(Newly evaluated alternative)*: Rejected to uphold deterministic reproducibility, auditability, zero new dependencies, and no external LLM calls during indexing/assessment.
- **Forcing at least 5 eligible candidates by loosening feasibility/novelty gates** *(Newly evaluated alternative)*: Rejected to avoid promoting conditional, uncertain, or duplicate-heavy tasks into downstream generation.

## Consequences
- **v1.1.0 Structural Evidence Hardening**: Removed phrase-list promotion rules from `novelty.py`, separated `example_parameters` and `unresolved_design_choices`, added bounded full-body AST structural inspection (`calls_made`, `dict_return_keys`, `uses_percent_formatting`, `formatting_placeholders`, `context_managers`, `conditional_branches`, `attribute_assigns`, `subscript_or_slice_targets`), replaced Click-specific compatibility strings with generic dependency/Python-version/docstring-constraint fields, enforced intra-manifest duplicate rejection + `RepoIndex` hash verification, and isolated outputs under `artifacts/assessment_v1_1/` & `artifacts/assessment_accepted_v1_1/` while protecting `1.0.0` evidence.
- Every assessed candidate is reconciled across 6 deterministic manifests (`schema_version = "1.1.0"`, `assessment_version = "1.1.0"`) with zero machine-specific paths or wall-clock timestamps.
- Read-only `target/click` v1.1.0 evaluation excludes `#3822` as `already_implemented`, promotes `1` accepted-only (`#3022`) and `2` combined-pool (`#3022`, `#2683`) candidates to `eligible`, and cleanly routes ambiguous/unsettled candidates (`#2679`, `#742`, `#2771`, `#2881`, `#2992`, `#1428`) to `review_required`.

## Trade-Offs
- Conservative evidence rules keep well-phrased but symbol-incomplete requests (e.g. `#2771`, `#2881`, `#3888`) in `review_required` (`uncertain`) until human review or deeper AST dataflow support is added.
- Static feasibility cannot guarantee compilation or passing downstream unit tests (`runtime_verified=false` until Engines 05–08).

## Supporting Evidence
- [docs/engines/03_NOVELTY_FEASIBILITY.md](../engines/03_NOVELTY_FEASIBILITY.md)
- [artifacts/assessment_accepted/eligible_candidates.json](../../artifacts/assessment_accepted/eligible_candidates.json)
- [artifacts/assessment/eligible_candidates.json](../../artifacts/assessment/eligible_candidates.json)
