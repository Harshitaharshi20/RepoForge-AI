# ADR-0005: Heuristic Test Mappings vs. Runtime Coverage

- **Status**: `IMPLEMENTED`, `VERIFIED`

## Context
Downstream task generation benefits from knowing which test files exercise which source modules, yet Engine 01 must remain strictly static and read-only without executing target test suites under `coverage.py`.

## Decision
Infer static test-to-module relationships in `test_mapper.py` using explicit signals (`direct_module_import`, `symbol_import`, `reexport_resolution`, `naming_convention`, `symbol_reference`), attaching `supporting_evidence`, numeric `confidence`, `confidence_level`, `is_runtime_coverage: Literal[False] = False`, and explicit disclaimers.

## Alternatives Considered
- **Running `pytest --cov` inside Engine 01**: Rejected because executing target tests violates pure static indexing and introduces runtime/platform variability (`102 skipped` on Windows in `reports/baseline.txt`).

## Consequences
- `artifacts/repo_index.json` and `reports/repo_intel_v1.md` provide grounded test-location hints (`165` mappings on Click) while preventing downstream stages from mistaking static hints for runtime execution coverage.

## Trade-Offs
- Modules imported only conditionally at runtime (e.g., `click._winconsole` inside `click._compat`) appear in `unmapped_source_modules`.

## Supporting Evidence
- [repoforge/intel/models.py](../../repoforge/intel/models.py#L171-L203)
- [repoforge/intel/test_mapper.py](../../repoforge/intel/test_mapper.py)
- [reports/repo_intel_v1.md](../../reports/repo_intel_v1.md#L95-L103)
